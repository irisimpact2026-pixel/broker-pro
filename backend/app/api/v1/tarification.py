"""
Tarification — calcul de prime et classement des offres pour le parcours client.
POST /calculer       — tarification rapide (VehiculeData simplifié)
POST /devis-complet  — tarification complète avec dossier conducteur + souscription
"""
from fastapi import APIRouter, Depends

from app.models.schemas import (
    User, Offre, Compagnie,
    VehiculeData, DemandeDevis, DemandeDevisVoyage,
)
from app.core.dependencies import get_current_user
from app.services.agent import (
    validate_vehicule_data,
    compute_voyage_prime, compute_auto_prime, offre_correspond_couverture, selectionner_offres,
    resolve_nb_jours, niveau_from_offre,
    NIVEAU_TARIF_JOUR, NIVEAU_PLAFOND, ZONE_FACTEUR_VOYAGE,
)

router = APIRouter()


# ─── Tarification rapide ──────────────────────────────────────────────────────

@router.post("/calculer")
async def calculer_tarification(
    data: VehiculeData,
    current_user: User = Depends(get_current_user),
):
    vehicule = validate_vehicule_data(data.model_dump())

    offres_docs = await Offre.find(Offre.is_active == True, Offre.type_assurance == "auto").to_list()

    result = []
    for offre in offres_docs:
        compagnie = await Compagnie.get(offre.compagnie_id)

        prime_base = offre.prime_annuelle_min
        antecedents = vehicule.get("antecedents", 0)
        puissance = vehicule.get("puissance_fiscale") or 7
        usage = vehicule.get("usage", "perso")
        annee = vehicule.get("annee")

        prime_estimee = prime_base
        if antecedents > 0:
            prime_estimee *= 1 + antecedents * 0.15
        if puissance > 10:
            prime_estimee *= 1 + (puissance - 10) * 0.04
        if usage == "commercial":
            prime_estimee *= 1.25
        if annee and annee < 2010:
            prime_estimee *= 1.1

        prime_estimee = round(prime_estimee, 2)
        score = round((len(offre.garanties) * 100) / max(prime_estimee, 1), 4)

        result.append({
            "offre_id": str(offre.id),
            "nom": offre.nom,
            "compagnie": compagnie.nom if compagnie else "Inconnue",
            "prime_estimee": prime_estimee,
            "prime_annuelle_min": offre.prime_annuelle_min,
            "prime_annuelle_max": offre.prime_annuelle_max,
            "franchise": offre.franchise,
            "garanties": offre.garanties,
            "score_qualite_prix": score,
        })

    result.sort(key=lambda x: x["score_qualite_prix"], reverse=True)

    if not result:
        base = 800 if vehicule.get("usage") == "commercial" else 500
        pf = vehicule.get("puissance_fiscale") or 7
        base += pf * 20
        base += vehicule.get("antecedents", 0) * 150
        if vehicule.get("annee") and vehicule["annee"] < 2010:
            base += 200

        result = [
            {
                "offre_id": None,
                "nom": "Estimation indicative calculée — Tous Risques",
                "compagnie": "Calcul automatique",
                "prime_estimee": round(base * 1.2, 2),
                "prime_annuelle_min": round(base, 2),
                "prime_annuelle_max": round(base * 1.5, 2),
                "franchise": 500,
                "garanties": ["Responsabilité civile", "Dommages collision", "Vol & incendie", "Bris de glace"],
                "score_qualite_prix": 0.8,
            },
            {
                "offre_id": None,
                "nom": "Estimation indicative calculée — Tiers Étendu",
                "compagnie": "Calcul automatique",
                "prime_estimee": round(base * 0.8, 2),
                "prime_annuelle_min": round(base * 0.7, 2),
                "prime_annuelle_max": round(base * 1.0, 2),
                "franchise": 300,
                "garanties": ["Responsabilité civile", "Vol & incendie"],
                "score_qualite_prix": 0.6,
            },
            {
                "offre_id": None,
                "nom": "Estimation indicative calculée — Tiers Simple",
                "compagnie": "Calcul automatique",
                "prime_estimee": round(base * 0.5, 2),
                "prime_annuelle_min": round(base * 0.4, 2),
                "prime_annuelle_max": round(base * 0.6, 2),
                "franchise": 200,
                "garanties": ["Responsabilité civile"],
                "score_qualite_prix": 0.4,
            },
        ]

    return {
        "vehicule": vehicule,
        "offres": result[:5],
    }


# ─── Tarification complète (dossier complet API assureur) ─────────────────────

def _calcul_score_risque(data: DemandeDevis) -> dict:
    """Score de risque interne — jamais montré au client."""
    score = 50
    c = data.conducteur_principal
    v = data.vehicule

    score += c.antecedents_sinistres_5ans * 10
    if c.coefficient_bonus_malus > 1:
        score += (c.coefficient_bonus_malus - 1) * 20
    if c.age and c.age < 25:
        score += 15
    if c.age and c.age > 70:
        score += 10
    if v.usage == "commercial":
        score += 10
    if v.puissance_fiscale and v.puissance_fiscale > 10:
        score += (v.puissance_fiscale - 10) * 2
    if not v.systeme_antivol:
        score += 5
    if v.parking_nuit in ("rue", "parking_public"):
        score += 8

    niveau = "faible" if score < 60 else "moyen" if score < 80 else "eleve"
    return {"score": min(100, round(score, 1)), "niveau": niveau}


@router.post("/devis-complet")
async def devis_complet(
    data: DemandeDevis,
    current_user: User = Depends(get_current_user),
):
    """Tarification enrichie depuis le dossier complet (conducteur + souscription)."""
    v = data.vehicule
    c = data.conducteur_principal
    s = data.souscription

    puissance = v.puissance_fiscale or 7
    annee = v.annee_fabrication
    usage = v.usage
    valeur_venale = v.valeur_venale or 0
    antecedents = c.antecedents_sinistres_5ans
    cbm = c.coefficient_bonus_malus if c.coefficient_bonus_malus else 1.0
    age = c.age
    type_couverture = s.type_couverture or "tiers_simple"

    offres_docs = await Offre.find(Offre.is_active == True, Offre.type_assurance == "auto").to_list()
    # Seules les offres qui répondent à la couverture demandée sont proposées
    # (table OFFRES_PAR_COUVERTURE) ; sans couverture choisie, tout le catalogue auto.
    # Une formule nommée par le client est toujours tarifée, même hors de cette table.
    offres_docs = [o for o in offres_docs if offre_correspond_couverture(o.nom, s.type_couverture)
                   or (s.formule_souhaitee and o.nom.strip().casefold() == s.formule_souhaitee.strip().casefold())]
    result = []

    for offre in offres_docs:
        compagnie = await Compagnie.get(offre.compagnie_id)
        prime = compute_auto_prime(
            offre.prime_annuelle_min,
            vehicule=v.model_dump(), conducteur=c.model_dump(), souscription=s.model_dump(),
        )
        score = round((len(offre.garanties) * 100) / max(prime, 1), 4)

        result.append({
            "offre_id": str(offre.id),
            "nom": offre.nom,
            "compagnie": compagnie.nom if compagnie else "Inconnue",
            "prime_estimee": prime,
            "prime_annuelle_min": offre.prime_annuelle_min,
            "prime_annuelle_max": offre.prime_annuelle_max,
            "franchise": s.franchise_souhaitee or offre.franchise,
            "garanties": offre.garanties,
            "score_qualite_prix": score,
            "couverture": type_couverture,
        })

    result.sort(key=lambda x: x["score_qualite_prix"], reverse=True)

    # Fallback IA si catalogue vide
    if not result:
        base = 800 if usage == "commercial" else 500
        base += puissance * 20
        base += antecedents * 150
        base *= cbm
        if age and age < 25:
            base *= 1.30
        if annee and annee < 2010:
            base += 200

        result = [
            {
                "offre_id": None,
                "nom": "Estimation indicative calculée — Tous Risques",
                "compagnie": "Calcul automatique",
                "prime_estimee": round(base * 1.4, 2),
                "franchise": s.franchise_souhaitee or 500,
                "garanties": ["Responsabilité civile", "Dommages collision", "Vol & incendie", "Bris de glace"],
                "score_qualite_prix": 0.8,
                "couverture": "tous_risques",
            },
            {
                "offre_id": None,
                "nom": "Estimation indicative calculée — Tiers Étendu",
                "compagnie": "Calcul automatique",
                "prime_estimee": round(base * 1.15, 2),
                "franchise": s.franchise_souhaitee or 300,
                "garanties": ["Responsabilité civile", "Vol & incendie"],
                "score_qualite_prix": 0.6,
                "couverture": "tiers_etendu",
            },
            {
                "offre_id": None,
                "nom": "Estimation indicative calculée — Tiers Simple",
                "compagnie": "Calcul automatique",
                "prime_estimee": round(base * 1.0, 2),
                "franchise": s.franchise_souhaitee or 200,
                "garanties": ["Responsabilité civile"],
                "score_qualite_prix": 0.4,
                "couverture": "tiers_simple",
            },
        ]

    return {
        "dossier": data.model_dump(),
        # Au moins la meilleure offre de chaque formule (et de celle nommée par le client).
        "offres": selectionner_offres(result, s.formule_souhaitee, 5),
        "score_risque": _calcul_score_risque(data),
    }


# ─── Tarification ASSURANCE VOYAGE ────────────────────────────────────────────

GARANTIES_VOYAGE = {
    "essentiel": [
        "Frais médicaux 100 000 DT", "Rapatriement sanitaire", "Assistance 24/7",
    ],
    "confort": [
        "Frais médicaux 150 000 DT", "Rapatriement sanitaire", "Assistance 24/7",
        "Bagages", "Responsabilité civile à l'étranger",
    ],
    "premium": [
        "Frais médicaux 250 000 DT", "Rapatriement sanitaire", "Assistance 24/7",
        "Bagages", "Responsabilité civile à l'étranger", "Annulation de voyage",
        "Retard de vol",
    ],
}


@router.post("/voyage")
async def tarification_voyage(
    data: DemandeDevisVoyage,
    current_user: User = Depends(get_current_user),
):
    """Tarification d'une assurance voyage : destination + durée + voyageurs + couverture."""
    v = data.voyage
    s = data.souscription

    zone = v.zone or "europe"
    nb_jours = resolve_nb_jours(v.model_dump())
    nb_voyageurs = v.nb_voyageurs or 1
    age_max = v.age_voyageur_principal
    options = s.options or []
    niveau_demande = s.niveau_couverture  # None → on tarifie tous les niveaux

    offres_docs = await Offre.find(Offre.is_active == True, Offre.type_assurance == "voyage").to_list()
    result = []

    for offre in offres_docs:
        niveau = niveau_from_offre(offre)
        if niveau_demande and niveau != niveau_demande:
            continue
        compagnie = await Compagnie.get(offre.compagnie_id)
        prime = compute_voyage_prime(
            niveau=niveau, zone=zone, nb_jours=nb_jours,
            nb_voyageurs=nb_voyageurs, age_max=age_max, options=options,
            tarif_jour=offre.tarif_jour,
        )
        result.append({
            "offre_id": str(offre.id),
            "nom": offre.nom,
            "compagnie": compagnie.nom if compagnie else "Inconnue",
            "niveau": niveau,
            "plafond_medical": NIVEAU_PLAFOND.get(niveau, ""),
            "prime_estimee": prime,
            "garanties": offre.garanties or GARANTIES_VOYAGE.get(niveau, []),
            "couverture": niveau,   # compat affichage front
        })

    result.sort(key=lambda x: x["prime_estimee"])

    # Fallback si le catalogue voyage est vide
    if not result:
        niveaux = [niveau_demande] if niveau_demande else ["essentiel", "confort", "premium"]
        for niv in niveaux:
            prime = compute_voyage_prime(
                niveau=niv, zone=zone, nb_jours=nb_jours,
                nb_voyageurs=nb_voyageurs, age_max=age_max, options=options,
            )
            result.append({
                "offre_id": None,
                "nom": f"Estimation indicative calculée — Voyage {niv.capitalize()}",
                "compagnie": "Calcul automatique",
                "niveau": niv,
                "plafond_medical": NIVEAU_PLAFOND.get(niv, ""),
                "prime_estimee": prime,
                "garanties": GARANTIES_VOYAGE.get(niv, []),
                "couverture": niv,
            })

    return {
        "dossier": data.model_dump(),
        "details": {
            "zone": zone,
            "nb_jours": nb_jours,
            "nb_voyageurs": nb_voyageurs,
            "age_voyageur_principal": age_max,
        },
        "offres": result[:5],
    }
