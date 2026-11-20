# -*- coding: utf-8 -*-
"""N1 — Évaluation de la détection de produit (auto / voyage).

Mesure `app.services.agent.detect_produit`, qui décide quel prompt système et
quel moteur de tarification s'appliquent. Une erreur ici n'est pas cosmétique :
elle envoie un client voyage dans un questionnaire véhicule.

Note de méthode : la catégorie `defaut_documente` regroupe les messages sans
aucun signal, pour lesquels la fonction retourne `auto` par convention. Ce n'est
pas une prédiction mais un choix produit ; ces items sont comptés dans
l'exactitude globale et isolés dans la ventilation par catégorie.
"""
from __future__ import annotations

from app.services.agent import detect_produit

from eval import corpus
from eval.metrics import classification_report, format_report_md
from eval.runners._commun import erreurs_md, ventilation_md

NOM = "produit"
TITRE = "N1 — Détection de produit (auto / voyage)"
CLASSES = ["auto", "voyage"]


def run(split: str = "test") -> dict:
    items = corpus.charger(NOM, split=split)
    y_true = [it["attendu"] for it in items]
    y_pred = [detect_produit(it["message"], it.get("contexte") or {}) for it in items]

    rapport = classification_report(y_true, y_pred, CLASSES)

    sans_defaut = [(it, t, p) for it, t, p in zip(items, y_true, y_pred)
                   if it.get("categorie") != "defaut_documente"]
    exact_hors_defaut = (
        sum(1 for _, t, p in sans_defaut if t == p) / len(sans_defaut) if sans_defaut else 0.0
    )

    erreurs = [
        {"id": it["id"], "message": it["message"],
         "contexte": str(it.get("contexte") or {}), "categorie": it.get("categorie", ""),
         "attendu": t, "predit": p}
        for it, t, p in zip(items, y_true, y_pred) if t != p
    ]

    markdown = "\n".join([
        format_report_md(rapport, f"{TITRE} — split `{split}` ({len(items)} messages)"),
        "",
        f"- Exactitude hors items `defaut_documente` : **{exact_hors_defaut:.3f}** "
        f"({len(sans_defaut)} messages porteurs d'un signal réel)",
        ventilation_md(items, y_true, y_pred, "categorie", "Exactitude par catégorie"),
        erreurs_md(erreurs, ["id", "message", "contexte", "attendu", "predit"]),
    ])

    return {
        "nom": NOM,
        "titre": TITRE,
        "split": split,
        "n": len(items),
        "metriques": {
            "exactitude": rapport["exactitude"],
            "f1_macro": rapport["f1_macro"],
            "exactitude_hors_defaut": exact_hors_defaut,
        },
        "rapport": rapport,
        "markdown": markdown,
        "erreurs": erreurs,
    }
