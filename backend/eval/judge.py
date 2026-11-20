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


async def noter(message_client: str, reponse: str, contexte: str = "") -> dict:
    """Note une réponse. Retourne {criteres..., justification, valide}."""
    demande = (
        f"CONTEXTE : {contexte or 'aucun'}\n\n"
        f"MESSAGE DU CLIENT :\n{message_client}\n\n"
        f"RÉPONSE DE L'AGENT :\n{reponse}"
    )
    try:
        # Modèle juge distinct et température 0 : la note ne doit pas dépendre du tirage.
        brut = await call_llm(PROMPT_JUGE, [], demande, model=modele_juge(), temperature=0)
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
