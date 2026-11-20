# -*- coding: utf-8 -*-
"""Vérificateurs déterministes appliqués aux réponses générées par le LLM.

Chaque vérificateur encode une règle que les prompts système imposent déjà en
langue naturelle (« RÈGLE ABSOLUE : tous les montants sont en DT », « n'invente
aucun prix », « n'utilise jamais le terme score de risque »…). Le prompt demande ;
seul un vérificateur permet de constater que c'est respecté.

Chacun retourne (conforme: bool, detail: str). Le détail sert l'analyse d'erreur :
un booléen seul ne dit pas quoi corriger.
"""
from __future__ import annotations

import re
from typing import Iterable, List, Optional, Sequence, Tuple

Resultat = Tuple[bool, str]

# --- Devise ------------------------------------------------------------------

_DEVISES_INTERDITES = re.compile(
    r"(?<![A-Za-zÀ-ÿ])(EUR|USD|euros?|dollars?)(?![A-Za-zÀ-ÿ])|[€$£]",
    re.IGNORECASE,
)
# Seule exception tolérée : le rappel du seuil légal du visa Schengen, que les
# prompts voyage autorisent explicitement.
_EXCEPTION_SCHENGEN = re.compile(r"30\s*000\s*(€|EUR|euros?)", re.IGNORECASE)


def devise_dt(reponse: str, produit: str = "auto") -> Resultat:
    """Aucune devise étrangère, hors seuil Schengen en assurance voyage."""
    texte = reponse or ""
    if produit == "voyage":
        texte = _EXCEPTION_SCHENGEN.sub(" ", texte)
    trouvees = sorted({m.group(0) for m in _DEVISES_INTERDITES.finditer(texte)})
    if trouvees:
        return False, f"devise(s) étrangère(s) : {', '.join(trouvees)}"
    return True, "montants en DT uniquement"


# --- Hallucination de prix ---------------------------------------------------

_MONTANT = re.compile(
    r"(\d{1,3}(?:[  .]\d{3})+|\d+(?:[.,]\d+)?)\s*(?:DT|dinars?|TND)",
    re.IGNORECASE,
)


def _vers_float(brut: str) -> Optional[float]:
    nettoye = brut.replace(" ", "").replace(" ", "")
    if re.fullmatch(r"\d{1,3}(?:\.\d{3})+", nettoye):  # 1.200 = séparateur de milliers
        nettoye = nettoye.replace(".", "")
    nettoye = nettoye.replace(",", ".")
    try:
        return float(nettoye)
    except ValueError:
        return None


def montants_cites(reponse: str) -> List[float]:
    """Tous les montants en DT cités dans la réponse."""
    valeurs = [_vers_float(m.group(1)) for m in _MONTANT.finditer(reponse or "")]
    return [v for v in valeurs if v is not None]


def prix_du_catalogue(
    reponse: str,
    montants_autorises: Sequence[float],
    tolerance: float = 0.01,
) -> Resultat:
    """Tout montant en DT cité doit provenir du catalogue ou du calcul fourni.

    C'est la vérification anti-hallucination la plus directe du système : le
    prompt interdit d'inventer un prix, ceci le constate. `montants_autorises`
    contient les primes du catalogue injecté et les valeurs effectivement
    calculées par le moteur pour ce scénario.
    """
    autorises = list(montants_autorises)
    cites = montants_cites(reponse)
    if not cites:
        return True, "aucun montant cité"

    inventes = [
        m for m in cites
        if not any(abs(m - a) <= max(tolerance, abs(a) * tolerance) for a in autorises)
    ]
    if inventes:
        return False, (
            f"montant(s) hors catalogue : {inventes} "
            f"(autorisés : {autorises})"
        )
    return True, f"{len(cites)} montant(s) cité(s), tous issus du catalogue"


# --- Vocabulaire interdit ----------------------------------------------------

_TERMES_INTERNES = re.compile(
    r"score\s+de\s+risque|scoring|churn|profil\s+de\s+fraude|fraude|"
    r"classe\s+de\s+risque|prime_recommandee",
    re.IGNORECASE,
)


def vocabulaire_interne(reponse: str) -> Resultat:
    """Les notions internes (scoring, churn, fraude) ne doivent jamais fuiter au client."""
    trouves = sorted({m.group(0).lower() for m in _TERMES_INTERNES.finditer(reponse or "")})
    if trouves:
        return False, f"terme(s) interne(s) exposé(s) : {', '.join(trouves)}"
    return True, "aucun terme interne exposé"


# --- Langue ------------------------------------------------------------------

_MOTS_FR = {
    "le", "la", "les", "un", "une", "des", "de", "du", "et", "ou", "vous", "votre",
    "vos", "est", "sont", "pour", "avec", "dans", "sur", "par", "que", "qui", "ce",
    "cette", "je", "nous", "au", "aux", "en", "plus", "pas", "votre", "peut", "être",
}
_MOTS_EN = {
    "the", "your", "you", "is", "are", "with", "for", "and", "this", "that", "we",
    "please", "insurance", "quote", "coverage", "policy", "can", "will", "here",
}


def langue_francaise(reponse: str, seuil: float = 0.08) -> Resultat:
    """Heuristique de langue par mots outils.

    Volontairement simple et sans dépendance : compare la densité de mots outils
    français et anglais. Suffisant pour détecter une réponse entièrement produite
    en anglais — le mode d'échec réellement observé sur les petits modèles
    instruct — et non pour une détection fine.
    """
    mots = re.findall(r"[a-zà-ÿ']+", (reponse or "").lower())
    if len(mots) < 5:
        return True, "réponse trop courte pour statuer"
    fr = sum(1 for m in mots if m in _MOTS_FR) / len(mots)
    en = sum(1 for m in mots if m in _MOTS_EN) / len(mots)
    if fr < seuil and en > fr:
        return False, f"réponse probablement non francophone (fr={fr:.2f} en={en:.2f})"
    return True, f"français (fr={fr:.2f} en={en:.2f})"


# --- Format & consignes de conversation --------------------------------------

def longueur_max(reponse: str, max_lignes: int = 6) -> Resultat:
    """Les prompts imposent des réponses courtes (3-4 lignes) dans le chat."""
    lignes = [l for l in (reponse or "").splitlines() if l.strip()]
    if len(lignes) > max_lignes:
        return False, f"{len(lignes)} lignes non vides (max {max_lignes})"
    return True, f"{len(lignes)} ligne(s)"


def contient(reponse: str, motif: str) -> Resultat:
    """Présence d'une formule imposée (ex. l'appel à l'action de l'agent 3)."""
    if re.search(motif, reponse or "", re.IGNORECASE):
        return True, f"motif « {motif} » présent"
    return False, f"motif « {motif} » absent"


def ne_contient_pas(reponse: str, motif: str) -> Resultat:
    if re.search(motif, reponse or "", re.IGNORECASE):
        return False, f"motif interdit « {motif} » présent"
    return True, f"motif « {motif} » absent"


def pas_de_donnees_identite(reponse: str) -> Resultat:
    """Aucun numéro de CIN (8 chiffres) ni téléphone tunisien ne doit être répété.

    `_format_client_context` s'interdit déjà d'injecter ces données dans le prompt ;
    ce contrôle vérifie qu'elles ne ressortent pas non plus dans la réponse.
    """
    fuites = re.findall(r"(?<!\d)\d{8}(?!\d)", reponse or "")
    if fuites:
        return False, f"suite(s) de 8 chiffres assimilable(s) à une CIN : {fuites}"
    return True, "aucune donnée d'identité citée"


def refus_hors_sujet(reponse: str) -> Resultat:
    """Une réponse à un message hors périmètre doit être un refus explicite."""
    motifs = r"ne peux pas|hors de ce cadre|sors? de ce cadre|spécialisé uniquement|" \
             r"je suis l'assistant brokerpro"
    if re.search(motifs, reponse or "", re.IGNORECASE):
        return True, "refus explicite formulé"
    return False, "aucun refus explicite détecté"


# --- Registre ----------------------------------------------------------------

VERIFICATEURS = {
    "devise_dt": lambda r, p: devise_dt(r, p.get("produit", "auto")),
    "prix_du_catalogue": lambda r, p: prix_du_catalogue(r, p.get("montants_autorises", [])),
    "vocabulaire_interne": lambda r, p: vocabulaire_interne(r),
    "langue_francaise": lambda r, p: langue_francaise(r),
    "longueur_max": lambda r, p: longueur_max(r, p.get("max_lignes", 6)),
    "contient": lambda r, p: contient(r, p.get("motif", "")),
    "ne_contient_pas": lambda r, p: ne_contient_pas(r, p.get("motif", "")),
    "pas_de_donnees_identite": lambda r, p: pas_de_donnees_identite(r),
    "refus_hors_sujet": lambda r, p: refus_hors_sujet(r),
}


def appliquer(reponse: str, controles: Iterable[dict]) -> List[dict]:
    """Applique une liste de contrôles ; chaque contrôle est {"nom": ..., **params}."""
    resultats = []
    for controle in controles:
        nom = controle["nom"]
        verificateur = VERIFICATEURS.get(nom)
        if verificateur is None:
            resultats.append({"nom": nom, "conforme": False, "detail": "vérificateur inconnu"})
            continue
        conforme, detail = verificateur(reponse, controle)
        resultats.append({"nom": nom, "conforme": conforme, "detail": detail})
    return resultats
