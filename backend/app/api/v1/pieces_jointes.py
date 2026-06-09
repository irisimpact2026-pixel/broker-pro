"""
Module Pièces jointes & KYC — Upload de documents, OCR, intégration Veriff.
"""
import os
import uuid
from datetime import datetime
from typing import Optional
from fastapi import APIRouter, HTTPException, UploadFile, File, Form, Depends, Request, Header
from beanie import PydanticObjectId

from app.models.schemas import PieceJointe, User
from app.core.dependencies import get_current_user, require_conseiller_or_admin
from app.core.config import settings
from app.services.ocr_service import extract_cin_data, extract_carte_grise_data
from app.services.veriff_service import create_session, verify_webhook_signature, parse_webhook_decision

router = APIRouter()

ALLOWED_MIME = {"image/jpeg", "image/png", "image/webp", "application/pdf"}
TYPE_DOC_MAP = {
    "cin": extract_cin_data,
    "carte_grise": extract_carte_grise_data,
    "vignette": None,
    "constat": None,
    "facture": None,
    "autre": None,
}


@router.post("/upload")
async def upload_document(
    type_document: str = Form(...),
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
):
    # Validation type document
    if type_document not in TYPE_DOC_MAP:
        raise HTTPException(status_code=400, detail=f"Type de document invalide. Valeurs acceptées : {list(TYPE_DOC_MAP)}")

    # Validation MIME type
    if file.content_type not in ALLOWED_MIME:
        raise HTTPException(status_code=400, detail="Format de fichier non supporté (jpeg, png, webp, pdf uniquement)")

    # Lecture et validation taille
    content = await file.read()
    if len(content) > settings.max_upload_bytes:
        raise HTTPException(status_code=400, detail=f"Fichier trop lourd (max {settings.MAX_UPLOAD_SIZE_MB} MB)")

    # Sauvegarde locale
    ext = file.filename.rsplit(".", 1)[-1] if "." in file.filename else "bin"
    filename = f"{uuid.uuid4().hex}.{ext}"
    upload_dir = os.path.join(settings.UPLOAD_DIR, type_document)
    os.makedirs(upload_dir, exist_ok=True)
    file_path = os.path.join(upload_dir, filename)

    import aiofiles
    async with aiofiles.open(file_path, "wb") as f:
        await f.write(content)

    url = f"/uploads/{type_document}/{filename}"

    # OCR si applicable
    ocr_data = None
    extract_fn = TYPE_DOC_MAP.get(type_document)
    if extract_fn and file.content_type.startswith("image/"):
        try:
            ocr_data = extract_fn(content)
        except Exception:
            ocr_data = None

    piece = PieceJointe(
        user_id=current_user.id,
        type_document=type_document,
        nom_fichier=file.filename,
        url=url,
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
        "type_document": type_document,
        "ocr_extrait": ocr_data,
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
            "mime_type": p.mime_type,
            "taille_octets": p.taille_octets,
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
            "valide": p.valide,
            "taille_octets": p.taille_octets,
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


# ─── KYC Veriff ───────────────────────────────────────────────────────────────

@router.post("/kyc/initier")
async def initier_kyc(current_user: User = Depends(get_current_user)):
    if current_user.kyc_status == "verified":
        return {"message": "KYC déjà validé", "kyc_status": "verified"}

    if not settings.VERIFF_API_KEY:
        # Mode dev : KYC simulé
        await current_user.set({
            "kyc_status": "verified",
            "kyc_provider": "veriff",
            "cin_valide": True,
            "workflow_step": max(current_user.workflow_step, 3),
            "updated_at": datetime.utcnow(),
        })
        return {"message": "KYC validé (mode développement)", "kyc_status": "verified"}

    try:
        session = await create_session(str(current_user.id), current_user.prenom, current_user.nom)
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"Erreur lors de la création de la session KYC : {e}")

    await current_user.set({
        "kyc_provider": "veriff",
        "kyc_reference": session["session_id"],
        "kyc_status": "pending",
        "updated_at": datetime.utcnow(),
    })

    # Avancer workflow à étape 2
    if current_user.workflow_step < 2:
        await current_user.set({"workflow_step": 2, "updated_at": datetime.utcnow()})

    return {
        "session_url": session["session_url"],
        "session_id": session["session_id"],
        "kyc_status": "pending",
    }


@router.post("/kyc/webhook")
async def kyc_webhook(
    request: Request,
    x_hmac_signature: Optional[str] = Header(None, alias="x-hmac-signature"),
):
    """Réception des décisions KYC de Veriff."""
    body_bytes = await request.body()

    if x_hmac_signature and not verify_webhook_signature(body_bytes, x_hmac_signature):
        raise HTTPException(status_code=401, detail="Signature webhook invalide")

    payload = await request.json()
    decision = parse_webhook_decision(payload)

    if not decision or not decision.get("user_id"):
        return {"status": "ignored"}

    user = await User.get(PydanticObjectId(decision["user_id"]))
    if not user:
        return {"status": "user_not_found"}

    updates = {
        "kyc_status": decision["status"],
        "kyc_reference": decision.get("reference", user.kyc_reference),
        "updated_at": datetime.utcnow(),
    }
    if decision["status"] == "verified":
        updates["cin_valide"] = True
        updates["workflow_step"] = max(user.workflow_step, 3)

    await user.set(updates)
    return {"status": "processed", "kyc_status": decision["status"]}
