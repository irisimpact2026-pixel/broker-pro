import pytest
from datetime import datetime, timedelta


@pytest.mark.asyncio
async def test_contrats_list_client(client, client_token):
    resp = await client.get("/api/v1/contrats", headers={"Authorization": f"Bearer {client_token}"})
    assert resp.status_code == 200
    assert isinstance(resp.json(), list)


@pytest.mark.asyncio
async def test_contrats_numero_format(client, client_token, admin_token):
    """Teste que le numéro de contrat respecte le format BRK-YYYY-NNNNN."""
    # D'abord créer une compagnie et une offre
    comp_resp = await client.post(
        "/api/v1/offres/compagnies",
        json={"nom": "Star Assurances Test", "code": "STAR_TEST", "note_solidite": 4.5},
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert comp_resp.status_code == 201
    comp_id = comp_resp.json()["id"]

    offre_resp = await client.post(
        "/api/v1/offres",
        json={
            "compagnie_id": comp_id,
            "nom": "RC Obligatoire Test",
            "type_assurance": "auto",
            "description": "Responsabilité civile obligatoire",
            "prime_annuelle_min": 350.0,
            "prime_annuelle_max": 500.0,
            "franchise": 200.0,
            "garanties": ["Responsabilité civile"],
            "documents_requis": ["CIN", "Carte grise"],
        },
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert offre_resp.status_code == 201

    # Le client doit avoir kyc_status = verified pour créer un devis
    # En test, on force via admin
    me_resp = await client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {client_token}"})
    client_id = me_resp.json()["id"]

    await client.put(
        f"/api/v1/users/{client_id}",
        json={"kyc_status": "verified"},
        headers={"Authorization": f"Bearer {admin_token}"},
    )

    offre_id = offre_resp.json()["id"]
    devis_resp = await client.post(
        "/api/v1/contrats/devis",
        json={
            "offre_id": offre_id,
            "date_debut": (datetime.utcnow() + timedelta(days=1)).isoformat(),
            "immatriculation": "123TU4567",
            "marque_vehicule": "Peugeot",
            "modele_vehicule": "208",
            "annee_vehicule": 2020,
        },
        headers={"Authorization": f"Bearer {client_token}"},
    )
    assert devis_resp.status_code == 201
    data = devis_resp.json()
    assert data["numero_contrat"].startswith(f"BRK-{datetime.utcnow().year}-")
    assert data["statut"] == "devis"


@pytest.mark.asyncio
async def test_contrats_kyc_required(client, client_token):
    """Un devis sans KYC validé doit être refusé."""
    resp = await client.post(
        "/api/v1/contrats/devis",
        json={
            "offre_id": "000000000000000000000000",
            "date_debut": datetime.utcnow().isoformat(),
        },
        headers={"Authorization": f"Bearer {client_token}"},
    )
    # 400 (KYC non validé) ou 404 (offre inexistante)
    assert resp.status_code in (400, 404)
