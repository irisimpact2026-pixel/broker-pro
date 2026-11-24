from datetime import datetime
from typing import Optional
from fastapi import APIRouter, HTTPException, status, Depends, Query
from pydantic import BaseModel, EmailStr
from beanie import PydanticObjectId

from app.models.schemas import PieceJointe, User
from app.core.dependencies import get_current_user, require_admin, require_conseiller_or_admin

router = APIRouter()


# ─── Schémas ─────────────────────────────────────────────────────────────────

class UserUpdate(BaseModel):
    prenom: Optional[str] = None
    nom: Optional[str] = None
    telephone: Optional[str] = None
    adresse: Optional[str] = None
    date_naissance: Optional[datetime] = None
    cin_numero: Optional[str] = None
    conseiller_id: Optional[str] = None


class UserAdminUpdate(UserUpdate):
    role: Optional[str] = None
    is_active: Optional[bool] = None
    kyc_status: Optional[str] = None
    workflow_step: Optional[int] = None


class WorkflowStepRequest(BaseModel):
    step: int


class KycDecisionRequest(BaseModel):
    decision: str          # "verified" | "rejected" | "pending"
    note: Optional[str] = None


def _serialize(user: User) -> dict:
    return {
        "id": str(user.id),
        "email": user.email,
        "prenom": user.prenom,
        "nom": user.nom,
        "role": user.role,
        "telephone": user.telephone,
        "adresse": user.adresse,
        "cin_numero": user.cin_numero,
        "cin_valide": user.cin_valide,
        "kyc_status": user.kyc_status,
        "workflow_step": user.workflow_step,
        "conseiller_id": str(user.conseiller_id) if user.conseiller_id else None,
        "is_active": user.is_active,
        "created_at": user.created_at.isoformat(),
    }


# ─── Endpoints ───────────────────────────────────────────────────────────────

@router.get("")
async def list_users(
    role: Optional[str] = Query(None),
    page: int = Query(1, ge=1),
    limit: int = Query(20, ge=1, le=100),
    _: User = Depends(require_admin),
):
    skip = (page - 1) * limit
    query = User.find(User.is_active == True)
    if role:
        query = User.find(User.role == role, User.is_active == True)
    users = await query.skip(skip).limit(limit).to_list()
    total = await User.find(User.is_active == True).count()
    return {"total": total, "page": page, "limit": limit, "items": [_serialize(u) for u in users]}


@router.get("/clients")
async def list_mes_clients(
    page: int = Query(1, ge=1),
    limit: int = Query(20, ge=1, le=100),
    current_user: User = Depends(require_conseiller_or_admin),
):
    """Retourne les clients assignés au conseiller connecté (ou tous pour admin)."""
    skip = (page - 1) * limit
    if current_user.role == "admin":
        users = await User.find(User.role == "client").skip(skip).limit(limit).to_list()
        total = await User.find(User.role == "client").count()
    else:
        # Show clients assigned to this conseiller + unassigned clients
        users = await User.find(
            User.role == "client",
            {"$or": [{"conseiller_id": current_user.id}, {"conseiller_id": None}]},
        ).skip(skip).limit(limit).to_list()
        total = await User.find(
            User.role == "client",
            {"$or": [{"conseiller_id": current_user.id}, {"conseiller_id": None}]},
        ).count()
    return {"total": total, "page": page, "limit": limit, "items": [_serialize(u) for u in users]}


@router.get("/{user_id}")
async def get_user(user_id: str, current_user: User = Depends(require_conseiller_or_admin)):
    user = await User.get(PydanticObjectId(user_id))
    if not user:
        raise HTTPException(status_code=404, detail="Utilisateur introuvable")
    # Un conseiller peut voir ses clients et les clients non assignés
    if current_user.role == "conseiller" and user.conseiller_id is not None and str(user.conseiller_id) != str(current_user.id):
        raise HTTPException(status_code=403, detail="Accès refusé")
    return _serialize(user)


@router.patch("/me/workflow_step")
async def advance_workflow_step(
    body: WorkflowStepRequest,
    current_user: User = Depends(get_current_user),
):
    if not (1 <= body.step <= 8):
        raise HTTPException(status_code=400, detail="Étape invalide (1-8)")
    new_step = max(current_user.workflow_step, body.step)
    await current_user.set({"workflow_step": new_step, "updated_at": datetime.utcnow()})
    return {"workflow_step": new_step}


@router.put("/me")
async def update_me(body: UserUpdate, current_user: User = Depends(get_current_user)):
    updates = {k: v for k, v in body.model_dump().items() if v is not None}
    if "conseiller_id" in updates:
        updates["conseiller_id"] = PydanticObjectId(updates["conseiller_id"])
    updates["updated_at"] = datetime.utcnow()
    await current_user.set(updates)
    return _serialize(current_user)


@router.put("/{user_id}")
async def update_user(
    user_id: str,
    body: UserAdminUpdate,
    _: User = Depends(require_admin),
):
    user = await User.get(PydanticObjectId(user_id))
    if not user:
        raise HTTPException(status_code=404, detail="Utilisateur introuvable")
    updates = {k: v for k, v in body.model_dump().items() if v is not None}
    if "conseiller_id" in updates:
        updates["conseiller_id"] = PydanticObjectId(updates["conseiller_id"])
    updates["updated_at"] = datetime.utcnow()
    await user.set(updates)
    return _serialize(user)


@router.put("/{user_id}/kyc")
async def set_kyc_decision(
    user_id: str,
    body: KycDecisionRequest,
    current_user: User = Depends(require_conseiller_or_admin),
):
    """Conseiller ou admin décide du statut KYC d'un client."""
    if body.decision not in ("verified", "rejected", "pending"):
        raise HTTPException(status_code=400, detail="Décision invalide. Valeurs acceptées : verified, rejected, pending")

    client = await User.get(PydanticObjectId(user_id))
    if not client:
        raise HTTPException(status_code=404, detail="Client introuvable")
    if client.role != "client":
        raise HTTPException(status_code=400, detail="L'utilisateur cible doit être un client")

    # Un conseiller ne peut agir que sur ses propres clients (ou non assignés)
    if current_user.role == "conseiller":
        if client.conseiller_id is not None and str(client.conseiller_id) != str(current_user.id):
            raise HTTPException(status_code=403, detail="Ce client n'est pas assigné à votre portefeuille")

    updates: dict = {
        "kyc_status": body.decision,
        "updated_at": datetime.utcnow(),
    }

    if body.decision == "verified":
        updates["cin_valide"] = True
        updates["workflow_step"] = max(client.workflow_step, 4)
        # S'assurer que le client est assigné à ce conseiller
        if current_user.role == "conseiller" and not client.conseiller_id:
            updates["conseiller_id"] = current_user.id
    elif body.decision == "rejected":
        updates["cin_valide"] = False

    await client.set(updates)

    # KYC validé par un humain : la CIN déposée (pièce validée de préférence) devient
    # l'identité du profil, si aucune n'y a encore été confirmée.
    if body.decision == "verified" and not client.cin_numero:
        from app.api.v1.pieces_jointes import appliquer_identite_cin
        cins = await PieceJointe.find(
            PieceJointe.user_id == client.id, PieceJointe.type_document == "cin",
        ).sort("-created_at").to_list()
        cins = [p for p in cins if (p.ocr_extrait or {}).get("cin_numero")]
        piece = next((p for p in cins if p.valide), None) or (cins[0] if cins else None)
        if piece:
            await appliquer_identite_cin(client, piece.ocr_extrait)

    return {
        "message": f"KYC {body.decision} pour {client.prenom} {client.nom}",
        "kyc_status": body.decision,
        "client_id": user_id,
    }


@router.delete("/{user_id}")
async def deactivate_user(user_id: str, _: User = Depends(require_admin)):
    user = await User.get(PydanticObjectId(user_id))
    if not user:
        raise HTTPException(status_code=404, detail="Utilisateur introuvable")
    await user.set({"is_active": False, "updated_at": datetime.utcnow()})
    return {"message": "Compte désactivé"}
