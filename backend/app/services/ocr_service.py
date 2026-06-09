"""
Service OCR — Extraction de données depuis CIN tunisienne et carte grise.
Utilise easyocr (primaire) avec fallback pytesseract.
"""
import re
from typing import Optional
from PIL import Image
import io


def _ocr_with_easyocr(image_bytes: bytes) -> str:
    try:
        import easyocr
        reader = easyocr.Reader(["fr", "ar"], gpu=False, verbose=False)
        result = reader.readtext(image_bytes, detail=0)
        return " ".join(result)
    except Exception:
        return ""


def _ocr_with_pytesseract(image_bytes: bytes) -> str:
    try:
        import pytesseract
        image = Image.open(io.BytesIO(image_bytes))
        return pytesseract.image_to_string(image, lang="fra+ara")
    except Exception:
        return ""


def extract_text(image_bytes: bytes) -> str:
    text = _ocr_with_easyocr(image_bytes)
    if not text.strip():
        text = _ocr_with_pytesseract(image_bytes)
    return text


def extract_cin_data(image_bytes: bytes) -> dict:
    """Extrait numéro CIN tunisien (format : 8 chiffres) et date de naissance."""
    text = extract_text(image_bytes)
    result = {"raw_text": text}

    # Numéro CIN : 8 chiffres consécutifs
    cin_match = re.search(r"\b(\d{8})\b", text)
    if cin_match:
        result["cin_numero"] = cin_match.group(1)

    # Date de naissance : dd/mm/yyyy ou dd-mm-yyyy
    dob_match = re.search(r"\b(\d{2})[/\-](\d{2})[/\-](\d{4})\b", text)
    if dob_match:
        result["date_naissance"] = f"{dob_match.group(1)}/{dob_match.group(2)}/{dob_match.group(3)}"

    # Nom / prénom (heuristique — lignes en majuscules)
    lines = [l.strip() for l in text.split("\n") if l.strip()]
    majuscule_lines = [l for l in lines if l.isupper() and len(l) > 2]
    if len(majuscule_lines) >= 2:
        result["nom"] = majuscule_lines[0]
        result["prenom"] = majuscule_lines[1]

    return result


def extract_carte_grise_data(image_bytes: bytes) -> dict:
    """Extrait immatriculation, marque et année depuis une carte grise tunisienne."""
    text = extract_text(image_bytes)
    result = {"raw_text": text}

    # Immatriculation tunisienne : format 123TU4567 ou 123 TU 4567
    immat_match = re.search(r"\b(\d{1,4})\s*(TU|RS|GR|MR|NT|SB|SF|SL|SM|SN|SS|ST|SZ)\s*(\d{1,5})\b", text, re.IGNORECASE)
    if immat_match:
        result["immatriculation"] = f"{immat_match.group(1)}{immat_match.group(2).upper()}{immat_match.group(3)}"

    # Année (4 chiffres entre 1990 et 2030)
    annee_match = re.search(r"\b(199\d|20[0-2]\d)\b", text)
    if annee_match:
        result["annee_vehicule"] = int(annee_match.group(1))

    # Marques connues
    marques = ["PEUGEOT", "RENAULT", "VOLKSWAGEN", "TOYOTA", "HYUNDAI", "KIA", "FORD", "FIAT", "SEAT", "DACIA", "CITROËN", "MERCEDES", "BMW", "AUDI"]
    text_upper = text.upper()
    for marque in marques:
        if marque in text_upper:
            result["marque_vehicule"] = marque.capitalize()
            break

    return result
