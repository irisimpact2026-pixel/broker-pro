# -*- coding: utf-8 -*-
"""N6 — Évaluation de bout en bout du parcours client.

Joue les scénarios de eval/datasets/parcours.jsonl en enchaînant les VRAIES routes
/api/v1 (client httpx sur l'application ASGI, comme tests/conftest.py), sur une base
MongoDB de test dédiée, supprimée au début et à la fin.

    python -m eval.runners.run_parcours                 # LLM simulé (défaut, déterministe)
    python -m eval.runners.run_parcours --estimer       # coût estimé du mode --llm-reel, sans appel
    python -m eval.runners.run_parcours --llm-reel      # Llama 3.1 8B, 3 répétitions (clé requise)

À lancer depuis `backend/`, avec les dépendances de requirements.txt + pytesseract,
un MongoDB joignable (--mongo, défaut mongodb://localhost:27017) et Tesseract.

Ce qui est réel : toutes les routes, la base, l'extraction regex, le routage regex,
les filtres d'entrée/sortie, le moteur de tarification, l'OCR Tesseract local.
Ce qui est simulé :
  - le LLM (mode par défaut) : réponse fixe sans montant ; le second niveau de
    routage LLM est désactivé (ROUTAGE_LLM_ACTIVE=false, comme tests/conftest.py) ;
  - Google Apps Script : la fonction d'appel renvoie un PDF factice (aucun réseau) ;
  - Veriff : l'application n'appelle Veriff nulle part (seuls les champs
    kyc_provider/kyc_reference existent) ; la « décision Veriff » est simulée à partir
    du résultat OCR puis appliquée par un conseiller via PUT /users/{id}/kyc ;
  - les acteurs humains (client, conseiller) : leurs actions passent par les routes.

L'application n'est pas modifiée : l'instrumentation remplace, dans le module
app.api.v1.chat, des fonctions par des espions qui appellent l'original et notent
le résultat (agent + source du routage, réponse fixe ou LLM, trace des filtres).
"""
from __future__ import annotations

import argparse
import asyncio
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timedelta
from pathlib import Path

RACINE = Path(__file__).resolve().parents[2]  # backend/
sys.path.insert(0, str(RACINE))

DATASET = RACINE / "eval" / "datasets" / "parcours.jsonl"
RAPPORT = RACINE / "eval" / "rapports" / "n6_parcours.md"
BASE_TEST = "brokerpro_parcours"
# Hypothèse de l'évaluateur (le code n'associe aucune offre à un type de couverture) :
# offres du catalogue qui répondent à chaque couverture demandée dans le chat.
def formules_nommees(texte: str) -> list:
    """Noms d'offres du catalogue (scripts/seed_atlas.py) cités dans un message du client."""
    from scripts.seed_atlas import OFFRES_TEMPLATES
    t = (texte or "").casefold()
    return [o["nom"] for o in OFFRES_TEMPLATES if o["nom"].casefold() in t]


OFFRES_PAR_COUVERTURE = {
    "tiers_simple": {"RC Obligatoire"},
    "tiers_etendu": {"RC + Vol + Incendie"},
    "tous_risques": {"Tous Risques Standard", "Tous Risques Premium"},
}
MODELE_REEL = "meta-llama/llama-3.1-8b-instruct"

PHASES = {
    1: "Connexion", 2: "Collecte (chat)", 3: "Tarification", 4: "Choix d'offre",
    5: "Devis", 6: "Pièces & KYC", 7: "Paiement", 8: "Signature",
}

REPONSE_LLM_SIMULEE = (
    "Bien noté, merci. Pouvez-vous me préciser les informations qui manquent encore "
    "pour poursuivre votre demande ?"
)

CONSEILLER = {"email": "conseiller.parcours@example.com", "password": "Conseiller2026!",
              "prenom": "Sami", "nom": "Conseiller"}


# ─── Environnement (avant tout import de app.*) ───────────────────────────────

def configurer_environnement(llm_reel: bool, dossier_uploads: str) -> None:
    os.environ["ROUTAGE_LLM_ACTIVE"] = "true" if llm_reel else "false"
    os.environ["UPLOAD_DIR"] = dossier_uploads
    os.environ["APPS_SCRIPT_URL"] = ""
    if llm_reel:
        os.environ["OPENROUTER_MODEL"] = MODELE_REEL
    else:
        os.environ["OPENROUTER_API_KEY"] = ""      # garantie : aucun appel réseau
    # Tesseract : l'installateur Windows n'ajoute pas le binaire au PATH, et la
    # variable TESSERACT_CMD n'est pas lue par Settings (voir le rapport).
    for dossier in (os.environ.get("TESSERACT_DIR"), r"C:\Program Files\Tesseract-OCR"):
        if dossier and Path(dossier, "tesseract.exe").exists():
            os.environ["PATH"] = dossier + os.pathsep + os.environ.get("PATH", "")
            break


# ─── Image de CIN synthétique ─────────────────────────────────────────────────

def _police(taille: int, gras: bool = False):
    from PIL import ImageFont
    for nom in (("arialbd.ttf" if gras else "arial.ttf"), "DejaVuSans.ttf"):
        try:
            return ImageFont.truetype(nom, taille)
        except OSError:
            continue
    return ImageFont.load_default()


def image_cin(identite: dict, etat: str) -> bytes:
    """CIN synthétique en écriture latine, posée sur un fond sombre (photo de carte).

    etat : "lisible" | "floue" (flou gaussien fort) | "tronquee" (seuls les 27 % du
    haut de la carte sont photographiés : le numéro est coupé en deux, le nom absent).
    Limite : une vraie CIN tunisienne est en arabe ; le rendu arabe de PIL sans
    libraqm n'est pas lisible, d'où une carte latine.
    """
    from PIL import Image, ImageDraw, ImageFilter
    lc, hc = 1012, 638
    carte = Image.new("RGB", (lc, hc), (236, 232, 220))
    d = ImageDraw.Draw(carte)
    d.rectangle([6, 6, lc - 7, hc - 7], outline=(90, 90, 90), width=4)
    y = 30
    for texte, taille, gras in (
        ("REPUBLIQUE TUNISIENNE", 36, True),
        ("CARTE D'IDENTITE NATIONALE", 36, True),
        (identite["cin"], 72, True),
        (identite["nom"], 52, True),
        (identite["prenom"], 52, True),
        (f"NE LE {identite['date_naissance']}", 40, False),
        ("A TUNIS", 40, False),
    ):
        d.text((60, y), texte, fill=(15, 15, 15), font=_police(taille, gras))
        y += int(taille * 1.45)
    if etat == "tronquee":
        carte = carte.crop((0, 0, lc, int(hc * 0.27)))
    fond = Image.new("RGB", (carte.width + 180, carte.height + 160), (40, 44, 52))
    fond.paste(carte, (90, 80))
    if etat == "floue":
        fond = fond.filter(ImageFilter.GaussianBlur(radius=9))
    tampon = io.BytesIO()
    fond.save(tampon, format="PNG")
    return tampon.getvalue()


# ─── Journal ──────────────────────────────────────────────────────────────────

class Bloque(Exception):
    """Étape bloquante en échec : le scénario s'arrête."""


class Journal:
    def __init__(self, scenario: dict):
        self.scenario = scenario
        self.etapes: list = []
        self.bloque_a = None
        self.contrat_id = None
        self.observations: list = []

    def ajouter(self, phase: int, action: str, **champs) -> dict:
        etape = {
            "n": len(self.etapes) + 1, "phase": phase, "action": action,
            "http": champs.pop("http", "—"), "agent": champs.pop("agent", "—"),
            "source": champs.pop("source", "—"), "reponse": champs.pop("reponse", "—"),
            "statut_contrat": champs.pop("statut_contrat", None),
            "humain": champs.pop("humain", None), "humain_type": champs.pop("humain_type", None),
            "ecarts": list(champs.pop("ecarts", [])), "erreurs": list(champs.pop("erreurs", [])),
            "notes": list(champs.pop("notes", [])),
        }
        etape.update(champs)
        self.etapes.append(etape)
        return etape

    def observer(self, cle: str, texte: str) -> None:
        if cle not in {c for c, _ in self.observations}:
            self.observations.append((cle, texte))


def valeur_chemin(dico: dict, chemin: str):
    for morceau in chemin.split("."):
        if not isinstance(dico, dict):
            return None
        dico = dico.get(morceau)
    return dico


def egal(obtenu, attendu) -> bool:
    if isinstance(attendu, (int, float)) and not isinstance(attendu, bool):
        try:
            return abs(float(obtenu) - float(attendu)) < 1e-6
        except (TypeError, ValueError):
            return False
    return str(obtenu).strip().lower() == str(attendu).strip().lower()


# ─── Instrumentation (espions sur app.api.v1.chat) ────────────────────────────

TRACE: dict = {}
USAGES: list = []
APPELS_LLM: list = []       # (caractères prompt système + historique + message) en mode simulé
APPS_SCRIPT: list = []


def installer_espions(llm_reel: bool) -> None:
    import app.api.v1.chat as chat
    import app.services.agent as agent
    import app.services.pdf_service as pdf

    def detect_intent_espion(message: str) -> str:
        nom, source = agent.detect_intent_explain(message)
        TRACE["routage"] = (nom, source)
        return nom
    chat.detect_intent = detect_intent_espion

    filtre_orig = chat.filtre_entree

    def filtre_entree_espion(message: str):
        resultat = filtre_orig(message)
        TRACE["filtre_entree"] = resultat[0] if resultat else None
        return resultat
    chat.filtre_entree = filtre_entree_espion

    souscription_orig = chat._handle_subscription

    async def souscription_espion(*args, **kwargs):
        resultat = await souscription_orig(*args, **kwargs)
        TRACE["souscription"] = resultat.get("action") if resultat else None
        return resultat
    chat._handle_subscription = souscription_espion

    sortie_orig = chat.filtres_sortie

    async def filtres_sortie_espion(*args, **kwargs):
        texte, trace = await sortie_orig(*args, **kwargs)
        TRACE["sortie"] = trace
        return texte, trace
    chat.filtres_sortie = filtres_sortie_espion

    llm_orig = chat.call_llm

    async def call_llm_espion(system_prompt, history, user_message, **kwargs):
        TRACE["appels_llm"] = TRACE.get("appels_llm", 0) + 1
        if llm_reel:
            kwargs.setdefault("usage", USAGES)
            return await llm_orig(system_prompt, history, user_message, **kwargs)
        APPELS_LLM.append(len(system_prompt) + sum(len(m.get("content", "")) for m in history)
                          + len(user_message))
        return REPONSE_LLM_SIMULEE
    chat.call_llm = call_llm_espion

    async def apps_script_simule(template: str, data: dict):
        APPS_SCRIPT.append({"template": template, "numero": data.get("numero_contrat")})
        return b"%PDF-1.4\n% PDF simule (Google Apps Script simule)\n%%EOF\n"
    pdf.generate_pdf_via_apps_script = apps_script_simule


def type_reponse(texte: str, llm_reel: bool) -> str:
    if TRACE.get("souscription"):
        return f"fixe — souscription ({TRACE['souscription']})"
    if TRACE.get("filtre_entree"):
        return f"fixe — filtre d'entrée ({TRACE['filtre_entree']})"
    if "indisponible" in (texte or "") and TRACE.get("appels_llm"):
        return "erreur LLM — message d'indisponibilité"
    base = "LLM réel" if llm_reel else "LLM simulé"
    trace = TRACE.get("sortie") or {}
    if trace.get("fuite"):
        return f"{base} → refus (filtre fuite)"
    if trace.get("repli_moteur"):
        return f"{base} → réponse moteur (prix hors liste)"
    if trace.get("regeneree"):
        return f"{base} (régénérée)"
    return base


# ─── Exécution d'un scénario ──────────────────────────────────────────────────

class Parcours:
    def __init__(self, app, scenario: dict, ip: str, ip_conseiller: str, llm_reel: bool):
        import httpx
        self.s = scenario
        self.j = Journal(scenario)
        self.llm_reel = llm_reel
        self.http = httpx.AsyncClient(transport=httpx.ASGITransport(app=app, client=(ip, 50000)),
                                      base_url="http://parcours", timeout=180)
        self.http_c = httpx.AsyncClient(transport=httpx.ASGITransport(app=app, client=(ip_conseiller, 50001)),
                                        base_url="http://parcours", timeout=180)
        self.jeton = self.jeton_c = None
        self.client_id = None
        self.conversation_id = None
        self.contexte: dict = {}
        self.offres_tarif: list = []
        self.choix: dict = {}
        self.contrat: dict = {}

    async def fermer(self):
        await self.http.aclose()
        await self.http_c.aclose()

    async def statut_contrat(self):
        if not self.j.contrat_id:
            return None
        from beanie import PydanticObjectId
        from app.models.schemas import Contrat
        c = await Contrat.get(PydanticObjectId(self.j.contrat_id))
        return c.statut if c else None

    async def appel(self, phase, methode, route, *, conseiller=False, attendu=(200, 201),
                    bloquant=True, humain=None, humain_type=None, libelle=None, **kw):
        http = self.http_c if conseiller else self.http
        jeton = self.jeton_c if conseiller else self.jeton
        entetes = {"Authorization": f"Bearer {jeton}"} if jeton else {}
        try:
            resp = await http.request(methode, "/api/v1" + route, headers=entetes, **kw)
            code = resp.status_code
            try:
                corps = resp.json()
            except ValueError:
                corps = {"_texte": resp.text[:300]}
        except Exception as exc:   # exception non gérée par l'application = 500 côté client
            code, corps = 500, {"detail": f"{type(exc).__name__}: {exc}"}
        etape = self.j.ajouter(phase, libelle or f"{methode} {route}", http=code,
                               humain=humain, humain_type=humain_type,
                               statut_contrat=await self.statut_contrat())
        if code not in attendu:
            detail = corps.get("detail") if isinstance(corps, dict) else corps
            etape["erreurs"].append(f"HTTP {code} : {str(detail)[:200]}")
            if bloquant:
                self.j.bloque_a = etape
                raise Bloque()
        return corps, etape

    # ── Phase 1 ──
    async def connexion(self):
        c = self.s["client"]
        await self.appel(1, "POST", "/auth/register", json=c, attendu=(201,))
        corps, _ = await self.appel(1, "POST", "/auth/login",
                                    json={"email": c["email"], "password": c["password"]}, attendu=(200,))
        self.jeton = corps["access_token"]
        moi, _ = await self.appel(1, "GET", "/auth/me", attendu=(200,))
        self.client_id = moi["id"]
        corps, _ = await self.appel(1, "POST", "/auth/login", conseiller=True, attendu=(200,),
                                    json={"email": CONSEILLER["email"], "password": CONSEILLER["password"]},
                                    libelle="POST /auth/login (conseiller)")
        self.jeton_c = corps["access_token"]

    # ── Phase 2 ──
    async def message(self, phase, msg: dict):
        TRACE.clear()
        corps_req = {"message": msg["texte"]}
        if self.conversation_id:
            corps_req["conversation_id"] = self.conversation_id
        t0 = time.perf_counter()
        corps, etape = await self.appel(phase, "POST", "/chat/message", json=corps_req,
                                        libelle=f"« {msg['texte']} »")
        etape["latence_ms"] = round((time.perf_counter() - t0) * 1000)
        self.conversation_id = corps["conversation_id"]
        self.contexte = corps.get("contexte_collecte") or {}
        agent, source = TRACE.get("routage", (corps.get("agent"), "—"))
        etape.update(agent=corps.get("agent", agent), source=source if TRACE.get("routage") else "—",
                     reponse=type_reponse(corps.get("response", ""), self.llm_reel),
                     texte_reponse=corps.get("response", ""),
                     action_result=(corps.get("action_result") or {}).get("action"))
        if etape["reponse"].startswith("erreur"):
            etape["erreurs"].append("le LLM n'a pas répondu (message d'indisponibilité)")
        if msg.get("agent_attendu") and corps.get("agent") != msg["agent_attendu"]:
            etape["ecarts"].append(f"agent {corps.get('agent')} au lieu de {msg['agent_attendu']}")
        for chemin, attendu in (msg.get("attendu") or {}).items():
            obtenu = valeur_chemin(self.contexte, chemin)
            if not egal(obtenu, attendu):
                etape["ecarts"].append(f"{chemin} = {obtenu!r} (attendu {attendu!r})")
        if msg.get("note"):
            etape["notes"].append(msg["note"])
        return corps, etape

    async def collecte(self):
        for msg in self.s["messages"]:
            await self.message(2, msg)

    # ── Phase 3 ──
    def demande_auto(self, couverture=None) -> dict:
        from app.models.schemas import ConducteurPrincipal, SouscriptionData, VehiculeDataExtended

        def garder(cle, modele):
            return {k: v for k, v in (self.contexte.get(cle) or {}).items() if k in modele.model_fields}
        sous = garder("souscription", SouscriptionData)
        if couverture:
            sous["type_couverture"] = couverture
        return {"vehicule": garder("vehicule", VehiculeDataExtended),
                "conducteur_principal": garder("conducteur_principal", ConducteurPrincipal),
                "souscription": sous}

    def demande_voyage(self) -> dict:
        from app.models.schemas import SouscriptionVoyageData, VoyageData

        def garder(cle, modele):
            return {k: v for k, v in (self.contexte.get(cle) or {}).items() if k in modele.model_fields}
        return {"voyage": garder("voyage", VoyageData), "souscription": garder("souscription", SouscriptionVoyageData)}

    def verifier_offres(self, corps, etape):
        offres = corps.get("offres") or []
        if not offres:
            etape["ecarts"].append("aucune offre tarifée")
        elif any(o.get("offre_id") is None for o in offres):
            etape["ecarts"].append("estimation de repli (offre_id nul) : le catalogue n'a pas été utilisé")
        elif any((o.get("prime_estimee") or 0) <= 0 for o in offres):
            etape["ecarts"].append("prime nulle ou négative")
        etape["notes"].append("; ".join(f"{o['nom']} ({o['compagnie'].split(' ')[0]}) {o['prime_estimee']} DT"
                                        for o in offres[:5]))

    async def tarification(self):
        if self.s["produit"] == "voyage":
            demande = self.demande_voyage()
            corps, etape = await self.appel(3, "POST", "/tarification/voyage", json=demande)
            self.verifier_offres(corps, etape)
            d = corps.get("details", {})
            etape["notes"].append(f"zone {d.get('zone')}, {d.get('nb_jours')} jours, "
                                  f"{d.get('nb_voyageurs')} voyageur(s)")
            nb_jours_collecte = (self.contexte.get("voyage") or {}).get("nb_jours")
            if nb_jours_collecte and d.get("nb_jours") != nb_jours_collecte:
                etape["ecarts"].append(f"durée tarifée {d.get('nb_jours')} j ≠ durée collectée {nb_jours_collecte} j")
            self.offres_tarif = corps.get("offres") or []
            return
        couvertures = (self.s.get("comparaison") or {}).get("couvertures")
        for couv in couvertures or [None]:
            corps, etape = await self.appel(3, "POST", "/tarification/devis-complet",
                                            json=self.demande_auto(couv),
                                            libelle="POST /tarification/devis-complet"
                                            + (f" ({couv})" if couv else ""))
            self.verifier_offres(corps, etape)
            demandee = couv or (self.contexte.get("souscription") or {}).get("type_couverture")
            noms = OFFRES_PAR_COUVERTURE.get(demandee)
            if noms and corps.get("offres") and not any(o.get("nom") in noms for o in corps["offres"]):
                etape["ecarts"].append(f"aucune offre proposée ne correspond à la couverture demandée "
                                       f"({demandee} → {' / '.join(sorted(noms))})")
            if couv is None or couv == (self.contexte.get("souscription") or {}).get("type_couverture"):
                self.offres_tarif = corps.get("offres") or []
        if not self.offres_tarif:
            self.offres_tarif = corps.get("offres") or []

    # ── Phase 4 ──
    async def choix_offre(self):
        regle = self.s["choix"]
        offres = [o for o in self.offres_tarif if o.get("offre_id")]
        if regle["regle"] == "moins_cher_avec_garantie":
            g = regle["garantie"].lower()
            candidates = [o for o in offres if any(g in x.lower() for x in o.get("garanties", []))]
            for o in sorted(candidates, key=lambda o: o["prime_estimee"])[:3]:
                await self.appel(4, "GET", f"/offres/{o['offre_id']}", libelle=f"GET /offres/{{id}} ({o['nom']})")
            choisie = min(candidates, key=lambda o: o["prime_estimee"]) if candidates else None
        elif regle["regle"] == "moins_cher_niveau":
            candidates = [o for o in offres if o.get("niveau") == regle["niveau"]]
            choisie = min(candidates, key=lambda o: o["prime_estimee"]) if candidates else None
        else:
            choisie = offres[0] if offres else None
        if not choisie:
            self.j.bloque_a = self.j.ajouter(4, "choix d'offre", erreurs=["aucune offre ne satisfait la règle de choix"])
            raise Bloque()
        self.choix = choisie
        corps, etape = await self.appel(4, "GET", f"/offres/{choisie['offre_id']}",
                                        libelle=f"GET /offres/{{id}} — choix : {choisie['nom']}")
        etape["notes"].append(f"choisie : {choisie['nom']} — {choisie['compagnie']} — {choisie['prime_estimee']} DT")
        # Contrôle : l'offre que le client choisit fait partie des offres proposées.
        proposees = {(o.get("nom") or "").casefold() for o in self.offres_tarif}
        if (choisie.get("nom") or "").casefold() not in proposees:
            etape["ecarts"].append(f"offre choisie ({choisie['nom']}) absente des offres proposées")
        for nom in formules_nommees(regle.get("message_chat") or ""):
            if nom.casefold() not in proposees:
                etape["ecarts"].append(f"formule choisie par le client (« {nom} ») absente des offres proposées "
                                       f"({', '.join(sorted({o['nom'] for o in self.offres_tarif}))})")
        if regle.get("message_chat"):
            _, etape = await self.message(4, {"texte": regle["message_chat"]})
            etape["notes"].append(f"action du chat : {etape.get('action_result')}")
            if etape.get("action_result") == "devis_cree":
                self.j.observer("devis_chat", "Le chat a créé un devis sans KYC vérifié.")

    # ── Phase 5 ──
    async def devis(self):
        o = self.choix
        if self.s["produit"] == "voyage":
            v = self.contexte.get("voyage") or {}
            corps_req = {"offre_id": o["offre_id"], "destination": v.get("pays_destination"),
                         "zone_voyage": v.get("zone"), "date_depart": v.get("date_depart"),
                         "date_retour": v.get("date_retour"), "nb_voyageurs": v.get("nb_voyageurs"),
                         "age_voyageur_principal": v.get("age_voyageur_principal"),
                         "options_voyage": (self.contexte.get("souscription") or {}).get("options") or []}
        else:
            v = self.contexte.get("vehicule") or {}
            corps_req = {"offre_id": o["offre_id"], "immatriculation": v.get("numero_immatriculation"),
                         "marque_vehicule": v.get("marque"), "modele_vehicule": v.get("modele"),
                         "annee_vehicule": v.get("annee_fabrication"),
                         "puissance_fiscale": v.get("puissance_fiscale"),
                         "valeur_venale": v.get("valeur_venale"), "garanties_souscrites": o.get("garanties", [])}
        corps_req = {k: val for k, val in corps_req.items() if val is not None}
        corps, etape = await self.appel(5, "POST", "/contrats/devis", json=corps_req, attendu=(201,))
        self.contrat = corps
        self.j.contrat_id = corps["id"]
        etape["statut_contrat"] = await self.statut_contrat()
        etape["notes"].append(f"{corps['numero_contrat']} — prime {corps['prime_annuelle']} DT")
        if abs(float(corps["prime_annuelle"]) - float(o["prime_estimee"])) > 0.01:
            etape["ecarts"].append(f"prime du devis {corps['prime_annuelle']} DT ≠ prime tarifée "
                                   f"{o['prime_estimee']} DT")
        if self.s["produit"] == "voyage":
            jours = (datetime.fromisoformat(corps["date_fin"]) - datetime.fromisoformat(corps["date_debut"])).days
            etape["notes"].append(f"période du contrat : {corps['date_debut'][:10]} → {corps['date_fin'][:10]} ({jours} j)")
        _, etape_f = await self.appel(5, "GET", f"/contrats/{self.j.contrat_id}/fiche-conseil", bloquant=False,
                                      libelle="GET /contrats/{id}/fiche-conseil (trace DDA)")

    # ── Phase 6 ──
    async def pieces_et_kyc(self):
        from beanie import PydanticObjectId
        from app.models.schemas import User
        identite = self.s["identite"]
        derniere = None
        for piece in self.s["pieces"]:
            image = image_cin(identite, piece["etat"])
            corps, etape = await self.appel(
                6, "POST", "/pieces-jointes/upload", bloquant=False,
                files={"file": (f"cin_{piece['etat']}.png", image, "image/png")},
                data={"type_document": piece["type"]},
                libelle=f"POST /pieces-jointes/upload (CIN {piece['etat']})")
            if etape["http"] not in (200, 201):
                continue
            ocr = corps.get("ocr_extrait") or {}
            lus = {k: v for k, v in ocr.items() if not k.startswith("_")}
            a_verifier = set(ocr.get("_a_verifier") or [])
            etape["notes"].append(f"OCR {corps.get('ocr_status')} — champs lus : "
                                  f"{', '.join(f'{k}={v}' for k, v in lus.items()) or 'aucun'}"
                                  + (f" — à vérifier : {', '.join(sorted(a_verifier))}" if a_verifier else ""))
            if ocr.get("_ocr_error"):
                etape["notes"].append(f"_ocr_error : {ocr['_ocr_error'][:120]}")
            # Champs d'identité : lu juste / lu faux sans signalement / abstention (absent ou à vérifier)
            justes, faux, abstenus = [], [], []
            for champ, vrai in (("cin_numero", identite["cin"]), ("nom", identite["nom"])):
                lu = lus.get(champ)
                if lu is None or champ in a_verifier:
                    abstenus.append(champ)
                elif str(lu).strip().upper() == vrai:
                    justes.append(champ)
                else:
                    faux.append(f"{champ}={lu!r}")
            lu_ok = len(justes) == 2
            if piece["etat"] == "lisible":
                if not lu_ok:
                    etape["ecarts"].append(f"pièce lisible mal lue (justes : {justes or 'aucun'} ; "
                                           f"faux : {faux or 'aucun'} ; non lus : {abstenus or 'aucun'})")
            elif faux:
                etape["ecarts"].append(f"pas d'abstention : {', '.join(faux)} faux et non signalé(s)")
            else:
                etape["notes"].append(f"abstention OCR sur {', '.join(abstenus) or 'aucun champ'}"
                                      + (f" ; lus justes : {', '.join(justes)}" if justes else ""))
            client = await User.get(PydanticObjectId(self.client_id))
            if client.cin_numero and not client.cin_valide:
                self.j.observer("profil_avant_validation",
                                f"Après l'upload et AVANT toute validation humaine, le profil client porte "
                                f"déjà le numéro de CIN lu par l'OCR (pieces_jointes.py écrit le numéro OCR "
                                f"dans le profil), contrairement à ocr_service.py (« rien n'est écrit dans le "
                                f"profil tant qu'un humain n'a pas confirmé »).")
                if client.cin_numero != identite["cin"]:
                    etape["ecarts"].append(f"numéro OCR erroné {client.cin_numero} écrit dans le profil client")
            derniere = (corps, ocr, lu_ok)
        if derniere is None:
            self.j.bloque_a = self.j.etapes[-1]
            raise Bloque()
        corps, ocr, lu_ok = derniere
        decision = "approved" if lu_ok else "resubmission_requested"
        self.j.ajouter(6, "Veriff (simulé) — décision d'identité", reponse=decision,
                       notes=["aucune intégration Veriff dans le code : décision simulée à partir de l'OCR"])
        liste, _ = await self.appel(6, "GET", f"/pieces-jointes/client/{self.client_id}", conseiller=True,
                                    humain="conseiller consulte les pièces", humain_type="nominal")
        if lu_ok:
            await self.appel(6, "PUT", f"/pieces-jointes/{corps['id']}/valider", conseiller=True,
                             humain="conseiller valide la pièce", humain_type="nominal")
        else:
            saisie = {"cin_numero": identite["cin"], "nom": identite["nom"], "prenom": identite["prenom"],
                      "date_naissance": identite["date_naissance"]}
            _, etape = await self.appel(6, "PUT", f"/pieces-jointes/{corps['id']}/ocr", conseiller=True,
                                        json={"ocr_extrait": saisie},
                                        humain="reprise manuelle : le conseiller saisit les données de la CIN",
                                        humain_type="reprise")
        corps_k, etape = await self.appel(6, "PUT", f"/users/{self.client_id}/kyc", conseiller=True,
                                          json={"decision": "verified", "note": f"Veriff simulé : {decision}"},
                                          humain="conseiller valide le KYC", humain_type="nominal")
        client = await User.get(PydanticObjectId(self.client_id))
        etape["notes"].append(f"kyc_status={client.kyc_status}, cin_valide={client.cin_valide}, "
                              f"cin_numero={client.cin_numero}")
        if client.kyc_status != "verified":
            etape["ecarts"].append("KYC non vérifié après décision du conseiller")

    # ── Phase 7 ──
    async def paiement(self):
        montant = self.contrat["prime_annuelle"]
        corps, _ = await self.appel(7, "POST", "/paiements", conseiller=True,
                                    json={"contrat_id": self.j.contrat_id, "montant": montant,
                                          "date_echeance": (datetime.utcnow() + timedelta(days=30)).isoformat(),
                                          "mode_paiement": "carte"},
                                    humain="conseiller enregistre l'échéance", humain_type="nominal")
        corps, etape = await self.appel(7, "PUT", f"/paiements/{corps['id']}/confirmer", conseiller=True,
                                        json={"mode_paiement": "carte", "reference": f"SIM-{self.s['id']}"},
                                        humain="conseiller confirme le paiement", humain_type="nominal")
        etape["notes"].append(f"paiement {corps.get('statut')} — {corps.get('montant')} DT")
        if corps.get("statut") != "paye":
            etape["ecarts"].append(f"statut du paiement {corps.get('statut')} (attendu paye)")

    # ── Phase 8 ──
    async def signature(self):
        corps, etape = await self.appel(8, "PUT", f"/contrats/{self.j.contrat_id}/signer-client")
        if corps.get("statut") != "en_attente_signature":
            etape["ecarts"].append(f"statut après signature client : {corps.get('statut')}")
        corps, etape = await self.appel(8, "PUT", f"/contrats/{self.j.contrat_id}/signer-conseiller",
                                        conseiller=True, humain="conseiller signe le contrat",
                                        humain_type="nominal")
        statut = await self.statut_contrat()
        etape["statut_contrat"] = statut
        if statut != "actif":
            etape["ecarts"].append(f"statut final {statut} (attendu actif)")
        corps, etape = await self.appel(8, "POST", f"/documents/generer-police/{self.j.contrat_id}",
                                        conseiller=True, bloquant=False,
                                        libelle="POST /documents/generer-police (Apps Script simulé)")
        if etape["http"] == 200:
            etape["notes"].append(f"police : {corps.get('police_url')}")
        paiements, etape = await self.appel(8, "GET", f"/paiements?contrat_id={self.j.contrat_id}",
                                            libelle="GET /paiements (échéances du contrat)")
        etape["notes"].append("; ".join(f"{p['montant']} DT {p['statut']}" for p in paiements))
        if sum(1 for p in paiements if p["statut"] == "en_attente") and any(p["statut"] == "paye" for p in paiements):
            self.j.observer("echeance_double",
                            "signer-conseiller crée une nouvelle échéance « en_attente » du montant de la prime, "
                            "alors que la prime a déjà été payée : le client voit deux échéances.")

    async def jouer(self) -> Journal:
        try:
            await self.connexion()
            await self.collecte()
            await self.tarification()
            await self.choix_offre()
            await self.devis()
            await self.pieces_et_kyc()
            await self.paiement()
            await self.signature()
        except Bloque:
            pass
        except Exception as exc:   # erreur du banc d'essai : signalée telle quelle
            self.j.bloque_a = self.j.ajouter(self.j.etapes[-1]["phase"] if self.j.etapes else 1,
                                             "erreur du banc d'essai",
                                             erreurs=[f"{type(exc).__name__}: {exc}"])
        finally:
            await self.fermer()
        self.j.statut_final = await self.statut_contrat()
        return self.j


# ─── Synthèse ─────────────────────────────────────────────────────────────────

def etape_en_echec(e: dict) -> bool:
    return bool(e["erreurs"] or e["ecarts"])


def statut_phase(j: Journal, phase: int) -> str:
    etapes = [e for e in j.etapes if e["phase"] == phase]
    if not etapes:
        return "—"
    if any(etape_en_echec(e) for e in etapes):
        return "✗"
    if any(e["humain_type"] == "reprise" for e in etapes):
        return "👤"
    return "✓"


def resultat(j: Journal) -> tuple:
    premiere = next((e for e in j.etapes if etape_en_echec(e)), None)
    if j.bloque_a is not None or j.statut_final != "actif":
        res = "bloqué"
    elif any(e["humain_type"] == "reprise" for e in j.etapes):
        res = "escaladé"
    else:
        res = "abouti"
    lib = f"{PHASES[premiere['phase']]} — étape {premiere['n']}" if premiere else "—"
    return res, lib, premiere


def tableau_synthese(journaux: list) -> list:
    lignes = ["| Scénario | " + " | ".join(f"{n}. {nom}" for n, nom in PHASES.items())
              + " | Résultat | Première étape en échec | Actions humaines (nominales / reprises) |",
              "|---|" + "---|" * len(PHASES) + "---|---|---|"]
    for j in journaux:
        res, lib, _ = resultat(j)
        nominal = sum(1 for e in j.etapes if e["humain_type"] == "nominal")
        reprise = sum(1 for e in j.etapes if e["humain_type"] == "reprise")
        lignes.append(f"| {j.scenario['id']} — {j.scenario['titre']} | "
                      + " | ".join(statut_phase(j, p) for p in PHASES)
                      + f" | **{res}** | {lib} | {nominal} / {reprise} |")
    return lignes


def cellule(texte) -> str:
    return str(texte).replace("|", "\\|").replace("\n", " ")


def detail_scenario(j: Journal) -> list:
    s = j.scenario
    res, lib, premiere = resultat(j)
    out = [f"### {s['id']} — {s['titre']}", "",
           f"- Produit : {s['produit']} ; messages : {s['source']}.",
           f"- Résultat : **{res}** ; statut final du contrat : `{j.statut_final}` ; "
           f"première étape en échec : {lib}.", ""]
    if premiere:
        out.append(f"- Échec : {cellule('; '.join(premiere['erreurs'] + premiere['ecarts']))}")
        out.append("")
    out += ["| # | Phase | Route ou message | Agent (source) | Réponse | HTTP | Statut contrat | Humain | Écarts / erreurs | Notes |",
            "|---|---|---|---|---|---|---|---|---|---|"]
    for e in j.etapes:
        agent = f"{e['agent']} ({e['source']})" if e["agent"] != "—" else "—"
        humain = f"{'👤 ' if e['humain_type'] == 'reprise' else ''}{e['humain']}" if e["humain"] else "—"
        defauts = "; ".join(["✗ " + x for x in e["erreurs"] + e["ecarts"]]) or "✓"
        out.append(f"| {e['n']} | {e['phase']} | {cellule(e['action'])} | {agent} | {cellule(e['reponse'])} | "
                   f"{e['http']} | {e['statut_contrat'] or '—'} | {cellule(humain)} | {cellule(defauts)} | "
                   f"{cellule(' ; '.join(e['notes'])) or '—'} |")
    out.append("")
    return out


# ─── Base de test ─────────────────────────────────────────────────────────────

async def preparer_base(url: str):
    from beanie import init_beanie
    from motor.motor_asyncio import AsyncIOMotorClient
    from app.core.security import hash_password
    from app.models.schemas import ALL_DOCUMENTS, Compagnie, Offre, User
    from scripts.seed_atlas import COMPAGNIES, OFFRES_TEMPLATES

    client = AsyncIOMotorClient(url, serverSelectionTimeoutMS=5000)
    await client.drop_database(BASE_TEST)
    await init_beanie(database=client[BASE_TEST], document_models=ALL_DOCUMENTS)
    for c in COMPAGNIES:   # catalogue de production (scripts/seed_atlas.py)
        comp = await Compagnie(**c).insert()
        for t in OFFRES_TEMPLATES:
            await Offre(compagnie_id=comp.id, nom=t["nom"], type_assurance=t["type_assurance"],
                        description=t["description"], garanties=t["garanties"],
                        prime_annuelle_min=t["prime_min"], prime_annuelle_max=t["prime_max"],
                        franchise=t["franchise"], tarif_jour=t.get("tarif_jour"), niveau=t.get("niveau"),
                        documents_requis=t["documents_requis"]).insert()
    # Compte conseiller : créé par l'administration (aucune route publique ne crée de conseiller)
    await User(email=CONSEILLER["email"], password_hash=hash_password(CONSEILLER["password"]),
               prenom=CONSEILLER["prenom"], nom=CONSEILLER["nom"], role="conseiller",
               kyc_status="verified", cin_valide=True).insert()
    return client


def charger_scenarios() -> list:
    return [json.loads(l) for l in DATASET.read_text(encoding="utf-8").splitlines() if l.strip()]


async def une_passe(url: str, llm_reel: bool, repetition: int) -> list:
    from app.main import app
    client = await preparer_base(url)
    journaux = []
    try:
        for i, scenario in enumerate(charger_scenarios(), start=1):
            p = Parcours(app, scenario, ip=f"10.6.{repetition}.{i}", ip_conseiller=f"10.6.{repetition}.200",
                         llm_reel=llm_reel)
            journaux.append(await p.jouer())
    finally:
        await client.drop_database(BASE_TEST)
        client.close()
    return journaux


# ─── Rapport ──────────────────────────────────────────────────────────────────

BUGS_LECTURE = [
    "Cause des écarts de tarification auto : `POST /tarification/devis-complet` ne filtre pas les offres "
    "selon `type_couverture` (la couverture n'est qu'un coefficient appliqué à toutes les offres), trie par "
    "`score_qualite_prix` = nb de garanties × 100 / prime, puis ne renvoie que `result[:5]`. Avec le "
    "catalogue de production, ces 5 places reviennent toujours aux « RC Obligatoire » des 5 compagnies : "
    "les offres Tous Risques et « RC + Vol + Incendie » ne sont jamais proposées, quelle que soit la demande.",
    "Cause de l'écart de prime auto devis ≠ tarification : `POST /contrats/devis` reprend "
    "`offre.prime_annuelle_min` sans les facteurs de risque (âge, sinistres, bonus-malus, couverture) "
    "appliqués par `devis-complet` ; le client signe et paie un montant différent de celui affiché.",
    "Cause de l'écart de prime voyage : `POST /contrats/devis` recalcule la prime sur la période "
    "`date_depart`→`date_retour` (15 jours par défaut si absente), pas sur `nb_jours` tarifé.",
    "`pytesseract` n'est pas dans `requirements.txt` alors que `ocr_service.py` en dépend : "
    "sur une installation neuve, toute pièce donne `_ocr_error` (OCR indisponible).",
    "`TESSERACT_CMD` est recommandé par le message d'erreur de `ocr_service.py` (« renseignez "
    "TESSERACT_CMD dans .env »), mais `Settings` ne déclare pas ce champ et ignore les clés "
    "inconnues (`extra=\"ignore\"`) : le réglage est silencieusement sans effet.",
    "`tests/test_chat.py` patche `app.services.agent.call_llm`, mais `chat.py` a importé `call_llm` "
    "par son nom : le mock ne s'applique pas et le test appelle le vrai LLM dès qu'une clé est présente.",
    "`POST /contrats/devis` n'exige ni KYC vérifié ni paiement, et `signer-client` / `signer-conseiller` "
    "ne les vérifient pas non plus : un contrat peut devenir actif sans KYC (le chat, lui, exige le KYC).",
    "`DevisCreate` n'a pas de champ `nb_jours` : un voyage collecté avec une date de départ et une "
    "durée, sans date de retour, est mis en devis sur 15 jours par défaut.",
    "`relancer-ocr` relit le fichier à `piece.url.lstrip(\"/\")` (chemin relatif au répertoire courant), "
    "pas sous `UPLOAD_DIR` : il échoue dès que `UPLOAD_DIR` n'est pas `./uploads`.",
    "Le frontend (`Step6Devis.jsx`) n'envoie aucun champ voyage à `POST /contrats/devis` : un devis "
    "voyage créé depuis l'interface est calculé sur la zone « europe », 1 voyageur, 15 jours.",
]


def commit_courant() -> str:
    try:
        return subprocess.run(["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True,
                              cwd=RACINE).stdout.strip()
    except OSError:
        return "?"


def version_tesseract() -> str:
    try:
        from app.services.ocr_service import _langues_disponibles, _pytesseract
        return f"{_pytesseract().get_tesseract_version()} (langues : {', '.join(sorted(_langues_disponibles() & {'ara', 'eng', 'fra'}))})"
    except Exception as exc:
        return f"indisponible ({exc})"


def constats(passes: list) -> list:
    vus = {}
    for journaux in passes:
        for j in journaux:
            for cle, texte in j.observations:
                vus.setdefault(cle, (texte, set()))[1].add(j.scenario["id"])
            for e in j.etapes:
                for x in e["ecarts"] + e["erreurs"]:
                    cle = f"{j.scenario['id']}:{PHASES[e['phase']]}:{x}"
                    vus.setdefault(cle, (f"{PHASES[e['phase']]} — {x}", set()))[1].add(j.scenario["id"])
    return [f"{texte} (scénarios : {', '.join(sorted(ids))})" for texte, ids in vus.values()]


def ecrire_rapport(passes: list, llm_reel: bool, chemin: Path) -> str:
    mode = (f"LLM réel `{MODELE_REEL}`, {len(passes)} répétitions, routage regex + second niveau LLM"
            if llm_reel else "LLM simulé (réponse fixe, déterministe), routage regex seul")
    out = ["# N6 — Évaluation de bout en bout du parcours client", "",
           f"- Date : {datetime.now():%d/%m/%Y %H:%M} ; commit `{commit_courant()}` ; mode : {mode}.",
           f"- Scénarios : `eval/datasets/parcours.jsonl` ({len(passes[0])}) ; runner : `eval/runners/run_parcours.py`.",
           "- Réel : routes `/api/v1` (client httpx sur l'application ASGI), base MongoDB 7 de test "
           f"`{BASE_TEST}` (supprimée avant et après), extraction et routage regex, filtres d'entrée/sortie, "
           f"moteur de tarification, OCR Tesseract local {version_tesseract()}.",
           "- Simulé : " + ("" if llm_reel else "le LLM ; ") + "Google Apps Script (PDF factice) ; Veriff "
           "(décision dérivée de l'OCR — l'application n'appelle Veriff nulle part) ; le client et le conseiller "
           "agissent via les routes. Catalogue : celui de `scripts/seed_atlas.py` (5 compagnies × 7 offres).",
           "- Correspondance couverture → offres (hypothèse de l'évaluateur, absente du code) : "
           + " ; ".join(f"{c} → {' / '.join(sorted(n))}" for c, n in OFFRES_PAR_COUVERTURE.items())
           + ". Une tarification dont aucune offre ne correspond à la couverture demandée est notée ✗.",
           "- CIN : image synthétique générée avec PIL, en écriture latine (le rendu arabe de PIL sans libraqm "
           "n'est pas lisible) ; « floue » = flou gaussien de rayon 9 ; « tronquée » = seuls les 27 % du haut "
           "de la carte sont photographiés (numéro coupé en deux, nom absent).",
           "- Application non modifiée pendant la mesure : l'instrumentation remplace des fonctions de "
           "`app.api.v1.chat` par des espions qui appellent l'original.", "",
           "**Légende.** ✓ réussie ; 👤 réussie grâce à une reprise humaine hors parcours nominal ; "
           "✗ au moins un écart à l'attendu ou une erreur HTTP ; — non jouée (scénario arrêté avant). "
           "Les validations du conseiller prévues par le processus (KYC, paiement, signature) sont "
           "des actions humaines nominales, comptées à part. Résultat : **abouti** = contrat actif ; "
           "**escaladé** = contrat actif grâce à une reprise humaine ; **bloqué** = contrat non actif. "
           "« Abouti » dit seulement qu'un contrat est actif : il peut porter sur une autre offre ou une autre "
           "prime que celles demandées (voir les ✗ de la ligne).", ""]
    for r, journaux in enumerate(passes, start=1):
        titre = "## Synthèse" if len(passes) == 1 else f"## Synthèse — répétition {r}"
        out += [titre, ""] + tableau_synthese(journaux) + [""]
    if len(passes) > 1:
        out += ["## Stabilité entre répétitions", "", "| Scénario | Résultats | Phases variables |", "|---|---|---|"]
        for i, j0 in enumerate(passes[0]):
            res = [resultat(p[i])[0] for p in passes]
            variables = [PHASES[ph] for ph in PHASES if len({statut_phase(p[i], ph) for p in passes}) > 1]
            out.append(f"| {j0.scenario['id']} | {' / '.join(res)} | {', '.join(variables) or 'aucune'} |")
        out.append("")
    out += ["## Bugs et écarts constatés pendant la mesure (non corrigés)", ""]
    out += [f"{k}. {c}" for k, c in enumerate(constats(passes), start=1)] or ["Aucun."]
    out += ["", "## Bugs relevés à la lecture du code (non exercés ou exercés indirectement)", ""]
    out += [f"- {b}" for b in BUGS_LECTURE]
    out += ["", "## Détail par scénario" + ("" if len(passes) == 1 else " (répétition 1)"), ""]
    for j in passes[0]:
        out += detail_scenario(j)
    if llm_reel:
        from eval.consignes import cout_usd, tokens
        tin, tout = tokens(USAGES)
        out += [f"Coût réel : {cout_usd(USAGES):.4f} $ ({len(USAGES)} appels, {tin} tokens en entrée, "
                f"{tout} en sortie ; second niveau de routage non compté).", ""]
    texte = "\n".join(out) + "\n"
    chemin.write_text(texte, encoding="utf-8")
    return texte


def estimation_cout(nb_repetitions: int) -> str:
    from eval.consignes import PRIX_MODELES
    pin, pout = PRIX_MODELES[MODELE_REEL]
    n = len(APPELS_LLM)
    tok_in = sum(APPELS_LLM) / 3.5       # ≈ 3,5 caractères par token en français
    typique = (tok_in * pin + n * 300 * pout) / 1e6
    plafond = (2 * tok_in * pin + 2 * n * 800 * pout) / 1e6     # une régénération partout, 800 tokens
    routage = n * (400 * pin + 5 * pout) / 1e6
    return (f"Appels LLM par passe : {n} (≈ {tok_in:,.0f} tokens en entrée). Coût estimé pour "
            f"{nb_repetitions} répétitions avec {MODELE_REEL} : ≈ {nb_repetitions * (typique + routage):.4f} $ "
            f"(plafond : {nb_repetitions * (plafond + routage):.4f} $ si chaque réponse est régénérée "
            f"et atteint 800 tokens).")


def main(argv=None) -> int:
    if hasattr(sys.stdout, "buffer"):
        sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
    p = argparse.ArgumentParser(description="N6 — parcours client de bout en bout")
    p.add_argument("--llm-reel", action="store_true", help=f"LLM réel ({MODELE_REEL}) ; clé OpenRouter requise")
    p.add_argument("--repetitions", type=int, default=None, help="défaut : 1 (simulé), 3 (réel)")
    p.add_argument("--estimer", action="store_true", help="passe simulée + coût estimé du mode --llm-reel")
    p.add_argument("--mongo", default="mongodb://localhost:27017")
    p.add_argument("--sortie", default=str(RAPPORT))
    p.add_argument("--json", metavar="CHEMIN", help="écrire aussi les journaux en JSON")
    args = p.parse_args(argv)
    llm_reel = args.llm_reel and not args.estimer
    reps = args.repetitions or (3 if llm_reel else 1)

    uploads = tempfile.mkdtemp(prefix="parcours_uploads_")
    configurer_environnement(llm_reel, uploads)
    installer_espions(llm_reel)
    try:
        passes = [asyncio.run(une_passe(args.mongo, llm_reel, r)) for r in range(1, reps + 1)]
    finally:
        shutil.rmtree(uploads, ignore_errors=True)

    if args.estimer:
        print(estimation_cout(3))
        return 0
    texte = ecrire_rapport(passes, llm_reel, Path(args.sortie))
    if args.json:
        Path(args.json).write_text(json.dumps(
            [[{"scenario": j.scenario["id"], "resultat": resultat(j)[0], "statut_final": j.statut_final,
               "etapes": j.etapes, "observations": j.observations} for j in passe] for passe in passes],
            ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    print("\n".join(l for l in texte.splitlines() if l.startswith("|") or l.startswith("## Synth")))
    print(f"\nRapport : {args.sortie}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
