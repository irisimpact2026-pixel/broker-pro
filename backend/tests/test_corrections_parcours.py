"""Non-régression des bugs relevés par l'évaluation de bout en bout N6
(eval/rapports/n6_parcours.md). Un test par bug ; chacun échouait avant sa correction."""
import uuid

import pytest

from app.models.schemas import Compagnie, Conversation, Offre, User

API = "/api/v1"
MDP = "Parcours2026!"


def _h(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


async def _nouveau_client(client) -> tuple[str, str]:
    """Inscrit un client neuf ; renvoie (token, id)."""
    email = f"n6.{uuid.uuid4().hex[:10]}@example.com"
    await client.post(f"{API}/auth/register", json={"email": email, "password": MDP, "prenom": "Test", "nom": "N6"})
    token = (await client.post(f"{API}/auth/login", json={"email": email, "password": MDP})).json()["access_token"]
    me = (await client.get(f"{API}/auth/me", headers=_h(token))).json()
    return token, me["id"]


async def _compagnie() -> Compagnie:
    code = f"N6{uuid.uuid4().hex[:6].upper()}"
    return await Compagnie(nom=f"Compagnie {code}", code=code, note_solidite=4.0).insert()


async def _offre_auto(nom="Tous Risques Standard", prime_min=400.0, nb_garanties=10) -> Offre:
    comp = await _compagnie()
    return await Offre(
        compagnie_id=comp.id, nom=nom, type_assurance="auto", description="offre de test N6",
        garanties=[f"Garantie {i}" for i in range(nb_garanties)],
        prime_annuelle_min=prime_min, prime_annuelle_max=prime_min * 2, franchise=200.0,
    ).insert()


async def _offre_voyage() -> Offre:
    comp = await _compagnie()
    return await Offre(
        compagnie_id=comp.id, nom="Voyage Essentiel", type_assurance="voyage", description="offre de test N6",
        garanties=["Frais médicaux", "Rapatriement sanitaire"], niveau="essentiel", tarif_jour=4.0,
        prime_annuelle_min=20.0, prime_annuelle_max=200.0,
    ).insert()


# ─── Bug 1 : prime facturée ≠ prime affichée ─────────────────────────────────

DOSSIER_AUTO = {
    "vehicule": {"marque": "Peugeot", "modele": "208", "annee_fabrication": 2020, "puissance_fiscale": 5},
    "conducteur_principal": {"age": 22, "annees_permis": 3, "antecedents_sinistres_5ans": 1,
                             "coefficient_bonus_malus": 1.0},
    "souscription": {"type_couverture": "tous_risques"},
}
# 400 × 1,15 (1 sinistre) × 1,30 (moins de 25 ans) × 1,40 (tous risques)
PRIME_AUTO_ATTENDUE = 837.2


async def _prime_affichee_auto(client, token, offre_id) -> float:
    resp = await client.post(f"{API}/tarification/devis-complet", json=DOSSIER_AUTO, headers=_h(token))
    assert resp.status_code == 200
    primes = {o["offre_id"]: o["prime_estimee"] for o in resp.json()["offres"]}
    assert offre_id in primes, "l'offre de test doit être proposée par la tarification"
    return primes[offre_id]


@pytest.mark.asyncio
async def test_devis_auto_reprend_la_prime_tarifee_dossier_dans_la_requete(client):
    token, _ = await _nouveau_client(client)
    offre = await _offre_auto()
    affichee = await _prime_affichee_auto(client, token, str(offre.id))
    assert affichee == PRIME_AUTO_ATTENDUE

    resp = await client.post(f"{API}/contrats/devis", headers=_h(token), json={
        "offre_id": str(offre.id), "marque_vehicule": "Peugeot", "modele_vehicule": "208",
        "annee_vehicule": 2020, "puissance_fiscale": 5,
        "conducteur_principal": DOSSIER_AUTO["conducteur_principal"], "type_couverture": "tous_risques",
    })
    assert resp.status_code == 201
    assert resp.json()["prime_annuelle"] == affichee


@pytest.mark.asyncio
async def test_devis_auto_reprend_la_prime_tarifee_dossier_collecte_par_le_chat(client):
    token, client_id = await _nouveau_client(client)
    await Conversation(client_id=client_id, contexte_collecte=DOSSIER_AUTO).insert()
    offre = await _offre_auto()
    affichee = await _prime_affichee_auto(client, token, str(offre.id))

    resp = await client.post(f"{API}/contrats/devis", headers=_h(token), json={
        "offre_id": str(offre.id), "marque_vehicule": "Peugeot", "modele_vehicule": "208",
        "annee_vehicule": 2020,
    })
    assert resp.status_code == 201
    assert resp.json()["prime_annuelle"] == affichee


async def _prime_affichee_voyage(client, token, offre_id, voyage) -> float:
    resp = await client.post(f"{API}/tarification/voyage", headers=_h(token),
                             json={"voyage": voyage, "souscription": {"niveau_couverture": "essentiel"}})
    assert resp.status_code == 200
    assert resp.json()["details"]["nb_jours"] == 10
    primes = {o["offre_id"]: o["prime_estimee"] for o in resp.json()["offres"]}
    return primes[offre_id]


VOYAGE_10_JOURS = {"zone": "europe", "pays_destination": "Espagne", "date_depart": "2027-08-05",
                   "nb_jours": 10, "nb_voyageurs": 1, "age_voyageur_principal": 29}


@pytest.mark.asyncio
async def test_devis_voyage_reprend_la_duree_tarifee_nb_jours_dans_la_requete(client):
    token, _ = await _nouveau_client(client)
    offre = await _offre_voyage()
    affichee = await _prime_affichee_voyage(client, token, str(offre.id), VOYAGE_10_JOURS)

    resp = await client.post(f"{API}/contrats/devis", headers=_h(token), json={
        "offre_id": str(offre.id), "destination": "Espagne", "zone_voyage": "europe",
        "date_depart": "2027-08-05T00:00:00", "nb_voyageurs": 1, "age_voyageur_principal": 29, "nb_jours": 10,
    })
    assert resp.status_code == 201
    assert resp.json()["prime_annuelle"] == affichee


@pytest.mark.asyncio
async def test_devis_voyage_reprend_la_duree_collectee_par_le_chat(client):
    token, client_id = await _nouveau_client(client)
    await Conversation(client_id=client_id, contexte_collecte={"voyage": VOYAGE_10_JOURS}).insert()
    offre = await _offre_voyage()
    affichee = await _prime_affichee_voyage(client, token, str(offre.id), VOYAGE_10_JOURS)

    resp = await client.post(f"{API}/contrats/devis", headers=_h(token), json={
        "offre_id": str(offre.id), "destination": "Espagne", "zone_voyage": "europe",
        "date_depart": "2027-08-05T00:00:00", "nb_voyageurs": 1, "age_voyageur_principal": 29,
    })
    assert resp.status_code == 201
    assert resp.json()["prime_annuelle"] == affichee
