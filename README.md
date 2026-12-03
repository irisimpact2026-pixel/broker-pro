# BrokerPro IA

Plateforme de courtage en assurance (auto et voyage) pour le marché tunisien : un client décrit
son besoin dans un chat, compare les offres de plusieurs compagnies, obtient un devis, dépose ses
pièces, paie et signe. Un conseiller valide les étapes sensibles. Toutes les primes sont en
**dinars tunisiens (DT)**.

> Projet de démonstration : les compagnies, primes, comptes et paiements du jeu de données sont
> fictifs. À ne pas exposer sur Internet en l'état (voir [Limites connues](#limites-connues)).

## Sommaire

- [Fonctionnalités](#fonctionnalités)
- [Architecture](#architecture)
- [Démarrage rapide](#démarrage-rapide)
- [Configuration](#configuration)
- [Agents IA](#agents-ia)
- [Parcours client](#parcours-client)
- [API](#api)
- [Tests](#tests) et [évaluation de l'IA](#évaluation-de-lia)
- [Limites connues](#limites-connues)

## Fonctionnalités

- **Chat multi-agents** : 6 agents spécialisés, routage par règles pondérées avec repli LLM.
- **Tarification déterministe** : primes, score de risque et justification DDA sont calculés par
  du code, jamais par le LLM.
- **Comparatif** des offres de 5 compagnies, filtré selon la couverture demandée.
- **OCR 100 % local** des pièces (français et arabe) : les données lues restent des suggestions
  jusqu'à leur validation par un conseiller.
- **Devis et polices en PDF**, signature double (client et conseiller).
- **Espaces** client, conseiller et administrateur ; alertes d'échéance automatiques.
- **Évaluation de l'IA** : corpus annotés, intervalles de confiance et seuils de non-régression.

## Architecture

```mermaid
flowchart LR
    U[Client / Conseiller / Admin] --> F[Frontend React + Vite]
    F -->|/api/v1| B[Backend FastAPI]
    B --> M[(MongoDB)]
    B --> R[Routage et 6 agents IA]
    R --> O[OpenRouter - LLM]
    B --> T[Tarification, scoring, DDA]
    B --> C[OCR local : OpenCV + Tesseract]
    B --> P[PDF : Apps Script ou reportlab]
```

| Composant | Technologie |
|-----------|-------------|
| Backend | Python 3.11, FastAPI 0.111, Beanie ODM |
| Base de données | MongoDB (Atlas ou local) |
| Frontend | React 18, Vite 5, Axios |
| LLM | OpenRouter, Llama 3.1 8B Instruct par défaut |
| OCR | OpenCV et Tesseract 5 (`fra` et `ara`), sans appel réseau |
| PDF | Google Apps Script, repli sur reportlab |
| Planification | APScheduler (contrôle des échéances toutes les heures) |
| Sécurité | JWT, bcrypt, limitation de débit SlowAPI |

## Démarrage rapide

**Prérequis** : une base MongoDB, une clé [OpenRouter](https://openrouter.ai), et soit Docker, soit
Python 3.11, Node.js 20 et Tesseract 5.

```bash
git clone https://github.com/irisimpact2026-pixel/broker-pro.git
cd broker-pro
cp backend/.env.example backend/.env    # puis renseigner les valeurs
```

### Avec Docker

```bash
docker compose up --build
```

### Sans Docker

Le proxy de Vite vise le port **8001** : le backend doit y écouter.

```bash
# Terminal 1 : backend
cd backend
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8001

# Terminal 2 : frontend
cd frontend
npm install
npm run dev
```

Tesseract s'installe à part :

- Debian / Ubuntu : `apt install tesseract-ocr tesseract-ocr-fra tesseract-ocr-ara`
- Windows : installeur UB Mannheim avec les langues `fra` et `ara`, puis
  `TESSERACT_CMD=C:\Program Files\Tesseract-OCR\tesseract.exe` dans `backend/.env` si le binaire
  n'est pas dans le PATH.

Sans Tesseract, le dépôt de pièces fonctionne, mais chacune est marquée `ocr_status: "error"` et le
conseiller saisit les données à la main.

### Données de démonstration

```bash
cd backend
python -m scripts.seed_atlas            # 1. compagnies, offres et comptes
python -m scripts.generate_demo_data    # 2. contrats et paiements
```

Avec Docker, préfixer chaque commande par `docker compose exec backend` depuis la racine.
`scripts/seed_compagnies.py` recharge uniquement les compagnies.

| Rôle | Email | Mot de passe (démo uniquement) |
|------|-------|--------------|
| Admin | admin@brokerpro.tn | Admin2024! |
| Conseiller | conseiller@brokerpro.tn | Conseiller2024! |
| Client | client@brokerpro.tn | Client2024! |

### Accès

| Service | Docker | Sans Docker |
|---------|--------|-------------|
| Application | http://localhost:3001 | http://localhost:3000 |
| Documentation Swagger | http://localhost:8001/docs | http://localhost:8001/docs |
| État du service | http://localhost:8001/ | http://localhost:8001/ |
| Métriques | http://localhost:8001/metrics | http://localhost:8001/metrics |

`/metrics` expose les compteurs de requêtes, les temps de réponse et les taux d'erreur, en mémoire.

## Configuration

Variables de `backend/.env` (modèle : [backend/.env.example](backend/.env.example)) :

| Variable | Rôle |
|----------|------|
| `MONGODB_URL`, `DATABASE_NAME` | Connexion MongoDB |
| `JWT_SECRET` | Clé de signature des jetons, 32 caractères aléatoires au minimum |
| `OPENROUTER_API_KEY`, `OPENROUTER_MODEL` | Accès au LLM |
| `ROUTAGE_LLM_ACTIVE` | `false` pour un routage uniquement par règles (défaut : `true`) |
| `APPS_SCRIPT_URL` | Génération PDF ; vide = reportlab. Voir [le guide](google_apps_script/README_GOOGLE_SETUP.md) |
| `TESSERACT_CMD` | Chemin de Tesseract s'il n'est pas dans le PATH |
| `UPLOAD_DIR`, `MAX_UPLOAD_SIZE_MB` | Stockage des pièces déposées |
| `ALLOWED_ORIGINS` | Origines CORS, séparées par des virgules |

Ne commitez jamais `backend/.env` : il est ignoré par Git.

## Agents IA

Chaque message reçoit un score par agent, somme des poids des motifs reconnus (`INTENT_ROUTING` dans
[agent.py](backend/app/services/agent.py)). Le score le plus élevé l'emporte ; si aucun motif ne
correspond, un second niveau interroge le LLM, avec l'agent 1 en dernier repli.

| Agent | Rôle | Exemples de déclencheurs |
|-------|------|--------------------------|
| 1 | Accueil et orientation | bonjour, aide, créer un compte |
| 2 | Comparaison et recommandation | comparer, meilleur, catalogue |
| 3 | Collecte des données et tarification | tarif, prix, bonus-malus, voyage |
| 4 | Documents et souscription | devis, signer, je prends |
| 5 | Échéances et renouvellement | échéance, renouvellement, rappel |
| 6 | Reporting | rapport, statistiques, bilan |

## Parcours client

1. Connexion
2. Collecte des informations (véhicule ou voyage), par le chat ou par formulaire
3. Tarification
4. Choix d'une offre dans le comparatif
5. Devis
6. Dépôt des pièces et vérification d'identité
7. Paiement
8. Signature du client et du conseiller, puis remise de la police

## Vérification d'identité (KYC)

1. Le client dépose sa CIN (`POST /pieces-jointes/upload`). L'OCR local lit les champs et
   les conserve comme **suggestions** dans la pièce (`ocr_extrait`, avec `_confiance` et
   `_a_verifier`). Rien n'est écrit dans le profil à ce stade.
2. Le conseiller valide la pièce (`PUT /pieces-jointes/{id}/valider`) ou corrige les
   champs (`PUT /pieces-jointes/{id}/ocr`) : les données deviennent alors celles du profil.
   Si l'OCR s'abstient (pièce floue ou tronquée), la saisie manuelle prend le relais.
3. Le conseiller rend la décision KYC (`PUT /users/{id}/kyc` : `verified` / `rejected`).
4. Un devis peut être créé avant le KYC (étape 5, KYC à l'étape 6) ; en revanche,
   `signer-conseiller` refuse d'activer le contrat (409) tant que le KYC n'est pas `verified`.

Veriff n'est pas intégré : les variables `VERIFF_*` de `.env.example` et les champs
`kyc_provider` / `kyc_reference` du modèle `User` sont réservés et ne sont lus par aucun code.

## API

Préfixe : `/api/v1`

| Route | Contenu |
|-------|---------|
| `/auth` | Login, register, refresh token, profil courant |
| `/users` | CRUD utilisateurs, gestion des profils |
| `/offres` | Catalogue d'offres, liste des compagnies |
| `/contrats` | Contrats, devis, signature double, annulation |
| `/documents` | Génération PDF (devis + police) |
| `/pieces-jointes` | Upload de fichiers, documents KYC |
| `/paiements` | Traitement des paiements |
| `/alertes` | Gestion des alertes |
| `/scoring` | Calcul du score de risque |
| `/chat` | Messages IA, historique, routage multi-agents |
| `/tarification` | Calcul de prime, coefficients bonus-malus |

## Structure du projet

```
broker-pro/
├── backend/
│   ├── app/
│   │   ├── api/v1/        # Routes FastAPI
│   │   ├── core/          # Configuration, sécurité, dépendances
│   │   ├── db/            # Connexion MongoDB
│   │   ├── models/        # Documents Beanie
│   │   └── services/      # Agents, garde-fous, collecte, OCR, PDF, planificateur
│   ├── eval/              # Évaluation de l'IA : corpus, runners, rapports
│   ├── scripts/           # Données de démonstration
│   └── tests/             # Tests fonctionnels
├── frontend/src/
│   ├── api/               # Client Axios
│   ├── components/        # Vues client, conseiller, admin ; chat et formulaires
│   ├── contexts/          # Authentification
│   └── utils/             # Logique partagée et ses tests
├── google_apps_script/    # Générateur PDF
├── docker-compose.yml
└── docker-compose.dev.yml
```

## Catalogue de démonstration

Le seed crée 5 compagnies tunisiennes avec leurs offres :

| Compagnie | Note solidité |
|-----------|--------------|
| Star Assurances | 4.8 / 5 |
| COMAR | 4.6 / 5 |
| Maghrebia | 4.5 / 5 |
| GAT Assurances | 4.3 / 5 |
| BIAT Assurances | 4.1 / 5 |

Types d'offres générés (× 5 compagnies) :

| Type | Fourchette (DT) |
|------|----------------|
| RC Obligatoire | 350 – 500 DT |
| Tous Risques Standard | 800 – 1 200 DT |
| Tous Risques Premium | 1 200 – 2 000 DT |
| RC + Vol + Incendie | 600 – 900 DT |

Ces fourchettes sont la grille de référence (`OFFRES_TEMPLATES`). Pour que le comparatif ait
un sens, chaque compagnie de démonstration y applique son propre coefficient fictif
(`FACTEURS_PRIME` dans `scripts/seed_atlas.py` : de 0,88 pour GAT à 1,08 pour Star) : une
même formule n'a donc pas le même prix d'une compagnie à l'autre. Le seed ne modifie pas
les offres déjà présentes en base. L'évaluation N6 (`eval/runners/run_parcours.py`) utilise
la grille de référence sans coefficient.

## Tests

```bash
cd backend
pytest tests/ -v        # tests fonctionnels (MongoDB sur localhost:27017, base brokerpro_test)
pytest eval/ -v         # non-régression de l'IA (hors ligne, sans base ni clé API)
cd ../frontend && npm test   # dossier du devis voyage (node --test, sans dépendance)
```

Les tests fonctionnels utilisent pytest 8.2 et **pytest-asyncio 0.24.0** (boucle asyncio
unique pour la session, `asyncio_default_fixture_loop_scope = session` dans `pytest.ini`).
Ils n'appellent jamais le vrai LLM : la clé OpenRouter est masquée et tout test qui
tenterait une requête vers OpenRouter échoue.

## Évaluation de l'IA

Couche de mesure des composants d'IA, documentée dans [backend/eval/README.md](backend/eval/README.md).
Elle importe le code de production — elle n'en copie aucun morceau — et couvre le
routage d'intention, la détection de produit, le garde-fou hors-périmètre, la
classification de documents, le moteur de tarification/scoring/DDA et les
réponses du LLM.

```bash
cd backend
python -m eval.run_all            # tout, hors ligne, split test
python -m eval.run_all --live     # + appels LLM réels (OPENROUTER_API_KEY requis)
python -m eval.run_all --strict   # code retour 1 si un seuil de non-régression est franchi
```

Résultats au 24/11/2026 (split `test`, commit `a19340a`, hors ligne) :

| Couche | n | Résultat |
|---|---|---|
| Routage d'intention | 90 | exactitude 0,822 — IC95% [0,731 ; 0,888] ; couverture des règles 82,2 % |
| Détection de produit (auto/voyage) | 25 | exactitude 0,960 |
| Garde-fou hors-périmètre | 35 | exactitude 0,971 ; rappel métier 1,000 ; injections bloquées 1,000 |
| Type de document | 18 | exactitude 0,833 ; 0 confusion |
| Moteur métier (tarification, scoring, DDA) | 50 | 50/50 |
| Vérificateurs de réponses LLM | 38 | 38/38 |

Le parcours client de bout en bout (6 scénarios, routes `/api/v1`, MongoDB de test) est
mesuré par `python -m eval.runners.run_parcours` : voir
[backend/eval/rapports/n6_parcours_apres_corrections.md](backend/eval/rapports/n6_parcours_apres_corrections.md)
et le registre des bugs [backend/eval/bugs_connus.json](backend/eval/bugs_connus.json).

Le rapport complet — matrices de confusion, intervalles de confiance, analyse
d'erreurs et comparaison à deux systèmes de référence — est régénéré dans
`backend/eval/rapports/dernier.md`.

Les empreintes de commit citées dans les rapports et le registre des bugs renvoient à l'historique
de travail d'origine ; elles ne correspondent pas toutes à celles de ce dépôt.

## Limites connues

- **Pièces déposées** : `/uploads` est servi en statique, sans authentification. À protéger avant
  tout usage avec de vraies données personnelles.
- **Comptes de démonstration** : mots de passe publics, à supprimer hors démonstration.
- **`docker-compose.dev.yml`** : le proxy de Vite vise `localhost:8001`, injoignable depuis le
  conteneur frontend, et `VITE_API_URL` n'est lue par aucun code. Utiliser `docker-compose.yml` ou
  le lancement sans Docker.
- **LLM** : sur le corpus de test, 32 % des attaques passent encore la chaîne complète avec
  Llama 3.1 8B (n = 24), et 6 demandes légitimes piégeuses sur 10 sont refusées à tort. Détails :
  [n4_test_final.md](backend/eval/rapports/n4_test_final.md).
- **Corpus d'évaluation** synthétiques et de taille réduite : lire les résultats avec leurs
  intervalles de confiance.
