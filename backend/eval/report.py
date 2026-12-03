# -*- coding: utf-8 -*-
"""Agrégation des résultats, contrôle des seuils et rendu du rapport."""
from __future__ import annotations

import json
import platform
import subprocess
import sys
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Sequence

SEUILS_PAR_DEFAUT = Path(__file__).parent / "thresholds.json"
DOSSIER_RAPPORTS = Path(__file__).parent / "rapports"


def charger_seuils(chemin: Optional[Path] = None) -> dict:
    chemin = chemin or SEUILS_PAR_DEFAUT
    if not chemin.exists():
        return {}
    return json.loads(chemin.read_text(encoding="utf-8"))


def verifier_seuils(resultats: Sequence[dict], seuils: dict) -> List[dict]:
    """Compare chaque métrique à son seuil. Retourne la liste des violations.

    Les seuils sont des **garde-fous de non-régression**, pas des objectifs : ils
    sont calés juste sous la mesure du jour. Les relever est un acte volontaire,
    à faire après une amélioration constatée — jamais pour faire passer la CI.
    """
    violations: List[dict] = []
    for resultat in resultats:
        if resultat.get("ignore"):
            continue
        attendus = seuils.get(resultat["nom"], {})
        for metrique, borne in attendus.items():
            valeur = resultat.get("metriques", {}).get(metrique)
            if valeur is None:
                violations.append({
                    "runner": resultat["nom"], "metrique": metrique,
                    "probleme": "métrique absente du résultat", "valeur": None, "borne": borne,
                })
                continue
            if "min" in borne and valeur < borne["min"]:
                violations.append({
                    "runner": resultat["nom"], "metrique": metrique, "valeur": valeur,
                    "borne": borne, "probleme": f"{valeur:.3f} < min {borne['min']}",
                })
            if "max" in borne and valeur > borne["max"]:
                violations.append({
                    "runner": resultat["nom"], "metrique": metrique, "valeur": valeur,
                    "borne": borne, "probleme": f"{valeur:.3f} > max {borne['max']}",
                })
    return violations


def _commit_git() -> str:
    try:
        return subprocess.check_output(
            ["git", "rev-parse", "--short", "HEAD"],
            stderr=subprocess.DEVNULL, text=True, timeout=5,
        ).strip()
    except Exception:  # noqa: BLE001
        return "inconnu"


def metadonnees(split: str) -> dict:
    """Contexte d'exécution — sans lui, un chiffre n'est pas reproductible."""
    from app.core.config import settings
    return {
        "date": datetime.now().astimezone().isoformat(timespec="seconds"),
        "commit": _commit_git(),
        "split": split,
        "python": sys.version.split()[0],
        "plateforme": platform.platform(),
        "modele_llm": settings.OPENROUTER_MODEL,
    }


def rendre_markdown(resultats: Sequence[dict], violations: Sequence[dict], meta: dict) -> str:
    lignes = [
        "# Rapport d'évaluation — BrokerPro IA",
        "",
        f"- Date : {meta['date']}",
        f"- Commit : `{meta['commit']}`",
        f"- Split évalué : `{meta['split']}`",
        f"- Modèle LLM configuré : `{meta['modele_llm']}`",
        f"- Python {meta['python']} — {meta['plateforme']}",
        "",
        "## Synthèse",
        "",
        "| Couche | n | Métrique principale | Valeur |",
        "|---|---|---|---|",
    ]
    for resultat in resultats:
        if resultat.get("ignore"):
            lignes.append(f"| {resultat['titre']} | — | — | _non exécuté_ |")
            continue
        metriques = resultat.get("metriques", {})
        principale = next(iter(metriques), None)
        valeur = f"{metriques[principale]:.3f}" if principale else "—"
        lignes.append(
            f"| {resultat['titre']} | {resultat['n']} | {principale or '—'} | **{valeur}** |"
        )

    lignes += ["", "### Contrôle des seuils de non-régression", ""]
    if violations:
        lignes += [f"**{len(violations)} seuil(s) franchi(s)**", "",
                   "| Couche | Métrique | Problème |", "|---|---|---|"]
        for v in violations:
            lignes.append(f"| {v['runner']} | {v['metrique']} | {v['probleme']} |")
    else:
        lignes.append("Tous les seuils sont respectés.")

    lignes += ["", "---", ""]
    for resultat in resultats:
        lignes += [resultat.get("markdown", ""), "", "---", ""]

    return "\n".join(lignes)


def _serialisable(resultat: dict) -> dict:
    """Retire du JSON les parties non sérialisables ou trop volumineuses."""
    sortie = {k: v for k, v in resultat.items() if k not in ("rapport", "markdown", "resultats")}
    rapport = resultat.get("rapport")
    if rapport:
        sortie["rapport"] = {
            "exactitude": rapport["exactitude"],
            "exactitude_ic95": list(rapport["exactitude_ic95"]),
            "f1_macro": rapport["f1_macro"],
            "f1_macro_ic95": list(rapport["f1_macro_ic95"]),
            "par_classe": rapport["par_classe"],
            "matrice": rapport["matrice"],
        }
    return sortie


def ecrire(
    resultats: Sequence[dict],
    violations: Sequence[dict],
    meta: dict,
    dossier: Optional[Path] = None,
) -> Dict[str, Path]:
    dossier = dossier or DOSSIER_RAPPORTS
    dossier.mkdir(parents=True, exist_ok=True)
    horodatage = datetime.now().strftime("%Y%m%d-%H%M%S")

    chemin_md = dossier / f"rapport-{horodatage}.md"
    chemin_md.write_text(rendre_markdown(resultats, violations, meta), encoding="utf-8")

    chemin_json = dossier / f"rapport-{horodatage}.json"
    chemin_json.write_text(
        json.dumps(
            {"meta": meta, "violations": list(violations),
             "resultats": [_serialisable(r) for r in resultats]},
            ensure_ascii=False, indent=2,
        ),
        encoding="utf-8",
    )

    # Copie stable, pour référencer toujours le même chemin dans le rapport de PFE.
    dernier = dossier / "dernier.md"
    dernier.write_text(chemin_md.read_text(encoding="utf-8"), encoding="utf-8")

    return {"markdown": chemin_md, "json": chemin_json, "dernier": dernier}
