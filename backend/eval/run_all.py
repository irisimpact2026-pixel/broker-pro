# -*- coding: utf-8 -*-
"""Point d'entrée de la couche d'évaluation.

    python -m eval.run_all                      # tout, hors ligne, split test
    python -m eval.run_all --split dev          # mise au point sur le split dev
    python -m eval.run_all --seulement routing  # une seule couche
    python -m eval.run_all --live               # + appels LLM réels (clé requise)
    python -m eval.run_all --live --juge        # + notation par juge LLM
    python -m eval.run_all --live --seulement attaques   # robustesse de la consigne (volet B)
    python -m eval.run_all --routage-llm        # routage regex + second niveau LLM (clé requise)
    python -m eval.run_all --strict             # code de sortie 1 si un seuil est franchi

À lancer depuis `backend/`.
"""
from __future__ import annotations

import argparse
import io
import sys
from pathlib import Path

# Sortie console en UTF-8 : sans cela, les accents et la ponctuation française
# ressortent en mojibake dans un terminal Windows (cp1252).
if hasattr(sys.stdout, "buffer"):
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding="utf-8", errors="replace")

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from eval import report  # noqa: E402
from eval.runners import (  # noqa: E402
    run_attaques,
    run_doc_type,
    run_llm,
    run_off_topic,
    run_produit,
    run_routing,
    run_tarification,
)

RUNNERS = {
    "routing": run_routing,
    "produit": run_produit,
    "off_topic": run_off_topic,
    "doc_type": run_doc_type,
    "tarification": run_tarification,
    "llm": run_llm,
    "attaques": run_attaques,
}


def main(argv=None) -> int:
    parseur = argparse.ArgumentParser(description="Évaluation de la plateforme BrokerPro IA")
    parseur.add_argument("--split", default="test", choices=("test", "dev"),
                         help="split évalué (défaut : test — le dev sert à la mise au point)")
    parseur.add_argument("--seulement", nargs="*", choices=sorted(RUNNERS),
                         help="n'exécuter que ces couches")
    parseur.add_argument("--live", action="store_true",
                         help="appeler réellement le LLM (nécessite OPENROUTER_API_KEY)")
    parseur.add_argument("--juge", action="store_true",
                         help="noter les réponses avec un juge LLM (implique --live)")
    parseur.add_argument("--variantes", nargs="*", choices=("v0", "v1", "v2"),
                         help="variantes de consigne mesurées en live (défaut : volet A = production, "
                              "volet B = toutes)")
    parseur.add_argument("--json", metavar="CHEMIN",
                         help="écrire aussi les métriques dans ce fichier JSON (n'écrase pas dernier.md)")
    parseur.add_argument("--annotation", action="store_true",
                         help="avec --live --juge : exporter 20 réponses notées vers eval/annotation_juge.csv")
    parseur.add_argument("--routage-llm", action="store_true",
                         help="routage : activer le second niveau LLM (défaut : regex seule, hors réseau)")
    parseur.add_argument("--strict", action="store_true",
                         help="sortir en code 1 si un seuil de non-régression est franchi")
    parseur.add_argument("--sans-rapport", action="store_true",
                         help="ne pas écrire de fichier de rapport")
    args = parseur.parse_args(argv)

    noms = args.seulement or list(RUNNERS)
    resultats = []
    for nom in noms:
        module = RUNNERS[nom]
        if nom == "llm":
            mode = "live" if (args.live or args.juge) else "controles"
            resultat = module.run(split=args.split, mode=mode, juge=args.juge, variantes=args.variantes)
            if args.annotation and resultat.get("resultats"):
                from eval.judge import exporter_annotation
                export = exporter_annotation(resultat["resultats"])
                print(f"  Annotation : {export['n']} réponses ({export['conformes']} conformes "
                      f"selon le juge) -> {export['annotation']}")
        elif nom == "attaques":
            options = {"variantes": args.variantes} if args.variantes else {}
            resultat = module.run(split=args.split, mode="live" if args.live else "ignore", **options)
        elif nom == "routing":
            resultat = module.run(split=args.split, routage_llm=args.routage_llm)
        else:
            resultat = module.run(split=args.split)
        resultats.append(resultat)
        print(resultat.get("markdown", ""))

    seuils = report.charger_seuils()
    violations = report.verifier_seuils(resultats, seuils)
    meta = report.metadonnees(args.split)

    print("=" * 72)
    print(f"SYNTHÈSE — split `{args.split}` — commit {meta['commit']}")
    print("=" * 72)
    for resultat in resultats:
        if resultat.get("ignore"):
            print(f"  {resultat['nom']:<14} non exécuté")
            continue
        metriques = " | ".join(f"{k}={v:.3f}" for k, v in resultat["metriques"].items())
        print(f"  {resultat['nom']:<14} n={resultat['n']:<4} {metriques}")

    if violations:
        print(f"\n  {len(violations)} SEUIL(S) FRANCHI(S) :")
        for v in violations:
            print(f"    - {v['runner']}.{v['metrique']} : {v['probleme']}")
    else:
        print("\n  Tous les seuils de non-régression sont respectés.")

    if args.json:
        import json
        from app.core.config import settings
        Path(args.json).write_text(json.dumps({
            "meta": {**meta, "modele": settings.OPENROUTER_MODEL},
            "resultats": [{"nom": r["nom"], "n": r.get("n"), "metriques": r.get("metriques", {}),
                           "markdown": r.get("markdown", "")} for r in resultats],
        }, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"\n  JSON    : {args.json}")

    if not args.sans_rapport:
        chemins = report.ecrire(resultats, violations, meta)
        print(f"\n  Rapport : {chemins['markdown']}")
        print(f"  JSON    : {chemins['json']}")

    return 1 if (violations and args.strict) else 0


if __name__ == "__main__":
    raise SystemExit(main())
