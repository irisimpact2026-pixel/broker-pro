# BrokerPro IA — Plateforme de Courtage en Assurance

SaaS multi-agents IA pour le marché tunisien. Toutes les primes sont en **DT (Dinars Tunisiens)**.

## Stack

| Composant | Technologie |
|-----------|-------------|
| Backend | FastAPI 0.111 + Beanie ODM (MongoDB Atlas) |
| Frontend | React 18 + Vite + CSS Glassmorphism |
| IA | 6 agents via OpenRouter (Llama 3.1 8B Instruct) |
| KYC | OCR local de la CIN (suggestions) + validation par un conseiller — Veriff **non intégré** |
| PDF | Google Apps Script (primaire) + reportlab (fallback) |
| OCR | 100 % local : OpenCV + Tesseract (fra + ara) via pytesseract — aucun appel réseau |
| Scheduler | APScheduler |
| Rate limiting | SlowAPI |

## Démarrage rapide

### 1. Configuration

```bash
cp backend/.env.example backend/.env
# Éditer backend/.env avec vos clés API
```

Variables obligatoires :
```env
MONGODB_URL=mongodb+srv://user:password@cluster.mongodb.net/brokerpro_v4
DATABASE_NAME=brokerpro_v4

JWT_SECRET=une-chaine-aleatoire-de-32-caracteres-minimum

OPENROUTER_API_KEY=sk-or-v1-...
OPENROUTER_MODEL=meta-llama/llama-3.1-8b-instruct

APPS_SCRIPT_URL=https://script.google.com/macros/s/YOUR_SCRIPT_ID/exec
```

Variables optionnelles :
```env
TESSERACT_CMD=          # chemin du binaire Tesseract s'il n'est pas dans le PATH
UPLOAD_DIR=./uploads
MAX_UPLOAD_SIZE_MB=5
ALLOWED_ORIGINS=http://localhost:3001,http://localhost:5173
ENVIRONMENT=development
```

### 2. Avec Docker (recommandé)

```bash
# Développement — hot-reload, ports 8000 / 3000
docker-compose -f docker-compose.dev.yml up --build

# Production — ports 8001 / 3001
docker-compose up --build
```

### 3. Sans Docker

**Backend :**
```bash
cd backend
pip install -r requirements.txt   # inclut pytesseract 0.3.13 et pytest-asyncio 0.24.0
uvicorn app.main:app --reload --port 8000
```

**OCR (Tesseract) :** `pytesseract` n'est qu'une interface ; le binaire Tesseract 5 doit être
installé sur la machine, avec les langues `fra` et `ara` :
- Debian/Ubuntu : `apt install tesseract-ocr tesseract-ocr-fra tesseract-ocr-ara`
- Windows : installeur UB Mannheim, puis `TESSERACT_CMD=C:\Program Files\Tesseract-OCR	esseract.exe`
  dans `backend/.env` si le binaire n'est pas dans le PATH.

Sans Tesseract, l'upload fonctionne mais chaque pièce est marquée `ocr_status: "error"` ;
le conseiller saisit alors les données à la main.

**Frontend :**
```bash
cd frontend
npm install
npm run dev
```

### 4. Seed des données démo

À exécuter dans l'ordre :

```bash
cd backend

# 1. Compagnies, offres et comptes démo (à lancer en premier)
python -m scripts.seed_atlas

# 2. Données transactionnelles — contrats, paiements
python -m scripts.generate_demo_data
```

> `seed_compagnies.py` est disponible pour réinitialiser uniquement les compagnies (non-destructif).

## Comptes démo

| Rôle | Email | Mot de passe |
|------|-------|--------------|
| Admin | admin@brokerpro.tn | Admin2024! |
| Conseiller | conseiller@brokerpro.tn | Conseiller2024! |
| Client | client@brokerpro.tn | Client2024! |

## Accès

| Service | URL |
|---------|-----|
| Frontend (dev) | http://localhost:3000 |
| API Swagger (dev) | http://localhost:8000/docs |
| Frontend (prod) | http://localhost:3001 |
| API (prod) | http://localhost:8001/docs |
| Health check | http://localhost:8000/health |

## Architecture des 6 agents IA

Le routage est basé sur des regex appliquées au message entrant (`INTENT_ROUTING` dans `backend/app/services/agent.py`).

| Agent | Déclencheurs | Rôle |
|-------|--------------|------|
| Agent 1 | salut, bonjour, aide, comment | Conseiller client — guide le workflow 8 étapes |
| Agent 2 | comparer, quelle offre, meilleur | Comparateur marché (conformité DDA) |
| Agent 3 | prime, tarif, combien, coût | Tarification et scoring risque |
| Agent 4 | devis, police, signer, documents | Génération de devis et gestion des contrats |
| Agent 5 | échéance, renouvellement, expir | Suivi proactif et relances (APScheduler) |
| Agent 6 | rapport, statistiques, bilan | Reporting (conseiller / admin) |

Chaque agent reçoit le contexte complet : profil client, catalogue d'offres, contrats, échéances, données de reporting et rôle utilisateur.

## Workflow client 8 étapes

| Étape | Composant | Description |
|-------|-----------|-------------|
| 1 | `ClientView` | Connexion et identification |
| 2 | `Step2VehiculeForm` | Collecte des informations véhicule |
| 3 | `Step3Tarification` | Sélection de la couverture et calcul de prime |
| 4 | `Step4Comparatif` | Comparaison des offres du marché |
| 5 | `Step5Devis` | Révision et validation du devis (PDF Google Apps Script) |
| 6 | `Step6KYC` | Vérification d'identité : OCR local de la CIN (suggestions), puis validation par le conseiller |
| 7 | `Step7Paiement` | Paiement de la prime |
| 8 | `Step8Contrat` | Signature double (client + conseiller) et remise de la police |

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

## Endpoints API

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
app4/
├── backend/
│   ├── app/
│   │   ├── api/v1/          # 12 sous-routeurs FastAPI
│   │   ├── core/            # Config, sécurité, dépendances
│   │   ├── db/              # Connexion MongoDB
│   │   ├── models/          # Schémas Beanie (schemas.py)
│   │   └── services/        # agent.py, ocr_service.py, pdf, kyc
│   ├── scripts/             # seed_atlas.py, generate_demo_data.py
│   ├── tests/               # Suite pytest
│   ├── Dockerfile
│   ├── requirements.txt
│   └── .env.example
├── frontend/
│   ├── src/
│   │   ├── components/      # 10 composants + steps/ (7 étapes)
│   │   ├── api/             # Client Axios (index.js)
│   │   ├── contexts/        # AuthContext
│   │   └── App.jsx          # Routage par rôle
│   ├── Dockerfile
│   └── nginx.conf
├── google_apps_script/
│   ├── Code.gs              # Générateur PDF par template
│   └── README_GOOGLE_SETUP.md
├── docker-compose.yml       # Production
└── docker-compose.dev.yml   # Développement
```

## Données de démonstration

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

## Configuration PDF (Google Apps Script)

Voir [google_apps_script/README_GOOGLE_SETUP.md](google_apps_script/README_GOOGLE_SETUP.md)

## Monitoring

Le backend expose des métriques en mémoire accessibles via l'endpoint `/health` :
- Uptime, compteurs de requêtes, temps de réponse (avg / min / max)
- Taux d'erreurs 4xx et 5xx séparés
- Top 10 des chemins les plus sollicités
