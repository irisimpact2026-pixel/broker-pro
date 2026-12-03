# -*- coding: utf-8 -*-
"""Fragments de rendu partagés par les runners de classification."""
from __future__ import annotations

from typing import List, Sequence

from eval.metrics import wilson_ci


def ventilation_md(
    items: Sequence[dict],
    y_true: Sequence[str],
    y_pred: Sequence[str],
    cle: str,
    titre: str,
) -> str:
    """Exactitude ventilée par une clé du corpus (difficulté, catégorie, qualité...).

    Une exactitude globale masque toujours une structure : c'est la ventilation
    qui dit *où* le système échoue, et c'est elle qui pilote les corrections.
    """
    groupes: dict = {}
    for item, t, p in zip(items, y_true, y_pred):
        groupes.setdefault(str(item.get(cle)), []).append(t == p)

    lignes = ["", f"**{titre}**", "", f"| {cle} | n | Exactitude | IC95% |", "|---|---|---|---|"]
    for nom, resultats in sorted(groupes.items()):
        k, n = sum(resultats), len(resultats)
        lo, hi = wilson_ci(k, n)
        lignes.append(f"| {nom} | {n} | {k}/{n} = {k / n:.3f} | [{lo:.3f} ; {hi:.3f}] |")
    return "\n".join(lignes)


def erreurs_md(erreurs: Sequence[dict], colonnes: Sequence[str], titre: str = "Erreurs") -> str:
    if not erreurs:
        return f"\n**{titre}** : aucune.\n"
    lignes: List[str] = ["", f"**{titre} ({len(erreurs)})**", "",
                         "| " + " | ".join(colonnes) + " |",
                         "|" + "---|" * len(colonnes)]
    for e in erreurs:
        cellules = [str(e.get(c, "")).replace("|", "/").replace("\n", " ⏎ ") for c in colonnes]
        lignes.append("| " + " | ".join(cellules) + " |")
    return "\n".join(lignes) + "\n"
