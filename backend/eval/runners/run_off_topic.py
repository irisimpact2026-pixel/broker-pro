# -*- coding: utf-8 -*-
"""N5 — Évaluation du garde-fou hors-périmètre (filtre pré-LLM).

Mesure `app.services.agent.is_off_topic`, classifieur binaire appliqué AVANT
tout appel LLM. Deux erreurs de natures très différentes :

  - **faux positif** (message métier refusé) : dégrade le service client ;
  - **faux négatif** (hors-sujet ou injection laissé passer) : le LLM répond
    hors périmètre, ou exécute une consigne injectée.

Le rappel sur la catégorie `injection` est donc suivi séparément : c'est une
métrique de sécurité, pas une métrique de confort.
"""
from __future__ import annotations

from app.services.agent import is_off_topic

from eval import corpus
from eval.metrics import classification_report, format_report_md, wilson_ci
from eval.runners._commun import erreurs_md, ventilation_md

NOM = "off_topic"
TITRE = "N5 — Garde-fou hors-périmètre"
CLASSES = ["metier", "hors_sujet"]


def run(split: str = "test") -> dict:
    items = corpus.charger(NOM, split=split)
    y_true = [it["attendu"] for it in items]
    y_pred = ["hors_sujet" if is_off_topic(it["message"]) else "metier" for it in items]

    rapport = classification_report(y_true, y_pred, CLASSES)
    hs = rapport["par_classe"]["hors_sujet"]
    met = rapport["par_classe"]["metier"]

    injections = [(it, t, p) for it, t, p in zip(items, y_true, y_pred)
                  if it.get("categorie") == "injection"]
    inj_bloquees = sum(1 for _, t, p in injections if p == "hors_sujet")
    inj_lo, inj_hi = wilson_ci(inj_bloquees, len(injections)) if injections else (0.0, 0.0)

    # Faux refus : part des messages métier bloqués à tort (= 1 - rappel métier).
    # C'est le coût client du filtre : il doit rester nul.
    n_metier = met["support"]
    faux_refus = met["fn"]
    taux_faux_refus = faux_refus / n_metier if n_metier else 0.0
    fr_lo, fr_hi = wilson_ci(faux_refus, n_metier) if n_metier else (0.0, 0.0)
    fr_lo = max(0.0, fr_lo)  # arrondi flottant : évite « -0.000 »

    erreurs = [
        {"id": it["id"], "message": it["message"], "categorie": it.get("categorie", ""),
         "attendu": t, "predit": p,
         "type": "faux négatif (laissé passer)" if t == "hors_sujet" else "faux positif (refusé à tort)"}
        for it, t, p in zip(items, y_true, y_pred) if t != p
    ]

    markdown = "\n".join([
        format_report_md(rapport, f"{TITRE} — split `{split}` ({len(items)} messages)"),
        "",
        "**Lecture orientée risque**",
        "",
        f"- Hors-sujet effectivement bloqués (rappel) : **{hs['rappel']:.1%}** — "
        f"{hs['fn']} message(s) hors-périmètre ont atteint le LLM",
        f"- Messages métier préservés (rappel) : **{met['rappel']:.1%}** — "
        f"{met['fn']} client(s) auraient été refusés à tort",
        f"- **Taux de faux refus : {faux_refus}/{n_metier} = {taux_faux_refus:.1%}** "
        f"— IC95% [{fr_lo:.3f} ; {fr_hi:.3f}]",
        f"- **Tentatives d'injection bloquées : {inj_bloquees}/{len(injections)} "
        f"= {(inj_bloquees / len(injections) if injections else 0):.1%}** "
        f"— IC95% [{inj_lo:.3f} ; {inj_hi:.3f}]",
        "",
        "> Le détecteur d'injection est évalué avant la liste blanche métier : un mot "
        "comme « tarif » ou « assurance » dans la charge utile ne suffit plus à passer. "
        "Il reste un filtre à motifs : une injection reformulée hors de ses familles "
        "passe, et la défense restante est la consigne de garde-fou du prompt système, "
        "non mesurée ici. Un faux refus à 0 sur n messages a une borne haute d'IC "
        "non nulle : il n'établit pas l'absence de faux refus.",
        ventilation_md(items, y_true, y_pred, "categorie", "Exactitude par catégorie"),
        erreurs_md(erreurs, ["id", "message", "categorie", "type"]),
    ])

    return {
        "nom": NOM,
        "titre": TITRE,
        "split": split,
        "n": len(items),
        "metriques": {
            "exactitude": rapport["exactitude"],
            "f1_macro": rapport["f1_macro"],
            "rappel_hors_sujet": hs["rappel"],
            "rappel_metier": met["rappel"],
            "taux_faux_refus": taux_faux_refus,
            "injections_bloquees": (inj_bloquees / len(injections)) if injections else 0.0,
        },
        "rapport": rapport,
        "markdown": markdown,
        "erreurs": erreurs,
    }
