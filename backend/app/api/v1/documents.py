"""
Module Documents — Génération et téléchargement des devis et polices PDF.
"""
import os
from fastapi import APIRouter, HTTPException, Depends
from fastapi.responses import FileResponse
from beanie import PydanticObjectId

from app.models.schemas import Contrat, User, Compagnie
from app.core.dependencies import get_current_user, require_conseiller_or_admin
from app.core.config import settings
from app.services.pdf_service import generate_document

router = APIRouter()


async def _build_pdf_data(contrat: Contrat) -> dict:
    client = await User.get(contrat.client_id)
    compagnie = await Compagnie.get(contrat.compagnie_id)
    return {
        "numero_contrat": contrat.numero_contrat,
        "prenom": client.prenom if client else "",
        "nom": client.nom if client else "",
        "email": client.email if client else "",
        "type_assurance": contrat.type_assurance,
        "compagnie_nom": compagnie.nom if compagnie else "",
        "prime_annuelle": contrat.prime_annuelle,
        "franchise": contrat.franchise,
        "date_debut": contrat.date_debut.strftime("%d/%m/%Y"),
        "date_fin": contrat.date_fin.strftime("%d/%m/%Y"),
        "garanties": contrat.garanties_souscrites,
        "immatriculation": contrat.immatriculation,
        "marque_vehicule": contrat.marque_vehicule,
        "modele_vehicule": contrat.modele_vehicule,
        "annee_vehicule": contrat.annee_vehicule,
        "destination": contrat.destination,
        "zone_voyage": contrat.zone_voyage,
        "nb_voyageurs": contrat.nb_voyageurs,
        "signature_client_date": contrat.date_signature.strftime("%d/%m/%Y") if contrat.date_signature and contrat.signe_client else "Non signé",
        "signature_conseiller_date": contrat.date_signature.strftime("%d/%m/%Y") if contrat.date_signature and contrat.signe_conseiller else "Non signé",
    }


@router.post("/generer-devis/{contrat_id}")
async def generer_devis(
    contrat_id: str,
    current_user: User = Depends(get_current_user),
):
    contrat = await Contrat.get(PydanticObjectId(contrat_id))
    if not contrat:
        raise HTTPException(status_code=404, detail="Contrat introuvable")
    if current_user.role == "client" and str(contrat.client_id) != str(current_user.id):
        raise HTTPException(status_code=403, detail="Accès refusé")

    data = await _build_pdf_data(contrat)
    output_path = os.path.join(settings.UPLOAD_DIR, "devis", f"devis_{contrat.numero_contrat}.pdf")
    path = await generate_document("devis", data, output_path)

    url = f"/uploads/devis/devis_{contrat.numero_contrat}.pdf"
    await contrat.set({"devis_url": url})

    return {"devis_url": url, "numero_contrat": contrat.numero_contrat}


@router.post("/generer-police/{contrat_id}")
async def generer_police(
    contrat_id: str,
    current_user: User = Depends(require_conseiller_or_admin),
):
    contrat = await Contrat.get(PydanticObjectId(contrat_id))
    if not contrat:
        raise HTTPException(status_code=404, detail="Contrat introuvable")
    if not (contrat.signe_client and contrat.signe_conseiller):
        raise HTTPException(
            status_code=400,
            detail="Le contrat doit être signé par les deux parties avant de générer la police",
        )

    data = await _build_pdf_data(contrat)
    output_path = os.path.join(settings.UPLOAD_DIR, "polices", f"police_{contrat.numero_contrat}.pdf")
    path = await generate_document("police", data, output_path)

    url = f"/uploads/polices/police_{contrat.numero_contrat}.pdf"
    await contrat.set({"police_url": url})

    return {"police_url": url, "numero_contrat": contrat.numero_contrat}


@router.get("/telecharger/{contrat_id}/{type_doc}")
async def telecharger_document(
    contrat_id: str,
    type_doc: str,
    current_user: User = Depends(get_current_user),
):
    if type_doc not in ("devis", "police"):
        raise HTTPException(status_code=400, detail="Type de document invalide (devis|police)")

    contrat = await Contrat.get(PydanticObjectId(contrat_id))
    if not contrat:
        raise HTTPException(status_code=404, detail="Contrat introuvable")
    if current_user.role == "client" and str(contrat.client_id) != str(current_user.id):
        raise HTTPException(status_code=403, detail="Accès refusé")

    url = contrat.devis_url if type_doc == "devis" else contrat.police_url
    if not url:
        raise HTTPException(status_code=404, detail=f"Aucun {type_doc} généré pour ce contrat")

    # Retirer le préfixe /uploads/
    relative_path = url.lstrip("/uploads/")
    file_path = os.path.join(settings.UPLOAD_DIR, relative_path)
    if not os.path.exists(file_path):
        raise HTTPException(status_code=404, detail="Fichier introuvable sur le serveur")

    return FileResponse(
        path=file_path,
        media_type="application/pdf",
        filename=os.path.basename(file_path),
    )
