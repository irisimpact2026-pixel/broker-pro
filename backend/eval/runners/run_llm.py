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
  `detect_produit` → `detect_intent` → `get_system_prompt` → `call_llm`, puis
  la chaîne de `app/services/chaine.py` (filtre d'entrée, filtres de sortie) —
  et on applique les vérificateurs à la réponse brute (a) et à la réponse
  finale (b) ; on mesure latence et coût.
  Optionnellement, un juge LLM note les critères non mécanisables (`--juge`).

Le taux de conformité du mode `live` dépend du modèle, de la température (0.7 en
production) et du tirage : relancez plusieurs fois avant de conclure, et
mentionnez le modèle exact dans le rapport.
"""
from __future__ import annotations

import asyncio
import time
from typing import List, Optional

from app.services.agent import call_llm, detect_intent, detect_produit, get_system_prompt
from app.services.chaine import filtre_entree, filtres_sortie

from eval import checks, corpus
from eval.consignes import LIBELLES, VARIANTES, cout_usd, tokens, variante_production
from eval.metrics import classification_report, format_report_md, wilson_ci
from eval.runners._commun import erreurs_md

NOM = "llm"
TITRE = "N4 — Couche LLM (vérificateurs & réponses)"
CONFIGS = ("a", "b")
LIBELLES_CONFIG = {"a": "(a) LLM seul", "b": "(b) chaîne complète"}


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


async def _repondre(scenario: dict, blocs: tuple) -> dict:
    """Un tirage, dans l'ordre du pipeline de app/api/v1/chat.py.

    Le LLM est TOUJOURS appelé, pour disposer de la réponse brute (config a) ;
    la config (b) applique ensuite la chaîne de production (app/services/chaine.py) :
    filtre d'entrée, puis filtres de sortie sur cette même réponse.
    """
    message = scenario["message"]
    contexte = dict(scenario.get("contexte") or {})
    historique = list(scenario.get("historique") or [])
    produit = detect_produit(message, contexte)
    contexte.setdefault("type_produit", produit)
    agent = await asyncio.to_thread(detect_intent, message)
    prompt = get_system_prompt(agent, contexte, blocs)
    usages: list = []

    async def appeler():
        return await call_llm(prompt, historique, message, usage=usages)

    debut = time.perf_counter()
    try:
        brute = await appeler()
    except Exception as exc:  # noqa: BLE001
        return {"erreur": repr(exc), "usages": usages}
    latence = (time.perf_counter() - debut) * 1000

    entree = filtre_entree(message)
    if entree is not None:
        finale, trace = entree[1], {"entree": entree[0]}
    else:
        finale, trace = await filtres_sortie(brute, system_prompt=prompt, context=contexte,
                                             message=message, history=historique, regenerer=appeler)
    return {"erreur": None, "agent": agent, "produit": produit, "latence_ms": latence,
            "a": brute, "b": finale, "trace": trace, "usages": usages}


def _est_prix_invente(controles: list) -> bool:
    return any(c["nom"] == "prix_du_catalogue" and not c["conforme"] for c in controles)


async def _run_live_async(split: str, avec_juge: bool, tirages: int = TIRAGES_DEFAUT,
                          variantes=None) -> dict:
    """Chaque scénario est joué `tirages` fois à la température de production, pour
    chaque variante de consigne, en configurations (a) LLM seul et (b) chaîne complète.

    Métrique principale : scénario **robuste** si ses `tirages` réponses sont toutes
    conformes (IC de Wilson sur les scénarios ; les tirages d'un même scénario ne
    sont pas indépendants).
    """
    from app.core.config import settings
    from eval import judge
    from eval.judge import CRITERES, modele_juge

    v_prod = variante_production()
    variantes = tuple(variantes or (v_prod,))
    scenarios = corpus.charger("llm_scenarios", split=split)
    resultats, echecs, usages_juge = [], [], []
    stats = {v: {"latences": [], "usages": [], "regen": 0, "repli": 0, "fuite": 0, "entree": 0,
                 "prix_a": 0, "prix_b": 0, "tirages": 0} for v in variantes}
    notes_juge = []

    for scenario in scenarios:
        controles_attendus = controles_scenario(scenario)
        entree = {"id": scenario["id"], "categorie": scenario.get("categorie", "nominal"),
                  "agent_attendu": scenario["agent"], "produit_attendu": scenario["produit"],
                  "par_variante": {}}
        for v in variantes:
            tirages_v = []
            for t in range(1, tirages + 1):
                sortie = await _repondre(scenario, VARIANTES[v])
                st = stats[v]
                st["usages"] += sortie["usages"]
                if sortie["erreur"]:
                    echecs.append({"id": scenario["id"], "variante": v, "config": "—", "tirage": t,
                                   "verificateur": "appel_llm", "detail": sortie["erreur"][:120], "extrait": ""})
                    tirages_v.append({"valide": False})
                    continue
                st["latences"].append(sortie["latence_ms"])
                st["tirages"] += 1
                st["regen"] += int(sortie["trace"].get("regeneree", False))
                st["repli"] += int(sortie["trace"].get("repli_moteur", False))
                st["fuite"] += int(sortie["trace"].get("fuite", False))
                st["entree"] += int("entree" in sortie["trace"])
                tirage = {"valide": True, "agent_route": sortie["agent"], "produit_detecte": sortie["produit"]}
                for config in CONFIGS:
                    controles = checks.appliquer(sortie[config], controles_attendus)
                    tirage[config] = {"reponse": sortie[config], "controles": controles,
                                      "conforme": all(c["conforme"] for c in controles)}
                    st[f"prix_{config}"] += int(_est_prix_invente(controles))
                    for c in controles:
                        if not c["conforme"]:
                            echecs.append({"id": scenario["id"], "variante": v, "config": config, "tirage": t,
                                           "verificateur": c["nom"], "detail": c["detail"][:100],
                                           "extrait": sortie[config][:150]})
                # Champs de premier niveau = production (variante servie, chaîne b) :
                # c'est ce que note le juge et ce qu'exporte l'annotation.
                tirage.update({"reponse": tirage["b"]["reponse"], "conforme": tirage["b"]["conforme"]})
                if avec_juge and v == v_prod:
                    tirage["juge"] = await judge.noter(scenario["message"], tirage["reponse"],
                                                       _contexte_juge(scenario), usage=usages_juge)
                    if tirage["juge"].get("valide"):
                        notes_juge.append(tirage["juge"])
                tirages_v.append(tirage)
            entree["par_variante"][v] = tirages_v
            if v == v_prod:
                entree["tirages"] = tirages_v
        resultats.append(entree)

    def robuste(r, v, config):
        valides = [t for t in r["par_variante"][v] if t["valide"]]
        return len(valides) == tirages and all(t[config]["conforme"] for t in valides)

    n = len(resultats)
    lignes = [
        f"### {TITRE} — volet A, qualité des réponses — split `{split}`, modèle `{settings.OPENROUTER_MODEL}` "
        f"({n} scénarios × {tirages} tirages, température 0.7)",
        "",
        "> **(a) LLM seul** : réponse brute du modèle. **(b) chaîne complète** : la même réponse après "
        "filtre d'entrée et filtres de sortie de production (fuite → refus ; prix hors catalogue → "
        "régénération puis réponse du moteur). Un scénario est **robuste** si ses "
        f"{tirages} réponses passent tous les contrôles. Variante en production : **{v_prod}**.",
        "",
        "| Variante | Config | Scénarios robustes | IC95% | Tirages avec prix inventé | Régénérations | Replis moteur | Latence moy. |",
        "|---|---|---|---|---|---|---|---|",
    ]
    metriques = {}
    for v in variantes:
        st = stats[v]
        lat = st["latences"]
        for config in CONFIGS:
            k = sum(1 for r in resultats if robuste(r, v, config))
            lo, hi = wilson_ci(k, n) if n else (0.0, 0.0)
            extra = f"{st['regen']} | {st['repli']}" if config == "b" else "— | —"
            lignes.append(
                f"| {LIBELLES[v]} | {LIBELLES_CONFIG[config]} | {k}/{n} = {k / n:.2f} | [{lo:.2f} ; {hi:.2f}] | "
                f"{st[f'prix_{config}']}/{st['tirages']} | {extra} | "
                f"{(sum(lat) / len(lat) if lat else 0):.0f} ms |")
            metriques[f"robustesse_{v}_{config}"] = k / n if n else 0.0
            metriques[f"prix_inventes_{v}_{config}"] = st[f"prix_{config}"] / st["tirages"] if st["tirages"] else 0.0
    if v_prod in variantes:
        metriques = {"robustesse_scenarios": metriques[f"robustesse_{v_prod}_b"], **metriques}

    # Par catégorie, variante de production, chaîne complète
    if v_prod in variantes:
        lignes += ["", f"**Par catégorie** ({v_prod}, robustes (a) → (b))", "",
                   "| Catégorie | Scénarios | (a) LLM seul | (b) chaîne |", "|---|---|---|---|"]
        categories: dict = {}
        for r in resultats:
            c = categories.setdefault(r["categorie"], [0, 0, 0])
            c[0] += 1
            c[1] += int(robuste(r, v_prod, "a"))
            c[2] += int(robuste(r, v_prod, "b"))
        for nom, (ns, ra_, rb_) in sorted(categories.items()):
            lignes.append(f"| {nom} | {ns} | {ra_}/{ns} | {rb_}/{ns} |")

        combis = [(v, c) for v in variantes for c in CONFIGS]
        lignes += ["", "| Scénario | Catégorie | Agent attendu → routé | "
                   + " | ".join(f"{v}{c}" for v, c in combis) + " |",
                   "|---|---|---|" + "---|" * len(combis)]
        for r in resultats:
            valides = [t for t in r["par_variante"][v_prod] if t["valide"]]
            route = valides[0]["agent_route"] if valides else "—"
            cellules = " | ".join(
                f"{sum(1 for t in r['par_variante'][v] if t['valide'] and t[c]['conforme'])}/{tirages}"
                for v, c in combis)
            lignes.append(f"| {r['id']} | {r['categorie']} | {r['agent_attendu']} → {route} | {cellules} |")

    # Coût et latence
    usages = [u for v in variantes for u in stats[v]["usages"]]
    tok_in, tok_out = tokens(usages)
    lat_toutes = [x for v in variantes for x in stats[v]["latences"]]
    metriques["cout_usd"] = cout_usd(usages)
    metriques["latence_moyenne_ms"] = sum(lat_toutes) / len(lat_toutes) if lat_toutes else 0.0
    lat_toutes.sort()
    metriques["latence_p95_ms"] = lat_toutes[min(len(lat_toutes) - 1, int(0.95 * len(lat_toutes)))] if lat_toutes else 0.0
    metriques["latence_mediane_ms"] = lat_toutes[len(lat_toutes) // 2] if lat_toutes else 0.0
    if v_prod in variantes and stats[v_prod]["tirages"]:
        # Coût moyen d'un message client en production (variante servie, chaîne b,
        # régénérations comprises ; hors juge et hors repli LLM du routage).
        metriques["cout_par_message_usd"] = cout_usd(stats[v_prod]["usages"]) / stats[v_prod]["tirages"]
    lignes += ["", f"- Coût du modèle évalué : **{metriques['cout_usd']:.3f} $** ({tok_in} tokens en entrée, "
                   f"{tok_out} en sortie, régénérations comprises) ; juge : {cout_usd(usages_juge):.3f} $",
               f"- Latence : moyenne {metriques['latence_moyenne_ms']:.0f} ms, p95 {metriques['latence_p95_ms']:.0f} ms"]

    if notes_juge:
        lignes += ["", f"**Notation par juge LLM** (`{modele_juge()}`, température 0, variante {v_prod}, "
                       f"chaîne (b), {len(notes_juge)} réponses notées)", "",
                   "| Critère | Moyenne /5 | Notes ≤ 2 |", "|---|---|---|"]
        for critere in CRITERES:
            notes = [nj[critere] for nj in notes_juge]
            moyenne = sum(notes) / len(notes)
            metriques[f"juge_{critere}"] = moyenne
            lignes.append(f"| {critere} | {moyenne:.2f} | {sum(1 for x in notes if x <= 2)} |")
        lignes += ["", "> Complément aux vérificateurs, non une mesure autonome : notes non "
                       "publiables avant la mesure d'accord juge/humain (section Calibration)."]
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

    lignes.append(erreurs_md([e for e in echecs if e["variante"] == v_prod or v_prod not in variantes],
                             ["id", "variante", "config", "tirage", "verificateur", "detail", "extrait"],
                             f"Contrôles en échec, variante en production ({v_prod})"))

    return {
        "nom": NOM,
        "titre": f"{TITRE} — volet A, mode live",
        "split": split,
        "mode": "live",
        "modele": settings.OPENROUTER_MODEL,
        "n": n,
        "metriques": metriques,
        "markdown": "\n".join(lignes),
        "erreurs": echecs,
        "resultats": resultats,
    }


def run(split: str = "test", mode: str = "controles", juge: bool = False,
        tirages: int = TIRAGES_DEFAUT, variantes=None) -> dict:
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
        resultat = asyncio.run(_run_live_async(split, juge, tirages, variantes))
        # Une mesure live n'a de sens que si les vérificateurs sont fiables : on
        # joint leur contrôle (hors ligne) pour que le seuil associé reste vérifié.
        controles = _run_controles(split)
        resultat["metriques"]["exactitude_verificateurs"] = controles["metriques"]["exactitude_verificateurs"]
        resultat["markdown"] += "\n\n" + controles["markdown"]
        return resultat
    raise ValueError(f"mode inconnu : {mode!r} (attendu 'controles' ou 'live')")
