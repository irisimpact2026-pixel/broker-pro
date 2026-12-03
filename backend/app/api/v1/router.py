from fastapi import APIRouter

api_router = APIRouter()

from app.api.v1.auth import router as auth_router
from app.api.v1.users import router as users_router
from app.api.v1.offres import router as offres_router
from app.api.v1.contrats import router as contrats_router
from app.api.v1.documents import router as documents_router
from app.api.v1.pieces_jointes import router as pieces_jointes_router
from app.api.v1.paiements import router as paiements_router
from app.api.v1.alertes import router as alertes_router
from app.api.v1.scoring import router as scoring_router
from app.api.v1.chat import router as chat_router
from app.api.v1.tarification import router as tarification_router

api_router.include_router(auth_router,          prefix="/auth",          tags=["Authentification"])
api_router.include_router(users_router,         prefix="/users",         tags=["Utilisateurs"])
api_router.include_router(offres_router,        prefix="/offres",        tags=["Offres & Compagnies"])
api_router.include_router(contrats_router,      prefix="/contrats",      tags=["Contrats"])
api_router.include_router(documents_router,     prefix="/documents",     tags=["Documents PDF"])
api_router.include_router(pieces_jointes_router,prefix="/pieces-jointes",tags=["Pièces jointes & KYC"])
api_router.include_router(paiements_router,     prefix="/paiements",     tags=["Paiements"])
api_router.include_router(alertes_router,       prefix="/alertes",       tags=["Alertes"])
api_router.include_router(scoring_router,       prefix="/scoring",       tags=["Scoring Risque"])
api_router.include_router(chat_router,          prefix="/chat",          tags=["Chat IA"])
api_router.include_router(tarification_router,  prefix="/tarification",  tags=["Tarification"])
