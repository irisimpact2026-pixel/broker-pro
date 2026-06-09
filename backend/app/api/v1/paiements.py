from datetime import datetime
from typing import Optional
from fastapi import APIRouter, HTTPException, status, Depends, Query
from pydantic import BaseModel
from beanie import PydanticObjectId

from app.models.schemas import Paiement, Contrat, User
from app.core.dependencies import get_current_user, require_conseiller_or_admin

router = APIRouter()


class PaiementCreate(BaseModel):
    contrat_id: str
    montant: float
    date_echeance: datetime
    mode_paiement: Optional[str] = None
    reference: Optional[str] = None


class PaiementConfirm(BaseModel):
    mode_paiement: str
    reference: Optional[str] = None


def _serialize(p: Paiement) -> dict:
    return {
        "id": str(p.id),
        "client_id": str(p.client_id),
        "contrat_id": str(p.contrat_id),
        "montant": p.montant,
        "date_echeance": p.date_echeance.isoformat(),
        "date_paiement": p.date_paiement.isoformat() if p.date_paiement else None,
        "statut": p.statut,
        "mode_paiement": p.mode_paiement,
        "reference": p.reference,
    }


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_paiement(
    body: PaiementCreate,
    current_user: User = Depends(require_conseiller_or_admin),
):
    contrat = await Contrat.get(PydanticObjectId(body.contrat_id))
    if not contrat:
        raise HTTPException(status_code=404, detail="Contrat introuvable")

    p = Paiement(
        client_id=contrat.client_id,
        contrat_id=contrat.id,
        montant=body.montant,
        date_echeance=body.date_echeance,
        mode_paiement=body.mode_paiement,
        reference=body.reference,
    )
    await p.insert()
    return _serialize(p)


@router.get("")
async def list_paiements(
    contrat_id: Optional[str] = Query(None),
    statut: Optional[str] = Query(None),
    current_user: User = Depends(get_current_user),
):
    if current_user.role == "client":
        paiements = await Paiement.find(Paiement.client_id == current_user.id).to_list()
    else:
        paiements = await Paiement.find_all().to_list()

    if contrat_id:
        paiements = [p for p in paiements if str(p.contrat_id) == contrat_id]
    if statut:
        paiements = [p for p in paiements if p.statut == statut]
    return [_serialize(p) for p in paiements]


@router.put("/{paiement_id}/confirmer")
async def confirmer_paiement(
    paiement_id: str,
    body: PaiementConfirm,
    current_user: User = Depends(require_conseiller_or_admin),
):
    p = await Paiement.get(PydanticObjectId(paiement_id))
    if not p:
        raise HTTPException(status_code=404, detail="Paiement introuvable")

    await p.set({
        "statut": "paye",
        "date_paiement": datetime.utcnow(),
        "mode_paiement": body.mode_paiement,
        "reference": body.reference or p.reference,
    })
    return _serialize(p)
