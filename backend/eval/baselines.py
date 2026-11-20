# -*- coding: utf-8 -*-
"""Systèmes de référence (baselines) pour situer le routeur à base de regex.

Sans point de comparaison, « 0,70 d'exactitude » ne veut rien dire : ni bon ni
mauvais. On compare donc le routeur de production à deux références :

  - **MajoriteRouter** : répond toujours la classe la plus fréquente du jeu
    d'entraînement. C'est le plancher absolu — tout système doit le battre.
  - **NaiveBayesRouter** : Bayes naïf multinomial sur n-grammes de caractères et
    mots, entraîné sur le split dev. Sans dépendance externe (stdlib seule), et
    surtout **insensible aux accents et aux fautes de frappe**, là où une regex
    littérale comme `différence` rate « difference ».

Les deux sont entraînés sur dev et évalués sur test, exactement comme le routeur
de production est mesuré sur test. Le test de McNemar (metrics.mcnemar_exact)
dit ensuite si l'écart observé est statistiquement significatif.
"""
from __future__ import annotations

import math
import unicodedata
from collections import Counter, defaultdict
from typing import Dict, Iterable, List, Sequence, Tuple


def normaliser(texte: str) -> str:
    """Minuscules + suppression des accents + compression des espaces."""
    texte = (texte or "").lower()
    texte = unicodedata.normalize("NFD", texte)
    texte = "".join(c for c in texte if unicodedata.category(c) != "Mn")
    return " ".join(texte.split())


class MajoriteRouter:
    """Plancher : prédit toujours la classe majoritaire du jeu d'entraînement."""

    nom = "majorite"

    def __init__(self) -> None:
        self.classe = "agent_1"

    def entrainer(self, exemples: Sequence[Tuple[str, str]]) -> "MajoriteRouter":
        if exemples:
            self.classe = Counter(label for _, label in exemples).most_common(1)[0][0]
        return self

    def predire(self, texte: str) -> str:
        return self.classe


class NaiveBayesRouter:
    """Bayes naïf multinomial sur sac de traits (mots + n-grammes de caractères)."""

    nom = "bayes_naif"

    def __init__(self, ngram_min: int = 3, ngram_max: int = 5, alpha: float = 0.2) -> None:
        self.ngram_min = ngram_min
        self.ngram_max = ngram_max
        self.alpha = alpha  # lissage de Laplace/Lidstone
        self.log_prior: Dict[str, float] = {}
        self.log_vraisemblance: Dict[str, Dict[str, float]] = {}
        self.log_inconnu: Dict[str, float] = {}
        self.classes: List[str] = []

    def traits(self, texte: str) -> List[str]:
        norme = normaliser(texte)
        traits = [f"m:{mot}" for mot in norme.split() if mot]
        compact = f" {norme} "
        for n in range(self.ngram_min, self.ngram_max + 1):
            for i in range(len(compact) - n + 1):
                traits.append(f"c:{compact[i:i + n]}")
        return traits

    def entrainer(self, exemples: Sequence[Tuple[str, str]]) -> "NaiveBayesRouter":
        comptes: Dict[str, Counter] = defaultdict(Counter)
        docs = Counter()
        vocabulaire = set()

        for texte, label in exemples:
            docs[label] += 1
            for trait in self.traits(texte):
                comptes[label][trait] += 1
                vocabulaire.add(trait)

        self.classes = sorted(docs)
        total_docs = sum(docs.values()) or 1
        taille_vocab = len(vocabulaire) or 1

        for classe in self.classes:
            self.log_prior[classe] = math.log(docs[classe] / total_docs)
            total = sum(comptes[classe].values())
            denom = total + self.alpha * taille_vocab
            self.log_vraisemblance[classe] = {
                trait: math.log((n + self.alpha) / denom)
                for trait, n in comptes[classe].items()
            }
            self.log_inconnu[classe] = math.log(self.alpha / denom)
        return self

    def predire(self, texte: str) -> str:
        if not self.classes:
            return "agent_1"
        traits = self.traits(texte)
        meilleur, meilleur_score = self.classes[0], -math.inf
        for classe in self.classes:
            score = self.log_prior[classe]
            vrais = self.log_vraisemblance[classe]
            inconnu = self.log_inconnu[classe]
            for trait in traits:
                score += vrais.get(trait, inconnu)
            if score > meilleur_score:
                meilleur, meilleur_score = classe, score
        return meilleur


def entrainer_baselines(
    exemples_dev: Iterable[dict],
    champ_texte: str = "message",
    champ_label: str = "attendu",
) -> List[object]:
    """Entraîne les baselines sur le split dev et les retourne prêtes à prédire."""
    paires = [(item[champ_texte], item[champ_label]) for item in exemples_dev]
    return [MajoriteRouter().entrainer(paires), NaiveBayesRouter().entrainer(paires)]
