"""
Module Pièces jointes — Upload de documents et OCR.
"""
import os
import uuid
import hashlib
from datetime import datetime
from typing import Optional, Any, Dict
from fastapi import APIRouter, HTTPException, UploadFile, File, Form, Depends
from pydantic import BaseModel
from beanie import PydanticObjectId

from app.models.schemas import PieceJointe, User
from app.core.dependencies import get_current_user, require_conseiller_or_admin
from app.core.config import settings
from app.services.ocr_service import extract_cin_data, extract_carte_grise_data, extract_permis_data, classify_document, _CLASSIFY_LABELS

router = APIRouter()

ALLOWED_MIME = {"image/jpeg", "image/png", "image/webp", "application/pdf"}

TYPE_DOC_MAP = {
    "cin": extract_cin_data,
    "carte_grise": extract_carte_grise_data,
    "permis": extract_permis_data,
    "vignette": None,
    "constat": None,
    "facture": None,
    "autre": None,
}


@router.post("/upload")
async def upload_document(
    type_document: str = Form(...),
    file: UploadFile = File(...),
    file_verso: Optional[UploadFile] = File(None),
    current_user: User = Depends(get_current_user),
):
    # Validation type document
    if type_document not in TYPE_DOC_MAP:
        raise HTTPException(status_code=400, detail=f"Type de document invalide. Valeurs acceptées : {list(TYPE_DOC_MAP)}")

    # Validation MIME type
    if file.content_type not in ALLOWED_MIME:
        raise HTTPException(status_code=400, detail="Format de fichier non supporté (jpeg, png, webp, pdf uniquement)")
    if file_verso and file_verso.content_type not in ALLOWED_MIME:
        raise HTTPException(status_code=400, detail="Format du verso non supporté (jpeg, png, webp, pdf uniquement)")

    # Lecture et validation taille
    content = await file.read()
    if len(content) > settings.max_upload_bytes:
        raise HTTPException(status_code=400, detail=f"Fichier trop lourd (max {settings.MAX_UPLOAD_SIZE_MB} MB)")

    content_verso = None
    if file_verso:
        content_verso = await file_verso.read()
        if len(content_verso) > settings.max_upload_bytes:
            raise HTTPException(status_code=400, detail=f"Verso trop lourd (max {settings.MAX_UPLOAD_SIZE_MB} MB)")

    # ── Validation cohérence recto/verso ──────────────────────────────────────
    if content_verso:
        if hashlib.sha256(content).hexdigest() == hashlib.sha256(content_verso).hexdigest():
            raise HTTPException(
                status_code=400,
                detail="Le recto et le verso sont identiques. Veuillez uploader les deux faces distinctes du document.",
            )

    # ── Vérification cohérence contenu/type (LLM classification) ─────────────
    CLASSIFIABLE = {"cin", "carte_grise", "permis"}
    if type_document in CLASSIFIABLE and file.content_type.startswith("image/"):
        detected = await classify_document(content)
        if detected in CLASSIFIABLE and detected != type_document:
            expected_label = _CLASSIFY_LABELS.get(type_document, type_document)
            detected_label = _CLASSIFY_LABELS.get(detected, detected)
            raise HTTPException(
                status_code=400,
                detail=(
                    f"Document incorrect : vous avez sélectionné « {expected_label} » "
                    f"mais l'image ressemble à une « {detected_label} ». "
                    f"Veuillez uploader le bon document ou changer le type sélectionné."
                ),
            )

    import aiofiles

    # Sauvegarde recto
    ext = file.filename.rsplit(".", 1)[-1] if "." in file.filename else "bin"
    filename = f"{uuid.uuid4().hex}.{ext}"
    upload_dir = os.path.join(settings.UPLOAD_DIR, type_document)
    os.makedirs(upload_dir, exist_ok=True)
    async with aiofiles.open(os.path.join(upload_dir, filename), "wb") as f:
        await f.write(content)
    url = f"/uploads/{type_document}/{filename}"

    # Sauvegarde verso si présent
    url_verso = None
    if content_verso and file_verso:
        ext_v = file_verso.filename.rsplit(".", 1)[-1] if "." in file_verso.filename else "bin"
        filename_v = f"{uuid.uuid4().hex}_verso.{ext_v}"
        async with aiofiles.open(os.path.join(upload_dir, filename_v), "wb") as f:
            await f.write(content_verso)
        url_verso = f"/uploads/{type_document}/{filename_v}"

    # OCR si applicable (recto + verso fusionnés)
    ocr_data = None
    ocr_status = "skipped"
    extract_fn = TYPE_DOC_MAP.get(type_document)
    if extract_fn and file.content_type.startswith("image/"):
        try:
            verso_img = content_verso if (content_verso and file_verso and file_verso.content_type.startswith("image/")) else None
            ocr_data = await extract_fn(content, verso_img)
            if ocr_data and ocr_data.get("_ocr_error"):
                ocr_status = "error"
            elif ocr_data and any(v is not None for k, v in ocr_data.items() if not k.startswith("_")):
                ocr_status = "success"
            else:
                ocr_status = "empty"
        except Exception as e:
            ocr_data = {"_ocr_error": str(e)}
            ocr_status = "error"

    piece = PieceJointe(
        user_id=current_user.id,
        type_document=type_document,
        nom_fichier=file.filename,
        url=url,
        url_verso=url_verso,
        taille_octets=len(content),
        mime_type=file.content_type,
        ocr_extrait=ocr_data,
    )
    await piece.insert()

    # Mise à jour automatique du profil si CIN détectée
    if type_document == "cin" and ocr_data and ocr_data.get("cin_numero"):
        await current_user.set({
            "cin_numero": ocr_data["cin_numero"],
            "updated_at": datetime.utcnow(),
        })
        # Avancer workflow à étape 3
        if current_user.workflow_step < 3:
            await current_user.set({"workflow_step": 3, "updated_at": datetime.utcnow()})

    return {
        "id": str(piece.id),
        "url": url,
        "url_verso": url_verso,
        "type_document": type_document,
        "ocr_extrait": ocr_data,
        "ocr_status": ocr_status,
        "taille_octets": len(content),
    }


@router.get("")
async def list_pieces(current_user: User = Depends(get_current_user)):
    pieces = await PieceJointe.find(PieceJointe.user_id == current_user.id).to_list()
    return [
        {
            "id": str(p.id),
            "type_document": p.type_document,
            "nom_fichier": p.nom_fichier,
            "url": p.url,
            "url_verso": p.url_verso,
            "mime_type": p.mime_type,
            "taille_octets": p.taille_octets,
            "ocr_extrait": p.ocr_extrait,
            "valide": p.valide,
            "created_at": p.created_at.isoformat(),
        }
        for p in pieces
    ]


@router.get("/client/{client_id}")
async def list_pieces_client(
    client_id: str,
    current_user: User = Depends(require_conseiller_or_admin),
):
    pieces = await PieceJointe.find(
        PieceJointe.user_id == PydanticObjectId(client_id)
    ).to_list()
    return [
        {
            "id": str(p.id),
            "type_document": p.type_document,
            "nom_fichier": p.nom_fichier,
            "url": p.url,
            "url_verso": p.url_verso,
            "mime_type": p.mime_type,
            "valide": p.valide,
            "taille_octets": p.taille_octets,
            "ocr_extrait": p.ocr_extrait,
            "created_at": p.created_at.isoformat(),
        }
        for p in pieces
    ]


@router.put("/{piece_id}/valider")
async def valider_piece(
    piece_id: str,
    current_user: User = Depends(require_conseiller_or_admin),
):
    piece = await PieceJointe.get(PydanticObjectId(piece_id))
    if not piece:
        raise HTTPException(status_code=404, detail="Document introuvable")
    await piece.set({"valide": True})
    return {"message": "Document validé", "id": piece_id}


class OcrUpdateRequest(BaseModel):
    ocr_extrait: Dict[str, Any]


@router.put("/{piece_id}/ocr")
async def update_ocr(
    piece_id: str,
    body: OcrUpdateRequest,
    current_user: User = Depends(require_conseiller_or_admin),
):
    """Le conseiller corrige les données OCR et confirme le document."""
    piece = await PieceJointe.get(PydanticObjectId(piece_id))
    if not piece:
        raise HTTPException(status_code=404, detail="Document introuvable")

    # Filtrer les valeurs vides
    ocr_clean = {k: v for k, v in body.ocr_extrait.items() if v not in (None, "", [])}

    await piece.set({
        "ocr_extrait": ocr_clean,
        "valide": True,
    })

    # Mise à jour automatique du profil client si CIN
    if piece.type_document == "cin":
        client = await User.get(piece.user_id)
        if client:
            profile_updates: Dict[str, Any] = {"updated_at": datetime.utcnow()}
            if ocr_clean.get("cin_numero"):
                profile_updates["cin_numero"] = ocr_clean["cin_numero"]
                profile_updates["cin_valide"] = True
            if ocr_clean.get("nom"):
                profile_updates["nom"] = ocr_clean["nom"]
            if ocr_clean.get("prenom"):
                profile_updates["prenom"] = ocr_clean["prenom"]
            if ocr_clean.get("adresse"):
                profile_updates["adresse"] = ocr_clean["adresse"]
            if ocr_clean.get("date_naissance"):
                raw_date = ocr_clean["date_naissance"]
                if isinstance(raw_date, str):
                    for fmt in ("%d/%m/%Y", "%Y-%m-%d", "%d-%m-%Y"):
                        try:
                            profile_updates["date_naissance"] = datetime.strptime(raw_date, fmt)
                            break
                        except ValueError:
                            continue
                else:
                    profile_updates["date_naissance"] = raw_date
            if len(profile_updates) > 1:
                await client.set(profile_updates)

    return {
        "message": "OCR mis à jour et document validé",
        "ocr_extrait": ocr_clean,
        "valide": True,
    }


@router.post("/{piece_id}/relancer-ocr")
async def relancer_ocr(
    piece_id: str,
    current_user: User = Depends(require_conseiller_or_admin),
):
    """Relance l'OCR sur un document déjà uploadé."""
    import aiofiles
    piece = await PieceJointe.get(PydanticObjectId(piece_id))
    if not piece:
        raise HTTPException(status_code=404, detail="Document introuvable")

    extract_fn = TYPE_DOC_MAP.get(piece.type_document)
    if not extract_fn:
        raise HTTPException(status_code=400, detail="OCR non disponible pour ce type de document")

    try:
        recto_path = piece.url.lstrip("/")
        async with aiofiles.open(recto_path, "rb") as f:
            content = await f.read()

        verso_content = None
        if piece.url_verso:
            try:
                async with aiofiles.open(piece.url_verso.lstrip("/"), "rb") as f:
                    verso_content = await f.read()
            except Exception:
                pass

        ocr_data = await extract_fn(content, verso_content)
        ocr_status = "error" if ocr_data.get("_ocr_error") else "success" if any(v for k, v in ocr_data.items() if not k.startswith("_")) else "empty"
    except Exception as e:
        ocr_data = {"_ocr_error": str(e)}
        ocr_status = "error"

    await piece.set({"ocr_extrait": ocr_data})
    return {"ocr_extrait": ocr_data, "ocr_status": ocr_status}

