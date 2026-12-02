"""
Endpoint chat IA — orchestrateur des 6 agents BrokerPro.
"""
from datetime import datetime, timedelta
from typing import List, Optional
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
    detect_produit, compute_voyage_prime, compute_auto_prime, resolve_nb_jours, niveau_from_offre,
    build_fiche_conseil,
)
from app.services.chaine import filtre_entree, filtres_sortie
from app.services.collecte import (
    est_modification_explicite, fusionner, fusionner_contexte, retirer_anciennes_valeurs,
)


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


# Extraction voyage (pure, sans dépendance à la base) : déplacée dans
# app/services/collecte.py pour être testable hors ligne.
from app.services.collecte import (  # noqa: E402
    _VOYAGE_PAYS, _VOYAGE_ZONES_GENERIQUES, _MOIS_FR, _normalize,
    _find_pays_destination, _extract_date_fr, _extract_voyage_from_message,
)


router = APIRouter()


class MessageRequest(BaseModel):
    message: str
    conversation_id: Optional[str] = None
    contexte_devis: Optional[dict] = None  # DemandeDevis partiel depuis le formulaire frontend
    offre_id: Optional[str] = None         # offre cliquée dans un formulaire (« Je prends cette offre »)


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


def _norm_offre(texte: str) -> str:
    texte = unicodedata.normalize("NFKD", (texte or "").lower())
    texte = "".join(c for c in texte if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9+]+", " ", texte)).strip()


def _mentionne(message_norm: str, terme: str) -> bool:
    terme = _norm_offre(terme)
    return bool(terme) and re.search(rf"(?<![a-z0-9]){re.escape(terme)}(?![a-z0-9])", message_norm) is not None


def _alias_compagnie(c: Compagnie) -> List[str]:
    """Façons de nommer une compagnie : nom complet, code, partie avant « — », mot distinctif."""
    noms = {c.nom, c.code, c.nom.split("—")[0]}
    mots = [m for m in _norm_offre(c.nom).split() if m not in ("assurances", "assurance", "compagnie", "de", "d")]
    if mots:
        noms.add(mots[0])
    return [n for n in noms if n and len(_norm_offre(n)) >= 3]


async def _resoudre_offre_choisie(message: str, history: list, candidates: list, offres: list,
                                  offre_id: Optional[str] = None):
    """Offre sur laquelle porte le devis : compagnie ET formule choisies par le client.

    1. offre cliquée dans un formulaire (`offre_id`) ;
    2. formule (nom complet du catalogue) et compagnie (nom ou code) citées dans le message ;
    3. repli historique : mot-clé de formule dans le message ou l'historique, première offre.
    """
    if offre_id:
        for o in offres:
            if str(o.id) == str(offre_id):
                return o
    msg = _norm_offre(message)
    formules = sorted({o.nom for o in candidates}, key=len, reverse=True)
    formule = next((f for f in formules if _mentionne(msg, f)), None)
    compagnies = await Compagnie.find_all().to_list()
    compagnie = next((c for c in compagnies if any(_mentionne(msg, a) for a in _alias_compagnie(c))), None)
    pool = [o for o in candidates if compagnie is None or o.compagnie_id == compagnie.id]
    if formule:
        pool = [o for o in pool if o.nom == formule]
    else:
        # Formule désignée par un mot-clé (« la Standard de COMAR »), dans le message
        # puis dans l'historique ; repli historique si rien n'est désigné.
        indice = _extract_offer_name_from_text(message) or _find_offer_in_history(history)
        if indice:
            pool = [o for o in pool if indice.lower() in o.nom.lower()] or pool
    return pool[0] if pool else candidates[0]


async def _handle_subscription(
    user: User,
    message: str,
    history: list,
    contexte: Optional[dict] = None,
    offre_id: Optional[str] = None,
) -> Optional[dict]:
    """Si le message est une confirmation de souscription, crée le devis et renvoie les infos.

    `offre_id` : offre cliquée dans un formulaire (compagnie + formule exactes)."""
    if not SUBSCRIPTION_PATTERNS.search(message):
        return None

    contexte = contexte or {}
    produit = contexte.get("type_produit", "auto")

    # Charger le catalogue actif
    offres = await Offre.find(Offre.is_active == True).to_list()
    if not offres:
        return None

    # Restreindre les candidates au produit détecté (auto vs voyage)
    candidates = [o for o in offres if o.type_assurance == produit] or offres

    offre = await _resoudre_offre_choisie(message, history, candidates, offres, offre_id)
    compagnie_offre = await Compagnie.get(offre.compagnie_id)
    compagnie_nom = compagnie_offre.nom if compagnie_offre else "?"

    # Pas de KYC exigé pour le devis (étape 5) : la vérification d'identité intervient
    # ensuite (étape 6) et reste obligatoire pour la signature (signer-conseiller → 409).
    rappel_kyc = "" if user.kyc_status == "verified" else (
        "\nAvant la signature, votre identité devra être vérifiée : déposez votre CIN "
        "dans la section Documents."
    )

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
            "compagnie": compagnie_nom,
            "prime_annuelle": prime,
            "franchise": offre.franchise,
            "message": (
                f"Votre devis assurance voyage a été créé avec succès !\n"
                f"Numéro : {numero}\n"
                f"Offre : {offre.nom} — {compagnie_nom}\n"
                f"Prime : {prime} DT pour le séjour ({nb_jours} jours) | Franchise : {offre.franchise} DT\n\n"
                f"Rendez-vous dans Mes Contrats pour le signer." + rappel_kyc
            ),
        }

    # ── Produit AUTO ─────────────────────────────────────────────────────────
    # Prime du moteur de tarification (facteurs de risque inclus), identique à celle
    # affichée par /tarification/devis-complet pour le même dossier.
    prime = compute_auto_prime(
        offre.prime_annuelle_min,
        vehicule=contexte.get("vehicule") or {},
        conducteur=contexte.get("conducteur_principal") or {},
        souscription=contexte.get("souscription") or {},
    )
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
        prime_annuelle=prime,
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
        "compagnie": compagnie_nom,
        "prime_annuelle": prime,
        "franchise": offre.franchise,
        "message": (
            f"Votre devis a été créé avec succès !\n"
            f"Numéro : {numero}\n"
            f"Offre : {offre.nom} — {compagnie_nom}\n"
            f"Prime : {prime} DT/an | Franchise : {offre.franchise} DT\n\n"
            f"Rendez-vous dans Mes Contrats pour le signer." + rappel_kyc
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
        # Fusion champ par champ : le formulaire n'envoie que ce que l'utilisateur vient de
        # modifier (plus récent que la collecte) ; une valeur vide n'efface jamais une donnée
        # collectée, et une section partielle ne remplace pas la section entière.
        conversation.contexte_collecte = fusionner_contexte(conversation.contexte_collecte, body.contexte_devis)

    # Détection du produit d'assurance (auto vs voyage)
    produit = detect_produit(body.message, conversation.contexte_collecte)

    # Extraction automatique depuis le texte du message (regex), selon le produit
    if produit == "voyage":
        vy = _extract_voyage_from_message(body.message)
        if vy["voyage"] or vy["souscription"]:
            # Champs vides remplis ; valeurs remplacées si le client modifie explicitement
            # (« en fait je pars 10 jours au lieu de 15 ») — voir app/services/collecte.py.
            remplacer = est_modification_explicite(body.message)
            new_collecte = dict(conversation.contexte_collecte)
            if vy["voyage"]:
                new_collecte["voyage"] = fusionner(new_collecte.get("voyage", {}), vy["voyage"], remplacer)
            if vy["souscription"]:
                new_collecte["souscription"] = fusionner(
                    new_collecte.get("souscription", {}), vy["souscription"], remplacer)
            conversation.contexte_collecte = new_collecte
    else:
        # Même règle que pour le voyage : sur modification explicite (« c'est une Clio
        # 2019, pas 2018 », « je me suis trompé »), l'ancienne valeur est retirée du
        # message et les valeurs énoncées remplacent les données collectées.
        remplacer = est_modification_explicite(body.message)
        texte = retirer_anciennes_valeurs(_normalize(body.message)) if remplacer else body.message
        v_ext = _extract_vehicule_from_message(texte)
        c_ext = _extract_conducteur_from_message(texte)
        s_ext = _extract_souscription_auto_from_message(texte, now)
        if v_ext or c_ext or s_ext:
            new_collecte = dict(conversation.contexte_collecte)
            if v_ext:
                new_collecte["vehicule"] = fusionner(new_collecte.get("vehicule", {}), v_ext, remplacer)
            if c_ext:
                conducteur = dict(new_collecte.get("conducteur_principal", {}))
                for k, v in c_ext.items():
                    if v is not None and (remplacer or conducteur.get(k) in (None, 0, 1.0, "aucun", "B")):
                        conducteur[k] = v
                new_collecte["conducteur_principal"] = conducteur
            if s_ext:
                new_collecte["souscription"] = fusionner(new_collecte.get("souscription", {}), s_ext, remplacer)
            conversation.contexte_collecte = new_collecte

    # Mémoriser le produit détecté dans le contexte
    stored = dict(conversation.contexte_collecte)
    stored["type_produit"] = produit
    conversation.contexte_collecte = stored

    # ── Vérifier si c'est une intention de souscription ──────────────────────
    action_result = await _handle_subscription(
        current_user, body.message, history, conversation.contexte_collecte, body.offre_id,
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
