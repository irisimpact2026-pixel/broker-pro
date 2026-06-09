from typing import List, Optional
from fastapi import APIRouter, HTTPException, status, Depends, Query
from pydantic import BaseModel
from beanie import PydanticObjectId

from app.models.schemas import Offre, Compagnie, User
from app.core.dependencies import require_admin, get_current_user

router = APIRouter()


# ─── Schémas ─────────────────────────────────────────────────────────────────

class CompagnieCreate(BaseModel):
    nom: str
    code: str
    logo_url: Optional[str] = None
    note_solidite: float = 0.0


class OffreCreate(BaseModel):
    compagnie_id: str
    nom: str
    type_assurance: str
    description: str
    garanties: List[str] = []
    prime_annuelle_min: float
    prime_annuelle_max: float
    franchise: float = 0.0
    conditions_eligibilite: List[str] = []
    documents_requis: List[str] = []
    conformite_dda: bool = True


class OffreUpdate(BaseModel):
    nom: Optional[str] = None
    description: Optional[str] = None
    garanties: Optional[List[str]] = None
    prime_annuelle_min: Optional[float] = None
    prime_annuelle_max: Optional[float] = None
    franchise: Optional[float] = None
    is_active: Optional[bool] = None


def _serialize_offre(o: Offre, compagnie: Optional[Compagnie] = None) -> dict:
    return {
        "id": str(o.id),
        "compagnie_id": str(o.compagnie_id),
        "compagnie_nom": compagnie.nom if compagnie else None,
        "nom": o.nom,
        "type_assurance": o.type_assurance,
        "description": o.description,
        "garanties": o.garanties,
        "prime_annuelle_min": o.prime_annuelle_min,
        "prime_annuelle_max": o.prime_annuelle_max,
        "franchise": o.franchise,
        "conditions_eligibilite": o.conditions_eligibilite,
        "documents_requis": o.documents_requis,
        "conformite_dda": o.conformite_dda,
        "is_active": o.is_active,
    }


def _serialize_compagnie(c: Compagnie) -> dict:
    return {
        "id": str(c.id),
        "nom": c.nom,
        "code": c.code,
        "logo_url": c.logo_url,
        "note_solidite": c.note_solidite,
        "is_active": c.is_active,
    }


# ─── Compagnies ───────────────────────────────────────────────────────────────

@router.get("/compagnies")
async def list_compagnies(_: User = Depends(get_current_user)):
    compagnies = await Compagnie.find(Compagnie.is_active == True).to_list()
    return [_serialize_compagnie(c) for c in compagnies]


@router.post("/compagnies", status_code=status.HTTP_201_CREATED)
async def create_compagnie(body: CompagnieCreate, _: User = Depends(require_admin)):
    existing = await Compagnie.find_one(Compagnie.code == body.code)
    if existing:
        raise HTTPException(status_code=409, detail="Code compagnie déjà utilisé")
    c = Compagnie(**body.model_dump())
    await c.insert()
    return _serialize_compagnie(c)


@router.put("/compagnies/{compagnie_id}")
async def update_compagnie(compagnie_id: str, body: CompagnieCreate, _: User = Depends(require_admin)):
    c = await Compagnie.get(PydanticObjectId(compagnie_id))
    if not c:
        raise HTTPException(status_code=404, detail="Compagnie introuvable")
    await c.set(body.model_dump(exclude_none=True))
    return _serialize_compagnie(c)


# ─── Offres ───────────────────────────────────────────────────────────────────

@router.get("")
async def list_offres(
    type_assurance: Optional[str] = Query(None),
    compagnie_id: Optional[str] = Query(None),
    _: User = Depends(get_current_user),
):
    query_filter = {"is_active": True}
    if type_assurance:
        query_filter["type_assurance"] = type_assurance
    if compagnie_id:
        query_filter["compagnie_id"] = PydanticObjectId(compagnie_id)

    offres = await Offre.find(Offre.is_active == True).to_list()
    if type_assurance:
        offres = [o for o in offres if o.type_assurance == type_assurance]
    if compagnie_id:
        offres = [o for o in offres if str(o.compagnie_id) == compagnie_id]

    # Enrichissement avec le nom de la compagnie
    compagnies_cache = {}
    result = []
    for o in offres:
        cid = str(o.compagnie_id)
        if cid not in compagnies_cache:
            compagnies_cache[cid] = await Compagnie.get(o.compagnie_id)
        result.append(_serialize_offre(o, compagnies_cache[cid]))
    return result


@router.get("/{offre_id}")
async def get_offre(offre_id: str, _: User = Depends(get_current_user)):
    o = await Offre.get(PydanticObjectId(offre_id))
    if not o:
        raise HTTPException(status_code=404, detail="Offre introuvable")
    compagnie = await Compagnie.get(o.compagnie_id)
    return _serialize_offre(o, compagnie)


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_offre(body: OffreCreate, _: User = Depends(require_admin)):
    compagnie = await Compagnie.get(PydanticObjectId(body.compagnie_id))
    if not compagnie:
        raise HTTPException(status_code=404, detail="Compagnie introuvable")
    data = body.model_dump()
    data["compagnie_id"] = PydanticObjectId(body.compagnie_id)
    o = Offre(**data)
    await o.insert()
    return _serialize_offre(o, compagnie)


@router.put("/{offre_id}")
async def update_offre(offre_id: str, body: OffreUpdate, _: User = Depends(require_admin)):
    o = await Offre.get(PydanticObjectId(offre_id))
    if not o:
        raise HTTPException(status_code=404, detail="Offre introuvable")
    await o.set({k: v for k, v in body.model_dump().items() if v is not None})
    return _serialize_offre(o)
