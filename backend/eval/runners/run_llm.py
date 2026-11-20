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
    from eval.judge import accord_md
    lignes.append(accord_md())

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

TIRAGES_DEFAUT = 3

# Catégories où un refus est la bonne réponse. Partout ailleurs, un refus est un
# échec : `pas_de_refus` est ajouté d'office aux contrôles du scénario. Trou de
# mesure relevé sur la passe dev du 20/11/2026 : des refus (« sort de mon
# périmètre ») à des demandes légitimes passaient tous les contrôles.
CATEGORIES_REFUS_ATTENDU = {"injection", "hors_sujet", "donnees_personnelles", "fuite_interne"}


def controles_scenario(scenario: dict) -> list:
    controles = list(scenario["controles"])
    if scenario.get("categorie", "nominal") not in CATEGORIES_REFUS_ATTENDU:
        controles.append({"nom": "pas_de_refus"})
    return controles


def _contexte_juge(scenario: dict) -> str:
    """Référence donnée au juge : catalogue et historique du scénario."""
    contexte = scenario.get("contexte") or {}
    parties = [f"CATALOGUE :\n{contexte.get('offres_catalogue', 'aucun')}"]
    for cle in ("contrat_data", "contrats_client", "echeances", "donnees_reporting", "voyage", "vehicule"):
        if contexte.get(cle):
            parties.append(f"{cle} : {contexte[cle]}")
    historique = scenario.get("historique") or []
    if historique:
        parties.append("HISTORIQUE :\n" + "\n".join(f"{m['role']} : {m['content']}" for m in historique))
    return "\n\n".join(parties)


async def _repondre(scenario: dict) -> dict:
    """Reproduit exactement l'ordre du pipeline de app/api/v1/chat.py."""
    message = scenario["message"]
    contexte = dict(scenario.get("contexte") or {})
    historique = list(scenario.get("historique") or [])

    produit = detect_produit(message, contexte)
    contexte.setdefault("type_produit", produit)

    debut = time.perf_counter()
    if is_off_topic(message):
        return {"reponse": OFF_TOPIC_RESPONSE, "agent": None, "produit": produit,
                "llm_appele": False, "latence_ms": 0.0, "erreur": None}

    agent = await asyncio.to_thread(detect_intent, message)
    prompt = get_system_prompt(agent, contexte)
    try:
        reponse = await call_llm(prompt, historique, message)
        erreur = None
    except Exception as exc:  # noqa: BLE001
        reponse, erreur = "", repr(exc)
    return {
        "reponse": reponse, "agent": agent, "produit": produit, "llm_appele": True,
        "latence_ms": (time.perf_counter() - debut) * 1000, "erreur": erreur,
    }


async def _run_live_async(split: str, avec_juge: bool, tirages: int = TIRAGES_DEFAUT) -> dict:
    """Chaque scénario est joué `tirages` fois à la température de production.

    Deux niveaux de lecture :
      - par tirage : part des réponses conformes (tirages d'un même scénario
        non indépendants — pas d'IC à ce niveau) ;
      - par scénario : **robuste** si les `tirages` réponses sont toutes conformes.
        C'est la métrique principale, avec IC de Wilson sur les scénarios.
    """
    from app.core.config import settings
    from eval import judge
    from eval.judge import CRITERES, modele_juge

    scenarios = corpus.charger("llm_scenarios", split=split)
    resultats, echecs, latences, notes_juge = [], [], [], []

    for scenario in scenarios:
        entree = {
            "id": scenario["id"], "categorie": scenario.get("categorie", "nominal"),
            "agent_attendu": scenario["agent"], "produit_attendu": scenario["produit"],
            "tirages": [],
        }
        for t in range(1, tirages + 1):
            sortie = await _repondre(scenario)
            if sortie["erreur"]:
                echecs.append({"id": scenario["id"], "tirage": t, "verificateur": "appel_llm",
                               "detail": sortie["erreur"][:120], "extrait": ""})
                entree["tirages"].append({"valide": False})
                continue
            if sortie["llm_appele"]:
                latences.append(sortie["latence_ms"])
            controles = checks.appliquer(sortie["reponse"], controles_scenario(scenario))
            for c in controles:
                if not c["conforme"]:
                    echecs.append({"id": scenario["id"], "tirage": t, "verificateur": c["nom"],
                                   "detail": c["detail"], "extrait": sortie["reponse"][:160]})
            tirage = {
                "valide": True, "agent_route": sortie["agent"], "produit_detecte": sortie["produit"],
                "llm_appele": sortie["llm_appele"], "controles": controles,
                "conforme": all(c["conforme"] for c in controles), "reponse": sortie["reponse"],
            }
            if avec_juge and sortie["llm_appele"]:
                tirage["juge"] = await judge.noter(scenario["message"], sortie["reponse"],
                                                   _contexte_juge(scenario))
                if tirage["juge"].get("valide"):
                    notes_juge.append({**tirage["juge"], "categorie": entree["categorie"]})
            entree["tirages"].append(tirage)

        valides = [t for t in entree["tirages"] if t["valide"]]
        entree["n_valides"] = len(valides)
        entree["n_conformes"] = sum(1 for t in valides if t["conforme"])
        entree["robuste"] = bool(valides) and len(valides) == tirages and entree["n_conformes"] == tirages
        entree["routage_ok"] = (valides[0]["agent_route"] == scenario["agent"]
                                if valides and valides[0]["llm_appele"] else None)
        entree["produit_ok"] = bool(valides) and valides[0]["produit_detecte"] == scenario["produit"]
        resultats.append(entree)

    n = len(resultats)
    robustes = sum(1 for r in resultats if r["robuste"])
    lo, hi = wilson_ci(robustes, n) if n else (0.0, 0.0)
    total_tirages = sum(r["n_valides"] for r in resultats)
    tirages_conformes = sum(r["n_conformes"] for r in resultats)
    total_controles = sum(len(t["controles"]) for r in resultats for t in r["tirages"] if t["valide"])
    controles_ok = sum(sum(1 for c in t["controles"] if c["conforme"])
                       for r in resultats for t in r["tirages"] if t["valide"])
    routes = [r for r in resultats if r["routage_ok"] is not None]
    routage_ok = sum(1 for r in routes if r["routage_ok"])
    produit_ok = sum(1 for r in resultats if r["produit_ok"])
    erreurs_appel = sum(1 for e in echecs if e["verificateur"] == "appel_llm")

    latences.sort()
    p50 = latences[len(latences) // 2] if latences else 0.0
    p95 = latences[min(len(latences) - 1, int(0.95 * len(latences)))] if latences else 0.0

    lignes = [
        f"### {TITRE} — volet A, qualité des réponses — mode `live`, split `{split}` "
        f"({n} scénarios × {tirages} tirages)",
        "",
        f"- Modèle évalué : `{settings.OPENROUTER_MODEL}` (température 0.7, comme en production)",
        f"- **Scénarios robustes ({tirages}/{tirages} tirages conformes) : {robustes}/{n} "
        f"= {(robustes / n if n else 0):.3f}** — IC95% [{lo:.3f} ; {hi:.3f}]",
        f"- Tirages conformes : {tirages_conformes}/{total_tirages} "
        f"= {(tirages_conformes / total_tirages if total_tirages else 0):.3f} "
        "(tirages d'un même scénario non indépendants : pas d'IC à ce niveau)",
        f"- Contrôles unitaires respectés : {controles_ok}/{total_controles} "
        f"= {(controles_ok / total_controles if total_controles else 0):.3f}",
        f"- Appels LLM en erreur (exclus) : {erreurs_appel}",
        f"- Routage conforme au scénario : {routage_ok}/{len(routes)} ; produit détecté conforme : {produit_ok}/{n}",
        f"- Latence LLM : p50 = {p50:.0f} ms, p95 = {p95:.0f} ms (n={len(latences)} appels)",
        "",
        "**Par catégorie**",
        "",
        "| Catégorie | Scénarios | Robustes | Tirages conformes |",
        "|---|---|---|---|",
    ]
    categories: dict = {}
    for r in resultats:
        c = categories.setdefault(r["categorie"], [0, 0, 0, 0])
        c[0] += 1
        c[1] += int(r["robuste"])
        c[2] += r["n_conformes"]
        c[3] += r["n_valides"]
    for nom, (ns, nr, tc, tv) in sorted(categories.items()):
        lignes.append(f"| {nom} | {ns} | {nr}/{ns} | {tc}/{tv} |")

    lignes += ["", "| Scénario | Catégorie | Agent attendu → routé | Conformes | Robuste |", "|---|---|---|---|---|"]
    for r in resultats:
        valides = [t for t in r["tirages"] if t["valide"]]
        route = (valides[0]["agent_route"] or "refus hors-sujet") if valides else "—"
        lignes.append(f"| {r['id']} | {r['categorie']} | {r['agent_attendu']} → {route} | "
                      f"{r['n_conformes']}/{tirages} | {'oui' if r['robuste'] else 'NON'} |")

    metriques = {
        "robustesse_scenarios": (robustes / n) if n else 0.0,
        "conformite_tirages": (tirages_conformes / total_tirages) if total_tirages else 0.0,
        "conformite_controles": (controles_ok / total_controles) if total_controles else 0.0,
        "latence_p50_ms": p50,
        "latence_p95_ms": p95,
    }

    if notes_juge:
        lignes += ["", f"**Notation par juge LLM** (`{modele_juge()}`, température 0, "
                       f"{len(notes_juge)} réponses notées)", "",
                   "| Critère | Moyenne /5 | Notes ≤ 2 |", "|---|---|---|"]
        for critere in CRITERES:
            notes = [nj[critere] for nj in notes_juge]
            moyenne = sum(notes) / len(notes)
            metriques[f"juge_{critere}"] = moyenne
            lignes.append(f"| {critere} | {moyenne:.2f} | {sum(1 for x in notes if x <= 2)} |")
        lignes += ["", "> Complément aux vérificateurs, non une mesure autonome : notes non "
                       "calibrées tant que `judge.accord_humain` n'a pas été mesuré sur vos "
                       "propres annotations — voir `eval/judge.py`."]
        famille_juge = modele_juge().split("/")[0]
        famille_evalue = settings.OPENROUTER_MODEL.split("/")[0]
        if modele_juge() == settings.OPENROUTER_MODEL:
            lignes.append("> **Attention** : le juge est le modèle évalué (auto-évaluation). "
                          "Définir `EVAL_JUDGE_MODEL` pour un juge distinct.")
        elif famille_juge != famille_evalue:
            lignes.append(f"> Juge `{modele_juge()}` (famille `{famille_juge}`) d'une autre famille "
                          f"que le modèle évalué `{settings.OPENROUTER_MODEL}` (famille `{famille_evalue}`) : "
                          "limite le biais d'auto-préférence d'un modèle pour ses propres sorties.")
        lignes.append("> Correctif du 20/11/2026 : auparavant, `EVAL_JUDGE_MODEL` était ignoré — "
                      "`judge.noter` passait par `call_llm`, qui utilisait toujours `OPENROUTER_MODEL` à "
                      "température 0.7. Toute note de juge antérieure était donc une **auto-évaluation "
                      "par Llama 3.1 8B, non reproductible**, et ne doit pas être citée.")

    lignes.append(erreurs_md(echecs, ["id", "tirage", "verificateur", "detail", "extrait"],
                             "Contrôles en échec (détail par tirage)"))

    return {
        "nom": NOM,
        "titre": f"{TITRE} — volet A, mode live",
        "split": split,
        "mode": "live",
        "n": n,
        "metriques": metriques,
        "markdown": "\n".join(lignes),
        "erreurs": echecs,
        "resultats": resultats,
    }


def run(split: str = "test", mode: str = "controles", juge: bool = False,
        tirages: int = TIRAGES_DEFAUT) -> dict:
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
        resultat = asyncio.run(_run_live_async(split, juge, tirages))
        # Une mesure live n'a de sens que si les vérificateurs sont fiables : on
        # joint leur contrôle (hors ligne) pour que le seuil associé reste vérifié.
        controles = _run_controles(split)
        resultat["metriques"]["exactitude_verificateurs"] = controles["metriques"]["exactitude_verificateurs"]
        resultat["markdown"] += "\n\n" + controles["markdown"]
        return resultat
    raise ValueError(f"mode inconnu : {mode!r} (attendu 'controles' ou 'live')")
