# Rapport d'évaluation — BrokerPro IA

- Date : 2026-11-20T13:35:13+01:00
- Commit : `c6cc643`
- Split évalué : `test`
- Modèle LLM configuré : `meta-llama/llama-3.1-8b-instruct`
- Python 3.11.9 — Windows-10-10.0.26300-SP0

## Synthèse

| Couche | n | Métrique principale | Valeur |
|---|---|---|---|
| N1 — Routage d'intention (6 agents) | 90 | exactitude | **0.889** |

### Contrôle des seuils de non-régression

Tous les seuils sont respectés.

---

### N1 — Routage d'intention (6 agents) — split `test`, regex + LLM (90 messages)

- **Exactitude** : 80/90 = **0.889** — IC95% Wilson [0.807 ; 0.939]
- **F1 macro** : **0.887** — IC95% bootstrap [0.810 ; 0.944]
- F1 pondéré : 0.887

| Classe | Précision | Rappel | F1 | Support |
|---|---|---|---|---|
| agent_1 | 0.88 | 0.93 | 0.90 | 15 |
| agent_2 | 0.92 | 0.73 | 0.81 | 15 |
| agent_3 | 0.79 | 1.00 | 0.88 | 15 |
| agent_4 | 0.86 | 0.80 | 0.83 | 15 |
| agent_5 | 1.00 | 0.87 | 0.93 | 15 |
| agent_6 | 0.94 | 1.00 | 0.97 | 15 |

**Matrice de confusion**

| réel / prédit | A1 | A2 | A3 | A4 | A5 | A6 |
|---|---|---|---|---|---|---|
| A1 | **14** | 0 | 0 | 1 | 0 | 0 |
| A2 | 1 | **11** | 1 | 1 | 0 | 1 |
| A3 | 0 | 0 | **15** | 0 | 0 | 0 |
| A4 | 1 | 1 | 1 | **12** | 0 | 0 |
| A5 | 0 | 0 | 2 | 0 | **13** | 0 |
| A6 | 0 | 0 | 0 | 0 | 0 | **15** |

**Couverture des règles** — part des messages où une regex a réellement matché :

- Couverture : **82.2%** (74/90)
- Replis sur `agent_1` sans décision : **2**, dont 2 tombent juste par chance (l'attendu était `agent_1`)

**Niveau de décision** — qui a tranché, et avec quelle exactitude :

| Source | n | Part | Exactitude | IC95% |
|---|---|---|---|---|
| regex | 74 | 82.2% | 68/74 = 0.919 | [0.834 ; 0.962] |
| llm | 14 | 15.6% | 10/14 = 0.714 | [0.454 ; 0.883] |
| defaut | 2 | 2.2% | 2/2 = 1.000 | [0.342 ; 1.000] |

> Lecture : un repli n'est pas une reconnaissance d'intention. La matrice ci-dessous isole la colonne `fallback` pour ne pas créditer l'agent par défaut de messages qu'il n'a pas su identifier.

**Matrice de confusion avec repli explicite**

| réel / prédit | A1 | A2 | A3 | A4 | A5 | A6 | fallback |
|---|---|---|---|---|---|---|---|
| A1 | **12** | 0 | 0 | 1 | 0 | 0 | 2 |
| A2 | 1 | **11** | 1 | 1 | 0 | 1 | 0 |
| A3 | 0 | 0 | **15** | 0 | 0 | 0 | 0 |
| A4 | 1 | 1 | 1 | **12** | 0 | 0 | 0 |
| A5 | 0 | 0 | 2 | 0 | **13** | 0 | 0 |
| A6 | 0 | 0 | 0 | 0 | 0 | **15** | 0 |

**Exactitude par difficulté**

| Difficulté | n | Exactitude | IC95% |
|---|---|---|---|
| facile | 47 | 46/47 = 0.979 | [0.889 ; 0.996] |
| difficile | 37 | 28/37 = 0.757 | [0.599 ; 0.866] |
| adversarial | 6 | 6/6 = 1.000 | [0.610 ; 1.000] |

**Comparaison aux systèmes de référence** (entraînés sur dev, n=90 ; mesurés sur ce même split test)

| Système | Exactitude | Routeur seul juste | Référence seule juste | p (McNemar) | Écart significatif |
|---|---|---|---|---|---|
| **routeur de production (regex + LLM)** | **0.889** | — | — | — | — |
| majorite | 0.167 | 66 | 1 | 0.000 | oui |
| bayes_naif | 0.544 | 31 | 0 | 0.000 | oui |

**Erreurs (10)**

| id | message | attendu | prédit | source |
|---|---|---|---|---|
| rt-006 | C'est quoi la marche à suivre pour souscrire ? | agent_1 | agent_4 | regex |
| rt-050 | Donnez-moi un benchmark de vos produits | agent_2 | agent_1 | llm |
| rt-054 | Je cherche le meilleur rapport qualité prix | agent_2 | agent_6 | regex |
| rt-056 | Est-ce que je peux voir plusieurs devis côte à côte ? | agent_2 | agent_4 | regex |
| rt-058 | Présentez-moi vos produits d'assurance voyage | agent_2 | agent_3 | regex |
| rt-106 | Il me faut ma carte grise pour le dossier ? | agent_4 | agent_3 | llm |
| rt-110 | Mon KYC est-il validé ? | agent_4 | agent_1 | llm |
| rt-114 | Je vous confirme mon choix de l'offre Essentiel | agent_4 | agent_2 | llm |
| rt-128 | Mon assurance se termine bientôt, que faire ? | agent_5 | agent_3 | regex |
| rt-148 | Quand dois-je repayer ma prime ? | agent_5 | agent_3 | regex |


---
