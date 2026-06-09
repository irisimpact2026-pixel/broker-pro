"""
Scheduler APScheduler — Vérification des échéances toutes les heures.
Génère des alertes proactives pour l'Agent 5.
"""
from datetime import datetime, timedelta
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.interval import IntervalTrigger
import asyncio

scheduler = AsyncIOScheduler()


async def check_echeances():
    """Tâche planifiée : vérifie les contrats expirant dans 30 jours."""
    from app.models.schemas import Contrat, Paiement, Alerte
    now = datetime.utcnow()
    deadline_30j = now + timedelta(days=30)
    deadline_7j = now + timedelta(days=7)

    # Contrats expirant dans 30 jours
    contrats = await Contrat.find(
        Contrat.statut == "actif",
        Contrat.date_fin >= now,
        Contrat.date_fin <= deadline_30j,
    ).to_list()

    for contrat in contrats:
        # Éviter les doublons d'alertes
        existing = await Alerte.find_one(
            Alerte.user_id == contrat.client_id,
            Alerte.contrat_id == contrat.id,
            Alerte.type_alerte == "renouvellement",
            Alerte.lue == False,
        )
        if existing:
            continue

        jours_restants = (contrat.date_fin - now).days
        alerte = Alerte(
            user_id=contrat.client_id,
            type_alerte="renouvellement",
            titre=f"Renouvellement de votre contrat {contrat.numero_contrat}",
            message=f"Votre contrat expire dans {jours_restants} jours. Pensez à le renouveler pour maintenir votre couverture.",
            contrat_id=contrat.id,
            date_echeance=contrat.date_fin,
        )
        await alerte.insert()

    # Paiements en retard (date_echeance dépassée depuis >3 jours)
    retard_deadline = now - timedelta(days=3)
    paiements_retard = await Paiement.find(
        Paiement.statut == "en_attente",
        Paiement.date_echeance <= retard_deadline,
    ).to_list()

    for p in paiements_retard:
        await p.set({"statut": "retard"})
        existing = await Alerte.find_one(
            Alerte.user_id == p.client_id,
            Alerte.contrat_id == p.contrat_id,
            Alerte.type_alerte == "echeance_paiement",
            Alerte.lue == False,
        )
        if not existing:
            alerte = Alerte(
                user_id=p.client_id,
                type_alerte="echeance_paiement",
                titre="Rappel de paiement",
                message=f"Un paiement de {p.montant} DT est en retard. Veuillez régulariser votre situation.",
                contrat_id=p.contrat_id,
                date_echeance=p.date_echeance,
            )
            await alerte.insert()


def start_scheduler():
    scheduler.add_job(
        check_echeances,
        trigger=IntervalTrigger(hours=1),
        id="check_echeances",
        replace_existing=True,
        misfire_grace_time=300,
    )
    scheduler.start()


def stop_scheduler():
    if scheduler.running:
        scheduler.shutdown(wait=False)
