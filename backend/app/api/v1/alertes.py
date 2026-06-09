from fastapi import APIRouter, HTTPException, Depends
from beanie import PydanticObjectId

from app.models.schemas import Alerte, User
from app.core.dependencies import get_current_user

router = APIRouter()


@router.get("")
async def list_alertes(current_user: User = Depends(get_current_user)):
    alertes = await Alerte.find(
        Alerte.user_id == current_user.id
    ).sort(-Alerte.created_at).limit(50).to_list()
    return [
        {
            "id": str(a.id),
            "type_alerte": a.type_alerte,
            "titre": a.titre,
            "message": a.message,
            "lue": a.lue,
            "contrat_id": str(a.contrat_id) if a.contrat_id else None,
            "date_echeance": a.date_echeance.isoformat() if a.date_echeance else None,
            "created_at": a.created_at.isoformat(),
        }
        for a in alertes
    ]


@router.put("/{alerte_id}/lire")
async def marquer_lue(alerte_id: str, current_user: User = Depends(get_current_user)):
    alerte = await Alerte.get(PydanticObjectId(alerte_id))
    if not alerte or str(alerte.user_id) != str(current_user.id):
        raise HTTPException(status_code=404, detail="Alerte introuvable")
    await alerte.set({"lue": True})
    return {"message": "Alerte marquée comme lue"}


@router.put("/lire-toutes")
async def marquer_toutes_lues(current_user: User = Depends(get_current_user)):
    alertes = await Alerte.find(Alerte.user_id == current_user.id, Alerte.lue == False).to_list()
    for a in alertes:
        await a.set({"lue": True})
    return {"message": f"{len(alertes)} alerte(s) marquée(s) comme lue(s)"}


@router.get("/non-lues/count")
async def count_non_lues(current_user: User = Depends(get_current_user)):
    count = await Alerte.find(Alerte.user_id == current_user.id, Alerte.lue == False).count()
    return {"count": count}
