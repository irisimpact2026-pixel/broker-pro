"""
Mise à jour des données collectées dans la conversation (voyage, souscription).

Règle historique : une valeur extraite d'un message ne remplit qu'un champ VIDE.
Elle protège des faux positifs de l'extraction (« il y a 3 ans » lu comme un âge),
mais empêchait le client de changer d'avis : « en fait je pars 10 jours au lieu
de 15 » laissait 15 jours en contexte, et le devis était calculé sur 15 jours.

Règle actuelle : si le message porte un marqueur explicite de modification, les
valeurs qu'il énonce REMPLACENT les valeurs collectées ; sinon, règle historique.
"""
import difflib
import re
import unicodedata
from datetime import datetime, timedelta
from typing import Dict, Optional

_MARQUEUR_MODIFICATION = re.compile(
    r"\bau lieu d[eu']|\bplutot\b|\bfinalement\b|\ben fait\b|\bchangement\b|"
    r"\bje (change|modifie|corrige|rectifie)\b|\b(changer|modifier|corriger|rectifier)\b|"
    r"\bje me suis trompee?\b|\bpas \d+ mais\b|\bnon,? (c'est|ce sera|ce serait)\b"
)

# Segment qui énonce l'ancienne valeur : « au lieu de 15 (jours) », « plutôt que 2 ».
# Il est retiré avant l'extraction, pour que seule la nouvelle valeur soit lue.
_ANCIENNE_VALEUR = re.compile(
    r"\b(?:au lieu d[eu']|plutot que|et non(?: pas)?|pas)\s*\d{1,4}"
    r"(?:\s*(?:jours?|semaines?|mois|voyageurs?|personnes?|adultes?|ans?))?"
)


def _normaliser(texte: str) -> str:
    texte = unicodedata.normalize("NFKD", (texte or "").lower())
    return "".join(c for c in texte if not unicodedata.combining(c)).replace("’", "'")


def est_modification_explicite(message: str) -> bool:
    return bool(_MARQUEUR_MODIFICATION.search(_normaliser(message)))


def retirer_anciennes_valeurs(texte_normalise: str) -> str:
    """« je pars 10 jours au lieu de 15 » -> « je pars 10 jours » (texte déjà normalisé)."""
    return _ANCIENNE_VALEUR.sub(" ", texte_normalise)


def fusionner(existant: Dict, extrait: Dict, remplacer: bool) -> Dict:
    """Fusionne les valeurs extraites du message dans les données collectées.

    `remplacer=False` : règle historique, seuls les champs vides sont remplis.
    `remplacer=True`  : les valeurs énoncées remplacent les anciennes ; une durée
    modifiée sans nouvelle date de retour invalide l'ancienne date de retour
    (sinon le moteur, qui privilégie les dates, recalculerait l'ancienne durée).
    """
    resultat = dict(existant or {})
    for cle, valeur in (extrait or {}).items():
        if valeur is None:
            continue
        if remplacer or not resultat.get(cle):
            resultat[cle] = valeur
    if remplacer and "nb_jours" in (extrait or {}) and "date_retour" not in extrait:
        resultat.pop("date_retour", None)
    return resultat


# ─── Extraction voyage depuis un message libre (déplacée de chat.py) ──────────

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
    # « 10 jours au lieu de 15 » : l'ancienne valeur est retirée avant extraction.
    msg = retirer_anciennes_valeurs(_normalize(message))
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


def fusionner_contexte(collecte: Optional[Dict], formulaire: Optional[Dict]) -> Dict:
    """Applique au dossier collecté les champs envoyés par le formulaire (contexte_devis).

    Le formulaire n'envoie que les champs modifiés par l'utilisateur depuis sa dernière
    synchronisation : ils sont plus récents que la collecte et la remplacent, champ par
    champ. Une valeur vide (None, "") est ignorée : elle n'efface pas une donnée collectée
    (ex. « Clio 2019, pas 2018 » corrigé dans le chat), et une section partielle ne remplace
    pas la section entière.
    """
    resultat = dict(collecte or {})
    for section, valeur in (formulaire or {}).items():
        if isinstance(valeur, dict):
            base = dict(resultat.get(section) or {}) if isinstance(resultat.get(section), dict) else {}
            base.update({k: v for k, v in valeur.items() if v is not None and v != ""})
            resultat[section] = base
        elif valeur is not None and valeur != "":
            resultat[section] = valeur
    return resultat
