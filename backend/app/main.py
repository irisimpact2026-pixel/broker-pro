from contextlib import asynccontextmanager
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.openapi.utils import get_openapi
from starlette.middleware.base import BaseHTTPMiddleware
from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.util import get_remote_address
from slowapi.errors import RateLimitExceeded
import os
import time
from collections import defaultdict

from app.core.config import settings
from app.db.mongodb import connect_db, close_db
from app.api.v1.router import api_router


# ─── Monitoring in-memory store ───────────────────────────────────────────────

class _Metrics:
    def __init__(self):
        self.start_time = time.time()
        self.total_requests = 0
        self.total_errors = 0
        self.total_client_errors = 0
        self._response_times: list = []
        self.by_path: dict = defaultdict(int)
        self.by_status: dict = defaultdict(int)

    def record(self, path: str, status: int, duration_ms: float):
        self.total_requests += 1
        self.by_path[path] += 1
        bucket = f"{status // 100}xx"
        self.by_status[bucket] += 1
        if status >= 500:
            self.total_errors += 1
        elif status >= 400:
            self.total_client_errors += 1
        self._response_times.append(duration_ms)
        if len(self._response_times) > 1000:
            self._response_times.pop(0)

    def snapshot(self) -> dict:
        times = self._response_times
        return {
            "uptime_seconds": round(time.time() - self.start_time, 1),
            "total_requests": self.total_requests,
            "total_errors_5xx": self.total_errors,
            "total_errors_4xx": self.total_client_errors,
            "response_time_ms": {
                "avg": round(sum(times) / len(times), 2) if times else 0,
                "min": round(min(times), 2) if times else 0,
                "max": round(max(times), 2) if times else 0,
                "last": round(times[-1], 2) if times else 0,
            },
            "requests_by_status": dict(self.by_status),
            "top_paths": dict(
                sorted(self.by_path.items(), key=lambda x: x[1], reverse=True)[:10]
            ),
        }


metrics = _Metrics()


class MonitoringMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        t0 = time.perf_counter()
        response = await call_next(request)
        duration_ms = (time.perf_counter() - t0) * 1000
        metrics.record(request.url.path, response.status_code, duration_ms)
        response.headers["X-Response-Time-Ms"] = str(round(duration_ms, 2))
        return response


@asynccontextmanager
async def lifespan(app: FastAPI):
    await connect_db()
    from app.services.scheduler import start_scheduler, stop_scheduler
    start_scheduler()
    yield
    stop_scheduler()
    await close_db()


limiter = Limiter(key_func=get_remote_address)

DESCRIPTION = """
## BrokerPro API

API REST pour la gestion complete du cycle de vie d une police d assurance.

### Authentification
1. Appelez POST /api/v1/auth/login pour obtenir votre access_token.
2. Cliquez sur Authorize en haut a droite.
3. Saisissez votre token dans le champ bearerAuth.

### Roles
| Role | Acces |
|------|-------|
| client | Ses propres contrats, devis, documents |
| conseiller | Tous les clients de son portefeuille |
| admin | Acces complet |
"""

OPENAPI_TAGS = [
    {"name": "Authentification",     "description": "Inscription, connexion, refresh token et profil courant."},
    {"name": "Utilisateurs",         "description": "Gestion des comptes utilisateurs."},
    {"name": "Offres & Compagnies",  "description": "Catalogue des offres et des compagnies d assurance."},
    {"name": "Contrats",             "description": "Souscription et suivi des contrats d assurance."},
    {"name": "Documents PDF",        "description": "Generation de documents PDF."},
    {"name": "Pieces jointes & KYC", "description": "Upload de pieces justificatives et verification KYC."},
    {"name": "Paiements",            "description": "Suivi des echeances et enregistrement des paiements."},
    {"name": "Alertes",              "description": "Notifications et alertes metier automatiques."},
    {"name": "Scoring Risque",       "description": "Calcul du score de risque client."},
    {"name": "Chat IA",              "description": "Assistant conversationnel IA (6 agents specialises)."},
    {"name": "monitoring",           "description": "Metriques et sante de l API."},
]

app = FastAPI(
    title="BrokerPro API",
    description=DESCRIPTION,
    version="1.0.0",
    contact={"name": "BrokerPro"},
    license_info={"name": "Proprietaire - Impact Risks"},
    openapi_tags=OPENAPI_TAGS,
    lifespan=lifespan,
    redirect_slashes=False,
    docs_url="/docs",
    redoc_url="/redoc",
    swagger_ui_parameters={"persistAuthorization": True, "displayRequestDuration": True},
)


def custom_openapi():
    if app.openapi_schema:
        return app.openapi_schema
    schema = get_openapi(
        title=app.title,
        version=app.version,
        description=app.description,
        contact=app.contact,
        license_info=app.license_info,
        tags=OPENAPI_TAGS,
        routes=app.routes,
    )
    schema.setdefault("components", {}).setdefault("securitySchemes", {})["bearerAuth"] = {
        "type": "http",
        "scheme": "bearer",
        "bearerFormat": "JWT",
        "description": "Entrez votre JWT access_token obtenu via /auth/login.",
    }
    for path in schema.get("paths", {}).values():
        for operation in path.values():
            if isinstance(operation, dict):
                operation.setdefault("security", [{"bearerAuth": []}])
    for pub_path in ["/api/v1/auth/login", "/api/v1/auth/register", "/api/v1/auth/refresh", "/", "/metrics"]:
        if pub_path in schema.get("paths", {}):
            for operation in schema["paths"][pub_path].values():
                if isinstance(operation, dict):
                    operation["security"] = []
    app.openapi_schema = schema
    return schema


app.openapi = custom_openapi

app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

app.add_middleware(MonitoringMiddleware)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.allowed_origins_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

os.makedirs(settings.UPLOAD_DIR, exist_ok=True)
app.mount("/uploads", StaticFiles(directory=settings.UPLOAD_DIR), name="uploads")

app.include_router(api_router, prefix="/api/v1")


@app.get("/", tags=["health"])
async def health():
    return {
        "status": "ok",
        "service": "BrokerPro API",
        "model": settings.OPENROUTER_MODEL,
        "vision_model": settings.OPENROUTER_VISION_MODEL,
        "environment": settings.ENVIRONMENT,
    }


@app.get("/metrics", tags=["monitoring"])
async def get_metrics():
    return {
        "model": settings.OPENROUTER_MODEL,
        "vision_model": settings.OPENROUTER_VISION_MODEL,
        **metrics.snapshot(),
    }
