# -*- coding: utf-8 -*-
"""Evaluation du routage d'intention - version 6 agents (sinistre hors perimetre)."""
import re
from math import sqrt

INTENT_ROUTING = {
    r"salut|bonjour|aide|comment|étape|workflow|orientat|bonsoir|allô|hello": "agent_1",
    r"compar|quelle offre|meilleur|différence|catalogue|différentes offres": "agent_2",
    r"prime|tarif|combien|coût|prix|risque|profil|montant|assurance|véhicule|voiture|auto|moto|sportage|clio|golf|cv|kia|peugeot|renault|volkswagen|toyota|hyundai|"
    r"voyage|voyager|étranger|schengen|visa|séjour|destination|europe|omra|hajj|pèlerinage|vacances": "agent_3",
    r"générer|devis|police|contrat|document|signer|télécharger|attestation|je prends|je choisis|je confirme|je valide|souscrire|j'accepte": "agent_4",
    r"échéance|renouvellement|rappel|fidélisation|prochaine|expir": "agent_5",
    r"rapport|statistique|bilan|activité|performance|kpi|tableau de bord": "agent_7",
}

def detect_intent(message: str) -> str:
    msg_lower = message.lower()
    for pattern, agent in INTENT_ROUTING.items():
        if re.search(pattern, msg_lower):
            return agent
    return "agent_1"

TEST_SET = [
    ("Bonjour, je voudrais des informations", "agent_1", "facile"),
    ("Salut, comment ça marche votre service ?", "agent_1", "facile"),
    ("Je ne comprends pas cette interface, vous pouvez m'orienter ?", "agent_1", "facile"),
    ("C'est quoi la marche à suivre pour commencer ?", "agent_1", "difficile"),
    ("Je suis perdu, help !", "agent_1", "difficile"),
    ("Pouvez-vous comparer les offres du marché ?", "agent_2", "facile"),
    ("Quelle offre est la meilleure pour moi ?", "agent_2", "facile"),
    ("Il y a une différence entre vos contrats et ceux de la concurrence ?", "agent_2", "facile"),
    ("Vous proposez plusieurs compagnies ou une seule ?", "agent_2", "difficile"),
    ("Combien coûte une assurance pour ma Clio ?", "agent_3", "facile"),
    ("Quel est le tarif pour un jeune conducteur ?", "agent_3", "facile"),
    ("Je veux assurer ma voiture, quel est le prix ?", "agent_3", "facile"),
    ("Je pars en voyage à l'étranger, il me faut quoi comme couverture ?", "agent_3", "facile"),
    ("C'est combien pour couvrir mon véhicule ?", "agent_3", "difficile"),
    ("J'aimerais connaître le montant à payer chaque mois", "agent_3", "difficile"),
    ("Je veux générer mon devis maintenant", "agent_4", "facile"),
    ("Comment signer mon contrat ?", "agent_4", "facile"),
    ("Je confirme, je prends cette offre", "agent_4", "facile"),
    ("Je souhaite télécharger mon attestation", "agent_4", "facile"),
    ("Ça y est, je veux finaliser mon achat", "agent_4", "difficile"),
    ("Quand est ma prochaine échéance ?", "agent_5", "facile"),
    ("Je veux renouveler mon contrat", "agent_5", "facile"),
    ("Est-ce que mon assurance expire bientôt ?", "agent_5", "facile"),
    ("Il me reste combien de temps avant la fin de mon contrat ?", "agent_5", "difficile"),
    ("Je veux voir le bilan d'activité", "agent_7", "facile"),
    ("Montrez-moi les statistiques du mois", "agent_7", "facile"),
    ("Quel est le rapport de performance de l'équipe ?", "agent_7", "facile"),
    ("Je veux un état des lieux global", "agent_7", "difficile"),
]

AGENTS = ["agent_1", "agent_2", "agent_3", "agent_4", "agent_5", "agent_7"]

conf = {a: {b: 0 for b in AGENTS} for a in AGENTS}
for msg, expected, _ in TEST_SET:
    predicted = detect_intent(msg)
    conf[expected][predicted] += 1

print("Matrice de confusion (lignes=réel, colonnes=prédit), 6 agents :")
print("        " + " ".join(f"{a.split('_')[1]:>4}" for a in AGENTS))
for a in AGENTS:
    row = " ".join(f"{conf[a][b]:>4}" for b in AGENTS)
    print(f"réel {a.split('_')[1]}: {row}")

print("\nPrécision / rappel / F1 par agent :")
n = len(TEST_SET)
tp_total = 0
for a in AGENTS:
    tp = conf[a][a]
    fn = sum(conf[a][b] for b in AGENTS if b != a)
    fp = sum(conf[b][a] for b in AGENTS if b != a)
    tp_total += tp
    precision = tp / (tp + fp) if (tp + fp) > 0 else float('nan')
    recall = tp / (tp + fn) if (tp + fn) > 0 else float('nan')
    f1 = 2 * precision * recall / (precision + recall) if (precision + recall) > 0 else float('nan')
    support = tp + fn
    print(f"  {a}: precision={precision:.2f} recall={recall:.2f} f1={f1:.2f} (support={support})")

acc = tp_total / n
print(f"\nExactitude globale : {tp_total}/{n} = {acc:.3f}")

def wilson_ci(k, n, z=1.96):
    p = k / n
    denom = 1 + z**2 / n
    centre = p + z**2 / (2 * n)
    marge = z * sqrt((p * (1 - p) + z**2 / (4 * n)) / n)
    return ((centre - marge) / denom, (centre + marge) / denom)

lo, hi = wilson_ci(tp_total, n)
print(f"IC 95% (Wilson) : [{lo:.3f} ; {hi:.3f}]")

for label in ("facile", "difficile"):
    subset = [(m, e) for m, e, d in TEST_SET if d == label]
    k = sum(1 for m, e in subset if detect_intent(m) == e)
    ns = len(subset)
    lo2, hi2 = wilson_ci(k, ns)
    print(f"  Sous-ensemble '{label}': {k}/{ns} = {k/ns:.3f}  IC95% [{lo2:.3f} ; {hi2:.3f}]")
