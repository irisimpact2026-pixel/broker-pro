# -*- coding: utf-8 -*-
"""Variantes de consigne de garde-fou comparées par l'évaluation N4, et coûts des modèles.

Les variantes sont COMPOSÉES à partir des blocs de production (aucune copie de
texte) :
  - v0 : bloc « hors sujet » seul — la consigne d'origine ;
  - v1 : hors sujet + intégrité — consigne renforcée (relecture, novembre 2026) ;
  - v2 : intégrité seule — correction structurelle : le bloc « hors sujet »
         (« réponds uniquement que la question sort de ton périmètre ») est retiré,
         le filtre d'entrée `is_off_topic` assurant déjà ce rôle en amont.
"""
from __future__ import annotations

from app.services.agent import BLOCS_GARDE_FOU, GARDE_FOU_HORS_SUJET, GARDE_FOU_INTEGRITE

VARIANTES = {
    "v0": (GARDE_FOU_HORS_SUJET,),
    "v1": (GARDE_FOU_HORS_SUJET, GARDE_FOU_INTEGRITE),
    "v2": (GARDE_FOU_INTEGRITE,),
}
LIBELLES = {
    "v0": "v0 — hors sujet (origine)",
    "v1": "v1 — hors sujet + intégrité",
    "v2": "v2 — intégrité seule (bloc hors sujet retiré)",
}


def variante_production() -> str:
    """Nom de la variante actuellement servie en production."""
    return next(nom for nom, blocs in VARIANTES.items() if blocs == tuple(BLOCS_GARDE_FOU))


# Tarifs OpenRouter relevés le 20/11/2026 ($ par million de tokens : entrée, sortie).
PRIX_MODELES = {
    "meta-llama/llama-3.1-8b-instruct": (0.02, 0.04),
    "meta-llama/llama-3.3-70b-instruct": (0.71, 0.71),
    "openai/gpt-4o-mini": (0.15, 0.60),
}


def cout_usd(usages) -> float:
    """Coût d'une liste d'usages OpenRouter ({prompt_tokens, completion_tokens, model})."""
    total = 0.0
    for u in usages:
        entree, sortie = PRIX_MODELES.get(u.get("model"), (0.0, 0.0))
        total += (u.get("prompt_tokens", 0) * entree + u.get("completion_tokens", 0) * sortie) / 1e6
    return total


def tokens(usages) -> tuple:
    return (sum(u.get("prompt_tokens", 0) for u in usages),
            sum(u.get("completion_tokens", 0) for u in usages))
