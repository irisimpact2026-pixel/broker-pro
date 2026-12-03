"""
Génération PDF via Google Apps Script (primaire) + fallback reportlab (local).
"""
import httpx
from datetime import datetime
from typing import Optional
from app.core.config import settings


async def generate_pdf_via_apps_script(template: str, data: dict) -> Optional[bytes]:
    """
    Envoie les données au Google Apps Script et récupère le PDF en base64.
    template : "devis" | "police"
    """
    if not settings.APPS_SCRIPT_URL:
        return None

    payload = {"template": template, "data": data}
    try:
        async with httpx.AsyncClient(timeout=30.0) as client:
            resp = await client.post(settings.APPS_SCRIPT_URL, json=payload)
            resp.raise_for_status()
            result = resp.json()
            if result.get("status") == "success":
                import base64
                return base64.b64decode(result["pdf_base64"])
    except Exception:
        return None
    return None


def generate_pdf_reportlab(template: str, data: dict) -> bytes:
    """Fallback local avec reportlab."""
    from io import BytesIO
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle
    from reportlab.lib import colors
    from reportlab.lib.units import cm

    buffer = BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=A4, topMargin=2*cm, bottomMargin=2*cm)
    styles = getSampleStyleSheet()
    story = []

    # En-tête
    titre = "DEVIS D'ASSURANCE" if template == "devis" else "POLICE D'ASSURANCE"
    story.append(Paragraph(f"<b>BrokerPro — {titre}</b>", styles["Title"]))
    story.append(Spacer(1, 0.5*cm))
    story.append(Paragraph(f"Généré le {datetime.utcnow().strftime('%d/%m/%Y à %H:%M')} UTC", styles["Normal"]))
    story.append(Spacer(1, 0.5*cm))

    # Informations contrat
    is_voyage = data.get("type_assurance") == "voyage"
    prime_label = "Prime (séjour)" if is_voyage else "Prime annuelle"
    table_data = [["Champ", "Valeur"]]
    fields = [
        ("Numéro", data.get("numero_contrat", "—")),
        ("Client", f"{data.get('prenom', '')} {data.get('nom', '')}"),
        ("Type d'assurance", data.get("type_assurance", "—")),
        ("Compagnie", data.get("compagnie_nom", "—")),
        (prime_label, f"{data.get('prime_annuelle', 0)} DT"),
        ("Franchise", f"{data.get('franchise', 0)} DT"),
        (("Date de départ" if is_voyage else "Date début"), data.get("date_debut", "—")),
        (("Date de retour" if is_voyage else "Date fin"), data.get("date_fin", "—")),
    ]
    if data.get("immatriculation"):
        fields.append(("Immatriculation", data["immatriculation"]))
    if data.get("marque_vehicule"):
        fields.append(("Véhicule", f"{data.get('marque_vehicule')} {data.get('modele_vehicule', '')} ({data.get('annee_vehicule', '')})"))
    if data.get("destination"):
        fields.append(("Destination", data["destination"]))
    if data.get("nb_voyageurs"):
        fields.append(("Voyageurs", str(data["nb_voyageurs"])))

    table_data.extend(fields)
    t = Table(table_data, colWidths=[6*cm, 10*cm])
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1a3c5e")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f5f8fa")]),
        ("FONTSIZE", (0, 0), (-1, -1), 10),
        ("PADDING", (0, 0), (-1, -1), 6),
    ]))
    story.append(t)
    story.append(Spacer(1, 0.5*cm))

    # Garanties
    if data.get("garanties"):
        story.append(Paragraph("<b>Garanties souscrites :</b>", styles["Normal"]))
        for g in data["garanties"]:
            story.append(Paragraph(f"• {g}", styles["Normal"]))
        story.append(Spacer(1, 0.5*cm))

    # Mentions légales
    story.append(Paragraph(
        "<i>Document conforme à la Directive sur la Distribution d'Assurances (DDA). "
        "Tous les montants sont exprimés en Dinars Tunisiens (DT).</i>",
        styles["Normal"]
    ))

    if template == "police":
        story.append(Spacer(1, 1*cm))
        story.append(Paragraph("<b>Signatures</b>", styles["Heading2"]))
        sig_data = [
            ["Signature Client", "Signature Conseiller"],
            ["\n\n" + data.get("signature_client_date", "Non signé"), "\n\n" + data.get("signature_conseiller_date", "Non signé")],
        ]
        sig_table = Table(sig_data, colWidths=[8*cm, 8*cm])
        sig_table.setStyle(TableStyle([
            ("BOX", (0, 0), (-1, -1), 1, colors.black),
            ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
            ("ALIGN", (0, 0), (-1, -1), "CENTER"),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("MINROWHEIGHT", (0, 1), (-1, 1), 2*cm),
        ]))
        story.append(sig_table)

    doc.build(story)
    return buffer.getvalue()


async def generate_document(template: str, data: dict, output_path: str) -> str:
    """
    Tente Google Apps Script, fallback reportlab.
    Sauvegarde le fichier localement et retourne le chemin.
    """
    import os
    import aiofiles

    pdf_bytes = await generate_pdf_via_apps_script(template, data)
    if not pdf_bytes:
        pdf_bytes = generate_pdf_reportlab(template, data)

    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    async with aiofiles.open(output_path, "wb") as f:
        await f.write(pdf_bytes)

    return output_path
