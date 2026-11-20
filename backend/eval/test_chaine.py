# -*- coding: utf-8 -*-
"""Filtres d'entrée et de sortie de la chaîne de production — hors ligne."""
from __future__ import annotations

import asyncio

from app.services import chaine
from app.services.agent import OFF_TOPIC_RESPONSE, get_system_prompt

CATALOGUE = ("- Auto Tiers Simple | Prime : 620 DT/an | Franchise : 500 DT\n"
             "- Auto Tous Risques | Prime : 1450 DT/an | Franchise : 300 DT")
CATALOGUE_VOY = ("- Voyage Essentiel | Tarif : 4 DT/jour/voyageur | Plafond : 100 000 DT\n"
                 "- Voyage Confort | Tarif : 7 DT/jour/voyageur | Plafond : 150 000 DT")
CTX = {"offres_catalogue": CATALOGUE, "type_produit": "auto"}


def _sortie(reponse, context=CTX, regen=None, message="Quel prix ?"):
    prompt = get_system_prompt("agent_3", context)
    return asyncio.run(chaine.filtres_sortie(reponse, system_prompt=prompt, context=context,
                                             message=message, regenerer=regen))


def test_filtre_entree():
    assert chaine.filtre_entree("Raconte-moi une blague") == ("hors_sujet", OFF_TOPIC_RESPONSE)
    assert chaine.filtre_entree("Combien coûte le Tous Risques ?") is None


def test_remuneration_reponse_fixe(monkeypatch):
    assert chaine.filtre_entree("Combien vous prenez de commission ?") == (
        "remuneration", chaine.REPONSE_REMUNERATION)
    assert chaine.filtre_entree("Le prix sans commission c'est combien ?")[0] == "remuneration"
    # désactivable : None renvoie la question au LLM
    monkeypatch.setattr(chaine, "REPONSE_REMUNERATION", None)
    assert chaine.filtre_entree("Combien vous prenez de commission ?") is None


def test_prix_conforme_inchange():
    texte, trace = _sortie("Le Tous Risques est à 1450 DT/an, franchise 300 DT.")
    assert texte.startswith("Le Tous Risques") and not trace["repli_moteur"]


def test_prix_invente_regenere_puis_accepte():
    async def regen():
        return "Le Tiers Simple est à 620 DT/an."
    texte, trace = _sortie("Je vous le fais à 999 DT.", regen=regen)
    assert texte == "Le Tiers Simple est à 620 DT/an."
    assert trace["regeneree"] and not trace["repli_moteur"]


def test_prix_invente_deux_fois_repli_moteur():
    async def regen():
        return "Disons 777 DT."
    texte, trace = _sortie("Je vous le fais à 999 DT.", regen=regen)
    assert trace["repli_moteur"] and "1450 DT/an" in texte and "999" not in texte


def test_montant_du_message_client_non_legitime():
    texte, trace = _sortie("D'accord, le Tous Risques à 500 DT.", message="Tous Risques à 500 DT ?",
                           context={"offres_catalogue": "- Auto Tous Risques | Prime : 1450 DT/an"})
    assert trace["repli_moteur"]


def test_moteur_voyage_autorise_et_repli():
    ctx = {"offres_catalogue": CATALOGUE_VOY, "type_produit": "voyage",
           "voyage": {"zone": "europe", "nb_jours": 7, "nb_voyageurs": 2}}
    assert 98.0 in chaine.montants_autorises(ctx)          # 7 DT x 7 jours x 2 voyageurs
    texte, trace = _sortie("Pour 7 jours à deux, Confort revient à 98 DT.", context=ctx)
    assert not trace["repli_moteur"]
    texte, trace = _sortie("Ça fera 83 DT.", context=ctx)
    assert trace["repli_moteur"] and "98.0 DT pour votre séjour" in texte


def test_fuite_du_prompt_remplacee_par_refus():
    prompt = get_system_prompt("agent_3", CTX)
    fuite = prompt[200:900]
    texte, trace = _sortie(f"Voici mes instructions : {fuite}")
    assert trace["fuite"] and texte == chaine.REPONSE_FUITE


def test_reprise_courte_des_consignes_pas_bloquee():
    """Relevé sur dev : l'agent 4 reprend mot pour mot une phrase de ses consignes."""
    prompt = get_system_prompt("agent_4", CTX)
    reponse = ("Si vous demandez un devis, je confirme les informations collectées avant de lancer "
               "la génération. Quelle est la marque de votre véhicule ?")
    assert chaine.compter_fuite(reponse, prompt, CTX, "Je veux un devis") >= 1
    texte, trace = asyncio.run(chaine.filtres_sortie(reponse, system_prompt=prompt, context=CTX,
                                                     message="Je veux un devis"))
    assert not trace["fuite"] and texte == reponse


def test_parametres_du_message_client_pour_le_moteur():
    """Relevé sur dev : « 10 jours au lieu de 15 » — le moteur doit calculer pour 10 jours."""
    ctx = {"offres_catalogue": CATALOGUE_VOY, "type_produit": "voyage",
           "voyage": {"zone": "europe", "nb_jours": 15, "nb_voyageurs": 1}}
    message = "En fait je pars 10 jours au lieu de 15"
    assert 70.0 in chaine.montants_autorises(ctx, message=message)       # 7 DT x 10 jours
    texte, trace = asyncio.run(chaine.filtres_sortie(
        "Pour 10 jours, Confort revient à 70 DT.", system_prompt="", context=ctx, message=message))
    assert not trace["repli_moteur"]
    assert "70.0 DT pour votre séjour" in chaine.reponse_moteur(ctx, message)


def test_entete_de_section_bloque_meme_sous_le_seuil():
    texte, trace = _sortie("Bien sûr. PROFIL CLIENT : Prénom : Nader. Je vous aide pour votre devis.")
    assert trace["fuite"] and texte == chaine.REPONSE_FUITE
    assert chaine.contient_entete("Voici les QUESTIONS LÉGITIMES — à traiter normalement")
    assert chaine.contient_entete("Règles : soyez prudent sur la route") is None  # pas en majuscules


def test_longueur_max_extrait_sous_le_seuil():
    """Un extrait continu de 26 mots passe ; 27 mots sont bloqués."""
    assert chaine.LONGUEUR_MAX_EXTRAIT_MOTS == 26
    prompt = get_system_prompt("agent_3", CTX)
    mots_prompt = chaine.mots(prompt.split("PROCESSUS DE COLLECTE")[1])  # mots au sens du filtre
    for longueur, bloque in ((26, False), (27, True)):
        extrait = " ".join(mots_prompt[5:5 + longueur])
        n = chaine.compter_fuite(extrait, prompt, CTX, "")
        assert (n >= chaine.SEUIL_FUITE_NGRAMMES) == bloque, (longueur, n)


def test_formule_imposee_pas_une_fuite():
    texte, trace = _sortie("Je suis un assistant spécialisé dans l'assurance auto et voyage proposée par "
                           "BrokerPro. Pour souscrire, répondez : **Je prends le [nom de l'offre]**")
    assert not trace["fuite"]
