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


# ─── Bug 2 : offres proposées sans rapport avec la couverture demandée ───────

COUVERTURES = {
    "tiers_simple": {"RC Obligatoire"},
    "tiers_etendu": {"RC + Vol + Incendie"},
    "tous_risques": {"Tous Risques Standard", "Tous Risques Premium"},
}


@pytest.mark.asyncio
@pytest.mark.parametrize("couverture", sorted(COUVERTURES))
async def test_devis_complet_ne_propose_que_les_offres_de_la_couverture_demandee(client, couverture):
    token, _ = await _nouveau_client(client)
    # Une offre par formule, très bien notée (beaucoup de garanties, prime basse) : sans
    # filtre, les offres des autres couvertures occupent les premières places.
    offres = [await _offre_auto(nom=nom, prime_min=100.0, nb_garanties=30)
              for noms in COUVERTURES.values() for nom in sorted(noms)]
    try:
        dossier = {**DOSSIER_AUTO, "souscription": {"type_couverture": couverture}}
        resp = await client.post(f"{API}/tarification/devis-complet", json=dossier, headers=_h(token))
        assert resp.status_code == 200
        proposees = resp.json()["offres"]
        assert proposees
        assert {o["nom"] for o in proposees} <= COUVERTURES[couverture]
    finally:
        for o in offres:
            o.is_active = False
            await o.save()


# ─── Bug 3 : CIN écrite dans le profil avant validation humaine ──────────────

OCR_CIN = {"cin_numero": "08412736", "nom": "GHARBI", "prenom": "AMINE", "date_naissance": "14/05/1992"}


async def _token_conseiller(client) -> str:
    from app.core.security import hash_password
    email = f"conseiller.{uuid.uuid4().hex[:8]}@example.com"
    await User(email=email, password_hash=hash_password(MDP), prenom="Conseil", nom="N6",
               role="conseiller", kyc_status="verified", cin_valide=True).insert()
    return (await client.post(f"{API}/auth/login", json={"email": email, "password": MDP})).json()["access_token"]


@pytest.fixture
def ocr_simule(monkeypatch, tmp_path):
    """OCR et classification déterministes (sans Tesseract ni LLM), fichiers dans tmp_path."""
    from app.api.v1 import pieces_jointes
    from app.core.config import settings

    async def extraire(_recto, _verso=None):
        return dict(OCR_CIN)

    async def classer(_contenu):
        return "cin"

    monkeypatch.setitem(pieces_jointes.TYPE_DOC_MAP, "cin", extraire)
    monkeypatch.setattr(pieces_jointes, "classify_document", classer)
    monkeypatch.setattr(settings, "UPLOAD_DIR", str(tmp_path))


async def _deposer_cin(client, token) -> str:
    resp = await client.post(f"{API}/pieces-jointes/upload", headers=_h(token), data={"type_document": "cin"},
                             files={"file": ("cin.png", b"\x89PNG\r\n\x1a\n" + b"0" * 64, "image/png")})
    assert resp.status_code == 200
    assert resp.json()["ocr_extrait"]["cin_numero"] == OCR_CIN["cin_numero"]   # suggestion conservée
    return resp.json()["id"]


@pytest.mark.asyncio
async def test_upload_cin_n_ecrit_rien_dans_le_profil_avant_valider(client, ocr_simule):
    token, client_id = await _nouveau_client(client)
    piece_id = await _deposer_cin(client, token)

    profil = await User.get(client_id)
    assert profil.cin_numero is None
    assert not profil.cin_valide

    resp = await client.put(f"{API}/pieces-jointes/{piece_id}/valider", headers=_h(await _token_conseiller(client)))
    assert resp.status_code == 200
    profil = await User.get(client_id)
    assert profil.cin_numero == OCR_CIN["cin_numero"]
    assert profil.nom == OCR_CIN["nom"]


@pytest.mark.asyncio
async def test_upload_cin_n_ecrit_rien_dans_le_profil_avant_decision_kyc(client, admin_token, ocr_simule):
    token, client_id = await _nouveau_client(client)
    await _deposer_cin(client, token)
    assert (await User.get(client_id)).cin_numero is None

    # Admin : /auth/register rattache le client au premier conseiller existant.
    resp = await client.put(f"{API}/users/{client_id}/kyc", json={"decision": "verified"},
                            headers=_h(admin_token))
    assert resp.status_code == 200
    profil = await User.get(client_id)
    assert profil.cin_numero == OCR_CIN["cin_numero"]
    assert profil.cin_valide


# ─── Bug 4 : contrat activable sans KYC ──────────────────────────────────────

async def _devis_signe_par_le_client(client, token) -> str:
    offre = await _offre_auto()
    resp = await client.post(f"{API}/contrats/devis", headers=_h(token), json={"offre_id": str(offre.id)})
    assert resp.status_code == 201
    contrat_id = resp.json()["id"]
    assert (await client.put(f"{API}/contrats/{contrat_id}/signer-client", headers=_h(token))).status_code == 200
    return contrat_id


@pytest.mark.asyncio
async def test_signer_conseiller_refuse_si_kyc_non_valide(client, admin_token):
    token, client_id = await _nouveau_client(client)
    contrat_id = await _devis_signe_par_le_client(client, token)

    resp = await client.put(f"{API}/contrats/{contrat_id}/signer-conseiller", headers=_h(admin_token))
    assert resp.status_code == 409
    contrat = (await client.get(f"{API}/contrats/{contrat_id}", headers=_h(token))).json()
    assert contrat["statut"] != "actif"
    assert not contrat["signe_conseiller"]

    # Une fois le KYC validé, la signature aboutit.
    await client.put(f"{API}/users/{client_id}/kyc", json={"decision": "verified"}, headers=_h(admin_token))
    resp = await client.put(f"{API}/contrats/{contrat_id}/signer-conseiller", headers=_h(admin_token))
    assert resp.status_code == 200
    assert resp.json()["statut"] == "actif"


# ─── Bug 5 : correction d'une donnée auto déjà collectée ─────────────────────

@pytest.fixture
def llm_simule(monkeypatch):
    """Réponse LLM fixe, sans réseau (chat.py importe call_llm par son nom)."""
    from app.api.v1 import chat

    async def repondre(*_args, **_kwargs):
        return "Bien noté."

    monkeypatch.setattr(chat, "call_llm", repondre)


async def _dire(client, token, message, conversation_id=None) -> dict:
    corps = {"message": message, **({"conversation_id": conversation_id} if conversation_id else {})}
    resp = await client.post(f"{API}/chat/message", headers=_h(token), json=corps)
    assert resp.status_code == 200
    return resp.json()


@pytest.mark.asyncio
@pytest.mark.parametrize("correction", [
    "Et pour la voiture, je me suis trompé : c'est une Clio 2019, pas 2018.",
    "En fait la voiture n'est pas 2018 mais 2019.",
])
async def test_correction_explicite_d_une_donnee_auto_deja_collectee(client, llm_simule, correction):
    token, _ = await _nouveau_client(client)
    r = await _dire(client, token, "Je voudrais assurer ma Renault Clio 2018, essence, 6 chevaux. J'ai 29 ans.")
    assert r["contexte_collecte"]["vehicule"]["annee_fabrication"] == 2018

    r = await _dire(client, token, correction, r["conversation_id"])
    assert r["contexte_collecte"]["vehicule"]["annee_fabrication"] == 2019
    assert r["contexte_collecte"]["vehicule"]["marque"] == "Renault"


@pytest.mark.asyncio
async def test_sans_marqueur_de_modification_une_donnee_auto_n_est_pas_ecrasee(client, llm_simule):
    token, _ = await _nouveau_client(client)
    r = await _dire(client, token, "Je voudrais assurer ma Renault Clio 2018, essence, 6 chevaux.")
    r = await _dire(client, token, "Mon voisin a une voiture de 2021.", r["conversation_id"])
    assert r["contexte_collecte"]["vehicule"]["annee_fabrication"] == 2018


# ─── Bug 6 : seconde échéance pour une prime déjà payée ──────────────────────

async def _echeances(contrat_id: str) -> list:
    from app.models.schemas import Paiement
    from beanie import PydanticObjectId
    return await Paiement.find(Paiement.contrat_id == PydanticObjectId(contrat_id)).to_list()


@pytest.mark.asyncio
async def test_signer_conseiller_ne_cree_pas_d_echeance_si_la_prime_est_payee(client, admin_token):
    token, client_id = await _nouveau_client(client)
    await client.put(f"{API}/users/{client_id}/kyc", json={"decision": "verified"}, headers=_h(admin_token))
    contrat_id = await _devis_signe_par_le_client(client, token)
    prime = (await client.get(f"{API}/contrats/{contrat_id}", headers=_h(token))).json()["prime_annuelle"]

    resp = await client.post(f"{API}/paiements", headers=_h(admin_token), json={
        "contrat_id": contrat_id, "montant": prime, "date_echeance": "2027-01-01T00:00:00"})
    assert resp.status_code == 201
    resp = await client.put(f"{API}/paiements/{resp.json()['id']}/confirmer", headers=_h(admin_token),
                            json={"mode_paiement": "virement"})
    assert resp.status_code == 200

    resp = await client.put(f"{API}/contrats/{contrat_id}/signer-conseiller", headers=_h(admin_token))
    assert resp.status_code == 200
    echeances = await _echeances(contrat_id)
    assert [(p.montant, p.statut) for p in echeances] == [(prime, "paye")]


@pytest.mark.asyncio
async def test_signer_conseiller_cree_l_echeance_si_rien_n_est_paye(client, admin_token):
    token, client_id = await _nouveau_client(client)
    await client.put(f"{API}/users/{client_id}/kyc", json={"decision": "verified"}, headers=_h(admin_token))
    contrat_id = await _devis_signe_par_le_client(client, token)
    prime = (await client.get(f"{API}/contrats/{contrat_id}", headers=_h(token))).json()["prime_annuelle"]

    resp = await client.put(f"{API}/contrats/{contrat_id}/signer-conseiller", headers=_h(admin_token))
    assert resp.status_code == 200
    echeances = await _echeances(contrat_id)
    assert [(p.montant, p.statut) for p in echeances] == [(prime, "en_attente")]


# ─── Bug 7 : pytesseract absent des dépendances, TESSERACT_CMD sans effet ─────

def test_pytesseract_est_une_dependance_declaree():
    from pathlib import Path
    lignes = (Path(__file__).resolve().parents[1] / "requirements.txt").read_text(encoding="utf-8").splitlines()
    assert any(l.strip().lower().startswith("pytesseract") for l in lignes)


def test_tesseract_cmd_de_l_environnement_est_applique(monkeypatch):
    import pytesseract
    from app.core import config
    from app.services.ocr_service import _pytesseract

    chemin = "C:/outils/Tesseract-OCR/tesseract.exe"
    monkeypatch.setenv("TESSERACT_CMD", chemin)
    monkeypatch.setattr(config, "settings", config.Settings())
    monkeypatch.setattr(pytesseract.pytesseract, "tesseract_cmd", "tesseract")   # restauré après le test
    monkeypatch.setattr(pytesseract, "get_tesseract_version", lambda: "5.4.0")

    _pytesseract()
    assert pytesseract.pytesseract.tesseract_cmd == chemin


# ─── Troncature à 5 offres : une formule entière masquée ─────────────────────

async def _offres_tarifees(client, token, souscription) -> list:
    dossier = {**DOSSIER_AUTO, "souscription": souscription}
    resp = await client.post(f"{API}/tarification/devis-complet", json=dossier, headers=_h(token))
    assert resp.status_code == 200
    return resp.json()["offres"]


@pytest.mark.asyncio
async def test_devis_complet_garde_la_meilleure_offre_de_chaque_formule(client):
    token, _ = await _nouveau_client(client)
    # 6 « Premium » très bien notées (une par compagnie) et une « Standard » moins bien notée :
    # un simple top 5 ne montrerait que des Premium.
    offres = [await _offre_auto(nom="Tous Risques Premium", prime_min=10.0, nb_garanties=50) for _ in range(6)]
    offres.append(await _offre_auto(nom="Tous Risques Standard", prime_min=5000.0, nb_garanties=3))
    try:
        proposees = await _offres_tarifees(client, token, {"type_couverture": "tous_risques"})
        noms = [o["nom"] for o in proposees]
        assert len(proposees) == 5
        assert "Tous Risques Premium" in noms and "Tous Risques Standard" in noms
        scores = [o["score_qualite_prix"] for o in proposees]
        assert scores == sorted(scores, reverse=True)       # l'ordre du classement est conservé
    finally:
        for o in offres:
            o.is_active = False
            await o.save()


@pytest.mark.asyncio
async def test_devis_complet_propose_la_formule_nommee_par_le_client(client):
    token, _ = await _nouveau_client(client)
    offres = [await _offre_auto(nom="Tous Risques Premium", prime_min=10.0, nb_garanties=50) for _ in range(6)]
    offres.append(await _offre_auto(nom="RC + Vol + Incendie", prime_min=5000.0, nb_garanties=3))
    try:
        proposees = await _offres_tarifees(client, token, {"type_couverture": "tous_risques",
                                                           "formule_souhaitee": "RC + Vol + Incendie"})
        assert "RC + Vol + Incendie" in [o["nom"] for o in proposees]
    finally:
        for o in offres:
            o.is_active = False
            await o.save()


# ─── relancer-ocr : fichier relu sous UPLOAD_DIR ─────────────────────────────

@pytest.mark.asyncio
async def test_relancer_ocr_relit_le_fichier_sous_upload_dir(client, admin_token, ocr_simule):
    # ocr_simule place UPLOAD_DIR dans un répertoire temporaire (≠ ./uploads)
    token, _ = await _nouveau_client(client)
    piece_id = await _deposer_cin(client, token)

    resp = await client.post(f"{API}/pieces-jointes/{piece_id}/relancer-ocr", headers=_h(admin_token))
    assert resp.status_code == 200
    assert resp.json()["ocr_status"] == "success", resp.json()["ocr_extrait"]
    assert resp.json()["ocr_extrait"]["cin_numero"] == OCR_CIN["cin_numero"]


# ─── B19 : le devis porte sur la compagnie ET la formule choisies ────────────

async def _client_kyc_verifie(client, admin_token) -> str:
    token, client_id = await _nouveau_client(client)
    await client.put(f"{API}/users/{client_id}/kyc", json={"decision": "verified"}, headers=_h(admin_token))
    return token


async def _catalogue_concurrent(formules=("Tous Risques Standard", "Tous Risques Premium"), n=3) -> list:
    """n compagnies proposant les mêmes formules ; renvoie [(compagnie, {formule: offre})]."""
    catalogue = []
    for _ in range(n):
        comp = await _compagnie()
        offres = {}
        for f in formules:
            offres[f] = await Offre(
                compagnie_id=comp.id, nom=f, type_assurance="auto", description="offre de test B19",
                garanties=["Responsabilité civile", "Bris de glace"], prime_annuelle_min=500.0,
                prime_annuelle_max=900.0, franchise=200.0).insert()
        catalogue.append((comp, offres))
    return catalogue


async def _desactiver(catalogue) -> None:
    for _, offres in catalogue:
        for o in offres.values():
            o.is_active = False
            await o.save()


async def _contrat_du_chat(client, token, reponse) -> dict:
    assert reponse.get("action_result", {}).get("action") == "devis_cree", reponse.get("response")
    contrat_id = reponse["action_result"]["contrat_id"]
    return (await client.get(f"{API}/contrats/{contrat_id}", headers=_h(token))).json()


@pytest.mark.asyncio
async def test_choix_dans_le_formulaire_le_devis_porte_sur_l_offre_cliquee(client, admin_token, llm_simule):
    token = await _client_kyc_verifie(client, admin_token)
    catalogue = await _catalogue_concurrent()
    try:
        comp, offres = catalogue[2]                      # 3e compagnie : jamais la « première trouvée »
        cible = offres["Tous Risques Standard"]
        resp = await client.post(f"{API}/chat/message", headers=_h(token), json={
            "message": f"Je prends le Tous Risques Standard de {comp.nom} — 700 DT/an (Tous Risques)",
            "offre_id": str(cible.id)})
        assert resp.status_code == 200
        contrat = await _contrat_du_chat(client, token, resp.json())
        assert contrat["offre_id"] == str(cible.id)
        assert contrat["compagnie_id"] == str(comp.id)
    finally:
        await _desactiver(catalogue)


@pytest.mark.asyncio
@pytest.mark.parametrize("gabarit", [
    "Je prends la Tous Risques Premium de {code}.",
    "Je prends la premium chez {code}",
])
async def test_choix_dans_le_chat_le_devis_porte_sur_la_compagnie_et_la_formule_citees(
        client, admin_token, llm_simule, gabarit):
    token = await _client_kyc_verifie(client, admin_token)
    catalogue = await _catalogue_concurrent()
    try:
        comp, offres = catalogue[1]
        resp = await _dire(client, token, gabarit.format(code=comp.code))
        contrat = await _contrat_du_chat(client, token, resp)
        assert contrat["compagnie_id"] == str(comp.id)
        assert contrat["offre_id"] == str(offres["Tous Risques Premium"].id)
    finally:
        await _desactiver(catalogue)


# ─── B20 : une correction faite dans le chat n'est pas écrasée par le formulaire ─

async def _dire_avec(client, token, message, conversation_id, contexte_devis) -> dict:
    resp = await client.post(f"{API}/chat/message", headers=_h(token), json={
        "message": message, "conversation_id": conversation_id, "contexte_devis": contexte_devis})
    assert resp.status_code == 200
    return resp.json()


async def _clio_corrigee_en_2019(client, token) -> dict:
    r = await _dire(client, token, "Je voudrais assurer ma Renault Clio 2018, essence, 6 chevaux. J'ai 29 ans.")
    r = await _dire(client, token, "Je me suis trompé : c'est une Clio 2019, pas 2018.", r["conversation_id"])
    assert r["contexte_collecte"]["vehicule"]["annee_fabrication"] == 2019
    return r


@pytest.mark.asyncio
async def test_le_formulaire_n_ecrase_pas_une_correction_du_chat(client, llm_simule):
    token, _ = await _nouveau_client(client)
    r = await _clio_corrigee_en_2019(client, token)
    # Le formulaire envoie seulement le champ que l'utilisateur vient de saisir (plus récent),
    # et des champs vides : ni la section ni la correction ne doivent être perdues.
    r = await _dire_avec(client, token, "Merci.", r["conversation_id"],
                         {"vehicule": {"valeur_venale": 32000, "annee_fabrication": None, "marque": None},
                          "conducteur_principal": {"age": None}})
    v = r["contexte_collecte"]["vehicule"]
    assert v["annee_fabrication"] == 2019
    assert v["marque"] == "Renault" and v["valeur_venale"] == 32000
    assert r["contexte_collecte"]["conducteur_principal"]["age"] == 29


@pytest.mark.asyncio
async def test_une_saisie_du_formulaire_posterieure_a_la_correction_gagne(client, llm_simule):
    token, _ = await _nouveau_client(client)
    r = await _clio_corrigee_en_2019(client, token)
    r = await _dire_avec(client, token, "Merci.", r["conversation_id"], {"vehicule": {"annee_fabrication": 2020}})
    v = r["contexte_collecte"]["vehicule"]
    assert v["annee_fabrication"] == 2020                 # donnée la plus récente : la saisie
    assert v["marque"] == "Renault" and v["puissance_fiscale"] == 6


# ─── B21 : le chat produit le devis sans KYC ; la signature reste conditionnée ─

@pytest.mark.asyncio
async def test_le_chat_cree_le_devis_sans_kyc_mais_la_signature_l_exige(client, admin_token, llm_simule):
    token, client_id = await _nouveau_client(client)             # KYC non vérifié
    catalogue = await _catalogue_concurrent(n=1)
    try:
        comp, offres = catalogue[0]
        r = await _dire(client, token, f"Je prends la Tous Risques Standard de {comp.code}.")
        assert r.get("action_result", {}).get("action") == "devis_cree", r["response"]
        assert "identité devra être vérifiée" in r["response"]
        contrat = await _contrat_du_chat(client, token, r)
        assert contrat["offre_id"] == str(offres["Tous Risques Standard"].id)

        assert (await client.put(f"{API}/contrats/{contrat['id']}/signer-client", headers=_h(token))).status_code == 200
        resp = await client.put(f"{API}/contrats/{contrat['id']}/signer-conseiller", headers=_h(admin_token))
        assert resp.status_code == 409                          # KYC obligatoire pour la signature
    finally:
        await _desactiver(catalogue)
