# BrokerPro — Plateforme de Courtage en Assurance

SaaS multi-agents IA pour le marché tunisien. Toutes les primes sont en **DT (Dinars Tunisiens)**.

## Stack

| Composant | Technologie |
|-----------|-------------|
| Backend | FastAPI + Beanie ODM (MongoDB) |
| Frontend | React 18 + Vite + CSS Glassmorphism |
| IA | LangChain + LiteLLM → OpenRouter |
| KYC | Veriff |
| PDF | Google Apps Script + fallback reportlab |
| Scheduler | APScheduler |
| OCR | easyocr + pytesseract |

## Démarrage rapide

### 1. Configuration

```bash
cp backend/.env.example backend/.env
# Éditer backend/.env avec vos clés API
```

Variables obligatoires :
```env
MONGODB_URL=mongodb+srv://...
OPENROUTER_API_KEY=sk-or-...
JWT_SECRET=une-chaine-de-32-chars-minimum
```

### 2. Avec Docker (recommandé)

```bash
# Production
docker-compose up --build

# Développement avec hot-reload
docker-compose -f docker-compose.dev.yml up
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

```bash
cd backend
python -m scripts.seed_atlas
python -m scripts.generate_demo_data
```

## Comptes démo

| Rôle | Email | Mot de passe |
|------|-------|-------------|
| Admin | admin@brokerpro.tn | Admin2024! |
| Conseiller | conseiller@brokerpro.tn | Conseiller2024! |
| Client | client@brokerpro.tn | Client2024! |

## Endpoints

- API : `http://localhost:8000/docs`
- Frontend : `http://localhost:3000`

## Tests

```bash
cd backend
pytest tests/ -v
```

## Configuration Google Apps Script (PDF)

Voir [google_apps_script/README_GOOGLE_SETUP.md](google_apps_script/README_GOOGLE_SETUP.md)

## Architecture des 7 agents IA

| Agent | Déclencheur | Rôle |
|-------|-------------|------|
| Agent 1 | Salutations, questions générales | Conseiller client, guide workflow |
| Agent 2 | "comparer", "quelle offre" | Comparateur marché (DDA) |
| Agent 3 | "prime", "tarif", "combien" | Tarification et scoring risque |
| Agent 4 | "devis", "police", "signer" | Documents et conformité |
| Agent 5 | Scheduler, "renouvellement" | Suivi proactif |
| Agent 6 | "sinistre", "accident" | Déclaration et instruction |
| Agent 7 | "rapport", "statistiques" | Reporting (conseiller/admin) |

## Workflow client 8 étapes

1. Connexion et identification
2. KYC — upload CIN (Veriff)
3. Collecte IA — informations véhicule
4. Documents — carte grise et vignette
5. Génération du devis (PDF via Google Apps Script)
6. Paiement de la prime
7. Signature double (client + conseiller)
8. Remise de la police d'assurance
