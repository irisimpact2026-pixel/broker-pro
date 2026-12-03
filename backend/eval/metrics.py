# -*- coding: utf-8 -*-
"""Métriques d'évaluation — implémentation autonome, stdlib uniquement.

Volontairement sans scikit-learn : le projet n'embarque pas la dépendance et les
formules restent lisibles et vérifiables telles quelles dans le rapport de PFE.

Contenu :
  - wilson_ci             intervalle de confiance d'une proportion (Wilson)
  - confusion_matrix      matrice de confusion réel x prédit
  - classification_report exactitude, précision/rappel/F1 par classe, macro & pondéré
  - bootstrap_ci          IC par ré-échantillonnage (pour le F1 macro)
  - mcnemar_exact         test d'hypothèse pour comparer DEUX systèmes appariés
  - format_*_md           rendu Markdown pour le rapport
"""
from __future__ import annotations

import math
import random
from typing import Callable, Dict, List, Optional, Sequence, Tuple


# --- Intervalles de confiance ------------------------------------------------

def wilson_ci(k: int, n: int, z: float = 1.96) -> Tuple[float, float]:
    """IC de Wilson pour une proportion k/n.

    Préféré à l'IC normal (Wald) car il reste valide sur petits effectifs et
    près de 0 ou 1 — cas fréquent ici (classes à ~25 exemples).
    """
    if n <= 0:
        return (float("nan"), float("nan"))
    p = k / n
    denom = 1 + z ** 2 / n
    centre = p + z ** 2 / (2 * n)
    marge = z * math.sqrt((p * (1 - p) + z ** 2 / (4 * n)) / n)
    return ((centre - marge) / denom, (centre + marge) / denom)


def bootstrap_ci(
    y_true: Sequence[str],
    y_pred: Sequence[str],
    stat: Callable[[Sequence[str], Sequence[str]], float],
    n_iter: int = 2000,
    alpha: float = 0.05,
    seed: int = 42,
) -> Tuple[float, float]:
    """IC par bootstrap percentile sur une statistique quelconque (ex. F1 macro).

    Le F1 macro n'étant pas une proportion, Wilson ne s'y applique pas.
    """
    n = len(y_true)
    if n == 0:
        return (float("nan"), float("nan"))
    rng = random.Random(seed)
    valeurs: List[float] = []
    for _ in range(n_iter):
        idx = [rng.randrange(n) for _ in range(n)]
        valeurs.append(stat([y_true[i] for i in idx], [y_pred[i] for i in idx]))
    valeurs.sort()
    lo = valeurs[int((alpha / 2) * n_iter)]
    hi = valeurs[min(n_iter - 1, int((1 - alpha / 2) * n_iter))]
    return (lo, hi)


# --- Matrice de confusion & scores -------------------------------------------

def confusion_matrix(
    y_true: Sequence[str],
    y_pred: Sequence[str],
    labels: Optional[Sequence[str]] = None,
) -> Tuple[Dict[str, Dict[str, int]], List[str]]:
    """Matrice réel x prédit.

    Les labels prédits absents de `labels` (ex. la classe technique `fallback`)
    sont conservés en colonne : on ne masque jamais une prédiction réellement
    émise par le système.
    """
    lignes = list(labels) if labels else sorted(set(y_true))
    colonnes = sorted(set(lignes) | set(y_pred), key=lambda x: (x not in lignes, x))
    cm = {r: {c: 0 for c in colonnes} for r in lignes}
    for reel, predit in zip(y_true, y_pred):
        cm.setdefault(reel, {c: 0 for c in colonnes})
        cm[reel][predit] = cm[reel].get(predit, 0) + 1
    return cm, colonnes


def _prf(tp: int, fp: int, fn: int) -> Tuple[float, float, float]:
    precision = tp / (tp + fp) if (tp + fp) else 0.0
    rappel = tp / (tp + fn) if (tp + fn) else 0.0
    f1 = 2 * precision * rappel / (precision + rappel) if (precision + rappel) else 0.0
    return precision, rappel, f1


def macro_f1(y_true: Sequence[str], y_pred: Sequence[str]) -> float:
    """F1 macro : moyenne non pondérée des F1 par classe réelle.

    Non pondéré = une classe rare pèse autant qu'une classe fréquente. C'est la
    métrique à regarder ici : un routeur qui ne sert bien que l'intention la plus
    fréquente n'est pas un bon routeur.
    """
    labels = sorted(set(y_true))
    total = 0.0
    for label in labels:
        tp = sum(1 for t, p in zip(y_true, y_pred) if t == label and p == label)
        fp = sum(1 for t, p in zip(y_true, y_pred) if t != label and p == label)
        fn = sum(1 for t, p in zip(y_true, y_pred) if t == label and p != label)
        total += _prf(tp, fp, fn)[2]
    return total / len(labels) if labels else 0.0


def classification_report(
    y_true: Sequence[str],
    y_pred: Sequence[str],
    labels: Optional[Sequence[str]] = None,
    bootstrap: bool = True,
    seed: int = 42,
) -> dict:
    """Rapport complet : exactitude + IC, P/R/F1 par classe, F1 macro + IC bootstrap."""
    labels = list(labels) if labels else sorted(set(y_true))
    n = len(y_true)
    corrects = sum(1 for t, p in zip(y_true, y_pred) if t == p)
    cm, colonnes = confusion_matrix(y_true, y_pred, labels)

    par_classe = {}
    for label in labels:
        tp = sum(1 for t, p in zip(y_true, y_pred) if t == label and p == label)
        fp = sum(1 for t, p in zip(y_true, y_pred) if t != label and p == label)
        fn = sum(1 for t, p in zip(y_true, y_pred) if t == label and p != label)
        precision, rappel, f1 = _prf(tp, fp, fn)
        par_classe[label] = {
            "precision": precision, "rappel": rappel, "f1": f1,
            "support": tp + fn, "tp": tp, "fp": fp, "fn": fn,
        }

    supports = sum(v["support"] for v in par_classe.values()) or 1
    rapport = {
        "n": n,
        "corrects": corrects,
        "exactitude": corrects / n if n else 0.0,
        "exactitude_ic95": wilson_ci(corrects, n),
        "f1_macro": (sum(v["f1"] for v in par_classe.values()) / len(labels)) if labels else 0.0,
        "f1_pondere": sum(v["f1"] * v["support"] for v in par_classe.values()) / supports,
        "par_classe": par_classe,
        "matrice": cm,
        "colonnes": colonnes,
        "labels": labels,
    }
    rapport["f1_macro_ic95"] = (
        bootstrap_ci(y_true, y_pred, macro_f1, seed=seed)
        if (bootstrap and n) else (float("nan"), float("nan"))
    )
    return rapport


# --- Comparaison de deux systèmes --------------------------------------------

def mcnemar_exact(
    y_true: Sequence[str],
    pred_a: Sequence[str],
    pred_b: Sequence[str],
) -> dict:
    """Test de McNemar exact (binomial) sur deux systèmes évalués sur LE MEME jeu.

    Ne compare que les désaccords : b = A juste / B faux, c = A faux / B juste.
    Sous H0 « les deux systèmes ont la même exactitude », b ~ Binomiale(b+c, 0.5).
    Comparer deux exactitudes globales sans ce test n'a pas de valeur statistique :
    les deux systèmes voient les mêmes exemples, les erreurs sont donc appariées.
    """
    b = sum(1 for t, a, bb in zip(y_true, pred_a, pred_b) if a == t and bb != t)
    c = sum(1 for t, a, bb in zip(y_true, pred_a, pred_b) if a != t and bb == t)
    n = b + c
    if n == 0:
        return {"b": 0, "c": 0, "p_value": 1.0, "significatif": False}
    k = min(b, c)
    cumul = sum(math.comb(n, i) for i in range(k + 1))
    p = min(1.0, 2 * cumul / (2 ** n))
    return {"b": b, "c": c, "p_value": p, "significatif": p < 0.05}


# --- Rendu Markdown ----------------------------------------------------------

def _court(label: str) -> str:
    return label.replace("agent_", "A")[:10]


def format_confusion_md(cm: Dict[str, Dict[str, int]], colonnes: Sequence[str]) -> str:
    entete = "| réel / prédit | " + " | ".join(_court(c) for c in colonnes) + " |"
    sep = "|---" * (len(colonnes) + 1) + "|"
    lignes = [entete, sep]
    for reel, row in cm.items():
        cellules = []
        for c in colonnes:
            v = row.get(c, 0)
            cellules.append(f"**{v}**" if (c == reel and v) else str(v))
        lignes.append(f"| {_court(reel)} | " + " | ".join(cellules) + " |")
    return "\n".join(lignes)


def format_report_md(rapport: dict, titre: str) -> str:
    lo, hi = rapport["exactitude_ic95"]
    f1lo, f1hi = rapport["f1_macro_ic95"]
    out = [
        f"### {titre}",
        "",
        f"- **Exactitude** : {rapport['corrects']}/{rapport['n']} = "
        f"**{rapport['exactitude']:.3f}** — IC95% Wilson [{lo:.3f} ; {hi:.3f}]",
        f"- **F1 macro** : **{rapport['f1_macro']:.3f}** — IC95% bootstrap [{f1lo:.3f} ; {f1hi:.3f}]",
        f"- F1 pondéré : {rapport['f1_pondere']:.3f}",
        "",
        "| Classe | Précision | Rappel | F1 | Support |",
        "|---|---|---|---|---|",
    ]
    for label, v in rapport["par_classe"].items():
        out.append(
            f"| {label} | {v['precision']:.2f} | {v['rappel']:.2f} | "
            f"{v['f1']:.2f} | {v['support']} |"
        )
    out += ["", "**Matrice de confusion**", "",
            format_confusion_md(rapport["matrice"], rapport["colonnes"]), ""]
    return "\n".join(out)
