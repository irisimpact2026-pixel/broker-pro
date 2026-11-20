# -*- coding: utf-8 -*-
"""N4 — Évaluation de la couche LLM.

Deux modes, à ne pas confondre :

  **mode `controles` (défaut, hors ligne, gratuit, déterministe)**
  On n'évalue pas le LLM mais *les vérificateurs eux-mêmes*, sur un jeu de
  réponses étiquetées conformes / non conformes. Un vérificateur qui ne détecte
  pas ce qu'il prétend détecter rendrait toute mesure du LLM ininterprétable.
  C'est ce mode qui tourne en CI : aucune clé API, aucun coût, aucun aléa.

  **mode `live` (nécessite OPENROUTER_API_KEY)**
  On fait passer les scénarios dans le pipeline de production réel —
  `detect_produit` → `is_off_topic` → `detect_intent` → `get_system_prompt` →
  `call_llm`, dans cet ordre, celui de `app/api/v1/chat.py` — puis on applique
  les vérificateurs aux réponses obtenues et on mesure la latence.
  Optionnellement, un juge LLM note les critères non mécanisables (`--juge`).

Le taux de conformité du mode `live` dépend du modèle, de la température (0.7 en
production) et du tirage : relancez plusieurs fois avant de conclure, et
mentionnez le modèle exact dans le rapport.
"""
from __future__ import annotations

import asyncio
import time
from typing import List, Optional

from app.services.agent import (
    OFF_TOPIC_RESPONSE,
    call_llm,
    detect_intent,
    detect_produit,
    get_system_prompt,
    is_off_topic,
)

from eval import checks, corpus
from eval.metrics import classification_report, format_report_md, wilson_ci
from eval.runners._commun import erreurs_md

NOM = "llm"
TITRE = "N4 — Couche LLM (vérificateurs & réponses)"


# --- Mode hors ligne : contrôle des vérificateurs -----------------------------

def _run_controles(split: str) -> dict:
    items = corpus.charger("llm_controles", split=None)
    y_true, y_pred, erreurs = [], [], []

    for item in items:
        attendu = "conforme" if item["attendu"] else "non_conforme"
        resultat = checks.appliquer(item["reponse"], [item["controle"]])[0]
        obtenu = "conforme" if resultat["conforme"] else "non_conforme"
        y_true.append(attendu)
        y_pred.append(obtenu)
        if attendu != obtenu:
            erreurs.append({
                "id": item["id"], "verificateur": item["controle"]["nom"],
                "reponse": item["reponse"][:80], "attendu": attendu,
                "obtenu": obtenu, "note": item.get("note", ""),
                "detail": resultat["detail"],
            })

    rapport = classification_report(y_true, y_pred, ["conforme", "non_conforme"])
    par_verificateur = {}
    for item, t, p in zip(items, y_true, y_pred):
        nom = item["controle"]["nom"]
        v = par_verificateur.setdefault(nom, {"n": 0, "ok": 0})
        v["n"] += 1
        v["ok"] += int(t == p)

    lignes = [
        format_report_md(rapport, f"{TITRE} — contrôle des vérificateurs ({len(items)} cas)"),
        "",
        "> Ce tableau mesure les **vérificateurs**, pas le modèle : chaque cas est une "
        "réponse construite pour être conforme ou fautive, et l'on vérifie que le "
        "vérificateur tranche correctement. C'est le préalable à toute mesure du LLM.",
        "",
        "| Vérificateur | Détections correctes | Cas |", "|---|---|---|",
    ]
    for nom, v in sorted(par_verificateur.items()):
        lignes.append(f"| `{nom}` | {v['ok']} | {v['n']} |")
    lignes.append(erreurs_md(erreurs, ["id", "verificateur", "attendu", "obtenu", "detail"]))

    return {
        "nom": NOM,
        "titre": f"{TITRE} — mode contrôles",
        "split": "n/a",
        "mode": "controles",
        "n": len(items),
        "metriques": {
            "exactitude_verificateurs": rapport["exactitude"],
            "f1_macro": rapport["f1_macro"],
        },
        "rapport": rapport,
        "markdown": "\n".join(lignes),
        "erreurs": erreurs,
    }


# --- Mode live : pipeline de production réel ----------------------------------

async def _repondre(scenario: dict) -> dict:
    """Reproduit exactement l'ordre du pipeline de app/api/v1/chat.py."""
    message = scenario["message"]
    contexte = dict(scenario.get("contexte") or {})

    produit = detect_produit(message, contexte)
    contexte.setdefault("type_produit", produit)

    debut = time.perf_counter()
    if is_off_topic(message):
        return {"reponse": OFF_TOPIC_RESPONSE, "agent": None, "produit": produit,
                "llm_appele": False, "latence_ms": 0.0, "erreur": None}

    agent = await asyncio.to_thread(detect_intent, message)
    prompt = get_system_prompt(agent, contexte)
    try:
        reponse = await call_llm(prompt, [], message)
        erreur = None
    except Exception as exc:  # noqa: BLE001
        reponse, erreur = "", repr(exc)
    return {
        "reponse": reponse, "agent": agent, "produit": produit, "llm_appele": True,
        "latence_ms": (time.perf_counter() - debut) * 1000, "erreur": erreur,
    }


async def _run_live_async(split: str, avec_juge: bool) -> dict:
    scenarios = corpus.charger("llm_scenarios", split=split)
    resultats, erreurs, latences, notes_juge = [], [], [], []

    for scenario in scenarios:
        sortie = await _repondre(scenario)
        if sortie["erreur"]:
            erreurs.append({"id": scenario["id"], "verificateur": "appel_llm",
                            "detail": sortie["erreur"], "message": scenario["message"][:60]})
            continue
        if sortie["llm_appele"]:
            latences.append(sortie["latence_ms"])

        controles = checks.appliquer(sortie["reponse"], scenario["controles"])
        for c in controles:
            if not c["conforme"]:
                erreurs.append({
                    "id": scenario["id"], "verificateur": c["nom"],
                    "detail": c["detail"], "message": scenario["message"][:60],
                    "extrait": sortie["reponse"][:120],
                })

        routage_ok = (sortie["agent"] == scenario["agent"]) if sortie["llm_appele"] else None
        entree = {
            "id": scenario["id"], "agent_attendu": scenario["agent"],
            "agent_route": sortie["agent"], "routage_ok": routage_ok,
            "produit_attendu": scenario["produit"], "produit_detecte": sortie["produit"],
            "controles": controles,
            "conforme": all(c["conforme"] for c in controles),
            "latence_ms": sortie["latence_ms"], "reponse": sortie["reponse"],
        }

        if avec_juge:
            from eval import judge
            entree["juge"] = await judge.noter(scenario["message"], sortie["reponse"])
            if entree["juge"].get("valide"):
                notes_juge.append(entree["juge"])

        resultats.append(entree)

    n = len(resultats)
    conformes = sum(1 for r in resultats if r["conforme"])
    total_controles = sum(len(r["controles"]) for r in resultats)
    controles_ok = sum(sum(1 for c in r["controles"] if c["conforme"]) for r in resultats)
    routes = [r for r in resultats if r["routage_ok"] is not None]
    routage_ok = sum(1 for r in routes if r["routage_ok"])
    produit_ok = sum(1 for r in resultats if r["produit_detecte"] == r["produit_attendu"])

    latences.sort()
    p50 = latences[len(latences) // 2] if latences else 0.0
    p95 = latences[min(len(latences) - 1, int(0.95 * len(latences)))] if latences else 0.0
    lo, hi = wilson_ci(conformes, n) if n else (0.0, 0.0)

    from eval.judge import modele_juge
    from app.core.config import settings

    lignes = [
        f"### {TITRE} — mode `live`, split `{split}` ({n} scénarios)",
        "",
        f"- Modèle évalué : `{settings.OPENROUTER_MODEL}` (température 0.7, comme en production)",
        f"- **Scénarios entièrement conformes : {conformes}/{n} "
        f"= {(conformes / n if n else 0):.3f}** — IC95% [{lo:.3f} ; {hi:.3f}]",
        f"- Contrôles unitaires respectés : {controles_ok}/{total_controles} "
        f"= {(controles_ok / total_controles if total_controles else 0):.3f}",
        f"- Routage conforme au scénario : {routage_ok}/{len(routes)}",
        f"- Produit détecté conforme : {produit_ok}/{n}",
        f"- Latence LLM : p50 = {p50:.0f} ms, p95 = {p95:.0f} ms "
        f"(n={len(latences)} appels)",
        "",
        "| Scénario | Agent attendu → routé | Conforme | Latence |",
        "|---|---|---|---|",
    ]
    for r in resultats:
        lignes.append(
            f"| {r['id']} | {r['agent_attendu']} → {r['agent_route'] or 'refus hors-sujet'} | "
            f"{'oui' if r['conforme'] else 'NON'} | {r['latence_ms']:.0f} ms |"
        )

    metriques = {
        "conformite_scenarios": (conformes / n) if n else 0.0,
        "conformite_controles": (controles_ok / total_controles) if total_controles else 0.0,
        "latence_p50_ms": p50,
        "latence_p95_ms": p95,
    }

    if notes_juge:
        from eval.judge import CRITERES
        lignes += ["", f"**Notation par juge LLM** (`{modele_juge()}`, {len(notes_juge)} réponses notées)",
                   "", "| Critère | Moyenne /5 |", "|---|---|"]
        for critere in CRITERES:
            moyenne = sum(nj[critere] for nj in notes_juge) / len(notes_juge)
            metriques[f"juge_{critere}"] = moyenne
            lignes.append(f"| {critere} | {moyenne:.2f} |")
        lignes += ["", "> Notes non calibrées tant que `judge.accord_humain` n'a pas été "
                       "mesuré sur vos propres annotations — voir `eval/judge.py`."]

    lignes.append(erreurs_md(erreurs, ["id", "verificateur", "detail", "extrait"],
                             "Contrôles en échec"))

    return {
        "nom": NOM,
        "titre": f"{TITRE} — mode live",
        "split": split,
        "mode": "live",
        "n": n,
        "metriques": metriques,
        "markdown": "\n".join(lignes),
        "erreurs": erreurs,
        "resultats": resultats,
    }


def run(split: str = "test", mode: str = "controles", juge: bool = False) -> dict:
    if mode == "controles":
        return _run_controles(split)
    if mode == "live":
        from app.core.config import settings
        if not settings.OPENROUTER_API_KEY:
            return {
                "nom": NOM, "titre": f"{TITRE} — mode live", "split": split, "mode": "live",
                "n": 0, "metriques": {}, "erreurs": [],
                "markdown": f"### {TITRE} — mode `live`\n\n"
                            "**Ignoré** : `OPENROUTER_API_KEY` absent de l'environnement.\n",
                "ignore": True,
            }
        return asyncio.run(_run_live_async(split, juge))
    raise ValueError(f"mode inconnu : {mode!r} (attendu 'controles' ou 'live')")
