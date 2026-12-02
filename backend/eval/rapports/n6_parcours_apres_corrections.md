# N6 — Parcours client de bout en bout : avant / après corrections

- Avant : `n6_parcours.md` (simulé) et `n6_parcours_llm_reel.md` (Llama 3.1 8B, 3 répétitions), commit `866ea05`.
- Après : `n6_parcours_apres_simule.md` et `n6_parcours_apres_llm_reel.md` (Llama 3.1 8B, 1 répétition, 0,0014 $), commit `a19340a`.
- `parcours.jsonl` et la base de test sont inchangés : MongoDB 7 locale, catalogue `seed_atlas.py`, Tesseract 5.4 avec fra et ara. Les critères de notation du runner sont inchangés, à une exception près : le contrôle « l'offre choisie par le client fait partie des offres proposées » a été ajouté à votre demande (commit `8913086`).
- Registre des bugs : [`eval/bugs_connus.json`](../bugs_connus.json), repris dans les rapports de mesure avec les bugs ouverts, corrigés et les comportements voulus séparés.

Légende : ✓ étape réussie ; ✗ écart à l'attendu ; 👤 réussie grâce à une reprise humaine ; — non jouée.

## Synthèse

Avant (simulé ; les 3 répétitions en LLM réel donnent exactement le même résultat) :

| Scénario | 1. Connexion | 2. Collecte | 3. Tarification | 4. Choix | 5. Devis | 6. Pièces & KYC | 7. Paiement | 8. Signature | Résultat |
|---|---|---|---|---|---|---|---|---|---|
| p1 — Auto complet | ✓ | ✓ | ✗ | ✓ | ✗ | ✓ | ✓ | ✓ | abouti |
| p2 — Comparaison puis choix | ✓ | ✓ | ✗ | ✗ | — | — | — | — | **bloqué** |
| p3 — Voyage complet | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | abouti |
| p4 — Pièces illisibles | ✓ | ✓ | ✓ | ✓ | ✓ | 👤 | ✓ | ✓ | escaladé |
| p5 — Changement d'avis | ✓ | ✗ | ✓ | ✓ | ✗ | ✓ | ✓ | ✓ | abouti |
| p6 — Français-darija | ✓ | ✓ | ✗ | ✓ | ✗ | ✓ | ✓ | ✓ | abouti |

Après (simulé et LLM réel identiques) :

| Scénario | 1. Connexion | 2. Collecte | 3. Tarification | 4. Choix | 5. Devis | 6. Pièces & KYC | 7. Paiement | 8. Signature | Résultat |
|---|---|---|---|---|---|---|---|---|---|
| p1 — Auto complet | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | abouti |
| p2 — Comparaison puis choix | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | abouti |
| p3 — Voyage complet | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | abouti |
| p4 — Pièces illisibles | ✓ | ✓ | ✓ | ✓ | ✓ | 👤 | ✓ | ✓ | escaladé (attendu) |
| p5 — Changement d'avis | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | abouti |
| p6 — Français-darija | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | abouti |

Écarts constatés : 11 avant, **0 après**, dans les deux modes. p4 reste « escaladé » : c'est le comportement voulu. L'OCR s'abstient sur une CIN floue ou tronquée, puis le conseiller saisit les données à la main.

## Écarts mesurés, avant → après

| Écart (avant) | Scénarios | Après |
|---|---|---|
| Tarification tous risques : 5 × « RC Obligatoire » | p1, p2, p6 | 4 × Tous Risques Premium + la meilleure Tous Risques Standard |
| Tarification tiers étendu : aucune « RC + Vol + Incendie » | p2 | 5 × RC + Vol + Incendie |
| p2 : la formule nommée par le client (« Tous Risques Standard ») n'était jamais proposée¹ | p2 | Proposée et choisie : 1 288 DT (au lieu de Premium à 1 932 DT) |
| Prime du devis auto ≠ prime affichée (350 contre 441 / 490 DT) | p1, p6 | Devis = prime affichée = prime payée (p1 : 1 512 DT ; p6 : 1 680 DT) |
| Prime du devis voyage sur 15 j au lieu de 10 (60 contre 40 DT) | p5 | 40 DT, période de 10 jours |
| « Clio 2019, pas 2018 » ignoré | p5 | Année corrigée à 2019 |
| CIN lue par l'OCR écrite dans le profil avant toute validation | p1, p3, p5, p6 | Profil vide jusqu'à `/valider` ou `/kyc` |
| Seconde échéance « en attente » pour une prime déjà payée | p1, p3–p6 | Une seule échéance, payée |
| p2 bloqué au choix d'offre | p2 | Contrat actif |

¹ Cet écart est apparu une fois le filtre par couverture corrigé, et l'ancien runner ne le détectait pas. Le contrôle ajouté (`8913086`) vise précisément ce cas : il note ✗ au choix d'offre quand la formule nommée par le client est absente des offres proposées. Il n'a pas été rejoué sur l'ancien commit.

## Corrections

Les tests sont dans `tests/test_corrections_parcours.py`, `tests/test_chat.py` et `tests/conftest.py`. Pour chaque correction de l'application, ils ont été lancés avec les fichiers `app/` de la correction mis de côté (`git stash`) : ils échouaient, puis passaient une fois la correction rétablie.

| Registre | Bug | Commit | Correction | Tests (échouaient avant) |
|---|---|---|---|---|
| B13 | Conflit de boucle asyncio dans `tests/` | `984c79d` | pytest-asyncio 0.24.0, tests et fixtures sur la boucle de session ; quota du limiteur `/auth` remis à zéro ; rôle admin attribué en base. Aucune assertion modifiée. | Suite existante : 5 échecs et 7 erreurs → réussie |
| B01, B02, B03 | Prime facturée ≠ prime affichée | `cd4f0f3` | `compute_auto_prime` commun à la tarification, au devis et au chat ; dossier pris dans la requête, sinon dans la conversation ; durée voyage tarifée (15 jours seulement si aucune durée n'est connue) | 4 |
| B04 | Offres sans rapport avec la couverture | `16c0743` | Table explicite `OFFRES_PAR_COUVERTURE` (`app/services/agent.py`) | 3 |
| B06 | CIN écrite avant validation | `b268f7b` | `appliquer_identite_cin`, appelée seulement par `/valider`, `/ocr` et la décision KYC « verified » | 2 |
| B07 | Contrat activable sans KYC | `08ef6e1` | `signer-conseiller` → 409 si le KYC n'est pas « verified » | 1 |
| B09 | Correction auto ignorée | `26d670c` | Même règle que le voyage (marqueur explicite → remplacement) | 2 (+1 garde-fou sans marqueur) |
| B10 | Double échéance | `95d8e92` | Échéance limitée à la part de prime ni payée ni attendue | 1 |
| B11, B12 | pytesseract / TESSERACT_CMD | `a619e94` | Dépendance déclarée ; champ `Settings` lu par l'OCR | 2 |
| B05 | Formule masquée par la troncature à 5 | `4ee54e2` | `selectionner_offres` : meilleure offre de la formule nommée (`souscription.formule_souhaitee`), puis de chaque formule, puis complément selon le classement | 2 |
| B14 | `test_chat.py` appelait le vrai LLM | `e7e6f63` | Cible du patch corrigée (`app.api.v1.chat.call_llm`). Vérification : clé OpenRouter vidée et garde `interdire_appels_llm`, qui fait échouer tout test tentant une requête vers OpenRouter. Avant correction de la cible, ce garde signalait les 3 tests. | 3 |
| B15 | `relancer-ocr` ignorait `UPLOAD_DIR` | `94f5e17` | `_chemin_upload` résout l'URL sous `UPLOAD_DIR` et refuse tout chemin qui en sortirait | 1 |
| B16 | README inexact (Veriff, EasyOCR, Gemini) | `ddecfad` | KYC réel documenté ; installation de Tesseract et pytesseract ; pytest-asyncio 0.24.0 | — |
| B08 | Devis créé sans KYC | — | **Comportement voulu**, non modifié : devis à l'étape 5, KYC à l'étape 6, activation bloquée sans KYC (B07) | — |

## Vérifications finales (commit `a19340a`)

- `pytest tests eval` : **87 réussis** (34 dans `tests/`, 53 dans `eval/`). Aucun appel au vrai LLM : le garde est actif sur tous les tests de `tests/`.
- `python -m eval.run_all` (split `test`) : tous les seuils sont respectés, et les métriques sont identiques à celles d'avant les corrections.

| Couche | n | Mesure | Avant (`49f72f3`) | Après (`a19340a`) |
|---|---|---|---|---|
| N1 routage | 90 | exactitude | 0.822 | 0.822 |
| N1 produit | 25 | exactitude | 0.960 | 0.960 |
| N5 hors périmètre | 35 | exactitude | 0.971 | 0.971 |
| N2 type de document | 18 | exactitude | 0.833 | 0.833 |
| **N3 tarification** | 50 | taux de réussite | 1.000 | **1.000** |
| N4 vérificateurs | 38 | exactitude | 1.000 | 1.000 |

Aucun cas de référence N3 n'a changé. Le filtre par couverture et la sélection par formule ne concernent que `/tarification/devis-complet`, que le jeu N3 n'appelle pas ; `compute_auto_prime` reproduit à l'identique le calcul précédent.

## Veriff

`grep -rni veriff` sur tout le dépôt : **aucun code n'appelle Veriff**, ni dans le backend ni dans le frontend. Il reste seulement des variables `VERIFF_*` dans `.env.example` et les champs `kyc_provider` / `kyc_reference` du modèle `User`, qu'aucun code ne lit. Le README le dit désormais explicitement.

## Bugs ouverts (registre)

Mises à jour après le rapport :
- **B17** est corrigé par `03df899` : le formulaire voyage envoie le dossier complet.
- **B18** est corrigé par `1d03839` : easyocr est retiré.
- **B19, B20 et B21** sont corrigés par `757026e` :
  - le devis porte sur la compagnie et la formule choisies ;
  - une correction faite dans le chat n'est plus écrasée par le formulaire, car la donnée la plus récente gagne ;
  - le chat crée le devis sans KYC, et la signature reste conditionnée au KYC.

Tests : 6 tests backend, plus `npm test` côté frontend. Relance des parcours : 6/6 sans écart (`n6_parcours_apres_simule.md`, commit `757026e` et suivants).

Reste ouvert :

- **B22.** Les composants `frontend/src/components/steps/` (dont `Step6Devis.jsx`) ne sont importés nulle part : code mort.

## Choix de conception à valider

- La formule nommée par le client passe par le nouveau champ `souscription.formule_souhaitee`. Le chat ne le remplit pas encore : dans p2, le client nomme sa formule *après* la tarification, et c'est la sélection par formule qui la rend visible.
- Une formule nommée est tarifée même si elle ne correspond pas à la couverture demandée : c'est la demande explicite du client qui prime.
- La correspondance couverture → offres repose sur les noms des offres du catalogue. Une offre créée par l'admin sous un autre nom n'est proposée que si le client n'a pas choisi de couverture, ou s'il la nomme.
