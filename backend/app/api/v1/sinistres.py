"""
Module Sinistres — Déclaration, instruction et scoring fraude interne.
Numérotation : SIN-YYYY-NNNNN
"""
from datetime import datetime
from typing import Optional, List
from fastapi import APIRouter, HTTPException, status, Depends, Query
from pydantic import BaseModel
from beanie import PydanticObjectId

from app.models.schemas import Sinistre, Contrat, User, Alerte
from app.core.dependencies import get_current_user, require_conseiller_or_admin
from app.services.agent import compute_fraud_score

router = APIRouter()


class SinistreCreate(BaseModel):
    contrat_id: str
    type_sinistre: str
    date_sinistre: datetime
    description: str
    lieu: Optional[str] = None
    montant_declare: Optional[float] = None


class SinistreUpdate(BaseModel):
    statut: Optional[str] = None
    montant_indemnise: Optional[float] = None
    commentaires_conseiller: Optional[str] = None


async def _next_numero_sinistre() -> str:
    year = datetime.utcnow().year
    count = await Sinistre.find().count()
    return f"SIN-{year}-{(count + 1):05d}"


def _serialize(s: Sinistre, include_fraud_score: bool = False) -> dict:
    data = {
        "id": str(s.id),
        "client_id": str(s.client_id),
        "contrat_id": str(s.contrat_id),
        "conseiller_id": str(s.conseiller_id) if s.conseiller_id else None,
        "numero_sinistre": s.numero_sinistre,
        "type_sinistre": s.type_sinistre,
        "date_sinistre": s.date_sinistre.isoformat(),
        "description": s.description,
        "lieu": s.lieu,
        "statut": s.statut,
        "montant_declare": s.montant_declare,
        "montant_indemnise": s.montant_indemnise,
        "pieces_jointes": s.pieces_jointes,
        "commentaires_conseiller": s.commentaires_conseiller,
        "created_at": s.created_at.isoformat(),
    }
    # Score fraude visible uniquement par conseiller/admin
    if include_fraud_score:
        data["score_fraude"] = s.score_fraude
    return data


@router.post("", status_code=status.HTTP_201_CREATED)
async def declarer_sinistre(body: SinistreCreate, current_user: User = Depends(get_current_user)):
    contrat = await Contrat.get(PydanticObjectId(body.contrat_id))
    if not contrat:
        raise HTTPException(status_code=404, detail="Contrat introuvable")
    if str(contrat.client_id) != str(current_user.id) and current_user.role not in ("admin", "conseiller"):
        raise HTTPException(status_code=403, detail="Accès refusé")
    if contrat.statut != "actif":
        raise HTTPException(status_code=400, detail="Le contrat doit être actif pour déclarer un sinistre")

    # Historique sinistres du client
    historique = await Sinistre.find(Sinistre.client_id == current_user.id).to_list()

    # Calcul score fraude (interne, silencieux)
    jours_depuis = (datetime.utcnow() - contrat.date_debut).days
    sinistre_data = {
        "jours_depuis_souscription": jours_depuis,
        "montant_declare": body.montant_declare or 0,
    }
    contrat_data = {"valeur_venale": contrat.valeur_venale or 0}
    score = compute_fraud_score(sinistre_data, contrat_data, historique)

    sinistre = Sinistre(
        client_id=current_user.id,
        contrat_id=contrat.id,
        conseiller_id=contrat.conseiller_id,
        numero_sinistre=await _next_numero_sinistre(),
        type_sinistre=body.type_sinistre,
        date_sinistre=body.date_sinistre,
        description=body.description,
        lieu=body.lieu,
        montant_declare=body.montant_declare,
        score_fraude=score,
    )
    await sinistre.insert()

    # Escalade automatique si score fraude élevé → alerte conseiller
    if score > 0.7:
        alerte = Alerte(
            user_id=contrat.conseiller_id,
            type_alerte="sinistre_update",
            titre="Vérification requise — Sinistre à instruire",
            message=f"Le sinistre {sinistre.numero_sinistre} nécessite une vérification approfondie.",
            contrat_id=contrat.id,
        )
        await alerte.insert()

    return _serialize(sinistre)


@router.get("")
async def list_sinistres(
    statut: Optional[str] = Query(None),
    current_user: User = Depends(get_current_user),
):
    if current_user.role == "client":
        sinistres = await Sinistre.find(Sinistre.client_id == current_user.id).to_list()
    elif current_user.role == "conseiller":
        sinistres = await Sinistre.find(Sinistre.conseiller_id == current_user.id).to_list()
    else:
        sinistres = await Sinistre.find_all().to_list()

    if statut:
        sinistres = [s for s in sinistres if s.statut == statut]

    include_score = current_user.role in ("admin", "conseiller")
    return [_serialize(s, include_fraud_score=include_score) for s in sinistres]


@router.get("/{sinistre_id}")
async def get_sinistre(sinistre_id: str, current_user: User = Depends(get_current_user)):
    sinistre = await Sinistre.get(PydanticObjectId(sinistre_id))
    if not sinistre:
        raise HTTPException(status_code=404, detail="Sinistre introuvable")
    if current_user.role == "client" and str(sinistre.client_id) != str(current_user.id):
        raise HTTPException(status_code=403, detail="Accès refusé")
    include_score = current_user.role in ("admin", "conseiller")
    return _serialize(sinistre, include_fraud_score=include_score)


@router.put("/{sinistre_id}")
async def update_sinistre(
    sinistre_id: str,
    body: SinistreUpdate,
    current_user: User = Depends(require_conseiller_or_admin),
):
    sinistre = await Sinistre.get(PydanticObjectId(sinistre_id))
    if not sinistre:
        raise HTTPException(status_code=404, detail="Sinistre introuvable")
    if current_user.role == "conseiller" and str(sinistre.conseiller_id) != str(current_user.id):
        raise HTTPException(status_code=403, detail="Accès refusé")

    updates = {k: v for k, v in body.model_dump().items() if v is not None}
    await sinistre.set(updates)

    # Alerte client si statut change
    if body.statut:
        statut_labels = {
            "accepte": "Sinistre accepté",
            "refuse": "Sinistre refusé",
            "en_instruction": "Sinistre en cours d'instruction",
            "clos": "Dossier sinistre clôturé",
        }
        if body.statut in statut_labels:
            alerte = Alerte(
                user_id=sinistre.client_id,
                type_alerte="sinistre_update",
                titre=statut_labels[body.statut],
                message=f"Votre sinistre {sinistre.numero_sinistre} a été mis à jour : {statut_labels[body.statut]}.",
            )
            await alerte.insert()

    return _serialize(sinistre, include_fraud_score=True)
