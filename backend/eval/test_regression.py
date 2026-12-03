# -*- coding: utf-8 -*-
"""Garde-fous de non-régression, exécutables en CI.

    pytest eval/ -v

Volontairement placé dans `eval/` et non dans `tests/` : la suite `tests/` ouvre
une connexion MongoDB via son conftest, alors que toute cette évaluation tourne
hors ligne, sans base et sans clé API. Elle peut donc s'exécuter sur n'importe
quel poste ou runner de CI.
"""
from __future__ import annotations

import pytest

from eval import corpus, report
from eval.runners import (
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
}

JEUX = {
    "routing": ("message", ["agent_1", "agent_2", "agent_3", "agent_4", "agent_5", "agent_6"]),
    "produit": ("message", ["auto", "voyage"]),
    "off_topic": ("message", ["metier", "hors_sujet"]),
    "doc_type": ("texte", ["cin", "carte_grise", "permis", "vignette", "constat",
                           "facture", "autre"]),
}


# --- Intégrité des jeux de données -------------------------------------------

@pytest.mark.parametrize("nom", sorted(JEUX))
def test_corpus_integre(nom):
    champ, labels = JEUX[nom]
    items = corpus.charger(nom)
    assert items, f"{nom} : corpus vide"

    identifiants = [it["id"] for it in items]
    assert len(identifiants) == len(set(identifiants)), f"{nom} : identifiants dupliqués"

    for item in items:
        assert item.get(champ) is not None, f"{nom}/{item['id']} : champ '{champ}' manquant"
        assert item["attendu"] in labels, f"{nom}/{item['id']} : label inconnu {item['attendu']!r}"
        assert item["split"] in ("dev", "test"), f"{nom}/{item['id']} : split invalide"


@pytest.mark.parametrize("nom", sorted(JEUX))
def test_corpus_splits_disjoints_et_peuples(nom):
    dev = {it["id"] for it in corpus.charger(nom, split="dev")}
    test = {it["id"] for it in corpus.charger(nom, split="test")}
    assert dev and test, f"{nom} : un split est vide"
    assert not (dev & test), f"{nom} : identifiants présents dans les deux splits"


@pytest.mark.parametrize("nom", sorted(JEUX))
def test_corpus_toutes_classes_dans_le_test(nom):
    """Une classe absente du split test n'est pas mesurée — donc pas garantie."""
    _, labels = JEUX[nom]
    presents = {it["attendu"] for it in corpus.charger(nom, split="test")}
    manquantes = set(labels) - presents
    assert not manquantes, f"{nom} : classes non représentées dans le test : {sorted(manquantes)}"


def test_corpus_routing_equilibre():
    """Un corpus déséquilibré rend l'exactitude globale trompeuse."""
    repartition = corpus.repartition(corpus.charger("routing"), "attendu")
    mini, maxi = min(repartition.values()), max(repartition.values())
    assert maxi / mini <= 1.5, f"routing : classes déséquilibrées {repartition}"


# --- Seuils de non-régression ------------------------------------------------

@pytest.fixture(scope="module")
def resultats():
    sorties = [module.run(split="test") for module in RUNNERS.values()]
    sorties.append(run_llm.run(mode="controles"))
    return sorties


def test_aucun_seuil_franchi(resultats):
    violations = report.verifier_seuils(resultats, report.charger_seuils())
    details = "\n".join(
        f"  - {v['runner']}.{v['metrique']} : {v['probleme']}" for v in violations
    )
    assert not violations, f"{len(violations)} seuil(s) de non-régression franchi(s) :\n{details}"


def test_moteur_metier_sans_echec():
    """Golden tests et invariants métier : aucune tolérance, ils sont déterministes."""
    resultat = run_tarification.run()
    echecs = "\n".join(f"  - [{e['famille']}] {e['nom']} : {e['detail']}"
                       for e in resultat["erreurs"])
    assert resultat["metriques"]["echecs"] == 0, f"Vérifications métier en échec :\n{echecs}"


def test_verificateurs_llm_fiables():
    """Les vérificateurs doivent détecter sans faute les cas étiquetés."""
    resultat = run_llm.run(mode="controles")
    assert resultat["metriques"]["exactitude_verificateurs"] == 1.0, (
        "Un vérificateur ne détecte pas ce qu'il prétend détecter — "
        "toute mesure de la couche LLM devient ininterprétable.\n"
        + "\n".join(f"  - {e['id']} ({e['verificateur']}) : {e['detail']}"
                    for e in resultat["erreurs"])
    )


# --- Cohérence entre l'évaluation et le code de production --------------------

def test_labels_du_corpus_alignes_sur_le_routage_de_production():
    """Le corpus ne doit jamais cibler un agent qui n'existe plus en production.

    C'est le défaut qui rendait l'ancien script `scripts/eval_routing.py` muet :
    il évaluait un `agent_7` absent du routeur réel.
    """
    from app.services.agent import AGENT_DEFAUT, INTENT_ROUTING

    agents_production = set(INTENT_ROUTING.values()) | {AGENT_DEFAUT}
    agents_corpus = {it["attendu"] for it in corpus.charger("routing")}
    assert agents_corpus <= agents_production, (
        f"Le corpus cible des agents inexistants : {sorted(agents_corpus - agents_production)}"
    )


def test_runners_appellent_bien_le_code_de_production():
    """Le routeur évalué est l'objet importé depuis app.services.agent, pas une copie."""
    from app.services import agent as agent_prod

    assert run_routing.detect_intent_explain is agent_prod.detect_intent_explain
    assert run_produit.detect_produit is agent_prod.detect_produit
    assert run_off_topic.is_off_topic is agent_prod.is_off_topic
