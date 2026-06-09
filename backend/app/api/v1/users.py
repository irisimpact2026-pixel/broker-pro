from datetime import datetime
from typing import Optional
from fastapi import APIRouter, HTTPException, status, Depends, Query
from pydantic import BaseModel, EmailStr
from beanie import PydanticObjectId

from app.models.schemas import User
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
        users = await User.find(
            User.conseiller_id == current_user.id, User.role == "client"
        ).skip(skip).limit(limit).to_list()
        total = await User.find(User.conseiller_id == current_user.id, User.role == "client").count()
    return {"total": total, "page": page, "limit": limit, "items": [_serialize(u) for u in users]}


@router.get("/{user_id}")
async def get_user(user_id: str, current_user: User = Depends(require_conseiller_or_admin)):
    user = await User.get(PydanticObjectId(user_id))
    if not user:
        raise HTTPException(status_code=404, detail="Utilisateur introuvable")
    # Un conseiller ne peut voir que ses propres clients
    if current_user.role == "conseiller" and str(user.conseiller_id) != str(current_user.id):
        raise HTTPException(status_code=403, detail="Accès refusé")
    return _serialize(user)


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


@router.delete("/{user_id}")
async def deactivate_user(user_id: str, _: User = Depends(require_admin)):
    user = await User.get(PydanticObjectId(user_id))
    if not user:
        raise HTTPException(status_code=404, detail="Utilisateur introuvable")
    await user.set({"is_active": False, "updated_at": datetime.utcnow()})
    return {"message": "Compte désactivé"}
