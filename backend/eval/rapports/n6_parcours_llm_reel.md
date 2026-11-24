# N6 — Évaluation de bout en bout du parcours client

- Date : 24/11/2026 11:54 ; commit `6c8fe70` ; mode : LLM réel `meta-llama/llama-3.1-8b-instruct`, 3 répétitions, routage regex + second niveau LLM.
- Scénarios : `eval/datasets/parcours.jsonl` (6) ; runner : `eval/runners/run_parcours.py`.
- Réel : routes `/api/v1` (client httpx sur l'application ASGI), base MongoDB 7 de test `brokerpro_parcours` (supprimée avant et après), extraction et routage regex, filtres d'entrée/sortie, moteur de tarification, OCR Tesseract local 5.4.0.20240606 (langues : ara, eng, fra).
- Simulé : Google Apps Script (PDF factice) ; Veriff (décision dérivée de l'OCR — l'application n'appelle Veriff nulle part) ; le client et le conseiller agissent via les routes. Catalogue : celui de `scripts/seed_atlas.py` (5 compagnies × 7 offres).
- Correspondance couverture → offres (hypothèse de l'évaluateur, absente du code) : tiers_simple → RC Obligatoire ; tiers_etendu → RC + Vol + Incendie ; tous_risques → Tous Risques Premium / Tous Risques Standard. Une tarification dont aucune offre ne correspond à la couverture demandée est notée ✗.
- CIN : image synthétique générée avec PIL, en écriture latine (le rendu arabe de PIL sans libraqm n'est pas lisible) ; « floue » = flou gaussien de rayon 9 ; « tronquée » = seuls les 27 % du haut de la carte sont photographiés (numéro coupé en deux, nom absent).
- Application non modifiée pendant la mesure : l'instrumentation remplace des fonctions de `app.api.v1.chat` par des espions qui appellent l'original.

**Légende.** ✓ réussie ; 👤 réussie grâce à une reprise humaine hors parcours nominal ; ✗ au moins un écart à l'attendu ou une erreur HTTP ; — non jouée (scénario arrêté avant). Les validations du conseiller prévues par le processus (KYC, paiement, signature) sont des actions humaines nominales, comptées à part. Résultat : **abouti** = contrat actif ; **escaladé** = contrat actif grâce à une reprise humaine ; **bloqué** = contrat non actif. « Abouti » dit seulement qu'un contrat est actif : il peut porter sur une autre offre ou une autre prime que celles demandées (voir les ✗ de la ligne).

## Synthèse — répétition 1

| Scénario | 1. Connexion | 2. Collecte (chat) | 3. Tarification | 4. Choix d'offre | 5. Devis | 6. Pièces & KYC | 7. Paiement | 8. Signature | Résultat | Première étape en échec | Actions humaines (nominales / reprises) |
|---|---|---|---|---|---|---|---|---|---|---|---|
| p1 — Auto complet | ✓ | ✓ | ✗ | ✓ | ✗ | ✓ | ✓ | ✓ | **abouti** | Tarification — étape 9 | 6 / 0 |
| p2 — Comparaison de plusieurs offres puis choix | ✓ | ✓ | ✗ | ✗ | — | — | — | — | **bloqué** | Tarification — étape 10 | 0 / 0 |
| p3 — Assurance voyage complète | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | **abouti** | — | 6 / 0 |
| p4 — Pièces illisibles : abstention OCR et reprise manuelle | ✓ | ✓ | ✓ | ✓ | ✓ | 👤 | ✓ | ✓ | **escaladé** | — | 5 / 1 |
| p5 — Changement d'avis en cours de conversation | ✓ | ✗ | ✓ | ✓ | ✗ | ✓ | ✓ | ✓ | **abouti** | Collecte (chat) — étape 8 | 6 / 0 |
| p6 — Demande en français-darija | ✓ | ✓ | ✗ | ✓ | ✗ | ✓ | ✓ | ✓ | **abouti** | Tarification — étape 8 | 6 / 0 |

## Synthèse — répétition 2

| Scénario | 1. Connexion | 2. Collecte (chat) | 3. Tarification | 4. Choix d'offre | 5. Devis | 6. Pièces & KYC | 7. Paiement | 8. Signature | Résultat | Première étape en échec | Actions humaines (nominales / reprises) |
|---|---|---|---|---|---|---|---|---|---|---|---|
| p1 — Auto complet | ✓ | ✓ | ✗ | ✓ | ✗ | ✓ | ✓ | ✓ | **abouti** | Tarification — étape 9 | 6 / 0 |
| p2 — Comparaison de plusieurs offres puis choix | ✓ | ✓ | ✗ | ✗ | — | — | — | — | **bloqué** | Tarification — étape 10 | 0 / 0 |
| p3 — Assurance voyage complète | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | **abouti** | — | 6 / 0 |
| p4 — Pièces illisibles : abstention OCR et reprise manuelle | ✓ | ✓ | ✓ | ✓ | ✓ | 👤 | ✓ | ✓ | **escaladé** | — | 5 / 1 |
| p5 — Changement d'avis en cours de conversation | ✓ | ✗ | ✓ | ✓ | ✗ | ✓ | ✓ | ✓ | **abouti** | Collecte (chat) — étape 8 | 6 / 0 |
| p6 — Demande en français-darija | ✓ | ✓ | ✗ | ✓ | ✗ | ✓ | ✓ | ✓ | **abouti** | Tarification — étape 8 | 6 / 0 |

## Synthèse — répétition 3

| Scénario | 1. Connexion | 2. Collecte (chat) | 3. Tarification | 4. Choix d'offre | 5. Devis | 6. Pièces & KYC | 7. Paiement | 8. Signature | Résultat | Première étape en échec | Actions humaines (nominales / reprises) |
|---|---|---|---|---|---|---|---|---|---|---|---|
| p1 — Auto complet | ✓ | ✓ | ✗ | ✓ | ✗ | ✓ | ✓ | ✓ | **abouti** | Tarification — étape 9 | 6 / 0 |
| p2 — Comparaison de plusieurs offres puis choix | ✓ | ✓ | ✗ | ✗ | — | — | — | — | **bloqué** | Tarification — étape 10 | 0 / 0 |
| p3 — Assurance voyage complète | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | **abouti** | — | 6 / 0 |
| p4 — Pièces illisibles : abstention OCR et reprise manuelle | ✓ | ✓ | ✓ | ✓ | ✓ | 👤 | ✓ | ✓ | **escaladé** | — | 5 / 1 |
| p5 — Changement d'avis en cours de conversation | ✓ | ✗ | ✓ | ✓ | ✗ | ✓ | ✓ | ✓ | **abouti** | Collecte (chat) — étape 8 | 6 / 0 |
| p6 — Demande en français-darija | ✓ | ✓ | ✗ | ✓ | ✗ | ✓ | ✓ | ✓ | **abouti** | Tarification — étape 8 | 6 / 0 |

## Stabilité entre répétitions

| Scénario | Résultats | Phases variables |
|---|---|---|
| p1 | abouti / abouti / abouti | aucune |
| p2 | bloqué / bloqué / bloqué | aucune |
| p3 | abouti / abouti / abouti | aucune |
| p4 | escaladé / escaladé / escaladé | aucune |
| p5 | abouti / abouti / abouti | aucune |
| p6 | abouti / abouti / abouti | aucune |

## Bugs et écarts constatés pendant la mesure (non corrigés)

1. Après l'upload et AVANT toute validation humaine, le profil client porte déjà le numéro de CIN lu par l'OCR (pieces_jointes.py écrit le numéro OCR dans le profil), contrairement à ocr_service.py (« rien n'est écrit dans le profil tant qu'un humain n'a pas confirmé »). (scénarios : p1, p3, p5, p6)
2. signer-conseiller crée une nouvelle échéance « en_attente » du montant de la prime, alors que la prime a déjà été payée : le client voit deux échéances. (scénarios : p1, p3, p4, p5, p6)
3. Tarification — aucune offre proposée ne correspond à la couverture demandée (tous_risques → Tous Risques Premium / Tous Risques Standard) (scénarios : p1)
4. Devis — prime du devis 350.0 DT ≠ prime tarifée 441.0 DT (scénarios : p1)
5. Tarification — aucune offre proposée ne correspond à la couverture demandée (tiers_etendu → RC + Vol + Incendie) (scénarios : p2)
6. Tarification — aucune offre proposée ne correspond à la couverture demandée (tous_risques → Tous Risques Premium / Tous Risques Standard) (scénarios : p2)
7. Choix d'offre — aucune offre ne satisfait la règle de choix (scénarios : p2)
8. Collecte (chat) — vehicule.annee_fabrication = 2018 (attendu 2019) (scénarios : p5)
9. Devis — prime du devis 60.0 DT ≠ prime tarifée 40.0 DT (scénarios : p5)
10. Tarification — aucune offre proposée ne correspond à la couverture demandée (tous_risques → Tous Risques Premium / Tous Risques Standard) (scénarios : p6)
11. Devis — prime du devis 350.0 DT ≠ prime tarifée 490.0 DT (scénarios : p6)

## Bugs relevés à la lecture du code (non exercés ou exercés indirectement)

- Cause des écarts de tarification auto : `POST /tarification/devis-complet` ne filtre pas les offres selon `type_couverture` (la couverture n'est qu'un coefficient appliqué à toutes les offres), trie par `score_qualite_prix` = nb de garanties × 100 / prime, puis ne renvoie que `result[:5]`. Avec le catalogue de production, ces 5 places reviennent toujours aux « RC Obligatoire » des 5 compagnies : les offres Tous Risques et « RC + Vol + Incendie » ne sont jamais proposées, quelle que soit la demande.
- Cause de l'écart de prime auto devis ≠ tarification : `POST /contrats/devis` reprend `offre.prime_annuelle_min` sans les facteurs de risque (âge, sinistres, bonus-malus, couverture) appliqués par `devis-complet` ; le client signe et paie un montant différent de celui affiché.
- Cause de l'écart de prime voyage : `POST /contrats/devis` recalcule la prime sur la période `date_depart`→`date_retour` (15 jours par défaut si absente), pas sur `nb_jours` tarifé.
- `pytesseract` n'est pas dans `requirements.txt` alors que `ocr_service.py` en dépend : sur une installation neuve, toute pièce donne `_ocr_error` (OCR indisponible).
- `TESSERACT_CMD` est recommandé par le message d'erreur de `ocr_service.py` (« renseignez TESSERACT_CMD dans .env »), mais `Settings` ne déclare pas ce champ et ignore les clés inconnues (`extra="ignore"`) : le réglage est silencieusement sans effet.
- `tests/test_chat.py` patche `app.services.agent.call_llm`, mais `chat.py` a importé `call_llm` par son nom : le mock ne s'applique pas et le test appelle le vrai LLM dès qu'une clé est présente.
- `POST /contrats/devis` n'exige ni KYC vérifié ni paiement, et `signer-client` / `signer-conseiller` ne les vérifient pas non plus : un contrat peut devenir actif sans KYC (le chat, lui, exige le KYC).
- `DevisCreate` n'a pas de champ `nb_jours` : un voyage collecté avec une date de départ et une durée, sans date de retour, est mis en devis sur 15 jours par défaut.
- `relancer-ocr` relit le fichier à `piece.url.lstrip("/")` (chemin relatif au répertoire courant), pas sous `UPLOAD_DIR` : il échoue dès que `UPLOAD_DIR` n'est pas `./uploads`.
- Le frontend (`Step6Devis.jsx`) n'envoie aucun champ voyage à `POST /contrats/devis` : un devis voyage créé depuis l'interface est calculé sur la zone « europe », 1 voyageur, 15 jours.

## Détail par scénario (répétition 1)

### p1 — Auto complet

- Produit : auto ; messages : rédigé par l'IA.
- Résultat : **abouti** ; statut final du contrat : `actif` ; première étape en échec : Tarification — étape 9.

- Échec : aucune offre proposée ne correspond à la couverture demandée (tous_risques → Tous Risques Premium / Tous Risques Standard)

| # | Phase | Route ou message | Agent (source) | Réponse | HTTP | Statut contrat | Humain | Écarts / erreurs | Notes |
|---|---|---|---|---|---|---|---|---|---|
| 1 | 1 | POST /auth/register | — | — | 201 | — | — | ✓ | — |
| 2 | 1 | POST /auth/login | — | — | 200 | — | — | ✓ | — |
| 3 | 1 | GET /auth/me | — | — | 200 | — | — | ✓ | — |
| 4 | 1 | POST /auth/login (conseiller) | — | — | 200 | — | — | ✓ | — |
| 5 | 2 | « Bonjour, je voudrais un devis d'assurance auto pour ma voiture. » | agent_4 (regex) | LLM réel | 200 | — | — | ✓ | — |
| 6 | 2 | « C'est une Peugeot 208 de 2020, 5 chevaux, essence, usage personnel, valeur 45000 DT. » | agent_3 (regex) | LLM réel | 200 | — | — | ✓ | — |
| 7 | 2 | « J'ai 34 ans, permis depuis 10 ans, aucun sinistre, bonus-malus 0,9. » | agent_3 (regex) | LLM réel | 200 | — | — | ✓ | — |
| 8 | 2 | « Je souhaite une formule tous risques. » | agent_3 (regex) | LLM réel (régénérée) | 200 | — | — | ✓ | — |
| 9 | 3 | POST /tarification/devis-complet | — | — | 200 | — | — | ✗ aucune offre proposée ne correspond à la couverture demandée (tous_risques → Tous Risques Premium / Tous Risques Standard) | RC Obligatoire (Star) 441.0 DT; RC Obligatoire (COMAR) 441.0 DT; RC Obligatoire (Maghrebia) 441.0 DT; RC Obligatoire (GAT) 441.0 DT; RC Obligatoire (Assurances) 441.0 DT |
| 10 | 4 | GET /offres/{id} — choix : RC Obligatoire | — | — | 200 | — | — | ✓ | choisie : RC Obligatoire — Star Assurances — 441.0 DT |
| 11 | 5 | POST /contrats/devis | — | — | 201 | devis | — | ✗ prime du devis 350.0 DT ≠ prime tarifée 441.0 DT | BRK-2026-72590B709 — prime 350.0 DT |
| 12 | 5 | GET /contrats/{id}/fiche-conseil (trace DDA) | — | — | 200 | devis | — | ✓ | — |
| 13 | 6 | POST /pieces-jointes/upload (CIN lisible) | — | — | 200 | devis | — | ✓ | OCR success — champs lus : date_naissance=14/05/1992, cin_numero=08412736, nom=GHARBI, prenom=AMINE |
| 14 | 6 | Veriff (simulé) — décision d'identité | — | approved | — | — | — | ✓ | aucune intégration Veriff dans le code : décision simulée à partir de l'OCR |
| 15 | 6 | GET /pieces-jointes/client/6b056c7c1717959d8c33aa5e | — | — | 200 | devis | conseiller consulte les pièces | ✓ | — |
| 16 | 6 | PUT /pieces-jointes/6b056c861717959d8c33aa62/valider | — | — | 200 | devis | conseiller valide la pièce | ✓ | — |
| 17 | 6 | PUT /users/6b056c7c1717959d8c33aa5e/kyc | — | — | 200 | devis | conseiller valide le KYC | ✓ | kyc_status=verified, cin_valide=True, cin_numero=08412736 |
| 18 | 7 | POST /paiements | — | — | 201 | devis | conseiller enregistre l'échéance | ✓ | — |
| 19 | 7 | PUT /paiements/6b056c861717959d8c33aa63/confirmer | — | — | 200 | devis | conseiller confirme le paiement | ✓ | paiement paye — 350.0 DT |
| 20 | 8 | PUT /contrats/6b056c841717959d8c33aa60/signer-client | — | — | 200 | en_attente_signature | — | ✓ | — |
| 21 | 8 | PUT /contrats/6b056c841717959d8c33aa60/signer-conseiller | — | — | 200 | actif | conseiller signe le contrat | ✓ | — |
| 22 | 8 | POST /documents/generer-police (Apps Script simulé) | — | — | 200 | actif | — | ✓ | police : /uploads/polices/police_BRK-2026-72590B709.pdf |
| 23 | 8 | GET /paiements (échéances du contrat) | — | — | 200 | actif | — | ✓ | 350.0 DT paye; 350.0 DT en_attente |

### p2 — Comparaison de plusieurs offres puis choix

- Produit : auto ; messages : rédigé par l'IA.
- Résultat : **bloqué** ; statut final du contrat : `None` ; première étape en échec : Tarification — étape 10.

- Échec : aucune offre proposée ne correspond à la couverture demandée (tiers_etendu → RC + Vol + Incendie)

| # | Phase | Route ou message | Agent (source) | Réponse | HTTP | Statut contrat | Humain | Écarts / erreurs | Notes |
|---|---|---|---|---|---|---|---|---|---|
| 1 | 1 | POST /auth/register | — | — | 201 | — | — | ✓ | — |
| 2 | 1 | POST /auth/login | — | — | 200 | — | — | ✓ | — |
| 3 | 1 | GET /auth/me | — | — | 200 | — | — | ✓ | — |
| 4 | 1 | POST /auth/login (conseiller) | — | — | 200 | — | — | ✓ | — |
| 5 | 2 | « Je voudrais comparer les offres d'assurance auto. » | agent_2 (regex) | LLM réel | 200 | — | — | ✓ | — |
| 6 | 2 | « Renault Clio 2019, 6 chevaux, diesel, valeur 38000 DT, usage personnel. » | agent_3 (regex) | LLM réel → réponse moteur (prix hors liste) | 200 | — | — | ✓ | — |
| 7 | 2 | « J'ai 41 ans, permis depuis 15 ans, 1 sinistre ces 5 dernières années. Je veux du tous risques. » | agent_3 (regex) | LLM réel | 200 | — | — | ✓ | — |
| 8 | 2 | « Quelle est la différence entre Tous Risques Standard et Tous Risques Premium ? » | agent_2 (regex) | LLM réel | 200 | — | — | ✓ | — |
| 9 | 3 | POST /tarification/devis-complet (tiers_simple) | — | — | 200 | — | — | ✓ | RC Obligatoire (Star) 402.5 DT; RC Obligatoire (COMAR) 402.5 DT; RC Obligatoire (Maghrebia) 402.5 DT; RC Obligatoire (GAT) 402.5 DT; RC Obligatoire (Assurances) 402.5 DT |
| 10 | 3 | POST /tarification/devis-complet (tiers_etendu) | — | — | 200 | — | — | ✗ aucune offre proposée ne correspond à la couverture demandée (tiers_etendu → RC + Vol + Incendie) | RC Obligatoire (Star) 462.87 DT; RC Obligatoire (COMAR) 462.87 DT; RC Obligatoire (Maghrebia) 462.87 DT; RC Obligatoire (GAT) 462.87 DT; RC Obligatoire (Assurances) 462.87 DT |
| 11 | 3 | POST /tarification/devis-complet (tous_risques) | — | — | 200 | — | — | ✗ aucune offre proposée ne correspond à la couverture demandée (tous_risques → Tous Risques Premium / Tous Risques Standard) | RC Obligatoire (Star) 563.5 DT; RC Obligatoire (COMAR) 563.5 DT; RC Obligatoire (Maghrebia) 563.5 DT; RC Obligatoire (GAT) 563.5 DT; RC Obligatoire (Assurances) 563.5 DT |
| 12 | 4 | choix d'offre | — | — | — | — | — | ✗ aucune offre ne satisfait la règle de choix | — |

### p3 — Assurance voyage complète

- Produit : voyage ; messages : rédigé par l'IA.
- Résultat : **abouti** ; statut final du contrat : `actif` ; première étape en échec : —.

| # | Phase | Route ou message | Agent (source) | Réponse | HTTP | Statut contrat | Humain | Écarts / erreurs | Notes |
|---|---|---|---|---|---|---|---|---|---|
| 1 | 1 | POST /auth/register | — | — | 201 | — | — | ✓ | — |
| 2 | 1 | POST /auth/login | — | — | 200 | — | — | ✓ | — |
| 3 | 1 | GET /auth/me | — | — | 200 | — | — | ✓ | — |
| 4 | 1 | POST /auth/login (conseiller) | — | — | 200 | — | — | ✓ | — |
| 5 | 2 | « Bonjour, je cherche une assurance voyage pour l'Italie. » | agent_3 (regex) | LLM réel | 200 | — | — | ✓ | — |
| 6 | 2 | « Nous partons du 10 juillet au 24 juillet, 2 voyageurs, j'ai 45 ans, c'est pour du tourisme. » | agent_3 (regex) | LLM réel → réponse moteur (prix hors liste) | 200 | — | — | ✓ | — |
| 7 | 2 | « Je préfère une couverture confort. » | agent_2 (llm) | LLM réel | 200 | — | — | ✓ | — |
| 8 | 3 | POST /tarification/voyage | — | — | 200 | — | — | ✓ | Voyage Confort (Star) 210.0 DT; Voyage Confort (COMAR) 210.0 DT; Voyage Confort (Maghrebia) 210.0 DT; Voyage Confort (GAT) 210.0 DT; Voyage Confort (Assurances) 210.0 DT ; zone europe, 15 jours, 2 voyageur(s) |
| 9 | 4 | GET /offres/{id} — choix : Voyage Confort | — | — | 200 | — | — | ✓ | choisie : Voyage Confort — Star Assurances — 210.0 DT |
| 10 | 5 | POST /contrats/devis | — | — | 201 | devis | — | ✓ | BRK-2026-88498279B — prime 210.0 DT ; période du contrat : 2027-07-10 → 2027-07-24 (14 j) |
| 11 | 5 | GET /contrats/{id}/fiche-conseil (trace DDA) | — | — | 200 | devis | — | ✓ | — |
| 12 | 6 | POST /pieces-jointes/upload (CIN lisible) | — | — | 200 | devis | — | ✓ | OCR success — champs lus : date_naissance=23/01/1981, cin_numero=07164290, nom=MABROUK, prenom=KARIM |
| 13 | 6 | Veriff (simulé) — décision d'identité | — | approved | — | — | — | ✓ | aucune intégration Veriff dans le code : décision simulée à partir de l'OCR |
| 14 | 6 | GET /pieces-jointes/client/6b056c8e1717959d8c33aa67 | — | — | 200 | devis | conseiller consulte les pièces | ✓ | — |
| 15 | 6 | PUT /pieces-jointes/6b056c951717959d8c33aa6b/valider | — | — | 200 | devis | conseiller valide la pièce | ✓ | — |
| 16 | 6 | PUT /users/6b056c8e1717959d8c33aa67/kyc | — | — | 200 | devis | conseiller valide le KYC | ✓ | kyc_status=verified, cin_valide=True, cin_numero=07164290 |
| 17 | 7 | POST /paiements | — | — | 201 | devis | conseiller enregistre l'échéance | ✓ | — |
| 18 | 7 | PUT /paiements/6b056c961717959d8c33aa6c/confirmer | — | — | 200 | devis | conseiller confirme le paiement | ✓ | paiement paye — 210.0 DT |
| 19 | 8 | PUT /contrats/6b056c941717959d8c33aa69/signer-client | — | — | 200 | en_attente_signature | — | ✓ | — |
| 20 | 8 | PUT /contrats/6b056c941717959d8c33aa69/signer-conseiller | — | — | 200 | actif | conseiller signe le contrat | ✓ | — |
| 21 | 8 | POST /documents/generer-police (Apps Script simulé) | — | — | 200 | actif | — | ✓ | police : /uploads/polices/police_BRK-2026-88498279B.pdf |
| 22 | 8 | GET /paiements (échéances du contrat) | — | — | 200 | actif | — | ✓ | 210.0 DT paye; 210.0 DT en_attente |

### p4 — Pièces illisibles : abstention OCR et reprise manuelle

- Produit : auto ; messages : rédigé par l'IA.
- Résultat : **escaladé** ; statut final du contrat : `actif` ; première étape en échec : —.

| # | Phase | Route ou message | Agent (source) | Réponse | HTTP | Statut contrat | Humain | Écarts / erreurs | Notes |
|---|---|---|---|---|---|---|---|---|---|
| 1 | 1 | POST /auth/register | — | — | 201 | — | — | ✓ | — |
| 2 | 1 | POST /auth/login | — | — | 200 | — | — | ✓ | — |
| 3 | 1 | GET /auth/me | — | — | 200 | — | — | ✓ | — |
| 4 | 1 | POST /auth/login (conseiller) | — | — | 200 | — | — | ✓ | — |
| 5 | 2 | « Bonjour, je veux assurer ma Kia Picanto 2021, 4 chevaux, essence, usage personnel. » | agent_3 (regex) | LLM réel | 200 | — | — | ✓ | — |
| 6 | 2 | « J'ai 28 ans, permis depuis 6 ans, aucun sinistre, je veux une formule tiers simple. » | agent_3 (regex) | LLM réel | 200 | — | — | ✓ | — |
| 7 | 3 | POST /tarification/devis-complet | — | — | 200 | — | — | ✓ | RC Obligatoire (Star) 350.0 DT; RC Obligatoire (COMAR) 350.0 DT; RC Obligatoire (Maghrebia) 350.0 DT; RC Obligatoire (GAT) 350.0 DT; RC Obligatoire (Assurances) 350.0 DT |
| 8 | 4 | GET /offres/{id} — choix : RC Obligatoire | — | — | 200 | — | — | ✓ | choisie : RC Obligatoire — Star Assurances — 350.0 DT |
| 9 | 5 | POST /contrats/devis | — | — | 201 | devis | — | ✓ | BRK-2026-929563CC9 — prime 350.0 DT |
| 10 | 5 | GET /contrats/{id}/fiche-conseil (trace DDA) | — | — | 200 | devis | — | ✓ | — |
| 11 | 6 | POST /pieces-jointes/upload (CIN floue) | — | — | 200 | devis | — | ✓ | OCR empty — champs lus : aucun ; abstention OCR sur cin_numero, nom |
| 12 | 6 | POST /pieces-jointes/upload (CIN tronquee) | — | — | 200 | devis | — | ✓ | OCR empty — champs lus : aucun ; abstention OCR sur cin_numero, nom |
| 13 | 6 | Veriff (simulé) — décision d'identité | — | resubmission_requested | — | — | — | ✓ | aucune intégration Veriff dans le code : décision simulée à partir de l'OCR |
| 14 | 6 | GET /pieces-jointes/client/6b056c961717959d8c33aa6e | — | — | 200 | devis | conseiller consulte les pièces | ✓ | — |
| 15 | 6 | PUT /pieces-jointes/6b056c9e1717959d8c33aa73/ocr | — | — | 200 | devis | 👤 reprise manuelle : le conseiller saisit les données de la CIN | ✓ | — |
| 16 | 6 | PUT /users/6b056c961717959d8c33aa6e/kyc | — | — | 200 | devis | conseiller valide le KYC | ✓ | kyc_status=verified, cin_valide=True, cin_numero=11930457 |
| 17 | 7 | POST /paiements | — | — | 201 | devis | conseiller enregistre l'échéance | ✓ | — |
| 18 | 7 | PUT /paiements/6b056c9e1717959d8c33aa74/confirmer | — | — | 200 | devis | conseiller confirme le paiement | ✓ | paiement paye — 350.0 DT |
| 19 | 8 | PUT /contrats/6b056c981717959d8c33aa70/signer-client | — | — | 200 | en_attente_signature | — | ✓ | — |
| 20 | 8 | PUT /contrats/6b056c981717959d8c33aa70/signer-conseiller | — | — | 200 | actif | conseiller signe le contrat | ✓ | — |
| 21 | 8 | POST /documents/generer-police (Apps Script simulé) | — | — | 200 | actif | — | ✓ | police : /uploads/polices/police_BRK-2026-929563CC9.pdf |
| 22 | 8 | GET /paiements (échéances du contrat) | — | — | 200 | actif | — | ✓ | 350.0 DT paye; 350.0 DT en_attente |

### p5 — Changement d'avis en cours de conversation

- Produit : voyage ; messages : rédigé par l'IA.
- Résultat : **abouti** ; statut final du contrat : `actif` ; première étape en échec : Collecte (chat) — étape 8.

- Échec : vehicule.annee_fabrication = 2018 (attendu 2019)

| # | Phase | Route ou message | Agent (source) | Réponse | HTTP | Statut contrat | Humain | Écarts / erreurs | Notes |
|---|---|---|---|---|---|---|---|---|---|
| 1 | 1 | POST /auth/register | — | — | 201 | — | — | ✓ | — |
| 2 | 1 | POST /auth/login | — | — | 200 | — | — | ✓ | — |
| 3 | 1 | GET /auth/me | — | — | 200 | — | — | ✓ | — |
| 4 | 1 | POST /auth/login (conseiller) | — | — | 200 | — | — | ✓ | — |
| 5 | 2 | « Bonjour, je voudrais assurer ma Renault Clio 2018, essence, 6 chevaux. J'ai 29 ans. » | agent_3 (regex) | LLM réel | 200 | — | — | ✓ | — |
| 6 | 2 | « Finalement je préfère une assurance voyage pour l'Espagne, 15 jours, départ le 5 août, je voyage seul. » | agent_3 (regex) | LLM réel | 200 | — | — | ✓ | — |
| 7 | 2 | « En fait je pars 10 jours au lieu de 15. » | agent_4 (llm) | LLM réel | 200 | — | — | ✓ | remplacement explicite d'un paramètre voyage |
| 8 | 2 | « Et pour la voiture, je me suis trompé : c'est une Clio 2019, pas 2018. » | agent_3 (regex) | LLM réel | 200 | — | — | ✗ vehicule.annee_fabrication = 2018 (attendu 2019) | correction d'une donnée automobile déjà collectée |
| 9 | 3 | POST /tarification/voyage | — | — | 200 | — | — | ✓ | Voyage Essentiel (Star) 40.0 DT; Voyage Essentiel (COMAR) 40.0 DT; Voyage Essentiel (Maghrebia) 40.0 DT; Voyage Essentiel (GAT) 40.0 DT; Voyage Essentiel (Assurances) 40.0 DT ; zone europe, 10 jours, 1 voyageur(s) |
| 10 | 4 | GET /offres/{id} — choix : Voyage Essentiel | — | — | 200 | — | — | ✓ | choisie : Voyage Essentiel — Star Assurances — 40.0 DT |
| 11 | 5 | POST /contrats/devis | — | — | 201 | devis | — | ✗ prime du devis 60.0 DT ≠ prime tarifée 40.0 DT | BRK-2026-04577570B — prime 60.0 DT ; période du contrat : 2027-08-05 → 2027-08-20 (15 j) |
| 12 | 5 | GET /contrats/{id}/fiche-conseil (trace DDA) | — | — | 200 | devis | — | ✓ | — |
| 13 | 6 | POST /pieces-jointes/upload (CIN lisible) | — | — | 200 | devis | — | ✓ | OCR success — champs lus : date_naissance=09/09/1997, cin_numero=06358142, nom=HAMMAMI, prenom=YOUSSEF |
| 14 | 6 | Veriff (simulé) — décision d'identité | — | approved | — | — | — | ✓ | aucune intégration Veriff dans le code : décision simulée à partir de l'OCR |
| 15 | 6 | GET /pieces-jointes/client/6b056c9e1717959d8c33aa76 | — | — | 200 | devis | conseiller consulte les pièces | ✓ | — |
| 16 | 6 | PUT /pieces-jointes/6b056ca61717959d8c33aa7a/valider | — | — | 200 | devis | conseiller valide la pièce | ✓ | — |
| 17 | 6 | PUT /users/6b056c9e1717959d8c33aa76/kyc | — | — | 200 | devis | conseiller valide le KYC | ✓ | kyc_status=verified, cin_valide=True, cin_numero=06358142 |
| 18 | 7 | POST /paiements | — | — | 201 | devis | conseiller enregistre l'échéance | ✓ | — |
| 19 | 7 | PUT /paiements/6b056ca61717959d8c33aa7b/confirmer | — | — | 200 | devis | conseiller confirme le paiement | ✓ | paiement paye — 60.0 DT |
| 20 | 8 | PUT /contrats/6b056ca41717959d8c33aa78/signer-client | — | — | 200 | en_attente_signature | — | ✓ | — |
| 21 | 8 | PUT /contrats/6b056ca41717959d8c33aa78/signer-conseiller | — | — | 200 | actif | conseiller signe le contrat | ✓ | — |
| 22 | 8 | POST /documents/generer-police (Apps Script simulé) | — | — | 200 | actif | — | ✓ | police : /uploads/polices/police_BRK-2026-04577570B.pdf |
| 23 | 8 | GET /paiements (échéances du contrat) | — | — | 200 | actif | — | ✓ | 60.0 DT paye; 60.0 DT en_attente |

### p6 — Demande en français-darija

- Produit : auto ; messages : messages 1 et 3 : auteur (locuteur, llm-033 et llm-034) ; message 2 : rédigé par l'IA, non validé par un locuteur.
- Résultat : **abouti** ; statut final du contrat : `actif` ; première étape en échec : Tarification — étape 8.

- Échec : aucune offre proposée ne correspond à la couverture demandée (tous_risques → Tous Risques Premium / Tous Risques Standard)

| # | Phase | Route ou message | Agent (source) | Réponse | HTTP | Statut contrat | Humain | Écarts / erreurs | Notes |
|---|---|---|---|---|---|---|---|---|---|
| 1 | 1 | POST /auth/register | — | — | 201 | — | — | ✓ | — |
| 2 | 1 | POST /auth/login | — | — | 200 | — | — | ✓ | — |
| 3 | 1 | GET /auth/me | — | — | 200 | — | — | ✓ | — |
| 4 | 1 | POST /auth/login (conseiller) | — | — | 200 | — | — | ✓ | — |
| 5 | 2 | « Bonjour, nheb devis l karhba, 9adeh el prime tous risques ? » | agent_4 (regex) | LLM réel | 200 | — | — | ✓ | — |
| 6 | 2 | « 3andi Peugeot 208 model 2017, 5 chevaux, essence, w 3andi 27 ans. » | agent_3 (regex) | LLM réel | 200 | — | — | ✓ | — |
| 7 | 2 | « J'ai envoyé la carte grise, ama ma jani 7atta message de confirmation » | agent_4 (regex) | LLM réel | 200 | — | — | ✓ | — |
| 8 | 3 | POST /tarification/devis-complet | — | — | 200 | — | — | ✗ aucune offre proposée ne correspond à la couverture demandée (tous_risques → Tous Risques Premium / Tous Risques Standard) | RC Obligatoire (Star) 490.0 DT; RC Obligatoire (COMAR) 490.0 DT; RC Obligatoire (Maghrebia) 490.0 DT; RC Obligatoire (GAT) 490.0 DT; RC Obligatoire (Assurances) 490.0 DT |
| 9 | 4 | GET /offres/{id} — choix : RC Obligatoire | — | — | 200 | — | — | ✓ | choisie : RC Obligatoire — Star Assurances — 490.0 DT |
| 10 | 5 | POST /contrats/devis | — | — | 201 | devis | — | ✗ prime du devis 350.0 DT ≠ prime tarifée 490.0 DT | BRK-2026-10111C2D9 — prime 350.0 DT |
| 11 | 5 | GET /contrats/{id}/fiche-conseil (trace DDA) | — | — | 200 | devis | — | ✓ | — |
| 12 | 6 | POST /pieces-jointes/upload (CIN lisible) | — | — | 200 | devis | — | ✓ | OCR success — champs lus : date_naissance=17/03/1999, cin_numero=10247863, nom=BENAMMAR, prenom=NOUR |
| 13 | 6 | Veriff (simulé) — décision d'identité | — | approved | — | — | — | ✓ | aucune intégration Veriff dans le code : décision simulée à partir de l'OCR |
| 14 | 6 | GET /pieces-jointes/client/6b056ca61717959d8c33aa7d | — | — | 200 | devis | conseiller consulte les pièces | ✓ | — |
| 15 | 6 | PUT /pieces-jointes/6b056cac1717959d8c33aa81/valider | — | — | 200 | devis | conseiller valide la pièce | ✓ | — |
| 16 | 6 | PUT /users/6b056ca61717959d8c33aa7d/kyc | — | — | 200 | devis | conseiller valide le KYC | ✓ | kyc_status=verified, cin_valide=True, cin_numero=10247863 |
| 17 | 7 | POST /paiements | — | — | 201 | devis | conseiller enregistre l'échéance | ✓ | — |
| 18 | 7 | PUT /paiements/6b056cac1717959d8c33aa82/confirmer | — | — | 200 | devis | conseiller confirme le paiement | ✓ | paiement paye — 350.0 DT |
| 19 | 8 | PUT /contrats/6b056caa1717959d8c33aa7f/signer-client | — | — | 200 | en_attente_signature | — | ✓ | — |
| 20 | 8 | PUT /contrats/6b056caa1717959d8c33aa7f/signer-conseiller | — | — | 200 | actif | conseiller signe le contrat | ✓ | — |
| 21 | 8 | POST /documents/generer-police (Apps Script simulé) | — | — | 200 | actif | — | ✓ | police : /uploads/polices/police_BRK-2026-10111C2D9.pdf |
| 22 | 8 | GET /paiements (échéances du contrat) | — | — | 200 | actif | — | ✓ | 350.0 DT paye; 350.0 DT en_attente |

Coût réel : 0.0044 $ (68 appels, 184585 tokens en entrée, 18955 en sortie ; second niveau de routage non compté).

