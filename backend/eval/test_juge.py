# -*- coding: utf-8 -*-
"""Calcul d'accord juge / humain — hors ligne."""
from __future__ import annotations

import math

from eval.judge import CRITERES, kappa_cohen, verdict_juge


def test_kappa_cohen_valeurs_de_reference():
    assert kappa_cohen(["c", "n", "c", "n"], ["c", "n", "c", "n"]) == 1.0
    # po = 0.5, pe = 0.5 : accord égal au hasard
    assert math.isclose(kappa_cohen(["c", "c", "n", "n"], ["c", "n", "c", "n"]), 0.0)
    # po = 0.8 ; pe = 0.6*0.6 + 0.4*0.4 = 0.52 ; kappa = 0.28 / 0.48
    a = ["c"] * 6 + ["n"] * 4
    b = ["c"] * 5 + ["n"] + ["c"] + ["n"] * 3
    assert math.isclose(kappa_cohen(a, b), 0.28 / 0.48)


def test_verdict_juge_seuil():
    notes = {c: 4 for c in CRITERES}
    assert verdict_juge(notes) == "conforme"
    notes[CRITERES[1]] = 2
    assert verdict_juge(notes) == "non_conforme"
