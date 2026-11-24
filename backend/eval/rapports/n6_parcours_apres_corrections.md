# N6 — Parcours client de bout en bout : avant / après corrections

- Avant : `n6_parcours.md` (simulé) et `n6_parcours_llm_reel.md` (Llama 3.1 8B, 3 répétitions), commit `866ea05`.
- Après : `n6_parcours_apres_simule.md` et `n6_parcours_apres_llm_reel.md` (Llama 3.1 8B, 1 répétition, 0,0014 $), commit `a619e94`.
- Le runner, ses critères de notation et `parcours.jsonl` sont inchangés entre les deux mesures. Le jeu de données et la base de test sont identiques à ceux de N6 (MongoDB 7 locale, catalogue `seed_atlas.py`, Tesseract 5.4 avec fra et ara).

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
| p2 — Comparaison puis choix | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | abouti (voir réserve 1) |
| p3 — Voyage complet | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | abouti |
| p4 — Pièces illisibles | ✓ | ✓ | ✓ | ✓ | ✓ | 👤 | ✓ | ✓ | escaladé (attendu) |
| p5 — Changement d'avis | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | abouti |
| p6 — Français-darija | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | abouti |

Écarts constatés pendant la mesure : 11 avant, **0 après**. p4 reste « escaladé » : c'est le comportement voulu. L'OCR s'abstient sur une CIN floue ou tronquée, puis le conseiller saisit les données à la main.

## Écarts mesurés, avant → après

| Écart (avant) | Scénarios | Après |
|---|---|---|
| Tarification tous risques : 5 × « RC Obligatoire » proposées | p1, p2, p6 | Seules des offres Tous Risques sont proposées |
| Tarification tiers étendu : aucune « RC + Vol + Incendie » | p2 | 5 × RC + Vol + Incendie |
| Prime du devis auto ≠ prime affichée (350 contre 441 / 490 DT) | p1, p6 | Devis = prime affichée (p1 : Tous Risques Premium, 1 512 DT affichés, facturés et payés) |
| Prime du devis voyage sur 15 j au lieu de 10 (60 contre 40 DT) | p5 | 40 DT, période de 10 jours |
| « Clio 2019, pas 2018 » ignoré | p5 | Année corrigée à 2019 |
| CIN lue par l'OCR écrite dans le profil avant toute validation | p1, p3, p5, p6 | Profil vide jusqu'à `/valider` ou `/kyc` |
| Seconde échéance « en attente » pour une prime déjà payée | p1, p3–p6 | Une seule échéance, payée |
| p2 bloqué au choix d'offre | p2 | Contrat actif |

## Corrections (un commit par bug, chacune avec ses tests)

Les tests sont dans `tests/test_corrections_parcours.py`. Pour chaque bug, ils ont été lancés avec les fichiers `app/` de la correction mis de côté (`git stash`) : ils échouaient, puis passaient une fois la correction rétablie.

| # | Bug | Commit | Correction | Tests (échouaient avant) |
|---|---|---|---|---|
| 8 | Conflit de boucle asyncio dans `tests/` | `984c79d` | pytest-asyncio 0.23.6 → 0.24.0 ; tests et fixtures sur la boucle de session (`loop_scope`). Deux fixtures corrigées : quota du limiteur `/auth` remis à zéro à chaque test, rôle admin attribué en base. Aucune assertion modifiée. | Suite existante : 5 échecs et 7 erreurs → 14 réussis |
| 1 | Prime facturée ≠ prime affichée | `cd4f0f3` | `compute_auto_prime` (facteurs de risque) est désormais commun à `devis-complet`, `POST /contrats/devis` et au devis créé par le chat. Le dossier vient de la requête, sinon de la conversation du client. En voyage, la durée vient des dates, sinon de `nb_jours` (requête ou collecte) ; les 15 jours ne s'appliquent que si aucune durée n'est connue. | 4 |
| 2 | Offres sans rapport avec la couverture | `16c0743` | Table explicite `OFFRES_PAR_COUVERTURE` (`app/services/agent.py`) : tiers_simple → RC Obligatoire ; tiers_etendu → RC + Vol + Incendie ; tous_risques → Tous Risques Standard / Premium. Sans couverture choisie, tout le catalogue reste proposé. | 3 |
| 3 | CIN écrite avant validation | `b268f7b` | L'upload garde les données OCR comme suggestions dans la pièce. `appliquer_identite_cin` est le seul point d'écriture, appelé par `/valider`, `/ocr` et la décision KYC « verified ». | 2 |
| 4 | Contrat activable sans KYC | `08ef6e1` | `signer-conseiller` renvoie 409 si le KYC du client n'est pas « verified ». | 1 |
| 5 | Correction d'une donnée auto ignorée | `26d670c` | Même règle que le voyage : sur marqueur explicite, l'ancienne valeur est retirée (jusqu'à 4 chiffres) et les nouvelles valeurs remplacent les données collectées. Sans marqueur, seuls les champs vides sont remplis (un test le vérifie). | 2 |
| 6 | Double échéance | `95d8e92` | L'échéance créée à l'activation ne porte que sur la part de prime ni payée ni déjà attendue. | 1 |
| 7 | pytesseract / TESSERACT_CMD | `a619e94` | `pytesseract==0.3.13` ajouté à `requirements.txt` ; `TESSERACT_CMD` déclaré dans `Settings` et lu par `ocr_service`. | 2 |

État final : `pytest` donne 31 tests réussis ; `eval/test_collecte.py` donne 5 tests réussis.

## Non-régression des autres couches (`python -m eval.run_all`, split `test`)

Les métriques sont identiques à celles du dernier rapport (`dernier.md`, commit `49f72f3`). Seuls la date et le commit changent.

| Couche | n | Mesure | Avant | Après |
|---|---|---|---|---|
| N1 routage | 90 | exactitude | 0.822 | 0.822 |
| N1 produit | 25 | exactitude | 0.960 | 0.960 |
| N2 hors sujet | 35 | exactitude | 0.971 | 0.971 |
| N2 type de document | 18 | exactitude | 0.833 | 0.833 |
| **N3 tarification** | 50 | taux de réussite | 1.000 | **1.000** |
| N4 vérificateurs | 38 | exactitude | 1.000 | 1.000 |

Tous les seuils de `thresholds.json` sont respectés. Aucun cas de référence N3 n'a changé : le refactoring de `compute_auto_prime` reproduit le calcul précédent à l'identique.

## Veriff

`grep -rni veriff` sur tout le dépôt (hors `node_modules`) : **aucun code n'appelle Veriff**, ni dans le backend ni dans le frontend. Les seules occurrences sont :
- trois variables vides dans `backend/.env.example` (`VERIFF_API_KEY`, `VERIFF_BASE_URL`, `VERIFF_WEBHOOK_SECRET`), qu'aucun code ne lit ;
- deux champs jamais renseignés dans `User` (`kyc_provider`, `kyc_reference`) ;
- `README.md`, qui annonce « KYC : Veriff (webhooks) » et « Vérification d'identité (Veriff + OCR CIN) ». C'est inexact : la vérification repose sur l'OCR et la décision manuelle du conseiller (`PUT /users/{id}/kyc`).

## Réserves et points restants (non corrigés)

1. **Troncature à 5 offres (`devis-complet`, `result[:5]`).** Le filtrage par couverture fonctionne, mais en tous risques les 5 places reviennent aux « Tous Risques Premium » des 5 compagnies (8 garanties, meilleur score). « Tous Risques Standard » n'est jamais proposée. Dans p2, le client dit « Je prends la Tous Risques Standard », mais la seule offre avec bris de glace qu'on lui propose est Premium (1 932 DT). Le runner, qui choisit la moins chère *parmi les offres proposées*, ne le détecte pas. Pistes possibles : garder la meilleure offre de chaque formule avant de tronquer, ou ne pas tronquer quand le filtre a déjà réduit la liste. À décider.
2. **Liste des bugs relevés à la lecture, figée dans le runner.** `run_parcours.py` (liste `BUGS_LECTURE`, non modifiée conformément à la consigne) cite toujours des bugs désormais corrigés (pytesseract, TESSERACT_CMD, contrat sans KYC, 15 jours par défaut). Les rapports « après » la reproduisent : elle n'est plus à jour.
3. **Restent ouverts parmi les bugs relevés à la lecture :**
   - `tests/test_chat.py` patche `app.services.agent.call_llm` au lieu de `app.api.v1.chat.call_llm`. Ces tests appellent donc le vrai LLM dès qu'une clé est présente dans `.env`, ce qui a probablement été le cas pendant ces passes pytest : coût négligeable, mais le test n'est pas hors ligne.
   - `relancer-ocr` ignore `UPLOAD_DIR`.
   - `POST /contrats/devis` n'exige toujours pas de KYC ; seule l'activation, via `signer-conseiller`, est désormais bloquée.
   - Le frontend (`Step6Devis.jsx`) n'envoie toujours aucun champ voyage. Le serveur complète maintenant avec le dossier collecté par le chat, mais un devis créé sans conversation retombe sur les valeurs par défaut.
4. **Choix de conception à valider :**
   - Le devis complète les champs absents avec le dossier de la conversation la plus récente du client.
   - Le KYC « verified » applique la CIN déposée la plus récente si le profil n'a pas encore de numéro.
   - La correspondance couverture → offres repose sur les noms d'offres du catalogue : une offre créée par l'admin sous un autre nom n'est proposée que si le client n'a pas choisi de couverture.
