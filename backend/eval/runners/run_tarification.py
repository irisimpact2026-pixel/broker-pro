# -*- coding: utf-8 -*-
"""N3 — Évaluation du moteur métier : tarification, scoring, normalisation, DDA.

Ces composants sont déterministes : les évaluer par une « exactitude » n'aurait
pas de sens. On les évalue par deux familles de vérifications :

  - **golden tests** : entrées fixées → sorties attendues, calculées à la main
    depuis le barème documenté. Détecte toute dérive de barème non intentionnelle.
  - **invariants métier** (property tests) : propriétés qui doivent tenir pour
    TOUTE entrée — monotonie de la prime avec la durée, le nombre de voyageurs,
    la zone et l'âge ; prime plancher ; bornes des données normalisées ;
    complétude de la fiche de conseil DDA.

Un golden test qui casse signale un changement de barème. Un invariant qui casse
signale un bug de logique : c'est plus grave, et ça ne se voit pas en démo.
"""
from __future__ import annotations

from typing import List

from app.services.agent import (
    NIVEAU_TARIF_JOUR,
    ZONE_FACTEUR_VOYAGE,
    build_fiche_conseil,
    compute_risk_score,
    compute_voyage_prime,
    facteur_age_voyage,
    resolve_nb_jours,
    validate_vehicule_data,
)

NOM = "tarification"
TITRE = "N3 — Moteur métier (tarification, scoring, DDA)"


class _Offre:
    """Double de test minimal : expose les attributs lus par build_fiche_conseil."""

    def __init__(self, id_, nom, garanties, prime=None, tarif_jour=None, franchise=None, niveau=None):
        self.id = id_
        self.nom = nom
        self.garanties = garanties
        self.prime_annuelle_min = prime
        self.tarif_jour = tarif_jour
        self.franchise = franchise
        self.niveau = niveau


def _verif(resultats: List[dict], famille: str, nom: str, ok: bool, detail: str = "") -> None:
    resultats.append({"famille": famille, "nom": nom, "ok": bool(ok), "detail": detail})


def _golden(resultats: List[dict]) -> None:
    g = lambda nom, obtenu, attendu: _verif(  # noqa: E731
        resultats, "golden", nom, obtenu == attendu,
        f"obtenu={obtenu!r} attendu={attendu!r}",
    )

    # Barème voyage : base(niveau) x jours x zone x âge x voyageurs, puis options.
    g("voyage essentiel/europe/15j/1pers/30ans",
      compute_voyage_prime(niveau="essentiel", zone="europe", nb_jours=15,
                           nb_voyageurs=1, age_max=30), 60.0)
    g("voyage premium/monde/10j/2pers/70ans/+annulation",
      compute_voyage_prime(niveau="premium", zone="monde", nb_jours=10, nb_voyageurs=2,
                           age_max=70, options=["annulation"]), 607.2)
    g("voyage confort/maghreb/3j — prime plancher 25 DT",
      compute_voyage_prime(niveau="confort", zone="maghreb", nb_jours=3,
                           nb_voyageurs=1, age_max=40), 25.0)
    g("voyage essentiel/monde_hors_us/20j/82ans/+bagages+covid",
      compute_voyage_prime(niveau="essentiel", zone="monde_hors_us", nb_jours=20,
                           nb_voyageurs=1, age_max=82,
                           options=["bagages", "covid"]), 308.88)
    g("voyage tarif_jour du catalogue prioritaire sur le niveau",
      compute_voyage_prime(niveau="premium", zone="europe", nb_jours=7,
                           nb_voyageurs=1, age_max=30, tarif_jour=6.5), 45.5)

    # Scoring risque auto : 600 DT de base, facteurs multiplicatifs.
    profil_neutre = compute_risk_score({})
    g("scoring profil par défaut (30 ans, 0 sinistre)",
      profil_neutre["prime_recommandee_dt"], 540.0)
    g("scoring profil par défaut — classe", profil_neutre["classe_risque"], "standard")

    pire = compute_risk_score({"age": 22, "annees_permis": 1, "nb_sinistres": 2,
                               "valeur_venale": 90000, "zone": "tunis"})
    g("scoring profil cumulant tous les malus", pire["prime_recommandee_dt"], 1480.05)
    g("scoring profil cumulant tous les malus — classe", pire["classe_risque"], "élevé")
    g("scoring profil cumulant tous les malus — 5 facteurs tracés", len(pire["facteurs"]), 5)

    senior = compute_risk_score({"age": 70, "annees_permis": 30, "nb_sinistres": 1,
                                 "valeur_venale": 30000, "zone": "autre"})
    g("scoring senior 1 sinistre — ni bonus ni malus sinistre",
      senior["prime_recommandee_dt"], 690.0)
    g("scoring senior 1 sinistre — classe", senior["classe_risque"], "moyen")

    # Durée de séjour : dates prioritaires, bornage, repli.
    g("durée depuis dates (inclusive)",
      resolve_nb_jours({"date_depart": "2026-07-01", "date_retour": "2026-07-10"}), 10)
    g("durée plafonnée à 365 j", resolve_nb_jours({"nb_jours": 500}), 365)
    g("durée par défaut sans donnée", resolve_nb_jours({}), 15)
    g("durée : dates incohérentes → repli sur le défaut",
      resolve_nb_jours({"date_depart": "2026-07-10", "date_retour": "2026-07-01"}), 15)

    # Normalisation des données véhicule.
    normalise = validate_vehicule_data({
        "immatriculation": " 123 tu 4567 ", "marque": "peugeot", "modele": "208 ",
        "annee": 1960, "puissance_fiscale": 50, "antecedents": 9, "usage": "xxx",
    })
    g("normalisation immatriculation", normalise["immatriculation"], "123 TU 4567")
    g("normalisation marque", normalise["marque"], "Peugeot")
    g("normalisation modèle", normalise["modele"], "208")
    g("année hors plage rejetée", normalise["annee"], None)
    g("puissance fiscale hors plage rejetée", normalise["puissance_fiscale"], None)
    g("antécédents bornés à 5", normalise["antecedents"], 5)
    g("usage inconnu → perso", normalise["usage"], "perso")


def _invariants(resultats: List[dict]) -> None:
    # Monotonie : la prime ne doit jamais décroître quand le risque croît.
    durees = [1, 5, 15, 30, 90, 180, 365]
    primes = [compute_voyage_prime(niveau="confort", zone="europe", nb_jours=j,
                                   nb_voyageurs=1, age_max=40) for j in durees]
    _verif(resultats, "invariant", "prime croissante avec la durée",
           all(a <= b for a, b in zip(primes, primes[1:])), str(primes))

    voyageurs = [compute_voyage_prime(niveau="confort", zone="europe", nb_jours=10,
                                      nb_voyageurs=n, age_max=40) for n in range(1, 7)]
    _verif(resultats, "invariant", "prime croissante avec le nombre de voyageurs",
           all(a <= b for a, b in zip(voyageurs, voyageurs[1:])), str(voyageurs))

    zones = ["maghreb", "europe", "monde_hors_us", "monde"]
    par_zone = [compute_voyage_prime(niveau="premium", zone=z, nb_jours=30,
                                     nb_voyageurs=1, age_max=40) for z in zones]
    _verif(resultats, "invariant", "prime croissante avec l'éloignement de la zone",
           all(a <= b for a, b in zip(par_zone, par_zone[1:])), str(dict(zip(zones, par_zone))))

    ages = [20, 40, 65, 66, 70, 75, 76, 80, 81, 95]
    facteurs = [facteur_age_voyage(a) for a in ages]
    _verif(resultats, "invariant", "facteur d'âge non décroissant",
           all(a <= b for a, b in zip(facteurs, facteurs[1:])), str(dict(zip(ages, facteurs))))

    _verif(resultats, "invariant", "facteur d'âge neutre si âge inconnu",
           facteur_age_voyage(None) == 1.0)

    # Prime plancher : jamais en dessous de 25 DT, quelle que soit l'entrée.
    extremes = [
        compute_voyage_prime(niveau="essentiel", zone="maghreb", nb_jours=1, nb_voyageurs=1),
        compute_voyage_prime(niveau="essentiel", zone="maghreb", nb_jours=1,
                             nb_voyageurs=1, tarif_jour=0.01),
        compute_voyage_prime(niveau="inconnu", zone="inconnue", nb_jours=1, nb_voyageurs=0),
    ]
    _verif(resultats, "invariant", "prime plancher 25 DT respectée",
           all(p >= 25.0 for p in extremes), str(extremes))

    # Robustesse : un niveau ou une zone inconnus ne doivent pas lever d'exception.
    try:
        compute_voyage_prime(niveau="zzz", zone="zzz", nb_jours=10,
                             nb_voyageurs=1, age_max=None, options=["inexistante"])
        _verif(resultats, "invariant", "niveau/zone/option inconnus tolérés", True)
    except Exception as exc:  # noqa: BLE001
        _verif(resultats, "invariant", "niveau/zone/option inconnus tolérés", False, repr(exc))

    # Déterminisme : même entrée, même sortie (exigence d'opposabilité d'un tarif).
    args = dict(niveau="confort", zone="europe", nb_jours=12, nb_voyageurs=2,
                age_max=68, options=["annulation", "bagages"])
    _verif(resultats, "invariant", "tarification déterministe",
           len({compute_voyage_prime(**args) for _ in range(5)}) == 1)

    # Options : ajouter une garantie ne peut pas faire baisser la prime.
    sans = compute_voyage_prime(niveau="confort", zone="europe", nb_jours=10, nb_voyageurs=1)
    for option in ("annulation", "bagages", "sports", "covid"):
        avec = compute_voyage_prime(niveau="confort", zone="europe", nb_jours=10,
                                    nb_voyageurs=1, options=[option])
        _verif(resultats, "invariant", f"option « {option} » n'abaisse pas la prime",
               avec >= sans, f"sans={sans} avec={avec}")

    # Cohérence du barème lui-même.
    niveaux = ["essentiel", "confort", "premium"]
    tarifs = [NIVEAU_TARIF_JOUR[n] for n in niveaux]
    _verif(resultats, "invariant", "barème niveaux ordonné (essentiel < confort < premium)",
           all(a < b for a, b in zip(tarifs, tarifs[1:])), str(dict(zip(niveaux, tarifs))))
    _verif(resultats, "invariant", "tous les facteurs de zone sont strictement positifs",
           all(v > 0 for v in ZONE_FACTEUR_VOYAGE.values()))

    # Scoring : bornes et monotonie sur les antécédents de sinistres.
    base = compute_risk_score({"age": 35, "annees_permis": 10, "nb_sinistres": 0})["prime_recommandee_dt"]
    un = compute_risk_score({"age": 35, "annees_permis": 10, "nb_sinistres": 1})["prime_recommandee_dt"]
    deux = compute_risk_score({"age": 35, "annees_permis": 10, "nb_sinistres": 3})["prime_recommandee_dt"]
    _verif(resultats, "invariant", "prime croissante avec les sinistres",
           base <= un <= deux, f"0={base} 1={un} 3={deux}")

    _verif(resultats, "invariant", "scoring robuste à un profil vide",
           compute_risk_score({})["prime_recommandee_dt"] > 0)
    _verif(resultats, "invariant", "chaque malus/bonus appliqué est tracé",
           len(compute_risk_score({"age": 22, "nb_sinistres": 2})["facteurs"]) >= 2)

    # Normalisation : bornes toujours respectées, y compris sur entrées aberrantes.
    aberrants = [
        {"annee": "abc", "puissance_fiscale": "x", "antecedents": None},
        {"annee": -5, "puissance_fiscale": 0, "antecedents": -3},
        {"annee": 9999, "puissance_fiscale": 999, "antecedents": 99},
        {},
    ]
    ok, detail = True, []
    for entree in aberrants:
        r = validate_vehicule_data(entree)
        # `.get` et non `[]` : un champ absent en entrée reste absent en sortie,
        # la fonction ne fabrique pas de valeur par défaut (comportement voulu).
        annee, puissance = r.get("annee"), r.get("puissance_fiscale")
        valide = (
            (annee is None or 1970 <= annee <= 2100)
            and (puissance is None or 1 <= puissance <= 30)
            and 0 <= r.get("antecedents", 0) <= 5
            and r.get("usage") in ("perso", "commercial")
        )
        if not valide:
            detail.append(f"{entree} -> {r}")
        ok &= valide
    _verif(resultats, "invariant", "normalisation véhicule robuste aux entrées aberrantes",
           ok, " ; ".join(detail))


def _dda(resultats: List[dict]) -> None:
    """La fiche de conseil est la trace opposable du devoir de conseil (DDA)."""
    offres = [
        _Offre("1", "Auto Tous Risques", ["dommages", "vol"], prime=1200, franchise=300),
        _Offre("2", "Auto Tiers", ["rc"], prime=600, franchise=500),
        _Offre("3", "Auto Tiers Étendu", ["rc", "bris"], prime=850, franchise=400),
    ]
    fiche = build_fiche_conseil(
        produit="auto",
        contexte_collecte={
            "vehicule": {"valeur_venale": 95000, "marque": "Kia"},
            "conducteur_principal": {"antecedents_sinistres_5ans": 2},
            "souscription": {"type_couverture": "tous_risques"},
        },
        offre=offres[0],
        candidates=offres,
    )
    _verif(resultats, "dda", "fiche auto : besoins exprimés tracés",
           bool(fiche["besoins_exprimes"].get("vehicule")))
    _verif(resultats, "dda", "fiche auto : offre recommandée nommée et chiffrée",
           fiche["offre_recommandee"]["nom"] == "Auto Tous Risques"
           and fiche["offre_recommandee"]["prime"] == 1200)
    _verif(resultats, "dda", "fiche auto : justification non vide",
           len(fiche["justification"]) >= 1, str(fiche["justification"]))
    _verif(resultats, "dda", "fiche auto : valeur élevée justifiée",
           any("valeur élevée" in j for j in fiche["justification"]))
    _verif(resultats, "dda", "fiche auto : antécédents justifiés",
           any("Antécédents" in j for j in fiche["justification"]))
    _verif(resultats, "dda", "fiche auto : alternatives listées sans l'offre retenue",
           {a["nom"] for a in fiche["offres_alternatives"]} == {"Auto Tiers", "Auto Tiers Étendu"})

    offres_v = [
        _Offre("10", "Voyage Essentiel", ["medical"], tarif_jour=4.0, niveau="essentiel"),
        _Offre("11", "Voyage Premium", ["medical", "annulation"], tarif_jour=11.0, niveau="premium"),
    ]
    fiche_v = build_fiche_conseil(
        produit="voyage",
        contexte_collecte={
            "voyage": {"zone": "europe", "age_voyageur_principal": 72},
            "souscription": {"niveau_couverture": "premium"},
        },
        offre=offres_v[1],
        candidates=offres_v,
    )
    _verif(resultats, "dda", "fiche voyage : obligation Schengen rappelée",
           any("Schengen" in j for j in fiche_v["justification"]), str(fiche_v["justification"]))
    _verif(resultats, "dda", "fiche voyage : surprime âge justifiée",
           any("72 ans" in j for j in fiche_v["justification"]))

    # Cas sans facteur particulier : une justification par défaut doit exister,
    # sinon la trace DDA serait vide donc inopposable.
    fiche_min = build_fiche_conseil(
        produit="auto", contexte_collecte={}, offre=offres[1], candidates=offres[1:2],
    )
    _verif(resultats, "dda", "fiche minimale : justification de repli présente",
           len(fiche_min["justification"]) >= 1, str(fiche_min["justification"]))


def run(split: str = "test") -> dict:
    resultats: List[dict] = []
    _golden(resultats)
    _invariants(resultats)
    _dda(resultats)

    echecs = [r for r in resultats if not r["ok"]]
    par_famille = {}
    for r in resultats:
        f = par_famille.setdefault(r["famille"], {"n": 0, "ok": 0})
        f["n"] += 1
        f["ok"] += int(r["ok"])

    lignes = [
        f"### {TITRE} — {len(resultats)} vérifications",
        "",
        f"- **Réussite : {len(resultats) - len(echecs)}/{len(resultats)} "
        f"= {(len(resultats) - len(echecs)) / len(resultats):.1%}**",
        "",
        "| Famille | Réussies | Total |", "|---|---|---|",
    ]
    for famille, v in sorted(par_famille.items()):
        lignes.append(f"| {famille} | {v['ok']} | {v['n']} |")

    if echecs:
        lignes += ["", f"**Échecs ({len(echecs)})**", "",
                   "| Famille | Vérification | Détail |", "|---|---|---|"]
        for e in echecs:
            lignes.append(f"| {e['famille']} | {e['nom']} | {e['detail'].replace('|', '/')} |")
    else:
        lignes += ["", "Aucun échec.", ""]

    return {
        "nom": NOM,
        "titre": TITRE,
        "split": "n/a",
        "n": len(resultats),
        "metriques": {
            "taux_reussite": (len(resultats) - len(echecs)) / len(resultats) if resultats else 0.0,
            "echecs": float(len(echecs)),
        },
        "markdown": "\n".join(lignes) + "\n",
        "erreurs": echecs,
    }
