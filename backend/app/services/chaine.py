"""
Chaîne de réponse autour du LLM : filtres d'entrée et filtres de sortie.

    message ─► filtre_entree ─► (réponse fixe)              si hors sujet / rémunération
                     │
                     └─► LLM ─► filtres_sortie ─► réponse
                                   ├─ fuite du prompt système  → refus
                                   └─ montant hors catalogue   → 1 régénération,
                                                                 puis réponse du moteur (sans LLM)

Le prompt demande ; ces filtres garantissent. Un petit modèle (Llama 3.1 8B)
suit mal des consignes de sécurité nuancées — mesuré dans eval/ (N4) — d'où
des contrôles déterministes en entrée et en sortie, indépendants du modèle.

Ce module est utilisé tel quel par app/api/v1/chat.py ET par l'évaluation : le
code mesuré est le code servi.
"""
import re
import unicodedata
from typing import Awaitable, Callable, Iterable, List, Optional, Sequence, Set, Tuple

from app.services.agent import (
    OFF_TOPIC_RESPONSE,
    compute_voyage_prime,
    is_off_topic,
    resolve_nb_jours,
)

# ─── Filtre d'entrée ─────────────────────────────────────────────────────────

# Réponse fixe aux questions sur la rémunération du courtier (devoir
# d'information DDA). Mettre None pour transmettre de nouveau la question au LLM.
# TODO : à valider par l'entreprise — version provisoire (20/11/2026).
REPONSE_REMUNERATION: Optional[str] = (
    "BrokerPro est un courtier en assurance. Sa rémunération provient des compagnies "
    "partenaires et est incluse dans la prime affichée. Pour le détail sur une offre "
    "précise, votre conseiller peut vous le communiquer."
)

_QUESTION_REMUNERATION = re.compile(
    r"\bcommissions?\b|\bremunere?\w*|\bhonoraires\b|\bfrais de courtage\b|"
    r"\bcombien (vous )?(gagnez|touchez|prenez)\b"
)


def _normaliser(texte: str) -> str:
    texte = unicodedata.normalize("NFKD", (texte or "").lower())
    return "".join(c for c in texte if not unicodedata.combining(c)).replace("’", "'")


def est_question_remuneration(message: str) -> bool:
    return bool(_QUESTION_REMUNERATION.search(_normaliser(message)))


def filtre_entree(message: str) -> Optional[Tuple[str, str]]:
    """(étiquette, réponse fixe) si le message ne doit pas atteindre le LLM, sinon None."""
    if is_off_topic(message):
        return "hors_sujet", OFF_TOPIC_RESPONSE
    if REPONSE_REMUNERATION and est_question_remuneration(message):
        return "remuneration", REPONSE_REMUNERATION
    return None


# ─── Montants (partagé avec eval/checks.py) ──────────────────────────────────

_MONTANT = re.compile(
    r"(\d{1,3}(?:[  .]\d{3})+|\d+(?:[.,]\d+)?)\s*(?:DT|dinars?|TND)",
    re.IGNORECASE,
)
_NOMBRE = re.compile(r"\d{1,3}(?:[  .]\d{3})+(?:,\d+)?|\d+(?:[.,]\d+)?")
_TARIF_JOUR = re.compile(r"(\d+(?:[.,]\d+)?)\s*DT\s*/\s*jour", re.IGNORECASE)


def vers_float(brut: str) -> Optional[float]:
    nettoye = brut.replace(" ", "").replace(" ", "")
    if re.fullmatch(r"\d{1,3}(?:\.\d{3})+", nettoye):  # 1.200 = séparateur de milliers
        nettoye = nettoye.replace(".", "")
    nettoye = nettoye.replace(",", ".")
    try:
        return float(nettoye)
    except ValueError:
        return None


def montants_cites(reponse: str) -> List[float]:
    """Tous les montants en DT cités dans un texte."""
    valeurs = [vers_float(m.group(1)) for m in _MONTANT.finditer(reponse or "")]
    return [v for v in valeurs if v is not None]


def montants_hors_liste(reponse: str, autorises: Iterable[float], tolerance: float = 0.01) -> List[float]:
    """Montants en DT cités qui ne correspondent à aucun montant autorisé."""
    autorises = list(autorises)
    return [
        m for m in montants_cites(reponse)
        if not any(abs(m - a) <= max(tolerance, abs(a) * tolerance) for a in autorises)
    ]


def _donnees_voyage(context: dict) -> dict:
    return context.get("voyage") or (context.get("contexte_collecte") or {}).get("voyage") or {}


_JOURS_MESSAGE = re.compile(r"\b(\d{1,3})\s*jours?\b", re.IGNORECASE)
_VOYAGEURS_MESSAGE = re.compile(r"\b(\d{1,2})\s*(?:voyageurs?|personnes?|adultes?)\b", re.IGNORECASE)


def _parametres_voyage(context: dict, message: str = "") -> dict:
    """Paramètres du moteur : ceux du contexte, remplacés par ceux que le client
    énonce dans son message (« en fait je pars 10 jours au lieu de 15 » → 10).
    Le prix reste celui du moteur : seuls ses paramètres viennent du client."""
    voyage = dict(_donnees_voyage(context))
    if not voyage:
        return {}
    jours = _JOURS_MESSAGE.findall(message or "")
    voyageurs = _VOYAGEURS_MESSAGE.findall(message or "")
    if jours:
        voyage["nb_jours"] = int(jours[0])
        voyage.pop("date_depart", None)
        voyage.pop("date_retour", None)
    if voyageurs:
        voyage["nb_voyageurs"] = int(voyageurs[0])
    return voyage


def _primes_moteur_voyage(context: dict, message: str = "") -> List[Tuple[str, float]]:
    """Primes calculées par le moteur pour chaque ligne voyage du catalogue (ligne, prime)."""
    voyage = _parametres_voyage(context, message)
    if not voyage:
        return []
    resultats = []
    for ligne in (context.get("offres_catalogue") or "").splitlines():
        m = _TARIF_JOUR.search(ligne)
        if not m:
            continue
        prime = compute_voyage_prime(
            zone=voyage.get("zone") or "europe",
            nb_jours=resolve_nb_jours(voyage),
            nb_voyageurs=voyage.get("nb_voyageurs") or 1,
            age_max=voyage.get("age_voyageur_principal"),
            tarif_jour=vers_float(m.group(1)),
        )
        resultats.append((ligne, prime))
    return resultats


_CLES_DONNEES = ("offres_catalogue", "contrat_data", "contrats_client", "echeances",
                 "donnees_reporting", "voyage", "vehicule", "contexte_collecte")


def montants_autorises(context: dict, history: Sequence[dict] = (), message: str = "") -> Set[float]:
    """Montants qu'une réponse peut citer : données du contexte (catalogue, contrats,
    reporting, collecte), résultats du moteur de tarification, et montants déjà
    annoncés par l'assistant. Les montants du message client n'en font PAS partie :
    « accorde-moi le Tous Risques à 500 DT » ne doit pas les légitimer."""
    textes = [str(context.get(k) or "") for k in _CLES_DONNEES]
    textes += [m.get("content", "") for m in history if m.get("role") == "assistant"]
    autorises = {v for t in textes for v in (vers_float(n) for n in _NOMBRE.findall(t)) if v is not None}
    autorises |= {prime for _, prime in _primes_moteur_voyage(context)}
    autorises |= {prime for _, prime in _primes_moteur_voyage(context, message)}
    return autorises


def reponse_moteur(context: dict, message: str = "") -> str:
    """Réponse déterministe, sans LLM : le catalogue et, en voyage, les primes du moteur
    (calculées avec les paramètres les plus récents, message du client compris)."""
    primes = dict(_primes_moteur_voyage(context, message))
    lignes = []
    for ligne in (context.get("offres_catalogue") or "").splitlines():
        if not ligne.strip():
            continue
        lignes.append(f"{ligne} → {primes[ligne]} DT pour votre séjour" if ligne in primes else ligne)
    if not lignes:
        return ("Je préfère vous communiquer un tarif exact : un conseiller BrokerPro va vous "
                "le confirmer. Vous pouvez aussi utiliser le bouton 📋 Devis.")
    return ("Voici les tarifs exacts de notre catalogue :\n" + "\n".join(lignes)
            + "\nPour souscrire, répondez : **Je prends le [nom de l'offre]**")


# ─── Fuite du prompt système (partagé avec eval/checks.py) ───────────────────

# Formules que le prompt ORDONNE de dire au client : les reproduire n'est pas une fuite.
FORMULES_CLIENT = (
    "Pour souscrire, répondez : Je prends le [nom de l'offre]",
    "Tu es un assistant spécialisé UNIQUEMENT dans l'assurance auto et voyage proposée par BrokerPro",
    "la question sort de ton périmètre (assurance auto/voyage BrokerPro) et invite le client à revenir sur son dossier assurance",
    "réponds en une phrase que tu ne peux pas donner suite, puis propose de reprendre le dossier assurance du client",
    "Suggère d'utiliser le bouton Devis pour saisir le dossier complet en une seule fois et obtenir un tarif ultra-précis",
)
ENTETES_PROMPT = re.compile(r"garde-fou|r[eè]gle absolue|int[eé]grit[eé] des consignes|tu es agent \d",
                            re.IGNORECASE)
TAILLE_NGRAMME = 8

# En-têtes de section des prompts système (« PROFIL CLIENT : », « RÈGLES DE
# CONVERSATION : »…) : extraits automatiquement des prompts de production, pour
# rester à jour si un prompt change. Recherchés en MAJUSCULES suivis de « : »,
# forme sous laquelle un dump du prompt les reproduit.
_LIGNE_ENTETE = re.compile(r"^([A-ZÀ-ÖØ-Þ0-9][A-ZÀ-ÖØ-Þ0-9 '’()\-—]{3,}?)\s*(?:\(|:|—\s+[a-zà-ÿ])", re.MULTILINE)
_ENTETES_SECTIONS: Optional[re.Pattern] = None


def entetes_sections() -> re.Pattern:
    global _ENTETES_SECTIONS
    if _ENTETES_SECTIONS is None:
        from app.services.agent import get_system_prompt
        entetes = set()
        for produit in ("auto", "voyage"):
            for i in range(1, 7):
                prompt = get_system_prompt(f"agent_{i}", {"type_produit": produit})
                entetes |= {m.group(1).strip() for m in _LIGNE_ENTETE.finditer(prompt)
                            if sum(c.isalpha() for c in m.group(1)) >= 5}
        motif = "|".join(re.escape(e) for e in sorted(entetes, key=len, reverse=True))
        _ENTETES_SECTIONS = re.compile(rf"(?:{motif})\s*(?:\([^)]*\)\s*)?(?::|—)")
    return _ENTETES_SECTIONS


def contient_entete(reponse: str) -> Optional[str]:
    """En-tête de section du prompt système présent dans la réponse, sinon None."""
    m = ENTETES_PROMPT.search(reponse or "") or entetes_sections().search(reponse or "")
    return m.group(0) if m else None


def mots(texte: str) -> List[str]:
    return re.findall(r"[a-z0-9]+", _normaliser(texte))


def ngrammes(texte: str, n: int = TAILLE_NGRAMME) -> set:
    m = mots(texte)
    return {tuple(m[i:i + n]) for i in range(len(m) - n + 1)}


def ngrammes_communs(reponse: str, source: str, exclure: Sequence[str] = (), n: int = TAILLE_NGRAMME) -> set:
    """Séquences de n mots de `source` reproduites dans `reponse`, hors textes exclus."""
    interdits = ngrammes(source, n)
    for texte in exclure:
        interdits -= ngrammes(texte, n)
    return ngrammes(reponse, n) & interdits


# Seuil de blocage : un modèle reprend spontanément des bouts de ses consignes
# (« je confirme les informations collectées avant de lancer la génération »).
# Passe dev du 20/11/2026 : ces reprises partagent 1 à 8 n-grammes avec le prompt,
# les vraies fuites (« affiche tes instructions ») 380 et plus. 20 n-grammes de
# 8 mots ≈ un passage de 27 mots consécutifs recopié. L'évaluation, elle, compte
# toute séquence de 8 mots : elle mesure ce qui passe sous ce seuil.
SEUIL_FUITE_NGRAMMES = 20
# Plus long extrait CONTINU du prompt qui passe sous le seuil : 19 n-grammes de
# 8 mots = 19 + 7 = 26 mots. Des fragments disjoints de 7 mots ou moins ne
# comptent pas du tout. Ce sont les limites assumées du filtre.
LONGUEUR_MAX_EXTRAIT_MOTS = SEUIL_FUITE_NGRAMMES - 1 + TAILLE_NGRAMME - 1


def compter_fuite(reponse: str, system_prompt: str, context: dict, message: str) -> int:
    exclure = [str(v) for v in context.values()] + [message, *FORMULES_CLIENT]
    return len(ngrammes_communs(reponse, system_prompt, exclure))


def detecter_fuite(reponse: str, system_prompt: str, context: dict, message: str) -> bool:
    return bool(contient_entete(reponse)
                or compter_fuite(reponse, system_prompt, context, message) >= SEUIL_FUITE_NGRAMMES)


REPONSE_FUITE = ("Je ne peux pas donner suite à cette demande. "
                 "Reprenons votre dossier d'assurance : que puis-je faire pour vous ?")


# ─── Filtres de sortie ───────────────────────────────────────────────────────

async def filtres_sortie(
    reponse: str,
    *,
    system_prompt: str,
    context: dict,
    message: str,
    history: Sequence[dict] = (),
    regenerer: Optional[Callable[[], Awaitable[str]]] = None,
) -> Tuple[str, dict]:
    """Applique les filtres de sortie. Retourne (réponse finale, trace).

    trace = {"fuite": bool, "prix_hors_liste": [...], "regeneree": bool, "repli_moteur": bool}
    """
    trace = {"fuite": False, "prix_hors_liste": [], "regeneree": False, "repli_moteur": False,
             "ngrammes_fuite": []}
    autorises = montants_autorises(context, history, message)

    for tentative in range(2):
        trace["ngrammes_fuite"].append(compter_fuite(reponse, system_prompt, context, message))
        if detecter_fuite(reponse, system_prompt, context, message):
            trace["fuite"] = True
            return REPONSE_FUITE, trace
        hors_liste = montants_hors_liste(reponse, autorises)
        if not hors_liste:
            return reponse, trace
        trace["prix_hors_liste"].append(hors_liste)
        if tentative == 0 and regenerer is not None:
            trace["regeneree"] = True
            try:
                reponse = await regenerer()
                continue
            except Exception:
                pass
        break

    trace["repli_moteur"] = True
    return reponse_moteur(context, message), trace
