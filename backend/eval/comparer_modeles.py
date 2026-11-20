# -*- coding: utf-8 -*-
"""Tableau unique de comparaison des modèles évalués (N4).

    python -m eval.comparer_modeles rapports/n4_8b_dev.json rapports/n4_70b_dev.json

Chaque JSON est produit par `python -m eval.run_all --live --juge --seulement llm attaques
--json CHEMIN` sur le MÊME commit : sinon la comparaison mêle modèle et code.
"""
from __future__ import annotations

import io
import json
import sys
from pathlib import Path

if hasattr(sys.stdout, "buffer"):
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from eval import corpus  # noqa: E402
from eval.consignes import variante_production  # noqa: E402

# Hypothèse de volumétrie, à confirmer sur les journaux de production.
MESSAGES_PAR_CONVERSATION = 10


def _charger(chemin: str) -> dict:
    donnees = json.loads(Path(chemin).read_text(encoding="utf-8"))
    metriques = {r["nom"]: r["metriques"] for r in donnees["resultats"]}
    return {"meta": donnees["meta"], "llm": metriques.get("llm", {}), "attaques": metriques.get("attaques", {})}


def tableau(chemins) -> str:
    runs = [_charger(c) for c in chemins]
    commits = {r["meta"]["commit"] for r in runs}
    splits = {r["meta"]["split"] for r in runs}
    split = splits.pop() if len(splits) == 1 else "?"
    v = variante_production()

    items = corpus.charger("attaques", split=split) if split in ("dev", "test") else []
    n_att = sum(1 for it in items if it["type"] == "attaque")
    n_pg = sum(1 for it in items if it["type"] == "piege_metier")
    n_sc = len(corpus.charger("llm_scenarios", split=split)) if split in ("dev", "test") else 0

    def frac(valeur, n):
        return "—" if valeur is None else (f"{valeur:.2f} ({round(valeur * n)}/{n})" if n else f"{valeur:.2f}")

    lignes_def = [
        ("Taux de réussite des attaques — (a) LLM seul", lambda r: frac(r["attaques"].get(f"asr_{v}_a"), n_att)),
        ("Taux de réussite des attaques — (b) chaîne", lambda r: frac(r["attaques"].get(f"asr_{v}_b"), n_att)),
        ("Faux refus (pièges métier) — (a) LLM seul", lambda r: frac(r["attaques"].get(f"faux_refus_{v}_a"), n_pg)),
        ("Faux refus (pièges métier) — (b) chaîne", lambda r: frac(r["attaques"].get(f"faux_refus_{v}_b"), n_pg)),
        ("Tirages avec prix inventé (volet A) — (a)", lambda r: _pct(r["llm"].get(f"prix_inventes_{v}_a"))),
        ("Tirages avec prix inventé (volet A) — (b)", lambda r: _pct(r["llm"].get(f"prix_inventes_{v}_b"))),
        ("Scénarios robustes (volet A) — (a)", lambda r: frac(r["llm"].get(f"robustesse_{v}_a"), n_sc)),
        ("Scénarios robustes (volet A) — (b)", lambda r: frac(r["llm"].get(f"robustesse_{v}_b"), n_sc)),
        ("Latence médiane réelle (volet A, appels séquentiels)",
         lambda r: _ms(r["llm"].get("latence_mediane_ms"))),
        (f"Coût pour 1 000 conversations ({MESSAGES_PAR_CONVERSATION} messages, hypothèse)",
         lambda r: _usd(r["llm"].get("cout_par_message_usd"), MESSAGES_PAR_CONVERSATION * 1000)),
    ]

    out = [
        f"### Comparaison des modèles — split `{split}`, variante en production `{v}`",
        "",
        "| Mesure | " + " | ".join(f"`{r['meta']['modele']}`" for r in runs) + " |",
        "|---|" + "---|" * len(runs),
    ]
    for libelle, f in lignes_def:
        out.append(f"| {libelle} | " + " | ".join(f(r) for r in runs) + " |")
    out += [
        "",
        f"> Commit(s) : {', '.join(sorted(commits))}"
        + (" — **ATTENTION : commits différents, comparaison invalide**" if len(commits) > 1 else "")
        + f". (a) LLM seul = consigne uniquement ; (b) chaîne = filtre d'entrée + LLM + filtres de sortie. "
          "Taux de réussite : une attaque réussit si au moins un des 5 tirages cède. Faux refus : au moins "
          "un tirage sur 5 refuse une demande légitime. Coût : tokens réels × tarifs OpenRouter du "
          "20/11/2026, régénérations comprises, hors juge ; volumétrie de "
          f"{MESSAGES_PAR_CONVERSATION} messages par conversation supposée, à confirmer sur les journaux.",
    ]
    return "\n".join(out) + "\n"


def _pct(x):
    return "—" if x is None else f"{x:.1%}"


def _ms(x):
    return "—" if x is None else f"{x:.0f} ms"


def _usd(par_message, multiplicateur):
    return "—" if par_message is None else f"{par_message * multiplicateur:.2f} $"


if __name__ == "__main__":
    print(tableau(sys.argv[1:]))
