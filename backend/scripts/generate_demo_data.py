"""
Script de génération de données démo — Contrats, Sinistres, Paiements.
À exécuter APRÈS seed_atlas.py
"""
import asyncio
import sys, os
from datetime import datetime, timedelta
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.db.mongodb import connect_db
from app.models.schemas import User, Offre, Contrat, Sinistre, Paiement


async def main():
    print("🔌 Connexion à MongoDB...")
    await connect_db()

    client = await User.find_one(User.email == "client@brokerpro.tn")
    conseiller = await User.find_one(User.email == "conseiller@brokerpro.tn")
    if not client or not conseiller:
        print("❌ Comptes démo introuvables. Exécutez d'abord seed_atlas.py")
        return

    offres = await Offre.find(Offre.is_active == True).limit(3).to_list()
    if not offres:
        print("❌ Aucune offre trouvée. Exécutez d'abord seed_atlas.py")
        return

    print("\n📋 Génération des contrats démo...")
    contrats_data = [
        {
            "offre": offres[0],
            "statut": "actif",
            "prime": offres[0].prime_annuelle_min,
            "signe_client": True,
            "signe_conseiller": True,
            "immatriculation": "123TU4567",
            "marque": "Peugeot",
            "modele": "208",
            "annee": 2019,
            "valeur_venale": 35000.0,
        },
        {
            "offre": offres[1] if len(offres) > 1 else offres[0],
            "statut": "devis",
            "prime": (offres[1] if len(offres) > 1 else offres[0]).prime_annuelle_min,
            "signe_client": False,
            "signe_conseiller": False,
            "immatriculation": "456TU7890",
            "marque": "Renault",
            "modele": "Clio",
            "annee": 2021,
            "valeur_venale": 45000.0,
        },
    ]

    created_contrats = []
    for i, cd in enumerate(contrats_data):
        existing = await Contrat.find_one(Contrat.client_id == client.id, Contrat.immatriculation == cd["immatriculation"])
        if existing:
            print(f"  ✓ Contrat {cd['immatriculation']} existe déjà")
            created_contrats.append(existing)
            continue

        year = datetime.utcnow().year
        count = await Contrat.find().count()
        numero = f"BRK-{year}-{(count + 1):05d}"

        date_debut = datetime.utcnow() - timedelta(days=30)
        contrat = Contrat(
            client_id=client.id,
            conseiller_id=conseiller.id,
            offre_id=cd["offre"].id,
            compagnie_id=cd["offre"].compagnie_id,
            numero_contrat=numero,
            type_assurance=cd["offre"].type_assurance,
            statut=cd["statut"],
            date_debut=date_debut,
            date_fin=date_debut + timedelta(days=365),
            prime_annuelle=cd["prime"],
            franchise=cd["offre"].franchise,
            garanties_souscrites=cd["offre"].garanties,
            immatriculation=cd["immatriculation"],
            marque_vehicule=cd["marque"],
            modele_vehicule=cd["modele"],
            annee_vehicule=cd["annee"],
            valeur_venale=cd["valeur_venale"],
            signe_client=cd["signe_client"],
            signe_conseiller=cd["signe_conseiller"],
            date_signature=datetime.utcnow() if cd["signe_client"] and cd["signe_conseiller"] else None,
        )
        await contrat.insert()
        created_contrats.append(contrat)
        print(f"  ✅ Contrat {numero} créé ({cd['statut']})")

    # ── Sinistre démo ────────────────────────────────────────────────────────
    if created_contrats and created_contrats[0].statut == "actif":
        contrat = created_contrats[0]
        existing_sin = await Sinistre.find_one(Sinistre.client_id == client.id)
        if not existing_sin:
            count_sin = await Sinistre.find().count()
            sin = Sinistre(
                client_id=client.id,
                contrat_id=contrat.id,
                conseiller_id=conseiller.id,
                numero_sinistre=f"SIN-{datetime.utcnow().year}-{(count_sin + 1):05d}",
                type_sinistre="accident",
                date_sinistre=datetime.utcnow() - timedelta(days=5),
                description="Accrochage en parking à Tunis-Centre. Dommages sur le pare-choc avant.",
                lieu="Parking Lac 1, Tunis",
                statut="en_instruction",
                montant_declare=2500.0,
                score_fraude=0.1,
            )
            await sin.insert()
            print(f"  ✅ Sinistre {sin.numero_sinistre} créé")

    # ── Paiement démo ────────────────────────────────────────────────────────
    if created_contrats and created_contrats[0].statut == "actif":
        contrat = created_contrats[0]
        existing_pay = await Paiement.find_one(Paiement.contrat_id == contrat.id)
        if not existing_pay:
            pay = Paiement(
                client_id=client.id,
                contrat_id=contrat.id,
                montant=contrat.prime_annuelle,
                date_echeance=datetime.utcnow() + timedelta(days=7),
                statut="en_attente",
            )
            await pay.insert()
            print(f"  ✅ Paiement de {pay.montant} DT créé")

    print("\n🎉 Données démo générées avec succès !")


if __name__ == "__main__":
    asyncio.run(main())
