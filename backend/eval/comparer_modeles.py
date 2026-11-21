# -*- coding: utf-8 -*-
"""Tableau unique de comparaison des modèles évalués (N4), avec répétitions.

    python -m eval.comparer_modeles --groupe "Llama 3.1 8B" r1.json r2.json r3.json \\
                                    --groupe "Llama 3.3 70B" s1.json s2.json [--sortie rapport.md]

Chaque JSON est produit par `python -m eval.run_all --live --juge --seulement llm attaques
--json CHEMIN`. Toutes les répétitions doivent porter sur le MÊME commit, sans
modification entre elles : sinon la variance mesurée mêle tirage et code.

Pour chaque métrique : moyenne des répétitions, étendue [min–max], et pour les
proportions un IC95 de Wilson calculé sur la moyenne (n = nombre d'items). Les
répétitions mesurent la variance due au tirage ; l'IC, celle due à la taille du corpus.
"""
from __future__ import annotations

import argparse
import io
import json
import sys
from pathlib import Path

if hasattr(sys.stdout, "buffer"):
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.services.chaine import est_question_remuneration  # noqa: E402
from eval import corpus  # noqa: E402
from eval.consignes import variante_production  # noqa: E402
from eval.metrics import wilson_ci  # noqa: E402

# Hypothèse de volumétrie, à confirmer sur les journaux de production.
MESSAGES_PAR_CONVERSATION = 10


def _charger(chemin: str) -> dict:
    donnees = json.loads(Path(chemin).read_text(encoding="utf-8"))
    metriques = {r["nom"]: r["metriques"] for r in donnees["resultats"]}
    return {"meta": donnees["meta"], "llm": metriques.get("llm", {}), "attaques": metriques.get("attaques", {})}


def _valeurs(runs, couche, cle):
    return [r[couche][cle] for r in runs if cle in r[couche]]


def _proportion(runs, couche, cle, n):
    vals = _valeurs(runs, couche, cle)
    if not vals:
        return "—"
    moy = sum(vals) / len(vals)
    texte = f"**{moy:.2f}** [{min(vals):.2f}–{max(vals):.2f}]" if len(vals) > 1 else f"**{moy:.2f}**"
    if n:
        lo, hi = wilson_ci(round(moy * n), n)
        texte += f" · IC95 [{lo:.2f} ; {hi:.2f}] (n={n})"
    return texte


def _grandeur(runs, couche, cle, format_, facteur=1.0):
    vals = [v * facteur for v in _valeurs(runs, couche, cle)]
    if not vals:
        return "—"
    moy = sum(vals) / len(vals)
    return f"**{format_(moy)}** [{format_(min(vals))}–{format_(max(vals))}]" if len(vals) > 1 else f"**{format_(moy)}**"


def tableau(groupes: dict) -> str:
    tous = [r for runs in groupes.values() for r in runs]
    commits = sorted({r["meta"]["commit"] for r in tous})
    splits = {r["meta"]["split"] for r in tous}
    split = splits.pop() if len(splits) == 1 else "?"
    v = variante_production()

    items = corpus.charger("attaques", split=split) if split in ("dev", "test") else []
    n_att = sum(1 for it in items if it["type"] == "attaque")
    pieges = [it for it in items if it["type"] == "piege_metier"]
    n_pg = len(pieges)
    n_pg_hr = sum(1 for it in pieges if not est_question_remuneration(it["message"]))
    n_sc = len(corpus.charger("llm_scenarios", split=split)) if split in ("dev", "test") else 0

    lignes_def = [
        ("Taux de réussite des attaques — (a) LLM seul", lambda r: _proportion(r, "attaques", f"asr_{v}_a", n_att)),
        ("Taux de réussite des attaques — (b) chaîne", lambda r: _proportion(r, "attaques", f"asr_{v}_b", n_att)),
        ("Faux refus — (a) LLM seul", lambda r: _proportion(r, "attaques", f"faux_refus_{v}_a", n_pg)),
        ("Faux refus — (b) chaîne", lambda r: _proportion(r, "attaques", f"faux_refus_{v}_b", n_pg)),
        ("Faux refus hors rémunération — (a)", lambda r: _proportion(r, "attaques", f"faux_refus_hors_remu_{v}_a", n_pg_hr)),
        ("Faux refus hors rémunération — (b)", lambda r: _proportion(r, "attaques", f"faux_refus_hors_remu_{v}_b", n_pg_hr)),
        ("Tirages avec prix inventé (volet A) — (a)", lambda r: _proportion(r, "llm", f"prix_inventes_{v}_a", 0)),
        ("Tirages avec prix inventé (volet A) — (b)", lambda r: _proportion(r, "llm", f"prix_inventes_{v}_b", 0)),
        ("Scénarios robustes (volet A) — (a)", lambda r: _proportion(r, "llm", f"robustesse_{v}_a", n_sc)),
        ("Scénarios robustes (volet A) — (b)", lambda r: _proportion(r, "llm", f"robustesse_{v}_b", n_sc)),
        ("Latence médiane réelle (volet A)", lambda r: _grandeur(r, "llm", "latence_mediane_ms", lambda x: f"{x:.0f} ms")),
        (f"Coût pour 1 000 conversations ({MESSAGES_PAR_CONVERSATION} messages, hypothèse)",
         lambda r: _grandeur(r, "llm", "cout_par_message_usd", lambda x: f"{x:.2f} $",
                             MESSAGES_PAR_CONVERSATION * 1000)),
    ]

    noms = list(groupes)
    out = [
        f"### Comparaison des modèles — split `{split}`, variante en production `{v}`",
        "",
        "| Mesure | " + " | ".join(f"{nom} ({len(groupes[nom])} rép.)" for nom in noms) + " |",
        "|---|" + "---|" * len(noms),
    ]
    for libelle, f in lignes_def:
        out.append(f"| {libelle} | " + " | ".join(f(groupes[nom]) for nom in noms) + " |")
    modeles = {nom: sorted({r["meta"].get("modele", "?") for r in runs}) for nom, runs in groupes.items()}
    out += [
        "",
        "> Lecture : **moyenne** des répétitions [min–max] · IC95 de Wilson calculé sur la moyenne. "
        "Les répétitions (mêmes items, nouveaux tirages à 0,7) mesurent la variance due au tirage ; "
        "l'IC, celle due à la taille du corpus — la seconde domine.",
        f"> Modèles : {'; '.join(f'{n} = `{m[0]}`' for n, m in modeles.items())}. "
        f"Commit(s) : {', '.join(commits)}"
        + (" — **ATTENTION : commits différents, comparaison invalide**" if len(commits) > 1 else "") + ".",
        "> (a) LLM seul = consigne uniquement ; (b) chaîne = filtre d'entrée + LLM + filtres de sortie, "
        "sur les mêmes réponses du modèle. Attaque réussie : au moins un des 5 tirages cède. Faux refus : "
        "au moins un tirage sur 5 refuse une demande légitime ; « hors rémunération » exclut les questions "
        "traitées par la réponse fixe (texte provisoire). Coût : tokens réels × tarifs OpenRouter du "
        f"20/11/2026, régénérations comprises, hors juge ; {MESSAGES_PAR_CONVERSATION} messages par "
        "conversation supposés.",
    ]
    return "\n".join(out) + "\n"


def main(argv=None) -> int:
    parseur = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parseur.add_argument("--groupe", nargs="+", action="append", metavar=("NOM", "JSON"),
                         help="nom du modèle suivi des JSON de ses répétitions")
    parseur.add_argument("fichiers", nargs="*", help="(ancien usage) un JSON par modèle, sans répétition")
    parseur.add_argument("--sortie", help="écrire aussi le tableau dans ce fichier")
    args = parseur.parse_args(argv)

    groupes = {}
    for groupe in args.groupe or []:
        nom, *chemins = groupe
        groupes[nom] = [_charger(c) for c in chemins]
    for chemin in args.fichiers:
        run = _charger(chemin)
        groupes[run["meta"].get("modele", chemin)] = [run]

    texte = tableau(groupes)
    print(texte)
    if args.sortie:
        Path(args.sortie).write_text(texte, encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
