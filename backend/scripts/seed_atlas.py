"""
Script de seed complet — Compagnies, Offres, Comptes démo.
Usage : python -m scripts.seed_atlas
"""
import asyncio
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.db.mongodb import connect_db
from app.models.schemas import User, Compagnie, Offre
from app.core.security import hash_password


COMPAGNIES = [
    {"nom": "Star Assurances", "code": "STAR", "note_solidite": 4.8},
    {"nom": "COMAR — Compagnie Méditerranéenne d'Assurances et de Réassurances", "code": "COMAR", "note_solidite": 4.5},
    {"nom": "Maghrebia Assurances", "code": "MAGHREBIA", "note_solidite": 4.3},
    {"nom": "GAT Assurances", "code": "GAT", "note_solidite": 4.1},
    {"nom": "Assurances BIAT", "code": "BIAT", "note_solidite": 4.6},
]

OFFRES_TEMPLATES = [
    {
        "nom": "RC Obligatoire",
        "type_assurance": "auto",
        "description": "Responsabilité civile obligatoire conformément au Code des assurances tunisien.",
        "garanties": ["Responsabilité civile tiers", "Défense et recours", "Assistance routière"],
        "prime_min": 350.0,
        "prime_max": 500.0,
        "franchise": 200.0,
        "documents_requis": ["CIN", "Carte grise", "Vignette"],
    },
    {
        "nom": "Tous Risques Standard",
        "type_assurance": "auto",
        "description": "Couverture complète avec dommages tous accidents.",
        "garanties": ["Responsabilité civile", "Dommages tous accidents", "Vol", "Incendie", "Bris de glace"],
        "prime_min": 800.0,
        "prime_max": 1200.0,
        "franchise": 500.0,
        "documents_requis": ["CIN", "Carte grise", "Vignette"],
    },
    {
        "nom": "Tous Risques Premium",
        "type_assurance": "auto",
        "description": "Couverture premium avec assistance internationale et véhicule de remplacement.",
        "garanties": ["Responsabilité civile", "Dommages tous accidents", "Vol", "Incendie", "Bris de glace", "Assistance internationale", "Véhicule de remplacement", "Protection du conducteur"],
        "prime_min": 1200.0,
        "prime_max": 2000.0,
        "franchise": 300.0,
        "documents_requis": ["CIN", "Carte grise", "Vignette"],
    },
    {
        "nom": "RC + Vol + Incendie",
        "type_assurance": "auto",
        "description": "Protection intermédiaire : responsabilité civile avec garanties vol et incendie.",
        "garanties": ["Responsabilité civile", "Vol", "Incendie", "Assistance routière"],
        "prime_min": 600.0,
        "prime_max": 900.0,
        "franchise": 400.0,
        "documents_requis": ["CIN", "Carte grise", "Vignette"],
    },
    # ── Assurance VOYAGE ──────────────────────────────────────────────────────
    {
        "nom": "Voyage Essentiel",
        "type_assurance": "voyage",
        "niveau": "essentiel",
        "tarif_jour": 4.0,
        "description": "Couverture voyage essentielle — conforme au minimum exigé pour un visa Schengen (30 000 €).",
        "garanties": ["Frais médicaux 30 000 €", "Rapatriement sanitaire", "Assistance 24/7"],
        "prime_min": 60.0,
        "prime_max": 300.0,
        "franchise": 0.0,
        "documents_requis": ["CIN", "Passeport", "Billet / réservation"],
    },
    {
        "nom": "Voyage Confort",
        "type_assurance": "voyage",
        "niveau": "confort",
        "tarif_jour": 7.0,
        "description": "Couverture voyage renforcée : santé, bagages et responsabilité civile à l'étranger.",
        "garanties": ["Frais médicaux 60 000 €", "Rapatriement sanitaire", "Assistance 24/7", "Bagages", "Responsabilité civile à l'étranger"],
        "prime_min": 110.0,
        "prime_max": 500.0,
        "franchise": 0.0,
        "documents_requis": ["CIN", "Passeport", "Billet / réservation"],
    },
    {
        "nom": "Voyage Premium",
        "type_assurance": "voyage",
        "niveau": "premium",
        "tarif_jour": 11.0,
        "description": "Couverture voyage maximale : plafond médical élevé, annulation et retard de vol inclus.",
        "garanties": ["Frais médicaux 100 000 €", "Rapatriement sanitaire", "Assistance 24/7", "Bagages", "Responsabilité civile à l'étranger", "Annulation de voyage", "Retard de vol"],
        "prime_min": 170.0,
        "prime_max": 800.0,
        "franchise": 0.0,
        "documents_requis": ["CIN", "Passeport", "Billet / réservation"],
    },
]

# Catalogue de DÉMONSTRATION : coefficient de prix propre à chaque compagnie, pour qu'une même
# formule n'ait pas le même prix partout et que le comparatif ait un sens. Valeurs fictives.
# OFFRES_TEMPLATES reste la grille de référence (inchangée) : l'évaluation N6
# (eval/runners/run_parcours.py) construit sa base de test à partir d'elle, sans ces coefficients.
FACTEURS_PRIME = {"STAR": 1.08, "COMAR": 1.00, "MAGHREBIA": 0.93, "GAT": 0.88, "BIAT": 1.04}


def primes_offre(code_compagnie: str, tmpl: dict) -> dict:
    """Primes d'une offre de démonstration pour une compagnie (coefficient FACTEURS_PRIME)."""
    f = FACTEURS_PRIME.get(code_compagnie, 1.0)
    arrondi = lambda x: round(x * f / 5) * 5          # primes annuelles arrondies à 5 DT
    return {
        "prime_annuelle_min": float(arrondi(tmpl["prime_min"])),
        "prime_annuelle_max": float(arrondi(tmpl["prime_max"])),
        "tarif_jour": round(tmpl["tarif_jour"] * f * 2) / 2 if tmpl.get("tarif_jour") else None,
    }


DEMO_USERS = [
    {
        "email": "admin@brokerpro.tn",
        "password": "Admin2024!",
        "prenom": "Mohamed",
        "nom": "Administrateur",
        "role": "admin",
        "kyc_status": "verified",
        "cin_valide": True,
    },
    {
        "email": "conseiller@brokerpro.tn",
        "password": "Conseiller2024!",
        "prenom": "Sami",
        "nom": "Ben Salah",
        "role": "conseiller",
        "kyc_status": "verified",
        "cin_valide": True,
    },
    {
        "email": "client@brokerpro.tn",
        "password": "Client2024!",
        "prenom": "Amel",
        "nom": "Trabelsi",
        "role": "client",
        "kyc_status": "verified",
        "cin_valide": True,
        "cin_numero": "12345678",
        "workflow_step": 3,
    },
]


async def main():
    print("🔌 Connexion à MongoDB...")
    await connect_db()

    # ── Comptes démo ─────────────────────────────────────────────────────────
    print("\n👤 Création des comptes démo...")
    conseiller_id = None
    for u_data in DEMO_USERS:
        existing = await User.find_one(User.email == u_data["email"])
        if existing:
            print(f"  ✓ {u_data['email']} existe déjà")
            if u_data["role"] == "conseiller":
                conseiller_id = existing.id
            continue
        pwd = u_data.pop("password")
        user = User(**u_data, password_hash=hash_password(pwd))
        await user.insert()
        print(f"  ✅ Créé : {u_data['email']} ({u_data['role']})")
        if u_data["role"] == "conseiller":
            conseiller_id = user.id

    # Assigner le conseiller au client
    client_user = await User.find_one(User.email == "client@brokerpro.tn")
    if client_user and conseiller_id and not client_user.conseiller_id:
        await client_user.set({"conseiller_id": conseiller_id})
        print("  🔗 Client assigné au conseiller")

    # ── Compagnies ────────────────────────────────────────────────────────────
    print("\n🏢 Création des compagnies...")
    compagnie_ids = {}
    for c_data in COMPAGNIES:
        existing = await Compagnie.find_one(Compagnie.code == c_data["code"])
        if existing:
            print(f"  ✓ {c_data['nom']} existe déjà")
            compagnie_ids[c_data["code"]] = existing.id
            continue
        c = Compagnie(**c_data)
        await c.insert()
        compagnie_ids[c_data["code"]] = c.id
        print(f"  ✅ Créé : {c_data['nom']}")

    # ── Offres ────────────────────────────────────────────────────────────────
    print(f"\n📋 Création des offres ({len(OFFRES_TEMPLATES)} × {len(COMPAGNIES)} compagnies)...")
    codes = list(compagnie_ids.keys())
    for code in codes:
        cid = compagnie_ids[code]
        for tmpl in OFFRES_TEMPLATES:
            offre_nom = tmpl["nom"]
            existing = await Offre.find_one(
                Offre.compagnie_id == cid,
                Offre.nom == offre_nom,
            )
            if existing:
                continue
            offre = Offre(
                compagnie_id=cid,
                nom=offre_nom,
                type_assurance=tmpl["type_assurance"],
                description=tmpl["description"],
                garanties=tmpl["garanties"],
                **primes_offre(code, tmpl),
                franchise=tmpl["franchise"],
                niveau=tmpl.get("niveau"),
                documents_requis=tmpl["documents_requis"],
                conformite_dda=True,
            )
            await offre.insert()
        print(f"  ✅ Offres créées pour {code}")

    print("\n🎉 Seed terminé !")
    print("\nComptes démo :")
    for u in DEMO_USERS:
        print(f"  {u['email']} / {u.get('password', '***')}")


if __name__ == "__main__":
    asyncio.run(main())
