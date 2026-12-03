# -*- coding: utf-8 -*-
"""N1 — Évaluation du routage d'intention vers les 6 agents.

Mesure la fonction de production `app.services.agent.detect_intent_explain`.
Aucune copie de la table de routage n'est faite ici : si les regex changent,
les chiffres changent, par construction.

Deux modes :
  - regex seule (défaut) : déterministe, hors réseau, reproductible ;
  - regex + LLM (`routage_llm=True`) : le second niveau classe les messages
    qu'aucun motif ne reconnaît. Dépend du modèle et du réseau.
"""
from __future__ import annotations

from typing import List

from app.services.agent import AGENT_DEFAUT, detect_intent_explain

from eval import corpus
from eval.baselines import entrainer_baselines
from eval.metrics import (
    classification_report,
    format_confusion_md,
    format_report_md,
    confusion_matrix,
    mcnemar_exact,
    wilson_ci,
)

NOM = "routing"
TITRE = "N1 — Routage d'intention (6 agents)"
AGENTS = ["agent_1", "agent_2", "agent_3", "agent_4", "agent_5", "agent_6"]
SOURCES = ("regex", "llm", "defaut")


def run(split: str = "test", routage_llm: bool = False) -> dict:
    items = corpus.charger(NOM, split=split)
    items_dev = corpus.charger(NOM, split="dev")

    y_true = [it["attendu"] for it in items]
    predictions = [detect_intent_explain(it["message"], utiliser_llm=routage_llm) for it in items]
    y_pred = [p for p, _ in predictions]
    sources = [s for _, s in predictions]

    rapport = classification_report(y_true, y_pred, AGENTS)

    # --- Vue « honnête » : le repli par défaut n'est pas une décision ---------
    # detect_intent renvoie AGENT_DEFAUT quand ni les regex ni le LLM ne
    # décident. Confondre ce repli avec une vraie reconnaissance gonfle
    # mécaniquement le rappel de l'agent par défaut. On isole donc la classe
    # technique `fallback`.
    y_pred_honnete = [p if s != "defaut" else "fallback" for p, s in predictions]
    cm_honnete, colonnes_honnete = confusion_matrix(y_true, y_pred_honnete, AGENTS)
    n = len(items)
    couverture = sources.count("regex") / n if n else 0.0
    replis = sources.count("defaut")
    replis_corrects = sum(
        1 for it, s in zip(items, sources) if s == "defaut" and it["attendu"] == AGENT_DEFAUT
    )

    # --- Part et exactitude de chaque niveau de décision ----------------------
    par_source = {}
    for source in SOURCES:
        sous = [(t, p) for t, p, s in zip(y_true, y_pred, sources) if s == source]
        k = sum(1 for t, p in sous if t == p)
        lo, hi = wilson_ci(k, len(sous)) if sous else (0.0, 0.0)
        par_source[source] = {
            "n": len(sous), "part": len(sous) / n if n else 0.0, "corrects": k,
            "exactitude": k / len(sous) if sous else None, "ic95": (lo, hi),
        }

    # --- Découpage par difficulté --------------------------------------------
    par_difficulte = {}
    for niveau in ("facile", "difficile", "adversarial"):
        sous = [(t, p) for t, p, it in zip(y_true, y_pred, items) if it["difficulte"] == niveau]
        if not sous:
            continue
        k = sum(1 for t, p in sous if t == p)
        lo, hi = wilson_ci(k, len(sous))
        par_difficulte[niveau] = {
            "n": len(sous), "corrects": k,
            "exactitude": k / len(sous), "ic95": (lo, hi),
        }

    # --- Comparaison aux baselines (entraînées sur dev, mesurées sur test) ----
    comparaisons = []
    for modele in entrainer_baselines(items_dev):
        pred_baseline = [modele.predire(it["message"]) for it in items]
        exact = sum(1 for t, p in zip(y_true, pred_baseline) if t == p) / len(y_true)
        test = mcnemar_exact(y_true, y_pred, pred_baseline)
        comparaisons.append({
            "nom": modele.nom,
            "exactitude": exact,
            "regex_seul_juste": test["b"],
            "baseline_seule_juste": test["c"],
            "p_value": test["p_value"],
            "significatif": test["significatif"],
        })

    erreurs = [
        {
            "id": it["id"], "message": it["message"], "attendu": t,
            "predit": p, "source": s, "repli": s == "defaut", "difficulte": it["difficulte"],
        }
        for it, t, p, s in zip(items, y_true, y_pred, sources) if t != p
    ]

    mode = "regex + LLM" if routage_llm else "regex seule"
    return {
        "nom": NOM,
        "titre": TITRE,
        "split": split,
        "mode": mode,
        "n": n,
        "metriques": {
            "exactitude": rapport["exactitude"],
            "f1_macro": rapport["f1_macro"],
            "couverture": couverture,
            "exactitude_adversarial": par_difficulte.get("adversarial", {}).get("exactitude", 1.0),
            "part_llm": par_source["llm"]["part"],
            "part_defaut": par_source["defaut"]["part"],
        },
        "rapport": rapport,
        "par_source": par_source,
        "markdown": _markdown(
            rapport, cm_honnete, colonnes_honnete, couverture, replis,
            replis_corrects, par_source, par_difficulte, comparaisons, erreurs, split,
            len(items_dev), mode,
        ),
        "erreurs": erreurs,
    }


def _markdown(
    rapport, cm_honnete, colonnes_honnete, couverture, replis, replis_corrects,
    par_source, par_difficulte, comparaisons, erreurs, split, n_dev, mode,
) -> str:
    out: List[str] = [format_report_md(
        rapport, f"{TITRE} — split `{split}`, {mode} ({rapport['n']} messages)"
    )]

    out += [
        "**Couverture des règles** — part des messages où une regex a réellement matché :",
        "",
        f"- Couverture : **{couverture:.1%}** ({par_source['regex']['n']}/{rapport['n']})",
        f"- Replis sur `{AGENT_DEFAUT}` sans décision : **{replis}**, "
        f"dont {replis_corrects} tombent juste par chance (l'attendu était `{AGENT_DEFAUT}`)",
        "",
        "**Niveau de décision** — qui a tranché, et avec quelle exactitude :",
        "",
        "| Source | n | Part | Exactitude | IC95% |",
        "|---|---|---|---|---|",
    ]
    for source, v in par_source.items():
        if v["n"]:
            lo, hi = v["ic95"]
            exact = f"{v['corrects']}/{v['n']} = {v['exactitude']:.3f}"
            ic = f"[{lo:.3f} ; {hi:.3f}]"
        else:
            exact, ic = "—", "—"
        out.append(f"| {source} | {v['n']} | {v['part']:.1%} | {exact} | {ic} |")
    out += [
        "",
        "> Lecture : un repli n'est pas une reconnaissance d'intention. La matrice "
        "ci-dessous isole la colonne `fallback` pour ne pas créditer l'agent par "
        "défaut de messages qu'il n'a pas su identifier.",
        "",
        "**Matrice de confusion avec repli explicite**",
        "",
        format_confusion_md(cm_honnete, colonnes_honnete),
        "",
        "**Exactitude par difficulté**",
        "",
        "| Difficulté | n | Exactitude | IC95% |",
        "|---|---|---|---|",
    ]
    for niveau, v in par_difficulte.items():
        lo, hi = v["ic95"]
        out.append(
            f"| {niveau} | {v['n']} | {v['corrects']}/{v['n']} = {v['exactitude']:.3f} "
            f"| [{lo:.3f} ; {hi:.3f}] |"
        )

    out += [
        "",
        f"**Comparaison aux systèmes de référence** (entraînés sur dev, n={n_dev} ; mesurés sur ce même split test)",
        "",
        "| Système | Exactitude | Routeur seul juste | Référence seule juste | p (McNemar) | Écart significatif |",
        "|---|---|---|---|---|---|",
        f"| **routeur de production ({mode})** | **{rapport['exactitude']:.3f}** | — | — | — | — |",
    ]
    for c in comparaisons:
        out.append(
            f"| {c['nom']} | {c['exactitude']:.3f} | {c['regex_seul_juste']} | "
            f"{c['baseline_seule_juste']} | {c['p_value']:.3f} | "
            f"{'oui' if c['significatif'] else 'non'} |"
        )

    if erreurs:
        out += ["", f"**Erreurs ({len(erreurs)})**", "",
                "| id | message | attendu | prédit | source |", "|---|---|---|---|---|"]
        for e in erreurs:
            msg = e["message"].replace("|", "/")
            out.append(
                f"| {e['id']} | {msg} | {e['attendu']} | {e['predit']} | {e['source']} |"
            )
    return "\n".join(out) + "\n"
