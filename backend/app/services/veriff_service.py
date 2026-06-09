"""
Service KYC Veriff — Création de sessions de vérification d'identité.
Docs : https://developers.veriff.com/
"""
import hashlib
import hmac
import json
from datetime import datetime
from typing import Optional
import httpx
from app.core.config import settings


async def create_session(user_id: str, prenom: str, nom: str) -> dict:
    """Crée une session Veriff et retourne l'URL de vérification."""
    payload = {
        "verification": {
            "callback": f"https://brokerpro.tn/api/v1/pieces-jointes/kyc/webhook",
            "person": {
                "firstName": prenom,
                "lastName": nom,
            },
            "document": {
                "type": "ID_CARD",
                "country": "TN",
            },
            "vendorData": user_id,
            "timestamp": datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%SZ"),
        }
    }

    headers = {
        "X-AUTH-CLIENT": settings.VERIFF_API_KEY,
        "Content-Type": "application/json",
    }

    async with httpx.AsyncClient(timeout=30.0) as client:
        resp = await client.post(
            f"{settings.VERIFF_BASE_URL}/sessions",
            headers=headers,
            json=payload,
        )
        resp.raise_for_status()
        data = resp.json()

    return {
        "session_id": data["verification"]["id"],
        "session_url": data["verification"]["url"],
        "status": data["verification"]["status"],
    }


def verify_webhook_signature(payload_bytes: bytes, x_hmac_signature: str) -> bool:
    """Vérifie la signature HMAC-SHA256 du webhook Veriff."""
    if not settings.VERIFF_WEBHOOK_SECRET:
        return True  # Passer en dev si pas de secret configuré
    expected = hmac.new(
        settings.VERIFF_WEBHOOK_SECRET.encode(),
        payload_bytes,
        hashlib.sha256,
    ).hexdigest()
    return hmac.compare_digest(expected, x_hmac_signature.lower())


def parse_webhook_decision(payload: dict) -> Optional[dict]:
    """
    Interprète la décision du webhook Veriff.
    Retourne {"user_id": str, "status": "verified"|"rejected"|"pending"} ou None.
    """
    verification = payload.get("verification") or payload.get("data", {}).get("verification", {})
    if not verification:
        return None

    status_map = {
        "approved": "verified",
        "declined": "rejected",
        "resubmission_requested": "pending",
        "review": "pending",
        "started": "pending",
        "submitted": "pending",
    }
    raw_status = verification.get("status", "").lower()
    mapped = status_map.get(raw_status, "pending")
    vendor_data = verification.get("vendorData") or verification.get("person", {}).get("vendorData")

    return {
        "user_id": vendor_data,
        "status": mapped,
        "reference": verification.get("id"),
    }
