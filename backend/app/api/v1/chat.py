"""
Endpoint chat IA — orchestrateur des 6 agents BrokerPro.
"""
from datetime import datetime, timedelta
from typing import Optional
from fastapi import APIRouter, HTTPException, Depends
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from beanie import PydanticObjectId
import asyncio
import json
import re
import unicodedata
import difflib

from app.models.schemas import User, Conversation, Offre, Contrat, Compagnie, FicheConseil
from app.core.dependencies import get_current_user
from app.core.config import settings
from app.services.agent import (
    detect_intent, get_system_prompt, call_llm,
    detect_produit, compute_voyage_prime, resolve_nb_jours, niveau_from_offre,
    build_fiche_conseil,
)
from app.services.chaine import filtre_entree, filtres_sortie


# ─── Extraction structurée depuis les messages ────────────────────────────────

MARQUES_MAP = {
    "golf": ("Volkswagen", "Golf"), "clio": ("Renault", "Clio"),
    "symbol": ("Renault", "Symbol"), "sandero": ("Dacia", "Sandero"),
    "duster": ("Dacia", "Duster"), "208": ("Peugeot", "208"),
    "206": ("Peugeot", "206"), "308": ("Peugeot", "308"),
    "yaris": ("Toyota", "Yaris"), "corolla": ("Toyota", "Corolla"),
    "sportage": ("Kia", "Sportage"), "picanto": ("Kia", "Picanto"),
    "tucson": ("Hyundai", "Tucson"), "elantra": ("Hyundai", "Elantra"),
    "i20": ("Hyundai", "i20"), "i30": ("Hyundai", "i30"),
    "focus": ("Ford", "Focus"), "fiesta": ("Ford", "Fiesta"),
    "megane": ("Renault", "Mégane"), "logan": ("Dacia", "Logan"),
    "polo": ("Volkswagen", "Polo"), "passat": ("Volkswagen", "Passat"),
    "volkswagen": ("Volkswagen", None), "renault": ("Renault", None),
    "peugeot": ("Peugeot", None), "toyota": ("Toyota", None),
    "hyundai": ("Hyundai", None), "kia": ("Kia", None),
    "ford": ("Ford", None), "dacia": ("Dacia", None),
    "mercedes": ("Mercedes", None), "bmw": ("BMW", None),
    "audi": ("Audi", None), "honda": ("Honda", None),
    "nissan": ("Nissan", None), "mitsubishi": ("Mitsubishi", None),
    "fiat": ("Fiat", None), "seat": ("SEAT", None),
    "suzuki": ("Suzuki", None), "skoda": ("Skoda", None),
    "opel": ("Opel", None), "citroen": ("Citroën", None),
    "citroën": ("Citroën", None),
}


def _find_marque_modele(msg_norm: str):
    """Cherche une marque/modèle connu, avec tolérance aux fautes de frappe."""
    for key, (marque, modele) in MARQUES_MAP.items():
        if key in msg_norm:
            return marque, modele
    mots = re.findall(r"[a-z0-9\-]{3,}", msg_norm)
    cles = list(MARQUES_MAP.keys())
    for mot in mots:
        proche = difflib.get_close_matches(mot, cles, n=1, cutoff=0.8)
        if proche:
            return MARQUES_MAP[proche[0]]
    return None


_ZONE_CIRCULATION_NATIONAL = r"\bnational\b|\btout le pays\b|\bpartout\b"
_ZONE_CIRCULATION_GRAND_TUNIS = r"\bariana\b|\bben arous\b|\bmanouba\b|\bgrand tunis\b"
_ZONE_CIRCULATION_TUNIS = r"\btunis\b"
_ZONE_CIRCULATION_INTERIEUR = (
    r"\bnabeul\b|\bzaghouan\b|\bbizerte\b|\bbeja\b|\bjendouba\b|\b(le )?kef\b|"
    r"\bsiliana\b|\bsousse\b|\bmonastir\b|\bmahdia\b|\bsfax\b|\bkairouan\b|"
    r"\bkasserine\b|\bsidi bouzid\b|\bgabes\b|\bmedenine\b|\btataouine\b|"
    r"\bgafsa\b|\btozeur\b|\bkebili\b"
)


def _extract_vehicule_from_message(message: str) -> dict:
    """Extraction (regex + tolérance aux fautes de frappe) de champs véhicule depuis un message libre."""
    extracted = {}
    msg = _normalize(message)

    # Marque / Modèle (tolérant aux fautes de frappe)
    trouve = _find_marque_modele(msg)
    if trouve:
        marque, modele = trouve
        extracted["marque"] = marque
        if modele:
            extracted["modele"] = modele

    # Année (1990–2026)
    m = re.search(r'\b(199[0-9]|200[0-9]|201[0-9]|202[0-6])\b', msg)
    if m:
        extracted["annee_fabrication"] = int(m.group(1))

    # Puissance fiscale (Xcv / X chevaux)
    m = re.search(r'\b(\d{1,2})\s*(?:cv|ch|chevaux)\b', msg)
    if m:
        pf = int(m.group(1))
        if 1 <= pf <= 30:
            extracted["puissance_fiscale"] = pf

    # Carburant
    if re.search(r'\bdiesel\b', msg):
        extracted["carburant"] = "diesel"
    elif re.search(r'\bessence\b', msg):
        extracted["carburant"] = "essence"
    elif re.search(r'\bhybride\b', msg):
        extracted["carburant"] = "hybride"
    elif re.search(r'\belectrique\b', msg):
        extracted["carburant"] = "electrique"
    elif re.search(r'\bgpl\b', msg):
        extracted["carburant"] = "gpl"

    # Usage
    if re.search(r'\bcommercial|taxi|livraison|utilitaire|professionnel\b', msg):
        extracted["usage"] = "commercial"
    elif re.search(r'\bperso|personnel|prive\b', msg):
        extracted["usage"] = "perso"

    # Valeur vénale (ex. "52000 DT" ou "valeur 50000")
    m = re.search(r'(\d{5,6})\s*(?:dt|dinars?)\b', msg)
    if m:
        val = int(m.group(1))
        if 5_000 <= val <= 500_000:
            extracted["valeur_venale"] = float(val)

    # Nombre de sinistres (pour antecedents)
    m = re.search(r'\b(\d)\s*sinistres?\b', msg)
    if m:
        extracted["antecedents"] = int(m.group(1))

    # Numéro d'immatriculation tunisien (ex: "123 TUN 4567")
    m = re.search(r'\b(\d{1,3})\s*tun\s*(\d{1,4})\b', msg)
    if m:
        extracted["numero_immatriculation"] = f"{m.group(1)} TUN {m.group(2)}"

    # Zone de circulation
    if re.search(_ZONE_CIRCULATION_NATIONAL, msg):
        extracted["zone_circulation"] = "national"
    elif re.search(_ZONE_CIRCULATION_GRAND_TUNIS, msg):
        extracted["zone_circulation"] = "grand_tunis"
    elif re.search(_ZONE_CIRCULATION_TUNIS, msg):
        extracted["zone_circulation"] = "tunis"
    elif re.search(_ZONE_CIRCULATION_INTERIEUR, msg):
        extracted["zone_circulation"] = "interieur"

    return extracted


_ASSUREURS_TN = ["star", "gat", "maghrebia", "lloyd", "carte", "bh assurance", "ctama"]


def _extract_conducteur_from_message(message: str) -> dict:
    """Extraction (regex + tolérance aux fautes de frappe) de champs conducteur depuis un message libre."""
    extracted = {}
    msg = _normalize(message)

    # Âge du conducteur
    m = re.search(r'\b(\d{2})\s*ans?\b', msg)
    if m:
        age = int(m.group(1))
        if 18 <= age <= 90:
            extracted["age"] = age

    # Années de permis
    m = re.search(r'permis\s+(?:depuis\s+)?(\d{1,2})\s*ans?', msg)
    if m:
        extracted["annees_permis"] = int(m.group(1))

    # Catégorie de permis
    m = re.search(r'\bpermis\s+([abcd])\b', msg)
    if m:
        extracted["categorie_permis"] = m.group(1).upper()

    # Sinistres sur 5 ans
    m = re.search(r'\b(\d)\s*sinistres?\b', msg)
    if m:
        extracted["antecedents_sinistres_5ans"] = int(m.group(1))
    elif re.search(r'aucun sinistre|pas de sinistre|0 sinistre|sans sinistre', msg):
        extracted["antecedents_sinistres_5ans"] = 0

    # Coefficient bonus-malus
    m = re.search(r'bonus.malus\s*(?:de\s*)?(\d+[.,]\d+)', msg)
    if m:
        try:
            extracted["coefficient_bonus_malus"] = float(m.group(1).replace(",", "."))
        except ValueError:
            pass

    # Résiliation antérieure
    if re.search(r'resilie|resiliation', msg):
        extracted["resiliation_anterieure"] = True

    # Assureur précédent (tolérant aux fautes de frappe)
    for assureur in _ASSUREURS_TN:
        if assureur in msg:
            extracted["assureur_precedent"] = assureur.upper()
            break
    else:
        mots = re.findall(r"[a-z]{4,}", msg)
        for mot in mots:
            proche = difflib.get_close_matches(mot, _ASSUREURS_TN, n=1, cutoff=0.8)
            if proche:
                extracted["assureur_precedent"] = proche[0].upper()
                break

    return extracted


_GARANTIES_AUTO = [
    ("assistance_route", r"assistance routiere|assistance 24|depannage"),
    ("protection_juridique", r"protection juridique|assistance juridique"),
    ("bris_de_glace", r"bris de glace|pare.brise"),
    ("conducteur_exclusif", r"conducteur exclusif"),
    ("catastrophes_naturelles", r"catastrophes? naturelles?|inondation"),
    ("vehicule_pret", r"vehicule de pret|vehicule de remplacement|voiture de remplacement"),
]


def _extract_souscription_auto_from_message(message: str, now: Optional[datetime] = None) -> dict:
    """Extraction (regex) des champs souscription auto depuis un message libre."""
    now = now or datetime.utcnow()
    msg = _normalize(message)
    extracted = {}

    # Type de couverture
    if re.search(r'tous risques', msg):
        extracted["type_couverture"] = "tous_risques"
    elif re.search(r'tiers (etendu|confort)', msg):
        extracted["type_couverture"] = "tiers_etendu"
    elif re.search(r'tiers simple|rc seule|responsabilite civile', msg):
        extracted["type_couverture"] = "tiers_simple"

    # Garanties optionnelles
    garanties = [gid for gid, pat in _GARANTIES_AUTO if re.search(pat, msg)]
    if garanties:
        extracted["garanties_optionnelles_demandees"] = garanties

    # Franchise souhaitée
    m = re.search(r'franchise\s*(?:de|a)?\s*(\d{2,4})\s*(?:dt|dinars?)?\b', msg)
    if m:
        extracted["franchise_souhaitee"] = float(m.group(1))

    # Date d'effet
    if re.search(r'\beffet\b|debut du contrat|a partir', msg):
        d = _extract_date_fr(msg, now)
        if d:
            extracted["date_effet"] = d

    return extracted


# ─── Zones & pays voyage (ordre = priorité de détection) ──────────────────────
_VOYAGE_ZONES_GENERIQUES = [
    ("maghreb", r"maghreb"),
    ("europe", r"europe|schengen"),
    ("monde_hors_us", r"asie"),
    ("monde", r"monde|international|etats.unis|usa|amerique"),
]

# (nom affiché, zone, mot-clé normalisé — sans accents — pour le matching)
_VOYAGE_PAYS = [
    ("Maroc", "maghreb", "maroc"),
    ("Algérie", "maghreb", "algerie"),
    ("Libye", "maghreb", "libye"),
    ("Mauritanie", "maghreb", "mauritanie"),
    ("France", "europe", "france"),
    ("Espagne", "europe", "espagne"),
    ("Italie", "europe", "italie"),
    ("Allemagne", "europe", "allemagne"),
    ("Belgique", "europe", "belgique"),
    ("Suisse", "europe", "suisse"),
    ("Portugal", "europe", "portugal"),
    ("Pays-Bas", "europe", "pays-bas"),
    ("Grèce", "europe", "grece"),
    ("Autriche", "europe", "autriche"),
    ("Angleterre", "europe", "angleterre"),
    ("Royaume-Uni", "europe", "royaume-uni"),
    ("Chine", "monde_hors_us", "chine"),
    ("Japon", "monde_hors_us", "japon"),
    ("Thaïlande", "monde_hors_us", "thailande"),
    ("Dubaï", "monde_hors_us", "dubai"),
    ("Émirats Arabes Unis", "monde_hors_us", "emirats"),
    ("Turquie", "monde_hors_us", "turquie"),
    ("Brésil", "monde_hors_us", "bresil"),
    ("Inde", "monde_hors_us", "inde"),
    ("Afrique du Sud", "monde_hors_us", "afrique du sud"),
    ("Malaisie", "monde_hors_us", "malaisie"),
    ("États-Unis", "monde", "etats-unis"),
    ("Canada", "monde", "canada"),
]

_MOIS_FR = {
    "janvier": 1, "fevrier": 2, "mars": 3, "avril": 4, "mai": 5, "juin": 6,
    "juillet": 7, "aout": 8, "septembre": 9, "octobre": 10, "novembre": 11, "decembre": 12,
}


def _normalize(text: str) -> str:
    """Minuscules + sans accents, pour un matching tolérant aux fautes de frappe."""
    text = unicodedata.normalize("NFD", text or "")
    return "".join(c for c in text if unicodedata.category(c) != "Mn").lower()


def _find_pays_destination(msg_norm: str):
    """Cherche un pays connu, avec tolérance aux fautes de frappe courantes (ex: 'canda')."""
    for nom, zone, cle in _VOYAGE_PAYS:
        if re.search(rf"\b{re.escape(cle)}\b", msg_norm):
            return nom, zone
    mots = re.findall(r"[a-z\-]{4,}", msg_norm)
    cles = [cle for _, _, cle in _VOYAGE_PAYS]
    for mot in mots:
        proche = difflib.get_close_matches(mot, cles, n=1, cutoff=0.8)
        if proche:
            for nom, zone, cle in _VOYAGE_PAYS:
                if cle == proche[0]:
                    return nom, zone
    return None


def _extract_date_fr(texte: str, now: datetime) -> Optional[str]:
    """Extrait une date (voyage, effet, etc.) au format ISO depuis du texte libre normalisé."""
    m = re.search(r"\b(\d{1,2})[/\-](\d{1,2})[/\-](\d{4})\b", texte)
    if m:
        try:
            return datetime(int(m.group(3)), int(m.group(2)), int(m.group(1))).strftime("%Y-%m-%d")
        except ValueError:
            pass
    m = re.search(r"\b(\d{1,2})\s+(" + "|".join(_MOIS_FR.keys()) + r")(?:\s+(\d{4}))?\b", texte)
    if m:
        jour, mois = int(m.group(1)), _MOIS_FR[m.group(2)]
        annee = int(m.group(3)) if m.group(3) else now.year
        try:
            d = datetime(annee, mois, jour)
            if not m.group(3) and d < now:
                d = datetime(annee + 1, mois, jour)
            return d.strftime("%Y-%m-%d")
        except ValueError:
            pass
    if re.search(r"\bapres.demain\b", texte):
        return (now + timedelta(days=2)).strftime("%Y-%m-%d")
    if re.search(r"\bdemain\b", texte):
        return (now + timedelta(days=1)).strftime("%Y-%m-%d")
    m = re.search(r"\bdans\s+(\d{1,2})\s+jours?\b", texte)
    if m:
        return (now + timedelta(days=int(m.group(1)))).strftime("%Y-%m-%d")
    m = re.search(r"\bdans\s+(\d{1,2})\s+semaines?\b", texte)
    if m:
        return (now + timedelta(weeks=int(m.group(1)))).strftime("%Y-%m-%d")
    if re.search(r"\bla semaine prochaine\b", texte):
        return (now + timedelta(weeks=1)).strftime("%Y-%m-%d")
    if re.search(r"\ble mois prochain\b", texte):
        return (now + timedelta(days=30)).strftime("%Y-%m-%d")
    # Jour du mois isolé, sans mois précisé (ex: "a partir du 10", "des le 10")
    m = re.search(r"(?:partir|depart|debut|commenc\w*)\D{0,15}?\b(\d{1,2})\b", texte)
    if not m:
        m = re.search(r"\bdu\s+(\d{1,2})\b(?!\s*(?:jours?|semaines?|smaines?|mois|ans?))", texte)
    if m:
        jour = int(m.group(1))
        try:
            d = datetime(now.year, now.month, jour)
            if d < now:
                mois, annee = (now.month % 12) + 1, now.year + (1 if now.month == 12 else 0)
                d = datetime(annee, mois, jour)
            return d.strftime("%Y-%m-%d")
        except ValueError:
            pass
    return None


def _extract_voyage_from_message(message: str, now: Optional[datetime] = None) -> dict:
    """Extraction (regex + tolérance aux fautes de frappe) des champs voyage depuis un message libre."""
    now = now or datetime.utcnow()
    msg = _normalize(message)
    voyage = {}
    souscription = {}

    # Pays précis + zone dérivée (avec tolérance aux fautes de frappe)
    trouve = _find_pays_destination(msg)
    if trouve:
        voyage["pays_destination"], voyage["zone"] = trouve
    else:
        for zone, pat in _VOYAGE_ZONES_GENERIQUES:
            if re.search(pat, msg):
                voyage["zone"] = zone
                break

    # Durée (jours / semaines / mois)
    m = re.search(r'(\d{1,3})\s*jours?', msg)
    if m:
        voyage["nb_jours"] = int(m.group(1))
    else:
        m = re.search(r'(\d{1,2})\s*se?maines?', msg)
        if m:
            voyage["nb_jours"] = int(m.group(1)) * 7
        elif re.search(r'\bune semaine\b', msg):
            voyage["nb_jours"] = 7
        elif re.search(r'\bquinze jours\b', msg):
            voyage["nb_jours"] = 15
        else:
            m = re.search(r'(\d{1,2})\s*mois', msg)
            if m:
                voyage["nb_jours"] = int(m.group(1)) * 30

    # Nombre de voyageurs
    m = re.search(r'(\d{1,2})\s*(?:voyageurs?|personnes?|adultes?)', msg)
    if m:
        voyage["nb_voyageurs"] = int(m.group(1))
    elif re.search(r'\b(seul|tout seul|juste moi)\b', msg):
        voyage["nb_voyageurs"] = 1
    elif re.search(r'\b(a deux|en couple)\b', msg):
        voyage["nb_voyageurs"] = 2

    # Âge du voyageur
    m = re.search(r'\b(\d{1,2})\s*ans?\b', msg)
    if m:
        age = int(m.group(1))
        if 0 < age <= 100:
            voyage["age_voyageur_principal"] = age

    # Motif
    if re.search(r'omra|omrah|hajj|pelerinage', msg):
        voyage["motif"] = "pelerinage"
    elif re.search(r'affaires|business|travail|professionnel|mission', msg):
        voyage["motif"] = "affaires"
    elif re.search(r'etudes?|universite|erasmus|etudiant', msg):
        voyage["motif"] = "etudes"
    elif re.search(r'tourisme|vacances|touriste|visite', msg):
        voyage["motif"] = "tourisme"

    # Niveau de couverture
    if re.search(r'premium|maximale|complete', msg):
        souscription["niveau_couverture"] = "premium"
    elif re.search(r'confort|intermediaire', msg):
        souscription["niveau_couverture"] = "confort"
    elif re.search(r'essentiel|basique|minimum|schengen|visa', msg):
        souscription["niveau_couverture"] = "essentiel"

    # Dates de voyage : "du X au Y", sinon une date isolée pour le départ
    m = re.search(r'\bdu\s+(.+?)\s+au\s+(.+?)(?:[.,]|$)', msg)
    if m:
        d1 = _extract_date_fr(m.group(1), now)
        d2 = _extract_date_fr(m.group(2), now)
        if d1:
            voyage["date_depart"] = d1
        if d2:
            voyage["date_retour"] = d2
    else:
        d1 = _extract_date_fr(msg, now)
        if d1:
            voyage["date_depart"] = d1

    # Si une seule date est connue et la durée aussi, on déduit l'autre date
    if voyage.get("date_depart") and not voyage.get("date_retour") and voyage.get("nb_jours"):
        try:
            depart = datetime.strptime(voyage["date_depart"], "%Y-%m-%d")
            voyage["date_retour"] = (depart + timedelta(days=voyage["nb_jours"])).strftime("%Y-%m-%d")
        except ValueError:
            pass

    return {"voyage": voyage, "souscription": souscription}


router = APIRouter()


class MessageRequest(BaseModel):
    message: str
    conversation_id: Optional[str] = None
    contexte_devis: Optional[dict] = None  # DemandeDevis partiel depuis le formulaire frontend


# ─── Détection et exécution de souscription ──────────────────────────────────

SUBSCRIPTION_PATTERNS = re.compile(
    r"je\s+prends|je\s+choisis|je\s+veux\s+(le|la|l'|souscrire)|"
    r"je\s+confirme|je\s+valide|souscrire|j'accepte|je\s+souscris|"
    r"allons[\s-]y|c'est\s+bon|ok\s+pour|d'accord\s+pour|"
    r"prenons\s+le|on\s+prend\s+le",
    re.IGNORECASE,
)


def _extract_offer_name_from_text(text: str) -> Optional[str]:
    """Extrait le nom de l'offre mentionnée dans un texte (standard / premium / confort / etc.)."""
    known = [
        "premium", "standard", "tiers", "tous risques", "tout risque",
        "confort", "essentiel", "voyage",
    ]
    lower = text.lower()
    for name in known:
        if name in lower:
            return name
    return None


def _find_offer_in_history(messages: list) -> Optional[str]:
    """Remonte l'historique pour trouver la dernière offre présentée."""
    for msg in reversed(messages):
        if msg.get("role") == "assistant":
            name = _extract_offer_name_from_text(msg.get("content", ""))
            if name:
                return name
    return None


def _parse_date(value) -> Optional[datetime]:
    if not value:
        return None
    try:
        return datetime.strptime(str(value)[:10], "%Y-%m-%d")
    except (ValueError, TypeError):
        return None


async def _handle_subscription(
    user: User,
    message: str,
    history: list,
    contexte: Optional[dict] = None,
) -> Optional[dict]:
    """Si le message est une confirmation de souscription, crée le devis et renvoie les infos."""
    if not SUBSCRIPTION_PATTERNS.search(message):
        return None

    contexte = contexte or {}
    produit = contexte.get("type_produit", "auto")

    # Offre choisie : d'abord dans le message, sinon dans l'historique
    offer_hint = _extract_offer_name_from_text(message) or _find_offer_in_history(history)

    # Charger le catalogue actif
    offres = await Offre.find(Offre.is_active == True).to_list()
    if not offres:
        return None

    # Restreindre les candidates au produit détecté (auto vs voyage)
    candidates = [o for o in offres if o.type_assurance == produit] or offres

    offre = None
    if offer_hint:
        for o in candidates:
            if offer_hint.lower() in o.nom.lower():
                offre = o
                break
    if not offre:
        offre = candidates[0]

    # KYC obligatoire
    if user.kyc_status != "verified":
        return {
            "action": "kyc_required",
            "message": (
                "Votre identité n'est pas encore vérifiée. "
                "Veuillez uploader votre CIN dans la section Documents pour pouvoir souscrire."
            ),
        }

    # Vérifier qu'un devis identique n'existe pas déjà
    existing = await Contrat.find_one(
        Contrat.client_id == user.id,
        Contrat.offre_id == offre.id,
        {"statut": {"$in": ["devis", "en_attente_signature"]}},
    )
    if existing:
        return {
            "action": "devis_existant",
            "contrat_id": str(existing.id),
            "numero_contrat": existing.numero_contrat,
            "message": (
                f"Vous avez déjà un devis en cours pour cette offre : {existing.numero_contrat}. "
                "Rendez-vous dans Mes Contrats pour le signer."
            ),
        }

    # Déterminer le conseiller
    conseiller_id = user.conseiller_id
    if not conseiller_id:
        fallback = await User.find_one(User.role == "conseiller", User.is_active == True)
        conseiller_id = fallback.id if fallback else user.id

    # Créer le devis — numéro unique : timestamp ms + suffixe aléatoire
    import secrets
    from datetime import timezone
    year = datetime.utcnow().year
    ts = int(datetime.now(timezone.utc).timestamp() * 1000) % 100000
    rand = secrets.token_hex(2).upper()
    numero = f"BRK-{year}-{ts:05d}{rand}"
    now = datetime.utcnow()

    # ── Produit VOYAGE ───────────────────────────────────────────────────────
    if produit == "voyage":
        voyage_ctx = contexte.get("voyage", {}) or {}
        sous_ctx = contexte.get("souscription", {}) or {}
        niveau = niveau_from_offre(offre)
        nb_jours = resolve_nb_jours(voyage_ctx)
        prime = compute_voyage_prime(
            niveau=niveau,
            zone=voyage_ctx.get("zone") or "europe",
            nb_jours=nb_jours,
            nb_voyageurs=voyage_ctx.get("nb_voyageurs") or 1,
            age_max=voyage_ctx.get("age_voyageur_principal"),
            options=sous_ctx.get("options") or [],
            tarif_jour=offre.tarif_jour,
        )
        date_debut = _parse_date(voyage_ctx.get("date_depart")) or now
        date_fin = _parse_date(voyage_ctx.get("date_retour")) or (date_debut + timedelta(days=nb_jours))

        contrat = Contrat(
            client_id=user.id,
            conseiller_id=conseiller_id,
            offre_id=offre.id,
            compagnie_id=offre.compagnie_id,
            numero_contrat=numero,
            type_assurance="voyage",
            statut="devis",
            date_debut=date_debut,
            date_fin=date_fin,
            prime_annuelle=prime,
            franchise=offre.franchise,
            garanties_souscrites=offre.garanties,
            destination=voyage_ctx.get("pays_destination") or voyage_ctx.get("zone"),
            zone_voyage=voyage_ctx.get("zone"),
            date_depart=date_debut,
            date_retour=date_fin,
            nb_voyageurs=voyage_ctx.get("nb_voyageurs") or 1,
        )
        await contrat.insert()
        if user.workflow_step < 5:
            await user.set({"workflow_step": 5, "updated_at": now})

        fiche = build_fiche_conseil(produit="voyage", contexte_collecte=contexte, offre=offre, candidates=candidates)
        await FicheConseil(
            client_id=user.id, contrat_id=contrat.id, conseiller_id=conseiller_id,
            type_produit="voyage", canal="agent_ia", **fiche,
        ).insert()

        return {
            "action": "devis_cree",
            "contrat_id": str(contrat.id),
            "numero_contrat": numero,
            "offre_nom": offre.nom,
            "prime_annuelle": prime,
            "franchise": offre.franchise,
            "message": (
                f"Votre devis assurance voyage a été créé avec succès !\n"
                f"Numéro : {numero}\n"
                f"Offre : {offre.nom}\n"
                f"Prime : {prime} DT pour le séjour ({nb_jours} jours) | Franchise : {offre.franchise} DT\n\n"
                f"Rendez-vous dans Mes Contrats pour le signer."
            ),
        }

    # ── Produit AUTO (comportement historique) ───────────────────────────────
    contrat = Contrat(
        client_id=user.id,
        conseiller_id=conseiller_id,
        offre_id=offre.id,
        compagnie_id=offre.compagnie_id,
        numero_contrat=numero,
        type_assurance=offre.type_assurance,
        statut="devis",
        date_debut=now,
        date_fin=now + timedelta(days=365),
        prime_annuelle=offre.prime_annuelle_min,
        franchise=offre.franchise,
        garanties_souscrites=offre.garanties,
    )
    await contrat.insert()

    # Avancer workflow
    if user.workflow_step < 5:
        await user.set({"workflow_step": 5, "updated_at": now})

    fiche = build_fiche_conseil(produit="auto", contexte_collecte=contexte, offre=offre, candidates=candidates)
    await FicheConseil(
        client_id=user.id, contrat_id=contrat.id, conseiller_id=conseiller_id,
        type_produit=offre.type_assurance, canal="agent_ia", **fiche,
    ).insert()

    return {
        "action": "devis_cree",
        "contrat_id": str(contrat.id),
        "numero_contrat": numero,
        "offre_nom": offre.nom,
        "prime_annuelle": offre.prime_annuelle_min,
        "franchise": offre.franchise,
        "message": (
            f"Votre devis a été créé avec succès !\n"
            f"Numéro : {numero}\n"
            f"Offre : {offre.nom}\n"
            f"Prime : {offre.prime_annuelle_min} DT/an | Franchise : {offre.franchise} DT\n\n"
            f"Rendez-vous dans Mes Contrats pour le signer."
        ),
    }


async def _build_context(user: User, contrat_id: Optional[str] = None, produit: Optional[str] = None) -> dict:
    # Confidentialité : seuls prénom + statuts métier sont transmis au LLM (tiers OpenRouter).
    # Le téléphone et le numéro de CIN restent en base et ne quittent jamais ce contexte.
    ctx = {
        "prenom": user.prenom,
        "kyc_status": user.kyc_status,
        "workflow_step": user.workflow_step,
        "role_utilisateur": user.role,
    }

    # Catalogue d'offres — filtré sur le produit détecté pour éviter la troncature
    offres = await Offre.find(Offre.is_active == True).to_list()
    if produit:
        filtres = [o for o in offres if o.type_assurance == produit]
        offres = filtres or offres
    offres = offres[:20]
    offres_lines = []
    for o in offres:
        compagnie = await Compagnie.get(o.compagnie_id)
        c_nom = compagnie.nom if compagnie else "?"
        if o.type_assurance == "voyage":
            offres_lines.append(
                f"- [{c_nom}] {o.nom} (voyage, niveau {o.niveau or '?'}) : à partir de {o.tarif_jour or '?'} DT/jour/personne | Garanties : {', '.join(o.garanties[:3])}"
            )
        else:
            offres_lines.append(
                f"- [{c_nom}] {o.nom} ({o.type_assurance}) : {o.prime_annuelle_min}–{o.prime_annuelle_max} DT/an | Franchise : {o.franchise} DT | Garanties : {', '.join(o.garanties[:3])}"
            )
    ctx["offres_catalogue"] = "\n".join(offres_lines) or "Aucune offre disponible"

    # Contrats actifs du client
    contrats = await Contrat.find(Contrat.client_id == user.id).to_list()
    if contrats:
        ctx["contrats_client"] = "\n".join(
            [f"- {c.numero_contrat} | {c.type_assurance} | {c.statut} | {c.prime_annuelle} DT | expire {c.date_fin.strftime('%d/%m/%Y')}"
             for c in contrats]
        )
        # Échéances dans 30 jours
        from datetime import timezone, timedelta
        now = datetime.utcnow()
        prochaines = [c for c in contrats if 0 < (c.date_fin - now).days <= 30]
        ctx["echeances"] = "\n".join(
            [f"- {c.numero_contrat} expire le {c.date_fin.strftime('%d/%m/%Y')}" for c in prochaines]
        ) or "Aucune échéance dans les 30 prochains jours"

    # Contrat spécifique
    if contrat_id:
        contrat = await Contrat.get(PydanticObjectId(contrat_id))
        if contrat:
            ctx["contrat_data"] = (
                f"Numéro : {contrat.numero_contrat}\n"
                f"Type : {contrat.type_assurance}\n"
                f"Prime : {contrat.prime_annuelle} DT\n"
                f"Franchise : {contrat.franchise} DT\n"
                f"Statut : {contrat.statut}\n"
                f"Signé client : {contrat.signe_client} | Signé conseiller : {contrat.signe_conseiller}"
            )

    return ctx


@router.post("/message")
async def send_message(
    body: MessageRequest,
    current_user: User = Depends(get_current_user),
):
    # Récupérer ou créer la conversation
    if body.conversation_id:
        conversation = await Conversation.get(PydanticObjectId(body.conversation_id))
        if not conversation or str(conversation.client_id) != str(current_user.id):
            raise HTTPException(status_code=404, detail="Conversation introuvable")
    else:
        conversation = Conversation(client_id=current_user.id)
        await conversation.insert()

    history = conversation.messages[-10:] if conversation.messages else []

    now = datetime.utcnow()

    # Mise à jour du contexte devis si fourni depuis le formulaire frontend
    if body.contexte_devis:
        merged = dict(conversation.contexte_collecte)
        merged.update(body.contexte_devis)
        conversation.contexte_collecte = merged

    # Détection du produit d'assurance (auto vs voyage)
    produit = detect_produit(body.message, conversation.contexte_collecte)

    # Extraction automatique depuis le texte du message (regex), selon le produit
    if produit == "voyage":
        vy = _extract_voyage_from_message(body.message)
        if vy["voyage"] or vy["souscription"]:
            new_collecte = dict(conversation.contexte_collecte)
            if vy["voyage"]:
                voyage = dict(new_collecte.get("voyage", {}))
                for k, val in vy["voyage"].items():
                    if val is not None and not voyage.get(k):
                        voyage[k] = val
                new_collecte["voyage"] = voyage
            if vy["souscription"]:
                sous = dict(new_collecte.get("souscription", {}))
                for k, val in vy["souscription"].items():
                    if val is not None and not sous.get(k):
                        sous[k] = val
                new_collecte["souscription"] = sous
            conversation.contexte_collecte = new_collecte
    else:
        v_ext = _extract_vehicule_from_message(body.message)
        c_ext = _extract_conducteur_from_message(body.message)
        s_ext = _extract_souscription_auto_from_message(body.message, now)
        if v_ext or c_ext or s_ext:
            new_collecte = dict(conversation.contexte_collecte)
            if v_ext:
                vehicule = dict(new_collecte.get("vehicule", {}))
                for k, v in v_ext.items():
                    if v is not None and not vehicule.get(k):
                        vehicule[k] = v
                new_collecte["vehicule"] = vehicule
            if c_ext:
                conducteur = dict(new_collecte.get("conducteur_principal", {}))
                for k, v in c_ext.items():
                    if v is not None and conducteur.get(k) in (None, 0, 1.0, "aucun", "B"):
                        conducteur[k] = v
                new_collecte["conducteur_principal"] = conducteur
            if s_ext:
                sous = dict(new_collecte.get("souscription", {}))
                for k, v in s_ext.items():
                    if v is not None and not sous.get(k):
                        sous[k] = v
                new_collecte["souscription"] = sous
            conversation.contexte_collecte = new_collecte

    # Mémoriser le produit détecté dans le contexte
    stored = dict(conversation.contexte_collecte)
    stored["type_produit"] = produit
    conversation.contexte_collecte = stored

    # ── Vérifier si c'est une intention de souscription ──────────────────────
    action_result = await _handle_subscription(
        current_user, body.message, history, conversation.contexte_collecte,
    )

    if action_result:
        agent = "agent_4"
        response_text = action_result["message"]

        if action_result.get("action") == "devis_cree" and action_result.get("contrat_id"):
            try:
                conversation.contrat_en_cours_id = PydanticObjectId(action_result["contrat_id"])
            except Exception:
                pass
    elif (entree := filtre_entree(body.message)) is not None:
        # Hors périmètre, ou question sur la rémunération : réponse fixe, sans appel LLM
        agent, response_text = entree
        action_result = None
    else:
        # Détection d'intention et routing normal (thread : le repli LLM est un appel HTTP synchrone)
        agent = await asyncio.to_thread(detect_intent, body.message)

        # Construction du contexte (inclut contexte_collecte + produit pour agent_3)
        contrat_id = str(conversation.contrat_en_cours_id) if conversation.contrat_en_cours_id else None
        context = await _build_context(current_user, contrat_id, produit)
        context["workflow_step"] = current_user.workflow_step
        context["contexte_collecte"] = conversation.contexte_collecte
        context["type_produit"] = produit

        # Appel LLM
        system_prompt = get_system_prompt(agent, context)
        try:
            brute = await call_llm(system_prompt, history, body.message)
            # Filtres de sortie : fuite du prompt -> refus ; montant hors catalogue ->
            # une régénération, puis réponse du moteur de tarification (sans LLM).
            response_text, _trace = await filtres_sortie(
                brute, system_prompt=system_prompt, context=context, message=body.message,
                history=history,
                regenerer=lambda: call_llm(system_prompt, history, body.message),
            )
        except Exception:
            response_text = "Je suis momentanément indisponible. Veuillez réessayer dans quelques instants."
        action_result = None

    # Sauvegarde des messages
    conversation.messages.append({"role": "user", "content": body.message, "timestamp": now.isoformat(), "agent": agent})
    conversation.messages.append({"role": "assistant", "content": response_text, "timestamp": now.isoformat(), "agent": agent})
    conversation.updated_at = now
    await conversation.save()

    result = {
        "conversation_id": str(conversation.id),
        "agent": agent,
        "model": settings.OPENROUTER_MODEL,
        "response": response_text,
        "timestamp": now.isoformat(),
        "contexte_collecte": conversation.contexte_collecte,
    }
    if action_result:
        result["action_result"] = action_result

    return result


@router.get("/history/{conversation_id}")
async def get_history(
    conversation_id: str,
    current_user: User = Depends(get_current_user),
):
    conversation = await Conversation.get(PydanticObjectId(conversation_id))
    if not conversation:
        raise HTTPException(status_code=404, detail="Conversation introuvable")
    if str(conversation.client_id) != str(current_user.id) and current_user.role not in ("admin", "conseiller"):
        raise HTTPException(status_code=403, detail="Accès refusé")
    return {
        "conversation_id": str(conversation.id),
        "messages": conversation.messages,
        "created_at": conversation.created_at.isoformat(),
    }


@router.get("/conversations")
async def list_conversations(current_user: User = Depends(get_current_user)):
    convs = await Conversation.find(Conversation.client_id == current_user.id).to_list()
    return [
        {
            "id": str(c.id),
            "nb_messages": len(c.messages),
            "created_at": c.created_at.isoformat(),
            "updated_at": c.updated_at.isoformat(),
        }
        for c in convs
    ]


@router.get("/stream/{conversation_id}")
async def stream_last_response(
    conversation_id: str,
    current_user: User = Depends(get_current_user),
):
    """SSE — diffuse le dernier message assistant caractère par caractère."""
    conversation = await Conversation.get(PydanticObjectId(conversation_id))
    if not conversation:
        raise HTTPException(status_code=404, detail="Conversation introuvable")

    last_assistant = next(
        (m for m in reversed(conversation.messages) if m["role"] == "assistant"),
        None,
    )
    if not last_assistant:
        raise HTTPException(status_code=404, detail="Aucun message assistant")

    async def event_generator():
        text = last_assistant["content"]
        for char in text:
            yield f"data: {json.dumps({'char': char})}\n\n"
            await asyncio.sleep(0.01)
        yield "data: [DONE]\n\n"

    return StreamingResponse(event_generator(), media_type="text/event-stream")
