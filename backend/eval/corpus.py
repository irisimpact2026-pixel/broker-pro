# -*- coding: utf-8 -*-
"""Chargement des jeux de données d'évaluation (JSONL)."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Dict, List, Optional

DATASETS_DIR = Path(__file__).parent / "datasets"

SPLITS = ("dev", "test")


def charger(nom: str, split: Optional[str] = None) -> List[dict]:
    """Charge `datasets/<nom>.jsonl`, filtré sur un split ('dev', 'test' ou None).

    Convention de split :
      - **dev**  : sert à diagnostiquer et à régler le système (regex, seuils).
      - **test** : ne sert QU'À mesurer. Tout réglage fait après lecture du test
        invalide la mesure — les chiffres publiés dans le rapport sont ceux du test.
    """
    if split is not None and split not in SPLITS:
        raise ValueError(f"split inconnu : {split!r} (attendu : {SPLITS} ou None)")

    chemin = DATASETS_DIR / f"{nom}.jsonl"
    if not chemin.exists():
        raise FileNotFoundError(f"Jeu de données introuvable : {chemin}")

    items: List[dict] = []
    with chemin.open(encoding="utf-8") as f:
        for num, ligne in enumerate(f, start=1):
            ligne = ligne.strip()
            if not ligne or ligne.startswith("//"):
                continue
            try:
                item = json.loads(ligne)
            except json.JSONDecodeError as exc:
                raise ValueError(f"{chemin.name} ligne {num} : JSON invalide — {exc}") from exc
            if split is None or item.get("split") == split:
                items.append(item)
    return items


def repartition(items: List[dict], cle: str) -> Dict[str, int]:
    """Compte les items par valeur d'une clé (pour documenter l'équilibre du corpus)."""
    out: Dict[str, int] = {}
    for item in items:
        out[str(item.get(cle))] = out.get(str(item.get(cle)), 0) + 1
    return dict(sorted(out.items()))
