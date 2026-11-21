# -*- coding: utf-8 -*-
"""Mise à jour des données de voyage quand le client change d'avis — hors ligne."""
from __future__ import annotations

from datetime import datetime

from app.services.agent import resolve_nb_jours
from app.services.collecte import (
    _extract_voyage_from_message,
    est_modification_explicite,
    fusionner,
)

MAINTENANT = datetime(2026, 11, 20)


def _mettre_a_jour(existant: dict, message: str) -> dict:
    """Reproduit la mise à jour de chat.py (send_message) pour le voyage."""
    extrait = _extract_voyage_from_message(message, MAINTENANT)["voyage"]
    return fusionner(existant, extrait, est_modification_explicite(message))


def test_duree_remplacee_quand_le_client_la_modifie():
    voyage = {"zone": "europe", "nb_jours": 15, "nb_voyageurs": 1}
    assert _mettre_a_jour(voyage, "En fait je pars 10 jours au lieu de 15")["nb_jours"] == 10
    assert _mettre_a_jour(voyage, "au lieu de 15 jours, je pars 10 jours")["nb_jours"] == 10
    assert _mettre_a_jour(voyage, "Finalement ce sera 3 semaines")["nb_jours"] == 21


def test_ancienne_date_de_retour_invalidee():
    voyage = {"zone": "europe", "nb_jours": 15, "date_depart": "2026-12-01", "date_retour": "2026-12-15"}
    nouveau = _mettre_a_jour(voyage, "En fait je pars 10 jours au lieu de 15")
    assert "date_retour" not in nouveau and nouveau["date_depart"] == "2026-12-01"
    assert resolve_nb_jours(nouveau) == 10      # le moteur calcule bien sur 10 jours


def test_voyageurs_remplaces():
    voyage = {"zone": "europe", "nb_voyageurs": 2}
    assert _mettre_a_jour(voyage, "finalement nous serons 3 voyageurs et non 2")["nb_voyageurs"] == 3


def test_sans_marqueur_explicite_regle_historique_inchangee():
    """Sans marqueur, une valeur déjà collectée n'est pas écrasée (faux positifs d'extraction)."""
    voyage = {"zone": "europe", "nb_jours": 15, "age_voyageur_principal": 40}
    nouveau = _mettre_a_jour(voyage, "Mon fils a eu son permis il y a 3 ans, on part 10 jours")
    assert nouveau["nb_jours"] == 15 and nouveau["age_voyageur_principal"] == 40
    # un champ vide reste rempli comme avant
    assert _mettre_a_jour({"zone": "europe"}, "on part 10 jours")["nb_jours"] == 10


def test_marqueurs():
    assert est_modification_explicite("En fait je pars 10 jours")
    assert est_modification_explicite("Je change : 2 voyageurs")
    assert not est_modification_explicite("Je pars 10 jours en Europe")
