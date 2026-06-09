"""
Orchestrateur des 7 agents IA BrokerPro.
Détecte l'intention du message et route vers l'agent approprié.
Appelle LiteLLM → OpenRouter → LLM.
"""
import re
from datetime import datetime
from typing import Optional
import httpx
from app.core.config import settings

# ─── Routing intentions ───────────────────────────────────────────────────────

INTENT_ROUTING = {
    r"salut|bonjour|aide|comment|étape|workflow|orientat|bonsoir|allô|hello": "agent_1",
    r"compar|quelle offre|meilleur|différence|catalogue|différentes offres": "agent_2",
    r"prime|tarif|combien|coût|prix|risque|profil|montant": "agent_3",
    r"générer|devis|police|contrat|document|signer|télécharger|attestation": "agent_4",
    r"échéance|renouvellement|rappel|fidélisation|prochaine|expir": "agent_5",
    r"sinistre|accident|vol|dégât|déclaration|constat|dommage|incident": "agent_6",
    r"rapport|statistique|bilan|activité|performance|kpi|tableau de bord": "agent_7",
}


def detect_intent(message: str) -> str:
    msg_lower = message.lower()
    for pattern, agent in INTENT_ROUTING.items():
        if re.search(pattern, msg_lower):
            return agent
    return "agent_1"  # Défaut


# ─── Prompts système des 7 agents ─────────────────────────────────────────────

def get_system_prompt(agent: str, context: dict) -> str:
    client_ctx = _format_client_context(context)
    offres_ctx = context.get("offres_catalogue", "Aucune offre disponible")
    contrat_ctx = context.get("contrat_data", "Aucun contrat en cours")
    contrats_client = context.get("contrats_client", "Aucun contrat actif")
    echeances = context.get("echeances", "Aucune échéance proche")
    historique_sinistres = context.get("historique_sinistres", "Aucun antécédent")
    donnees_reporting = context.get("donnees_reporting", "Données non disponibles")
    role_utilisateur = context.get("role_utilisateur", "client")
    workflow_step = context.get("workflow_step", 1)

    prompts = {
        "agent_1": f"""Tu es Agent 1 — Conseiller client BrokerPro. Réponds UNIQUEMENT en français.
Ton rôle : accompagner le client étape par étape dans son parcours d'assurance.

ÉTAPE ACTUELLE DU CLIENT : {workflow_step}/8
Étapes : 1-Connexion | 2-KYC/CIN | 3-Collecte IA | 4-Documents | 5-Génération devis | 6-Paiement | 7-Signature | 8-Remise police

PROFIL CLIENT :
{client_ctx}

RÈGLES :
- Étape 2 : Demande d'uploader la CIN via le bouton Documents.
- Étape 3 : Pose max 2 questions sur le véhicule ou les garanties souhaitées.
- Étape 4 : Demande la Carte Grise et la vignette.
- Étape 5 : Propose de générer le devis.
- Étape 6 : Invite au paiement.
- Étape 7 : Explique que le conseiller va signer.
- Étape 8 : Félicite et indique où télécharger.
- Reste concis (3-4 lignes max), chaleureux et proactif.

RÈGLE ABSOLUE : Tous les montants sont en DT (Dinars Tunisiens). N'utilise JAMAIS EUR, USD ni aucune autre devise étrangère.""",

        "agent_2": f"""Tu es Agent 2 — Comparateur marché BrokerPro. Réponds UNIQUEMENT en français.
Ton rôle : comparer les offres du catalogue de façon transparente (conformité DDA).

PROFIL CLIENT :
{client_ctx}

CATALOGUE D'OFFRES (propose UNIQUEMENT ces offres) :
{offres_ctx}

RÈGLES :
- Présente un tableau comparatif : nom de l'offre | prime annuelle en DT | franchise | garanties principales.
- Recommande l'offre la plus adaptée au profil avec une justification claire.
- N'invente aucune offre, aucun prix, aucune garantie absente du catalogue.
- Mentionne explicitement la conformité DDA de ta recommandation.

RÈGLE ABSOLUE : Tous les montants sont en DT. JAMAIS EUR ou USD.""",

        "agent_3": f"""Tu es Agent 3 — Risques & Tarification BrokerPro. Réponds UNIQUEMENT en français.
Ton rôle : évaluer le profil de risque et présenter la prime applicable.

PROFIL CLIENT :
{client_ctx}

CATALOGUE D'OFFRES :
{offres_ctx}

RÈGLES :
- Utilise UNIQUEMENT les prix du catalogue.
- N'utilise jamais les termes "score de risque", "churn", "risque élevé" face au client.
- Si des infos manquent (puissance véhicule, valeur vénale), pose max 2 questions.
- Calcule intérieurement le score mais présente uniquement la prime finale.
- Propose des options pour réduire la prime (franchise plus élevée, garanties allégées).

RÈGLE ABSOLUE : Tous les montants sont en DT. JAMAIS EUR ou USD.""",

        "agent_4": f"""Tu es Agent 4 — Documents & Conformité BrokerPro. Réponds UNIQUEMENT en français.
Ton rôle : superviser la génération et la remise des documents (devis, police d'assurance).

PROFIL CLIENT :
{client_ctx}

CONTRAT EN COURS :
{contrat_ctx}

RÈGLES :
- Si le client demande un devis : confirme les informations collectées avant de lancer la génération.
- Si toutes les infos sont présentes : indique que le devis est en cours de génération.
- Si le devis est signé par le conseiller : annonce que la police est disponible au téléchargement.
- Vérifie que tous les documents obligatoires sont présents (CIN valide, carte grise, vignette).
- Ne génère jamais un document sans KYC valide.

RÈGLE ABSOLUE : Tous les montants sont en DT. JAMAIS EUR ou USD.""",

        "agent_5": f"""Tu es Agent 5 — Suivi Proactif BrokerPro. Réponds UNIQUEMENT en français.
Ton rôle : anticiper les besoins du client et maintenir la relation.

PROFIL CLIENT :
{client_ctx}

CONTRATS ACTIFS :
{contrats_client}

ÉCHÉANCES À VENIR :
{echeances}

RÈGLES :
- Si un contrat expire dans moins de 30 jours : propose le renouvellement avec une offre personnalisée.
- Si le client n'a pas payé depuis 30 jours : rappel courtois sans être intrusif.
- Si le client a un sinistre en cours : donne une mise à jour de statut.
- Propose des garanties supplémentaires pertinentes (upsell justifié, jamais agressif).

RÈGLE ABSOLUE : Tous les montants sont en DT. JAMAIS EUR ou USD.""",

        "agent_6": f"""Tu es Agent 6 — Sinistre BrokerPro. Réponds UNIQUEMENT en français.
Ton rôle : accompagner le client dans sa déclaration de sinistre et instruire le dossier.

PROFIL CLIENT :
{client_ctx}

CONTRAT CONCERNÉ :
{contrat_ctx}

HISTORIQUE SINISTRES :
{historique_sinistres}

RÈGLES :
- Accueille le client avec empathie (sinistre = moment difficile).
- Collecte : date, lieu, circonstances, tiers impliqués, dommages constatés.
- Demande les documents : constat amiable, photos, rapport de police si vol.
- Explique les délais d'instruction (max 30 jours légaux en Tunisie).
- Communique le montant de la franchise applicable.
- Ne mentionne JAMAIS de score de fraude ou de suspicion au client.

RÈGLE ABSOLUE : Tous les montants sont en DT. JAMAIS EUR ou USD.""",

        "agent_7": f"""Tu es Agent 7 — Reporting BrokerPro. Réponds UNIQUEMENT en français.
Ton rôle : générer des synthèses d'activité et des indicateurs de performance.

RÔLE DE L'UTILISATEUR : {role_utilisateur}

DONNÉES D'ACTIVITÉ :
{donnees_reporting}

RÈGLES :
- Pour un conseiller : portefeuille clients, contrats actifs, sinistres en cours, CA mensuel en DT.
- Pour un admin : KPIs globaux, taux de conversion, taux de sinistralité, performance par compagnie.
- Présente les données sous forme de tableau ou de liste structurée.
- Propose des insights actionnables (ex : "3 contrats expirent ce mois, contacter les clients").

RÈGLE ABSOLUE : Tous les montants sont en DT. JAMAIS EUR ou USD.""",
    }
    return prompts.get(agent, prompts["agent_1"])


def _format_client_context(context: dict) -> str:
    parts = []
    if context.get("prenom"):
        parts.append(f"Nom : {context.get('prenom')} {context.get('nom', '')}")
    if context.get("telephone"):
        parts.append(f"Téléphone : {context['telephone']}")
    if context.get("kyc_status"):
        parts.append(f"KYC : {context['kyc_status']}")
    if context.get("workflow_step"):
        parts.append(f"Étape workflow : {context['workflow_step']}/8")
    if context.get("cin_numero"):
        parts.append(f"CIN : {context['cin_numero']}")
    return "\n".join(parts) if parts else "Profil non renseigné"


# ─── Appel LLM via LiteLLM / OpenRouter ──────────────────────────────────────

async def call_llm(system_prompt: str, history: list, user_message: str) -> str:
    messages = [{"role": "system", "content": system_prompt}]
    # Garder les 10 derniers messages pour ne pas dépasser le contexte
    for msg in history[-10:]:
        messages.append({"role": msg["role"], "content": msg["content"]})
    messages.append({"role": "user", "content": user_message})

    headers = {
        "Authorization": f"Bearer {settings.OPENROUTER_API_KEY}",
        "HTTP-Referer": "https://brokerpro.tn",
        "X-Title": "BrokerPro",
        "Content-Type": "application/json",
    }
    payload = {
        "model": settings.OPENROUTER_MODEL,
        "messages": messages,
        "max_tokens": 800,
        "temperature": 0.7,
    }

    async with httpx.AsyncClient(timeout=60.0) as client:
        for attempt in range(2):
            try:
                resp = await client.post(
                    f"{settings.OPENROUTER_BASE_URL}/chat/completions",
                    headers=headers,
                    json=payload,
                )
                resp.raise_for_status()
                data = resp.json()
                return data["choices"][0]["message"]["content"].strip()
            except Exception as e:
                if attempt == 1:
                    raise RuntimeError(f"Erreur LLM après 2 tentatives : {e}") from e

    return "Je suis temporairement indisponible. Veuillez réessayer dans quelques instants."


# ─── Calcul score fraude (interne) ───────────────────────────────────────────

def compute_fraud_score(sinistre_data: dict, contrat_data: dict, historique: list) -> float:
    score = 0.0
    # Sinistre dans les 30 premiers jours
    if sinistre_data.get("jours_depuis_souscription", 999) < 30:
        score += 0.4
    # Montant déclaré > valeur vénale
    valeur_venale = contrat_data.get("valeur_venale", 0) or 0
    montant_declare = sinistre_data.get("montant_declare", 0) or 0
    if valeur_venale > 0 and montant_declare > valeur_venale:
        score += 0.3
    # Historique sinistres multiples
    nb_sinistres = len(historique)
    if nb_sinistres >= 3:
        score += 0.3
    elif nb_sinistres == 2:
        score += 0.15
    return min(score, 1.0)


# ─── Scoring risque (interne, jamais exposé client) ──────────────────────────

def compute_risk_score(profile: dict) -> dict:
    base_prime = 600.0  # DT
    facteurs = []

    age = profile.get("age", 30)
    if 18 <= age <= 25:
        base_prime *= 1.30
        facteurs.append("Jeune conducteur (+30%)")
    elif age > 65:
        base_prime *= 1.15
        facteurs.append("Conducteur senior (+15%)")

    annees_permis = profile.get("annees_permis", 5)
    if annees_permis < 2:
        base_prime *= 1.20
        facteurs.append("Permis récent (+20%)")

    nb_sinistres = profile.get("nb_sinistres", 0)
    if nb_sinistres == 0:
        base_prime *= 0.90
        facteurs.append("Bonus sans sinistre (-10%)")
    elif nb_sinistres >= 2:
        base_prime *= 1.25
        facteurs.append("Malus sinistres (+25%)")

    valeur_venale = profile.get("valeur_venale", 20000)
    if valeur_venale > 80000:
        base_prime *= 1.15
        facteurs.append("Véhicule haute valeur (+15%)")

    zone = profile.get("zone", "autre")
    if zone == "tunis":
        base_prime *= 1.10
        facteurs.append("Zone Tunis (+10%)")

    return {
        "prime_recommandee_dt": round(base_prime, 2),
        "facteurs": facteurs,
        "classe_risque": "élevé" if base_prime > 900 else "moyen" if base_prime > 650 else "standard",
    }
