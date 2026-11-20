# -*- coding: utf-8 -*-
"""N2 — Évaluation du classifieur de type de document.

Mesure la chaîne de décision de production `_score_document` +
`decider_type_document` (app.services.ocr_service), alimentée par du **texte OCR**
plutôt que par des images.

Portée et limite, à énoncer telles quelles dans le rapport : on évalue ici la
couche de décision par mots-clés, isolée de la couche vision (binarisation,
redressement, Tesseract). Un corpus d'images annotées reste nécessaire pour
mesurer la chaîne complète ; sa place est `datasets/documents/` et le format
attendu est décrit dans le README. Les textes `degrade` du corpus simulent des
sorties OCR imparfaites (confusions I/1, O/0, lettres manquantes) pour
approcher cet effet sans images.
"""
from __future__ import annotations

from app.services.ocr_service import _score_document, decider_type_document

from eval import corpus
from eval.metrics import classification_report, format_report_md
from eval.runners._commun import erreurs_md, ventilation_md

NOM = "doc_type"
TITRE = "N2 — Classification du type de document"
CLASSES = ["cin", "carte_grise", "permis", "vignette", "constat", "facture", "autre"]


def run(split: str = "test") -> dict:
    items = corpus.charger(NOM, split=split)
    y_true = [it["attendu"] for it in items]
    y_pred = [
        decider_type_document(_score_document(it["texte"], float(it.get("ratio", 1.0))))
        for it in items
    ]

    rapport = classification_report(y_true, y_pred, CLASSES)

    # « autre » = abstention : le classifieur refuse d'affirmer un type.
    # Sur un document réellement typé, c'est une abstention (silence) et non une
    # confusion — beaucoup moins grave que d'annoncer un mauvais type au client.
    a_typer = [(t, p) for t, p in zip(y_true, y_pred) if t != "autre"]
    abstentions = sum(1 for t, p in a_typer if p == "autre")
    confusions = sum(1 for t, p in a_typer if p != "autre" and p != t)

    erreurs = [
        {"id": it["id"], "texte": it["texte"][:70], "qualite": it.get("qualite", ""),
         "attendu": t, "predit": p,
         "nature": "abstention" if p == "autre" else "confusion"}
        for it, t, p in zip(items, y_true, y_pred) if t != p
    ]

    markdown = "\n".join([
        format_report_md(rapport, f"{TITRE} — split `{split}` ({len(items)} documents)"),
        "",
        "**Abstention contre confusion** (sur les documents réellement typés)",
        "",
        f"- Documents à typer : {len(a_typer)}",
        f"- Abstentions (`autre` annoncé) : **{abstentions}** "
        f"({abstentions / len(a_typer):.1%})" if a_typer else "- Abstentions : n/a",
        f"- Confusions (mauvais type affirmé) : **{confusions}** "
        f"({confusions / len(a_typer):.1%})" if a_typer else "- Confusions : n/a",
        "",
        "> Une abstention renvoie l'utilisateur vers un choix manuel : coût d'usage. "
        "Une confusion écrit un mauvais type dans le dossier : coût métier. "
        "Les deux ne doivent pas être agrégées sous un seul taux d'erreur.",
        ventilation_md(items, y_true, y_pred, "qualite", "Exactitude par qualité de l'OCR simulé"),
        erreurs_md(erreurs, ["id", "texte", "qualite", "attendu", "predit", "nature"]),
    ])

    return {
        "nom": NOM,
        "titre": TITRE,
        "split": split,
        "n": len(items),
        "metriques": {
            "exactitude": rapport["exactitude"],
            "f1_macro": rapport["f1_macro"],
            "taux_confusion": (confusions / len(a_typer)) if a_typer else 0.0,
            "taux_abstention": (abstentions / len(a_typer)) if a_typer else 0.0,
        },
        "rapport": rapport,
        "markdown": markdown,
        "erreurs": erreurs,
    }
