"""
Module Contrats — Workflow 8 étapes BrokerPro.
Numérotation : BRK-YYYY-NNNNN
"""
from datetime import datetime, timedelta
from typing import Optional, List
from fastapi import APIRouter, HTTPException, status, Depends, Query
from pydantic import BaseModel
from beanie import PydanticObjectId

from app.models.schemas import Contrat, Offre, User, Paiement
from app.core.dependencies import get_current_user, require_conseiller_or_admin

router = APIRouter()


# ─── Schémas ─────────────────────────────────────────────────────────────────

class DevisCreate(BaseModel):
    offre_id: str
    client_id: Optional[str] = None        # Admin/conseiller peut créer pour un client
    date_debut: datetime
    garanties_souscrites: List[str] = []
    # Données véhicule (auto)
    immatriculation: Optional[str] = None
    marque_vehicule: Optional[str] = None
    modele_vehicule: Optional[str] = None
    annee_vehicule: Optional[int] = None
    puissance_fiscale: Optional[int] = None
    valeur_venale: Optional[float] = None


async def _next_numero_contrat() -> str:
    year = datetime.utcnow().year
    count = await Contrat.find().count()
    return f"BRK-{year}-{(count + 1):05d}"


def _serialize(c: Contrat) -> dict:
    return {
        "id": str(c.id),
        "client_id": str(c.client_id),
        "conseiller_id": str(c.conseiller_id),
        "offre_id": str(c.offre_id),
        "compagnie_id": str(c.compagnie_id),
        "numero_contrat": c.numero_contrat,
        "type_assurance": c.type_assurance,
        "statut": c.statut,
        "date_debut": c.date_debut.isoformat(),
        "date_fin": c.date_fin.isoformat(),
        "prime_annuelle": c.prime_annuelle,
        "franchise": c.franchise,
        "garanties_souscrites": c.garanties_souscrites,
        "immatriculation": c.immatriculation,
        "marque_vehicule": c.marque_vehicule,
        "modele_vehicule": c.modele_vehicule,
        "annee_vehicule": c.annee_vehicule,
        "puissance_fiscale": c.puissance_fiscale,
        "valeur_venale": c.valeur_venale,
        "signe_client": c.signe_client,
        "signe_conseiller": c.signe_conseiller,
        "date_signature": c.date_signature.isoformat() if c.date_signature else None,
        "devis_url": c.devis_url,
        "police_url": c.police_url,
        "created_at": c.created_at.isoformat(),
    }


# ─── Endpoints ───────────────────────────────────────────────────────────────

@router.post("/devis", status_code=status.HTTP_201_CREATED)

async def create_devis(body: DevisCreate, current_user: User = Depends(get_current_user)):
    # Déterminer le client
    if body.client_id and current_user.role in ("admin", "conseiller"):
        client = await User.get(PydanticObjectId(body.client_id))
    else:
        client = current_user

    if not client:
        raise HTTPException(status_code=404, detail="Client introuvable")

    # KYC obligatoire pour créer un devis
    if client.kyc_status != "verified":
        raise HTTPException(
            status_code=400,
            detail="KYC non validé — le client doit compléter la vérification d'identité avant de souscrire",
        )

    offre = await Offre.get(PydanticObjectId(body.offre_id))
    if not offre or not offre.is_active:
        raise HTTPException(status_code=404, detail="Offre introuvable ou inactive")

    # Le conseiller par défaut est celui assigné au client
    conseiller_id = client.conseiller_id
    if not conseiller_id:
        # Assigner le premier conseiller disponible ou l'admin
        fallback = await User.find_one(User.role == "conseiller", User.is_active == True)
        if fallback:
            conseiller_id = fallback.id
        else:
            admin = await User.find_one(User.role == "admin")
            conseiller_id = admin.id if admin else client.id

    date_fin = body.date_debut + timedelta(days=365)

    contrat = Contrat(
        client_id=client.id,
        conseiller_id=conseiller_id,
        offre_id=offre.id,
        compagnie_id=offre.compagnie_id,
        numero_contrat=await _next_numero_contrat(),
        type_assurance=offre.type_assurance,
        statut="devis",
        date_debut=body.date_debut,
        date_fin=date_fin,
        prime_annuelle=offre.prime_annuelle_min,
        franchise=offre.franchise,
        garanties_souscrites=body.garanties_souscrites or offre.garanties,
        immatriculation=body.immatriculation,
        marque_vehicule=body.marque_vehicule,
        modele_vehicule=body.modele_vehicule,
        annee_vehicule=body.annee_vehicule,
        puissance_fiscale=body.puissance_fiscale,
        valeur_venale=body.valeur_venale,
    )
    await contrat.insert()

    # Avancer le workflow client à l'étape 5 si étape < 5
    if client.workflow_step < 5:
        await client.set({"workflow_step": 5, "updated_at": datetime.utcnow()})

    return _serialize(contrat)


@router.get("")
async def list_contrats(
    statut: Optional[str] = Query(None),
    current_user: User = Depends(get_current_user),
):
    if current_user.role == "client":
        contrats = await Contrat.find(Contrat.client_id == current_user.id).to_list()
    elif current_user.role == "conseiller":
        contrats = await Contrat.find(Contrat.conseiller_id == current_user.id).to_list()
    else:
        contrats = await Contrat.find_all().to_list()

    if statut:
        contrats = [c for c in contrats if c.statut == statut]
    return [_serialize(c) for c in contrats]


@router.get("/{contrat_id}")
async def get_contrat(contrat_id: str, current_user: User = Depends(get_current_user)):
    contrat = await Contrat.get(PydanticObjectId(contrat_id))
    if not contrat:
        raise HTTPException(status_code=404, detail="Contrat introuvable")
    # Vérification d'accès
    if current_user.role == "client" and str(contrat.client_id) != str(current_user.id):
        raise HTTPException(status_code=403, detail="Accès refusé")
    if current_user.role == "conseiller" and str(contrat.conseiller_id) != str(current_user.id):
        raise HTTPException(status_code=403, detail="Accès refusé")
    return _serialize(contrat)


@router.put("/{contrat_id}/signer-client")
async def signer_client(contrat_id: str, current_user: User = Depends(get_current_user)):
    contrat = await Contrat.get(PydanticObjectId(contrat_id))
    if not contrat or str(contrat.client_id) != str(current_user.id):
        raise HTTPException(status_code=404, detail="Contrat introuvable")
    if contrat.signe_client:
        raise HTTPException(status_code=400, detail="Déjà signé par le client")

    updates = {"signe_client": True, "statut": "en_attente_signature"}
    if contrat.signe_conseiller:
        updates["statut"] = "actif"
        updates["date_signature"] = datetime.utcnow()

    await contrat.set(updates)

    # Avancer le workflow
    if current_user.workflow_step < 7:
        await current_user.set({"workflow_step": 7, "updated_at": datetime.utcnow()})

    return _serialize(contrat)


@router.put("/{contrat_id}/signer-conseiller")
async def signer_conseiller(
    contrat_id: str,
    current_user: User = Depends(require_conseiller_or_admin),
):
    contrat = await Contrat.get(PydanticObjectId(contrat_id))
    if not contrat:
        raise HTTPException(status_code=404, detail="Contrat introuvable")
    if current_user.role == "conseiller" and str(contrat.conseiller_id) != str(current_user.id):
        raise HTTPException(status_code=403, detail="Accès refusé")
    if contrat.signe_conseiller:
        raise HTTPException(status_code=400, detail="Déjà signé par le conseiller")

    updates = {"signe_conseiller": True}
    if contrat.signe_client:
        updates["statut"] = "actif"
        updates["date_signature"] = datetime.utcnow()
        # Avancer le client à l'étape 8
        client = await User.get(contrat.client_id)
        if client and client.workflow_step < 8:
            await client.set({"workflow_step": 8, "updated_at": datetime.utcnow()})
        # Créer l'échéance de paiement annuelle
        paiement = Paiement(
            client_id=contrat.client_id,
            contrat_id=contrat.id,
            montant=contrat.prime_annuelle,
            date_echeance=contrat.date_debut + timedelta(days=30),
            statut="en_attente",
        )
        await paiement.insert()

    await contrat.set(updates)
    return _serialize(contrat)


@router.put("/{contrat_id}/resilier")
async def resilier_contrat(
    contrat_id: str,
    current_user: User = Depends(require_conseiller_or_admin),
):
    contrat = await Contrat.get(PydanticObjectId(contrat_id))
    if not contrat:
        raise HTTPException(status_code=404, detail="Contrat introuvable")
    await contrat.set({"statut": "resilie"})
    return {"message": "Contrat résilié", "numero_contrat": contrat.numero_contrat}
