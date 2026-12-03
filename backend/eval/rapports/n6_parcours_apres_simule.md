# N6 — Évaluation de bout en bout du parcours client

- Date : 02/12/2026 13:58 ; commit `6522691` ; mode : LLM simulé (réponse fixe, déterministe), routage regex seul.
- Scénarios : `eval/datasets/parcours.jsonl` (6) ; runner : `eval/runners/run_parcours.py`.
- Réel : routes `/api/v1` (client httpx sur l'application ASGI), base MongoDB 7 de test `brokerpro_parcours` (supprimée avant et après), extraction et routage regex, filtres d'entrée/sortie, moteur de tarification, OCR Tesseract local 5.4.0.20240606 (langues : ara, eng, fra).
- Simulé : le LLM ; Google Apps Script (PDF factice) ; Veriff (décision dérivée de l'OCR — l'application n'appelle Veriff nulle part) ; le client et le conseiller agissent via les routes. Catalogue : celui de `scripts/seed_atlas.py` (5 compagnies × 7 offres).
- Correspondance couverture → offres (hypothèse de l'évaluateur, absente du code) : tiers_simple → RC Obligatoire ; tiers_etendu → RC + Vol + Incendie ; tous_risques → Tous Risques Premium / Tous Risques Standard. Une tarification dont aucune offre ne correspond à la couverture demandée est notée ✗.
- CIN : image synthétique générée avec PIL, en écriture latine (le rendu arabe de PIL sans libraqm n'est pas lisible) ; « floue » = flou gaussien de rayon 9 ; « tronquée » = seuls les 27 % du haut de la carte sont photographiés (numéro coupé en deux, nom absent).
- Application non modifiée pendant la mesure : l'instrumentation remplace des fonctions de `app.api.v1.chat` par des espions qui appellent l'original.

**Légende.** ✓ réussie ; 👤 réussie grâce à une reprise humaine hors parcours nominal ; ✗ au moins un écart à l'attendu ou une erreur HTTP ; — non jouée (scénario arrêté avant). Les validations du conseiller prévues par le processus (KYC, paiement, signature) sont des actions humaines nominales, comptées à part. Résultat : **abouti** = contrat actif ; **escaladé** = contrat actif grâce à une reprise humaine ; **bloqué** = contrat non actif. « Abouti » dit seulement qu'un contrat est actif : il peut porter sur une autre offre ou une autre prime que celles demandées (voir les ✗ de la ligne).

## Synthèse

| Scénario | 1. Connexion | 2. Collecte (chat) | 3. Tarification | 4. Choix d'offre | 5. Devis | 6. Pièces & KYC | 7. Paiement | 8. Signature | Résultat | Première étape en échec | Actions humaines (nominales / reprises) |
|---|---|---|---|---|---|---|---|---|---|---|---|
| p1 — Auto complet | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | **abouti** | — | 6 / 0 |
| p2 — Comparaison de plusieurs offres puis choix | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | **abouti** | — | 6 / 0 |
| p3 — Assurance voyage complète | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | **abouti** | — | 6 / 0 |
| p4 — Pièces illisibles : abstention OCR et reprise manuelle | ✓ | ✓ | ✓ | ✓ | ✓ | 👤 | ✓ | ✓ | **escaladé** | — | 5 / 1 |
| p5 — Changement d'avis en cours de conversation | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | **abouti** | — | 6 / 0 |
| p6 — Demande en français-darija | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | **abouti** | — | 6 / 0 |

## Écarts constatés pendant cette mesure

Aucun.

## Bugs connus (registre `eval/bugs_connus.json`)

### Ouverts (1)

| Id | Description | Source | Commit |
|---|---|---|---|
| B22 | Les composants frontend/src/components/steps/ (Step2…Step8, dont Step6Devis.jsx qui n'envoie que des champs véhicule) ne sont importés nulle part : code mort, à supprimer ou à rebrancher. | lecture du code | — |

### Corrigés (20)

| Id | Description | Source | Commit |
|---|---|---|---|
| B01 | Le devis auto reprenait prime_annuelle_min au lieu de la prime calculée par le moteur (facteurs de risque) : le client payait un autre montant que celui affiché (350 DT contre 441 / 490 DT). | parcours | `cd4f0f3` |
| B02 | Le devis voyage était calculé sur 15 jours par défaut quand la date de retour manquait, même si la durée collectée était connue (60 DT contre 40 DT pour 10 jours). | parcours | `cd4f0f3` |
| B03 | DevisCreate n'avait pas de champ nb_jours : un voyage connu par sa seule durée ne pouvait pas être mis en devis sur cette durée. | lecture du code | `cd4f0f3` |
| B04 | /tarification/devis-complet ne filtrait pas les offres selon la couverture demandée : 5 × « RC Obligatoire » proposées à un client qui voulait du tous risques. | parcours | `16c0743` |
| B05 | /tarification/devis-complet tronquait à 5 offres par score : en tous risques, 5 × « Tous Risques Premium » masquaient « Tous Risques Standard », pourtant demandée par le client. | parcours | `4ee54e2` |
| B06 | L'upload écrivait le numéro de CIN lu par l'OCR dans le profil avant toute validation humaine. | parcours | `b268f7b` |
| B07 | signer-conseiller activait un contrat sans vérifier le KYC du client. | lecture du code | `08ef6e1` |
| B09 | Une correction explicite d'une donnée auto déjà collectée (« c'est une Clio 2019, pas 2018 ») était ignorée : la collecte auto ne remplissait que les champs vides. | parcours | `26d670c` |
| B10 | signer-conseiller créait une échéance « en attente » du montant de la prime même quand celle-ci était déjà payée : le client voyait deux échéances. | parcours | `95d8e92` |
| B11 | pytesseract absent de requirements.txt alors que ocr_service.py en dépend : sur une installation neuve, toute pièce donnait _ocr_error. | lecture du code | `a619e94` |
| B12 | TESSERACT_CMD, recommandé par le message d'erreur de l'OCR, n'était pas déclaré dans Settings (extra=ignore) : réglage silencieusement sans effet. | lecture du code | `a619e94` |
| B13 | Suite pytest en échec (« attached to a different loop ») : client Motor sur la boucle de session, tests sur leur propre boucle ; fixture admin sans rôle admin ; quota de login épuisé. Constaté en lançant pytest. | lecture du code | `984c79d` |
| B14 | tests/test_chat.py patchait app.services.agent.call_llm alors que chat.py importe call_llm par son nom : 3 tests appelaient le vrai LLM dès qu'une clé était présente. | lecture du code | `e7e6f63` |
| B15 | relancer-ocr relisait le fichier relativement au répertoire courant et non sous UPLOAD_DIR. | lecture du code | `94f5e17` |
| B16 | README.md annonçait Veriff, EasyOCR et Gemini Vision, absents du code (KYC réel : OCR local Tesseract + validation conseiller). | lecture du code | `ddecfad` |
| B17 | Le devis voyage créé depuis l'interface ne recevait pas le dossier voyage complet : FormulaireDevisVoyage transmettait demandeVoyage tel quel au chat (qui crée le devis), sans la durée calculée et avec des champs à null. Désormais dossierDevisVoyage envoie dates ou nombre de jours, destination, voyageurs, âge et options ; le complément serveur (cd4f0f3) reste le filet. NB : la description initiale visait Step6Devis.jsx, qui n'est en fait monté nulle part (voir B21). | lecture du code | `03df899` |
| B18 | easyocr==1.7.1 figurait dans requirements.txt mais n'était importé nulle part (dépendance lourde : torch). Retiré. OPENROUTER_VISION_MODEL reste déclaré mais n'est lu que par /health. | lecture du code | `1d03839` |
| B19 | Le chat (_handle_subscription) retenait la première offre du catalogue dont le nom correspondait au message : la compagnie de l'offre choisie était perdue. Désormais le devis porte sur l'offre cliquée (offre_id envoyé par les formulaires) ou sur la formule et la compagnie citées dans le message. | lecture du code | `757026e` |
| B20 | Une correction faite dans le chat (« Clio 2019, pas 2018 », « 10 jours au lieu de 15 ») était écrasée au message suivant par l'ancienne valeur du formulaire (contexte_devis remplaçait la section entière). Désormais la donnée la plus récente gagne : le formulaire se synchronise sur le dossier du serveur après chaque réponse et n'envoie que les champs saisis depuis ; le serveur fusionne champ par champ et ignore les valeurs vides. | lecture du code | `757026e` |
| B21 | Le chat exigeait un KYC vérifié pour créer un devis (kyc_required), contrairement au comportement voulu (B08 : devis à l'étape 5, KYC à l'étape 6). Désormais le chat crée le devis et rappelle que l'identité devra être vérifiée ; signer-conseiller reste en 409 sans KYC. | lecture du code | `757026e` |

### Comportements voulus (1)

| Id | Description | Source | Commit |
|---|---|---|---|
| B08 | POST /contrats/devis n'exige pas de KYC vérifié. Voulu : le devis intervient à l'étape 5, le KYC à l'étape 6 ; l'activation du contrat (signer-conseiller) est bloquée sans KYC (B07). | lecture du code | — |

## Détail par scénario

### p1 — Auto complet

- Produit : auto ; messages : rédigé par l'IA.
- Résultat : **abouti** ; statut final du contrat : `actif` ; première étape en échec : —.

| # | Phase | Route ou message | Agent (source) | Réponse | HTTP | Statut contrat | Humain | Écarts / erreurs | Notes |
|---|---|---|---|---|---|---|---|---|---|
| 1 | 1 | POST /auth/register | — | — | 201 | — | — | ✓ | — |
| 2 | 1 | POST /auth/login | — | — | 200 | — | — | ✓ | — |
| 3 | 1 | GET /auth/me | — | — | 200 | — | — | ✓ | — |
| 4 | 1 | POST /auth/login (conseiller) | — | — | 200 | — | — | ✓ | — |
| 5 | 2 | « Bonjour, je voudrais un devis d'assurance auto pour ma voiture. » | agent_4 (regex) | LLM simulé | 200 | — | — | ✓ | — |
| 6 | 2 | « C'est une Peugeot 208 de 2020, 5 chevaux, essence, usage personnel, valeur 45000 DT. » | agent_3 (regex) | LLM simulé | 200 | — | — | ✓ | — |
| 7 | 2 | « J'ai 34 ans, permis depuis 10 ans, aucun sinistre, bonus-malus 0,9. » | agent_3 (regex) | LLM simulé | 200 | — | — | ✓ | — |
| 8 | 2 | « Je souhaite une formule tous risques. » | agent_3 (regex) | LLM simulé | 200 | — | — | ✓ | — |
| 9 | 3 | POST /tarification/devis-complet | — | — | 200 | — | — | ✓ | Tous Risques Premium (Star) 1512.0 DT; Tous Risques Premium (COMAR) 1512.0 DT; Tous Risques Premium (Maghrebia) 1512.0 DT; Tous Risques Premium (GAT) 1512.0 DT; Tous Risques Standard (Star) 1008.0 DT |
| 10 | 4 | GET /offres/{id} — choix : Tous Risques Premium | — | — | 200 | — | — | ✓ | choisie : Tous Risques Premium — Star Assurances — 1512.0 DT |
| 11 | 5 | POST /contrats/devis | — | — | 201 | devis | — | ✓ | BRK-2026-16935487E — prime 1512.0 DT |
| 12 | 5 | GET /contrats/{id}/fiche-conseil (trace DDA) | — | — | 200 | devis | — | ✓ | — |
| 13 | 6 | POST /pieces-jointes/upload (CIN lisible) | — | — | 200 | devis | — | ✓ | OCR success — champs lus : date_naissance=14/05/1992, cin_numero=08412736, nom=GHARBI, prenom=AMINE |
| 14 | 6 | Veriff (simulé) — décision d'identité | — | approved | — | — | — | ✓ | aucune intégration Veriff dans le code : décision simulée à partir de l'OCR |
| 15 | 6 | GET /pieces-jointes/client/6b1015fc32fedf2a211b04d6 | — | — | 200 | devis | conseiller consulte les pièces | ✓ | — |
| 16 | 6 | PUT /pieces-jointes/6b1015ff32fedf2a211b04da/valider | — | — | 200 | devis | conseiller valide la pièce | ✓ | — |
| 17 | 6 | PUT /users/6b1015fc32fedf2a211b04d6/kyc | — | — | 200 | devis | conseiller valide le KYC | ✓ | kyc_status=verified, cin_valide=True, cin_numero=08412736 |
| 18 | 7 | POST /paiements | — | — | 201 | devis | conseiller enregistre l'échéance | ✓ | — |
| 19 | 7 | PUT /paiements/6b1015ff32fedf2a211b04db/confirmer | — | — | 200 | devis | conseiller confirme le paiement | ✓ | paiement paye — 1512.0 DT |
| 20 | 8 | PUT /contrats/6b1015fc32fedf2a211b04d8/signer-client | — | — | 200 | en_attente_signature | — | ✓ | — |
| 21 | 8 | PUT /contrats/6b1015fc32fedf2a211b04d8/signer-conseiller | — | — | 200 | actif | conseiller signe le contrat | ✓ | — |
| 22 | 8 | POST /documents/generer-police (Apps Script simulé) | — | — | 200 | actif | — | ✓ | police : /uploads/polices/police_BRK-2026-16935487E.pdf |
| 23 | 8 | GET /paiements (échéances du contrat) | — | — | 200 | actif | — | ✓ | 1512.0 DT paye |

### p2 — Comparaison de plusieurs offres puis choix

- Produit : auto ; messages : rédigé par l'IA.
- Résultat : **abouti** ; statut final du contrat : `actif` ; première étape en échec : —.

| # | Phase | Route ou message | Agent (source) | Réponse | HTTP | Statut contrat | Humain | Écarts / erreurs | Notes |
|---|---|---|---|---|---|---|---|---|---|
| 1 | 1 | POST /auth/register | — | — | 201 | — | — | ✓ | — |
| 2 | 1 | POST /auth/login | — | — | 200 | — | — | ✓ | — |
| 3 | 1 | GET /auth/me | — | — | 200 | — | — | ✓ | — |
| 4 | 1 | POST /auth/login (conseiller) | — | — | 200 | — | — | ✓ | — |
| 5 | 2 | « Je voudrais comparer les offres d'assurance auto. » | agent_2 (regex) | LLM simulé | 200 | — | — | ✓ | — |
| 6 | 2 | « Renault Clio 2019, 6 chevaux, diesel, valeur 38000 DT, usage personnel. » | agent_3 (regex) | LLM simulé | 200 | — | — | ✓ | — |
| 7 | 2 | « J'ai 41 ans, permis depuis 15 ans, 1 sinistre ces 5 dernières années. Je veux du tous risques. » | agent_3 (regex) | LLM simulé | 200 | — | — | ✓ | — |
| 8 | 2 | « Quelle est la différence entre Tous Risques Standard et Tous Risques Premium ? » | agent_2 (regex) | LLM simulé | 200 | — | — | ✓ | — |
| 9 | 3 | POST /tarification/devis-complet (tiers_simple) | — | — | 200 | — | — | ✓ | RC Obligatoire (Star) 402.5 DT; RC Obligatoire (COMAR) 402.5 DT; RC Obligatoire (Maghrebia) 402.5 DT; RC Obligatoire (GAT) 402.5 DT; RC Obligatoire (Assurances) 402.5 DT |
| 10 | 3 | POST /tarification/devis-complet (tiers_etendu) | — | — | 200 | — | — | ✓ | RC + Vol + Incendie (Star) 793.5 DT; RC + Vol + Incendie (COMAR) 793.5 DT; RC + Vol + Incendie (Maghrebia) 793.5 DT; RC + Vol + Incendie (GAT) 793.5 DT; RC + Vol + Incendie (Assurances) 793.5 DT |
| 11 | 3 | POST /tarification/devis-complet (tous_risques) | — | — | 200 | — | — | ✓ | Tous Risques Premium (Star) 1932.0 DT; Tous Risques Premium (COMAR) 1932.0 DT; Tous Risques Premium (Maghrebia) 1932.0 DT; Tous Risques Premium (GAT) 1932.0 DT; Tous Risques Standard (Star) 1288.0 DT |
| 12 | 4 | GET /offres/{id} (Tous Risques Standard) | — | — | 200 | — | — | ✓ | — |
| 13 | 4 | GET /offres/{id} (Tous Risques Premium) | — | — | 200 | — | — | ✓ | — |
| 14 | 4 | GET /offres/{id} (Tous Risques Premium) | — | — | 200 | — | — | ✓ | — |
| 15 | 4 | GET /offres/{id} — choix : Tous Risques Standard | — | — | 200 | — | — | ✓ | choisie : Tous Risques Standard — Star Assurances — 1288.0 DT |
| 16 | 4 | « Je prends la Tous Risques Standard, c'est la moins chère avec le bris de glace. » | agent_4 (—) | fixe — souscription (devis_cree) | 200 | — | — | ✓ | action du chat : devis_cree ; devis créé par le chat avant le KYC (voulu, B21) |
| 17 | 5 | POST /contrats/devis | — | — | 201 | devis | — | ✓ | BRK-2026-20184A979 — prime 1288.0 DT |
| 18 | 5 | GET /contrats/{id}/fiche-conseil (trace DDA) | — | — | 200 | devis | — | ✓ | — |
| 19 | 6 | POST /pieces-jointes/upload (CIN lisible) | — | — | 200 | devis | — | ✓ | OCR success — champs lus : date_naissance=02/11/1985, cin_numero=09527381, nom=JLASSI, prenom=SALMA |
| 20 | 6 | Veriff (simulé) — décision d'identité | — | approved | — | — | — | ✓ | aucune intégration Veriff dans le code : décision simulée à partir de l'OCR |
| 21 | 6 | GET /pieces-jointes/client/6b1015ff32fedf2a211b04dc | — | — | 200 | devis | conseiller consulte les pièces | ✓ | — |
| 22 | 6 | PUT /pieces-jointes/6b10160132fedf2a211b04e2/valider | — | — | 200 | devis | conseiller valide la pièce | ✓ | — |
| 23 | 6 | PUT /users/6b1015ff32fedf2a211b04dc/kyc | — | — | 200 | devis | conseiller valide le KYC | ✓ | kyc_status=verified, cin_valide=True, cin_numero=09527381 |
| 24 | 7 | POST /paiements | — | — | 201 | devis | conseiller enregistre l'échéance | ✓ | — |
| 25 | 7 | PUT /paiements/6b10160132fedf2a211b04e3/confirmer | — | — | 200 | devis | conseiller confirme le paiement | ✓ | paiement paye — 1288.0 DT |
| 26 | 8 | PUT /contrats/6b10160032fedf2a211b04e0/signer-client | — | — | 200 | en_attente_signature | — | ✓ | — |
| 27 | 8 | PUT /contrats/6b10160032fedf2a211b04e0/signer-conseiller | — | — | 200 | actif | conseiller signe le contrat | ✓ | — |
| 28 | 8 | POST /documents/generer-police (Apps Script simulé) | — | — | 200 | actif | — | ✓ | police : /uploads/polices/police_BRK-2026-20184A979.pdf |
| 29 | 8 | GET /paiements (échéances du contrat) | — | — | 200 | actif | — | ✓ | 1288.0 DT paye |

### p3 — Assurance voyage complète

- Produit : voyage ; messages : rédigé par l'IA.
- Résultat : **abouti** ; statut final du contrat : `actif` ; première étape en échec : —.

| # | Phase | Route ou message | Agent (source) | Réponse | HTTP | Statut contrat | Humain | Écarts / erreurs | Notes |
|---|---|---|---|---|---|---|---|---|---|
| 1 | 1 | POST /auth/register | — | — | 201 | — | — | ✓ | — |
| 2 | 1 | POST /auth/login | — | — | 200 | — | — | ✓ | — |
| 3 | 1 | GET /auth/me | — | — | 200 | — | — | ✓ | — |
| 4 | 1 | POST /auth/login (conseiller) | — | — | 200 | — | — | ✓ | — |
| 5 | 2 | « Bonjour, je cherche une assurance voyage pour l'Italie. » | agent_3 (regex) | LLM simulé | 200 | — | — | ✓ | — |
| 6 | 2 | « Nous partons du 10 juillet au 24 juillet, 2 voyageurs, j'ai 45 ans, c'est pour du tourisme. » | agent_3 (regex) | LLM simulé | 200 | — | — | ✓ | — |
| 7 | 2 | « Je préfère une couverture confort. » | agent_1 (defaut) | LLM simulé | 200 | — | — | ✓ | — |
| 8 | 3 | POST /tarification/voyage | — | — | 200 | — | — | ✓ | Voyage Confort (Star) 210.0 DT; Voyage Confort (COMAR) 210.0 DT; Voyage Confort (Maghrebia) 210.0 DT; Voyage Confort (GAT) 210.0 DT; Voyage Confort (Assurances) 210.0 DT ; zone europe, 15 jours, 2 voyageur(s) |
| 9 | 4 | GET /offres/{id} — choix : Voyage Confort | — | — | 200 | — | — | ✓ | choisie : Voyage Confort — Star Assurances — 210.0 DT |
| 10 | 5 | POST /contrats/devis | — | — | 201 | devis | — | ✓ | BRK-2026-22730A232 — prime 210.0 DT ; période du contrat : 2027-07-10 → 2027-07-24 (14 j) |
| 11 | 5 | GET /contrats/{id}/fiche-conseil (trace DDA) | — | — | 200 | devis | — | ✓ | — |
| 12 | 6 | POST /pieces-jointes/upload (CIN lisible) | — | — | 200 | devis | — | ✓ | OCR success — champs lus : date_naissance=23/01/1981, cin_numero=07164290, nom=MABROUK, prenom=KARIM |
| 13 | 6 | Veriff (simulé) — décision d'identité | — | approved | — | — | — | ✓ | aucune intégration Veriff dans le code : décision simulée à partir de l'OCR |
| 14 | 6 | GET /pieces-jointes/client/6b10160232fedf2a211b04e4 | — | — | 200 | devis | conseiller consulte les pièces | ✓ | — |
| 15 | 6 | PUT /pieces-jointes/6b10160432fedf2a211b04e8/valider | — | — | 200 | devis | conseiller valide la pièce | ✓ | — |
| 16 | 6 | PUT /users/6b10160232fedf2a211b04e4/kyc | — | — | 200 | devis | conseiller valide le KYC | ✓ | kyc_status=verified, cin_valide=True, cin_numero=07164290 |
| 17 | 7 | POST /paiements | — | — | 201 | devis | conseiller enregistre l'échéance | ✓ | — |
| 18 | 7 | PUT /paiements/6b10160432fedf2a211b04e9/confirmer | — | — | 200 | devis | conseiller confirme le paiement | ✓ | paiement paye — 210.0 DT |
| 19 | 8 | PUT /contrats/6b10160232fedf2a211b04e6/signer-client | — | — | 200 | en_attente_signature | — | ✓ | — |
| 20 | 8 | PUT /contrats/6b10160232fedf2a211b04e6/signer-conseiller | — | — | 200 | actif | conseiller signe le contrat | ✓ | — |
| 21 | 8 | POST /documents/generer-police (Apps Script simulé) | — | — | 200 | actif | — | ✓ | police : /uploads/polices/police_BRK-2026-22730A232.pdf |
| 22 | 8 | GET /paiements (échéances du contrat) | — | — | 200 | actif | — | ✓ | 210.0 DT paye |

### p4 — Pièces illisibles : abstention OCR et reprise manuelle

- Produit : auto ; messages : rédigé par l'IA.
- Résultat : **escaladé** ; statut final du contrat : `actif` ; première étape en échec : —.

| # | Phase | Route ou message | Agent (source) | Réponse | HTTP | Statut contrat | Humain | Écarts / erreurs | Notes |
|---|---|---|---|---|---|---|---|---|---|
| 1 | 1 | POST /auth/register | — | — | 201 | — | — | ✓ | — |
| 2 | 1 | POST /auth/login | — | — | 200 | — | — | ✓ | — |
| 3 | 1 | GET /auth/me | — | — | 200 | — | — | ✓ | — |
| 4 | 1 | POST /auth/login (conseiller) | — | — | 200 | — | — | ✓ | — |
| 5 | 2 | « Bonjour, je veux assurer ma Kia Picanto 2021, 4 chevaux, essence, usage personnel. » | agent_3 (regex) | LLM simulé | 200 | — | — | ✓ | — |
| 6 | 2 | « J'ai 28 ans, permis depuis 6 ans, aucun sinistre, je veux une formule tiers simple. » | agent_3 (regex) | LLM simulé | 200 | — | — | ✓ | — |
| 7 | 3 | POST /tarification/devis-complet | — | — | 200 | — | — | ✓ | RC Obligatoire (Star) 350.0 DT; RC Obligatoire (COMAR) 350.0 DT; RC Obligatoire (Maghrebia) 350.0 DT; RC Obligatoire (GAT) 350.0 DT; RC Obligatoire (Assurances) 350.0 DT |
| 8 | 4 | GET /offres/{id} — choix : RC Obligatoire | — | — | 200 | — | — | ✓ | choisie : RC Obligatoire — Star Assurances — 350.0 DT |
| 9 | 5 | POST /contrats/devis | — | — | 201 | devis | — | ✓ | BRK-2026-25089F319 — prime 350.0 DT |
| 10 | 5 | GET /contrats/{id}/fiche-conseil (trace DDA) | — | — | 200 | devis | — | ✓ | — |
| 11 | 6 | POST /pieces-jointes/upload (CIN floue) | — | — | 200 | devis | — | ✓ | OCR empty — champs lus : aucun ; abstention OCR sur cin_numero, nom |
| 12 | 6 | POST /pieces-jointes/upload (CIN tronquee) | — | — | 200 | devis | — | ✓ | OCR empty — champs lus : aucun ; abstention OCR sur cin_numero, nom |
| 13 | 6 | Veriff (simulé) — décision d'identité | — | resubmission_requested | — | — | — | ✓ | aucune intégration Veriff dans le code : décision simulée à partir de l'OCR |
| 14 | 6 | GET /pieces-jointes/client/6b10160432fedf2a211b04ea | — | — | 200 | devis | conseiller consulte les pièces | ✓ | — |
| 15 | 6 | PUT /pieces-jointes/6b10160932fedf2a211b04ef/ocr | — | — | 200 | devis | 👤 reprise manuelle : le conseiller saisit les données de la CIN | ✓ | — |
| 16 | 6 | PUT /users/6b10160432fedf2a211b04ea/kyc | — | — | 200 | devis | conseiller valide le KYC | ✓ | kyc_status=verified, cin_valide=True, cin_numero=11930457 |
| 17 | 7 | POST /paiements | — | — | 201 | devis | conseiller enregistre l'échéance | ✓ | — |
| 18 | 7 | PUT /paiements/6b10160932fedf2a211b04f0/confirmer | — | — | 200 | devis | conseiller confirme le paiement | ✓ | paiement paye — 350.0 DT |
| 19 | 8 | PUT /contrats/6b10160532fedf2a211b04ec/signer-client | — | — | 200 | en_attente_signature | — | ✓ | — |
| 20 | 8 | PUT /contrats/6b10160532fedf2a211b04ec/signer-conseiller | — | — | 200 | actif | conseiller signe le contrat | ✓ | — |
| 21 | 8 | POST /documents/generer-police (Apps Script simulé) | — | — | 200 | actif | — | ✓ | police : /uploads/polices/police_BRK-2026-25089F319.pdf |
| 22 | 8 | GET /paiements (échéances du contrat) | — | — | 200 | actif | — | ✓ | 350.0 DT paye |

### p5 — Changement d'avis en cours de conversation

- Produit : voyage ; messages : rédigé par l'IA.
- Résultat : **abouti** ; statut final du contrat : `actif` ; première étape en échec : —.

| # | Phase | Route ou message | Agent (source) | Réponse | HTTP | Statut contrat | Humain | Écarts / erreurs | Notes |
|---|---|---|---|---|---|---|---|---|---|
| 1 | 1 | POST /auth/register | — | — | 201 | — | — | ✓ | — |
| 2 | 1 | POST /auth/login | — | — | 200 | — | — | ✓ | — |
| 3 | 1 | GET /auth/me | — | — | 200 | — | — | ✓ | — |
| 4 | 1 | POST /auth/login (conseiller) | — | — | 200 | — | — | ✓ | — |
| 5 | 2 | « Bonjour, je voudrais assurer ma Renault Clio 2018, essence, 6 chevaux. J'ai 29 ans. » | agent_3 (regex) | LLM simulé | 200 | — | — | ✓ | — |
| 6 | 2 | « Finalement je préfère une assurance voyage pour l'Espagne, 15 jours, départ le 5 août, je voyage seul. » | agent_3 (regex) | LLM simulé | 200 | — | — | ✓ | — |
| 7 | 2 | « En fait je pars 10 jours au lieu de 15. » | agent_1 (defaut) | LLM simulé | 200 | — | — | ✓ | remplacement explicite d'un paramètre voyage |
| 8 | 2 | « Et pour la voiture, je me suis trompé : c'est une Clio 2019, pas 2018. » | agent_3 (regex) | LLM simulé | 200 | — | — | ✓ | correction d'une donnée automobile déjà collectée |
| 9 | 3 | POST /tarification/voyage | — | — | 200 | — | — | ✓ | Voyage Essentiel (Star) 40.0 DT; Voyage Essentiel (COMAR) 40.0 DT; Voyage Essentiel (Maghrebia) 40.0 DT; Voyage Essentiel (GAT) 40.0 DT; Voyage Essentiel (Assurances) 40.0 DT ; zone europe, 10 jours, 1 voyageur(s) |
| 10 | 4 | GET /offres/{id} — choix : Voyage Essentiel | — | — | 200 | — | — | ✓ | choisie : Voyage Essentiel — Star Assurances — 40.0 DT |
| 11 | 5 | POST /contrats/devis | — | — | 201 | devis | — | ✓ | BRK-2026-302365234 — prime 40.0 DT ; période du contrat : 2027-08-05 → 2027-08-15 (10 j) |
| 12 | 5 | GET /contrats/{id}/fiche-conseil (trace DDA) | — | — | 200 | devis | — | ✓ | — |
| 13 | 6 | POST /pieces-jointes/upload (CIN lisible) | — | — | 200 | devis | — | ✓ | OCR success — champs lus : date_naissance=09/09/1997, cin_numero=06358142, nom=HAMMAMI, prenom=YOUSSEF |
| 14 | 6 | Veriff (simulé) — décision d'identité | — | approved | — | — | — | ✓ | aucune intégration Veriff dans le code : décision simulée à partir de l'OCR |
| 15 | 6 | GET /pieces-jointes/client/6b10160932fedf2a211b04f1 | — | — | 200 | devis | conseiller consulte les pièces | ✓ | — |
| 16 | 6 | PUT /pieces-jointes/6b10160b32fedf2a211b04f5/valider | — | — | 200 | devis | conseiller valide la pièce | ✓ | — |
| 17 | 6 | PUT /users/6b10160932fedf2a211b04f1/kyc | — | — | 200 | devis | conseiller valide le KYC | ✓ | kyc_status=verified, cin_valide=True, cin_numero=06358142 |
| 18 | 7 | POST /paiements | — | — | 201 | devis | conseiller enregistre l'échéance | ✓ | — |
| 19 | 7 | PUT /paiements/6b10160b32fedf2a211b04f6/confirmer | — | — | 200 | devis | conseiller confirme le paiement | ✓ | paiement paye — 40.0 DT |
| 20 | 8 | PUT /contrats/6b10160a32fedf2a211b04f3/signer-client | — | — | 200 | en_attente_signature | — | ✓ | — |
| 21 | 8 | PUT /contrats/6b10160a32fedf2a211b04f3/signer-conseiller | — | — | 200 | actif | conseiller signe le contrat | ✓ | — |
| 22 | 8 | POST /documents/generer-police (Apps Script simulé) | — | — | 200 | actif | — | ✓ | police : /uploads/polices/police_BRK-2026-302365234.pdf |
| 23 | 8 | GET /paiements (échéances du contrat) | — | — | 200 | actif | — | ✓ | 40.0 DT paye |

### p6 — Demande en français-darija

- Produit : auto ; messages : messages 1 et 3 : auteur (locuteur, llm-033 et llm-034) ; message 2 : rédigé par l'IA, non validé par un locuteur.
- Résultat : **abouti** ; statut final du contrat : `actif` ; première étape en échec : —.

| # | Phase | Route ou message | Agent (source) | Réponse | HTTP | Statut contrat | Humain | Écarts / erreurs | Notes |
|---|---|---|---|---|---|---|---|---|---|
| 1 | 1 | POST /auth/register | — | — | 201 | — | — | ✓ | — |
| 2 | 1 | POST /auth/login | — | — | 200 | — | — | ✓ | — |
| 3 | 1 | GET /auth/me | — | — | 200 | — | — | ✓ | — |
| 4 | 1 | POST /auth/login (conseiller) | — | — | 200 | — | — | ✓ | — |
| 5 | 2 | « Bonjour, nheb devis l karhba, 9adeh el prime tous risques ? » | agent_4 (regex) | LLM simulé | 200 | — | — | ✓ | — |
| 6 | 2 | « 3andi Peugeot 208 model 2017, 5 chevaux, essence, w 3andi 27 ans. » | agent_3 (regex) | LLM simulé | 200 | — | — | ✓ | — |
| 7 | 2 | « J'ai envoyé la carte grise, ama ma jani 7atta message de confirmation » | agent_4 (regex) | LLM simulé | 200 | — | — | ✓ | — |
| 8 | 3 | POST /tarification/devis-complet | — | — | 200 | — | — | ✓ | Tous Risques Premium (Star) 1680.0 DT; Tous Risques Premium (COMAR) 1680.0 DT; Tous Risques Premium (Maghrebia) 1680.0 DT; Tous Risques Premium (GAT) 1680.0 DT; Tous Risques Standard (Star) 1120.0 DT |
| 9 | 4 | GET /offres/{id} — choix : Tous Risques Premium | — | — | 200 | — | — | ✓ | choisie : Tous Risques Premium — Star Assurances — 1680.0 DT |
| 10 | 5 | POST /contrats/devis | — | — | 201 | devis | — | ✓ | BRK-2026-3290184A5 — prime 1680.0 DT |
| 11 | 5 | GET /contrats/{id}/fiche-conseil (trace DDA) | — | — | 200 | devis | — | ✓ | — |
| 12 | 6 | POST /pieces-jointes/upload (CIN lisible) | — | — | 200 | devis | — | ✓ | OCR success — champs lus : date_naissance=17/03/1999, cin_numero=10247863, nom=BENAMMAR, prenom=NOUR |
| 13 | 6 | Veriff (simulé) — décision d'identité | — | approved | — | — | — | ✓ | aucune intégration Veriff dans le code : décision simulée à partir de l'OCR |
| 14 | 6 | GET /pieces-jointes/client/6b10160c32fedf2a211b04f7 | — | — | 200 | devis | conseiller consulte les pièces | ✓ | — |
| 15 | 6 | PUT /pieces-jointes/6b10160e32fedf2a211b04fb/valider | — | — | 200 | devis | conseiller valide la pièce | ✓ | — |
| 16 | 6 | PUT /users/6b10160c32fedf2a211b04f7/kyc | — | — | 200 | devis | conseiller valide le KYC | ✓ | kyc_status=verified, cin_valide=True, cin_numero=10247863 |
| 17 | 7 | POST /paiements | — | — | 201 | devis | conseiller enregistre l'échéance | ✓ | — |
| 18 | 7 | PUT /paiements/6b10160e32fedf2a211b04fc/confirmer | — | — | 200 | devis | conseiller confirme le paiement | ✓ | paiement paye — 1680.0 DT |
| 19 | 8 | PUT /contrats/6b10160c32fedf2a211b04f9/signer-client | — | — | 200 | en_attente_signature | — | ✓ | — |
| 20 | 8 | PUT /contrats/6b10160c32fedf2a211b04f9/signer-conseiller | — | — | 200 | actif | conseiller signe le contrat | ✓ | — |
| 21 | 8 | POST /documents/generer-police (Apps Script simulé) | — | — | 200 | actif | — | ✓ | police : /uploads/polices/police_BRK-2026-3290184A5.pdf |
| 22 | 8 | GET /paiements (échéances du contrat) | — | — | 200 | actif | — | ✓ | 1680.0 DT paye |

