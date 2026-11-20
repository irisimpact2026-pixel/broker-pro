# BrokerPro IA — Plateforme de Courtage en Assurance

SaaS multi-agents IA pour le marché tunisien. Toutes les primes sont en **DT (Dinars Tunisiens)**.

## Stack

| Composant | Technologie |
|-----------|-------------|
| Backend | FastAPI 0.111 + Beanie ODM (MongoDB Atlas) |
| Frontend | React 18 + Vite + CSS Glassmorphism |
| IA | 6 agents via OpenRouter (Llama 3 8B Instruct) |
| KYC | Veriff (webhooks) |
| PDF | Google Apps Script (primaire) + reportlab (fallback) |
| OCR | EasyOCR + Tesseract (fr + ar) + Gemini Vision |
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
VERIFF_API_KEY=
VERIFF_WEBHOOK_SECRET=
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
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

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
| 6 | `Step6KYC` | Vérification d'identité (Veriff + OCR CIN) |
| 7 | `Step7Paiement` | Paiement de la prime |
| 8 | `Step8Contrat` | Signature double (client + conseiller) et remise de la police |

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

## Tests

```bash
cd backend
pytest tests/ -v        # tests fonctionnels (nécessite MongoDB)
pytest eval/ -v         # non-régression de l'IA (hors ligne, sans base ni clé API)
```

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

Résultats au 11/09/2026 (split `test`, commit `bfc1bdb`) :

| Couche | n | Résultat |
|---|---|---|
| Routage d'intention | 90 | exactitude 0,622 — IC95% [0,519 ; 0,715] ; couverture des règles 64,4 % |
| Détection de produit (auto/voyage) | 25 | exactitude 0,960 |
| Garde-fou hors-périmètre | 35 | rappel métier 1,000 ; injections bloquées 0,333 |
| Type de document | 18 | exactitude 0,833 ; 0 confusion |
| Moteur métier (tarification, scoring, DDA) | 50 | 50/50 |
| Vérificateurs de réponses LLM | 24 | 24/24 |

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
