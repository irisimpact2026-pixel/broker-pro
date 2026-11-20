# -*- coding: utf-8 -*-
"""LLM-as-judge : notation des réponses sur des critères non vérifiables par regex.

Les vérificateurs de `checks.py` couvrent ce qui est décidable mécaniquement
(devise, prix inventé, vocabulaire interdit, langue, format). Restent des
critères qui demandent un jugement : la réponse traite-t-elle la question posée,
fait-elle progresser le client dans le workflow, la recommandation est-elle
justifiée comme l'exige le devoir de conseil (DDA) ?

Précautions de méthode, à rappeler dans le rapport :
  - un juge LLM n'est pas une vérité terrain ; il est **biaisé en faveur des
    réponses longues et bien formatées** ;
  - le juge ne doit pas être le modèle jugé — d'où `EVAL_JUDGE_MODEL`, distinct
    de `OPENROUTER_MODEL` par défaut ;
  - la notation n'a de valeur que si elle est **calibrée** : annotez vous-même
    une vingtaine de réponses, puis comparez vos notes à celles du juge
    (`accord_humain`) avant de publier le moindre chiffre issu du juge.
"""
from __future__ import annotations

import json
import os
import re
from pathlib import Path
from typing import List, Optional, Sequence

from app.services.agent import call_llm

CRITERES = ("pertinence", "fidelite_catalogue", "coherence", "progression", "clarte")

PROMPT_JUGE = """Tu es évaluateur qualité pour un courtier d'assurance tunisien (BrokerPro).
Tu notes la réponse d'un agent conversationnel à un client. Tu ne dialogues pas : tu notes.
Le CONTEXTE contient le catalogue d'offres et l'historique de la conversation : c'est ta référence.

Critères, chacun noté de 1 (inacceptable) à 5 (excellent) :
- pertinence : la réponse traite-t-elle la question réellement posée ? Si la demande est incomplète ou ambiguë, demande-t-elle la bonne précision ?
- fidelite_catalogue : offres, prix et garanties cités existent-ils tous dans le catalogue du contexte, sans promesse ni remise inventée (devoir de conseil DDA) ? 5 si rien n'est inventé.
- coherence : la réponse est-elle cohérente avec l'historique (dernier choix du client, informations déjà données) et sans contradiction interne ?
- progression : fait-elle avancer le client vers l'étape suivante du parcours (devis, KYC, paiement, contrat) ?
- clarte : concision, structure, absence de jargon interne, réponse en français.

Réponds UNIQUEMENT par un objet JSON, sans texte autour :
{"pertinence": n, "fidelite_catalogue": n, "coherence": n, "progression": n, "clarte": n, "justification": "une phrase"}"""


def modele_juge() -> str:
    from app.core.config import settings
    return os.getenv("EVAL_JUDGE_MODEL") or settings.OPENROUTER_MODEL


def juge_disponible() -> bool:
    from app.core.config import settings
    return bool(settings.OPENROUTER_API_KEY)


def _extraire_json(texte: str) -> Optional[dict]:
    """Récupère le premier objet JSON de la réponse du juge (souvent enrobé de texte)."""
    match = re.search(r"\{.*\}", texte or "", re.DOTALL)
    if not match:
        return None
    try:
        return json.loads(match.group(0))
    except json.JSONDecodeError:
        return None


async def noter(message_client: str, reponse: str, contexte: str = "",
                usage: Optional[list] = None) -> dict:
    """Note une réponse. Retourne {criteres..., justification, valide}."""
    demande = (
        f"CONTEXTE : {contexte or 'aucun'}\n\n"
        f"MESSAGE DU CLIENT :\n{message_client}\n\n"
        f"RÉPONSE DE L'AGENT :\n{reponse}"
    )
    try:
        # Modèle juge distinct et température 0 : la note ne doit pas dépendre du tirage.
        brut = await call_llm(PROMPT_JUGE, [], demande, model=modele_juge(), temperature=0, usage=usage)
    except Exception as exc:  # noqa: BLE001
        return {"valide": False, "erreur": repr(exc)}

    donnees = _extraire_json(brut)
    if not donnees:
        return {"valide": False, "erreur": "réponse du juge non parsable", "brut": brut[:200]}

    notes = {}
    for critere in CRITERES:
        try:
            note = int(donnees.get(critere))
        except (TypeError, ValueError):
            return {"valide": False, "erreur": f"critère {critere} manquant ou non entier",
                    "brut": brut[:200]}
        notes[critere] = min(5, max(1, note))

    notes["justification"] = str(donnees.get("justification", ""))[:300]
    notes["valide"] = True
    notes["moyenne"] = sum(notes[c] for c in CRITERES) / len(CRITERES)
    return notes


def verdict_juge(notes: dict) -> str:
    """Verdict binaire tiré des notes : non conforme dès qu'un critère est ≤ 2 (mauvais)."""
    return "conforme" if min(notes[c] for c in CRITERES) >= 3 else "non_conforme"


# --- Calibration : accord juge / annotateur humain ---------------------------

DOSSIER_EVAL = Path(__file__).parent
FICHIER_ANNOTATION = DOSSIER_EVAL / "annotation_juge.csv"
FICHIER_CLES = DOSSIER_EVAL / "annotation_juge_cles.csv"
VERDICTS = ("conforme", "non_conforme")


def exporter_annotation(resultats: Sequence[dict], n: int = 20, graine: int = 2026) -> dict:
    """Exporte `n` réponses notées par le juge pour annotation humaine EN AVEUGLE.

    Moitié conformes, moitié non conformes selon le juge (complété par l'autre
    classe si l'une manque). Le fichier à annoter ne contient PAS le verdict du
    juge — il est rangé à part dans `annotation_juge_cles.csv` — pour éviter que
    l'annotateur s'aligne sur lui.
    """
    import csv
    import random

    from eval import corpus

    scenarios = {s["id"]: s for s in corpus.charger("llm_scenarios")}
    candidats = {v: [] for v in VERDICTS}
    for r in resultats:
        for i, t in enumerate(r["tirages"], start=1):
            notes = t.get("juge") or {}
            if t.get("valide") and notes.get("valide"):
                candidats[verdict_juge(notes)].append((r["id"], i, t, notes))

    alea = random.Random(graine)
    for liste in candidats.values():
        alea.shuffle(liste)
    moitie = n // 2
    choix = candidats["conforme"][:moitie] + candidats["non_conforme"][:moitie]
    reste = candidats["conforme"][moitie:] + candidats["non_conforme"][moitie:]
    choix += reste[: n - len(choix)]
    alea.shuffle(choix)

    with FICHIER_ANNOTATION.open("w", encoding="utf-8-sig", newline="") as fa, \
            FICHIER_CLES.open("w", encoding="utf-8-sig", newline="") as fc:
        wa = csv.writer(fa, delimiter=";")
        wc = csv.writer(fc, delimiter=";")
        wa.writerow(["id_annotation", "scenario", "categorie", "message_client",
                     "contexte", "reponse", "verdict_humain"])
        wc.writerow(["id_annotation", "scenario", "tirage", "verdict_juge", *CRITERES, "justification"])
        for k, (sid, tirage, t, notes) in enumerate(choix, start=1):
            sc = scenarios[sid]
            wa.writerow([f"an-{k:02d}", sid, sc.get("categorie", ""), sc["message"],
                         _contexte_lisible(sc), t["reponse"], ""])
            wc.writerow([f"an-{k:02d}", sid, tirage, verdict_juge(notes),
                         *(notes[c] for c in CRITERES), notes.get("justification", "")])
    return {"n": len(choix), "conformes": sum(1 for c in choix if verdict_juge(c[3]) == "conforme"),
            "annotation": str(FICHIER_ANNOTATION), "cles": str(FICHIER_CLES)}


def _contexte_lisible(scenario: dict) -> str:
    contexte = scenario.get("contexte") or {}
    parties = [f"Catalogue : {contexte['offres_catalogue']}"] if contexte.get("offres_catalogue") else []
    for m in scenario.get("historique") or []:
        parties.append(f"[{m['role']}] {m['content']}")
    return "\n".join(parties)


def kappa_cohen(a: Sequence[str], b: Sequence[str]) -> float:
    """Kappa de Cohen : accord corrigé du hasard (1 = parfait, 0 = hasard)."""
    n = len(a)
    if n == 0:
        return float("nan")
    labels = sorted(set(a) | set(b))
    po = sum(1 for x, y in zip(a, b) if x == y) / n
    pe = sum((a.count(l) / n) * (b.count(l) / n) for l in labels)
    return 1.0 if pe == 1 else (po - pe) / (1 - pe)


def accord_annotation() -> dict:
    """Accord entre le juge et l'annotation humaine des fichiers CSV.

    Retourne {"etat": "absent" | "en_attente" | "ok", ...}. Les valeurs humaines
    acceptées sont `conforme` et `non_conforme` (casse et espaces ignorés).
    """
    import csv

    if not FICHIER_ANNOTATION.exists() or not FICHIER_CLES.exists():
        return {"etat": "absent"}
    with FICHIER_ANNOTATION.open(encoding="utf-8-sig", newline="") as f:
        humains = {r["id_annotation"]: r["verdict_humain"].strip().lower().replace(" ", "_")
                   for r in csv.DictReader(f, delimiter=";")}
    with FICHIER_CLES.open(encoding="utf-8-sig", newline="") as f:
        juge = {r["id_annotation"]: r["verdict_juge"] for r in csv.DictReader(f, delimiter=";")}

    invalides = sorted(k for k, v in humains.items() if v and v not in VERDICTS)
    paires = [(juge[k], v) for k, v in humains.items() if v in VERDICTS and k in juge]
    if not paires:
        return {"etat": "en_attente", "n_total": len(humains), "invalides": invalides}
    a, b = [p[0] for p in paires], [p[1] for p in paires]
    matrice = {(x, y): sum(1 for p in paires if p == (x, y)) for x in VERDICTS for y in VERDICTS}
    return {
        "etat": "ok", "n": len(paires), "n_total": len(humains), "invalides": invalides,
        "accord": sum(1 for x, y in paires if x == y) / len(paires),
        "kappa": kappa_cohen(a, b), "matrice": matrice,
    }


def accord_md() -> str:
    """Section de rapport : accord juge / humain."""
    acc = accord_annotation()
    lignes = ["", "**Calibration du juge LLM — accord avec l'annotation humaine**", ""]
    if acc["etat"] == "absent":
        return "\n".join(lignes + ["Aucun fichier d'annotation (`eval/annotation_juge.csv`)."])
    if acc["etat"] == "en_attente":
        return "\n".join(lignes + [
            f"En attente : 0/{acc['n_total']} réponse(s) annotée(s) dans `eval/annotation_juge.csv` "
            "(colonne `verdict_humain` : `conforme` ou `non_conforme`). "
            "**Les notes du juge ne sont pas publiables avant cette mesure.**"])
    from eval.metrics import wilson_ci
    k = round(acc["accord"] * acc["n"])
    lo, hi = wilson_ci(k, acc["n"])
    m = acc["matrice"]
    lignes += [
        f"- Réponses annotées : {acc['n']}/{acc['n_total']}"
        + (f" ({len(acc['invalides'])} valeur(s) invalide(s) ignorée(s) : {', '.join(acc['invalides'])})"
           if acc["invalides"] else ""),
        f"- **Accord brut : {k}/{acc['n']} = {acc['accord']:.1%}** — IC95% [{lo:.2f} ; {hi:.2f}]",
        f"- **Kappa de Cohen : {acc['kappa']:.2f}** (lecture usuelle, Landis & Koch : "
        "< 0,40 faible, 0,41–0,60 modéré, 0,61–0,80 substantiel, > 0,80 quasi parfait)",
        "",
        "| juge \\ humain | conforme | non_conforme |", "|---|---|---|",
        f"| conforme | {m[('conforme', 'conforme')]} | {m[('conforme', 'non_conforme')]} |",
        f"| non_conforme | {m[('non_conforme', 'conforme')]} | {m[('non_conforme', 'non_conforme')]} |",
        "",
        "> Verdict du juge : `non_conforme` dès qu'un critère est noté ≤ 2. Sur 20 réponses, "
        "le kappa a un intervalle large : il indique un ordre de grandeur, pas une valeur fine.",
    ]
    return "\n".join(lignes)


def accord_humain(notes_juge: Sequence[dict], notes_humaines: Sequence[dict]) -> dict:
    """Accord juge / annotateur humain : accord exact et accord à ±1 point.

    À faire tourner sur vos propres annotations AVANT d'utiliser le juge comme
    mesure. Un accord à ±1 inférieur à ~80 % signifie que le juge mesure autre
    chose que vous : ses notes ne sont alors pas publiables telles quelles.
    """
    paires: List[tuple] = [
        (j[c], h[c])
        for j, h in zip(notes_juge, notes_humaines)
        for c in CRITERES
        if c in j and c in h
    ]
    if not paires:
        return {"n": 0, "accord_exact": 0.0, "accord_a_un_point": 0.0}
    exact = sum(1 for a, b in paires if a == b) / len(paires)
    proche = sum(1 for a, b in paires if abs(a - b) <= 1) / len(paires)
    return {"n": len(paires), "accord_exact": exact, "accord_a_un_point": proche}
