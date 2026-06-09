"""
Module Scoring Risque — Calcul interne, visible uniquement par conseiller/admin.
"""
from datetime import datetime
from typing import Optional
from fastapi import APIRouter, HTTPException, Depends
from pydantic import BaseModel
from beanie import PydanticObjectId

from app.models.schemas import User, Sinistre, Contrat
from app.core.dependencies import require_conseiller_or_admin
from app.services.agent import compute_risk_score

router = APIRouter()


class ScoringRequest(BaseModel):
    client_id: str
    age: Optional[int] = None
    annees_permis: Optional[int] = None
    valeur_venale: Optional[float] = None
    zone: Optional[str] = "autre"   # "tunis" | "autre"
    type_vehicule: Optional[str] = None


@router.post("/calculer")
async def calculer_score(
    body: ScoringRequest,
    current_user: User = Depends(require_conseiller_or_admin),
):
    client = await User.get(PydanticObjectId(body.client_id))
    if not client:
        raise HTTPException(status_code=404, detail="Client introuvable")

    # Historique sinistres
    sinistres = await Sinistre.find(Sinistre.client_id == client.id).to_list()
    sinistres_acceptes = [s for s in sinistres if s.statut == "accepte"]

    # Âge calculé depuis la date de naissance
    age = body.age
    if not age and client.date_naissance:
        age = (datetime.utcnow() - client.date_naissance).days // 365

    profile = {
        "age": age or 35,
        "annees_permis": body.annees_permis or 5,
        "nb_sinistres": len(sinistres_acceptes),
        "valeur_venale": body.valeur_venale or 30000,
        "zone": body.zone or "autre",
    }

    result = compute_risk_score(profile)
    return {
        "client_id": body.client_id,
        "client_nom": f"{client.prenom} {client.nom}",
        **result,
        "nb_sinistres_historique": len(sinistres_acceptes),
        "profile_utilise": profile,
    }


@router.get("/{client_id}")
async def get_score_client(
    client_id: str,
    current_user: User = Depends(require_conseiller_or_admin),
):
    client = await User.get(PydanticObjectId(client_id))
    if not client:
        raise HTTPException(status_code=404, detail="Client introuvable")

    sinistres = await Sinistre.find(Sinistre.client_id == client.id).to_list()
    contrats = await Contrat.find(Contrat.client_id == client.id, Contrat.statut == "actif").to_list()

    # Score basique avec les données disponibles
    age = None
    if client.date_naissance:
        age = (datetime.utcnow() - client.date_naissance).days // 365

    profile = {
        "age": age or 35,
        "annees_permis": 5,
        "nb_sinistres": len([s for s in sinistres if s.statut == "accepte"]),
        "valeur_venale": 30000,
        "zone": "autre",
    }
    result = compute_risk_score(profile)

    return {
        "client_id": client_id,
        "client_nom": f"{client.prenom} {client.nom}",
        "kyc_status": client.kyc_status,
        "nb_contrats_actifs": len(contrats),
        "nb_sinistres_total": len(sinistres),
        **result,
    }
