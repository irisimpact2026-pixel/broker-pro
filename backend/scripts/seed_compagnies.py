"""
Script dédié à la création des compagnies uniquement.
Utile pour ré-initialiser sans toucher aux utilisateurs.
"""
import asyncio, sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from app.db.mongodb import connect_db
from app.models.schemas import Compagnie

COMPAGNIES = [
    {"nom": "Star Assurances", "code": "STAR", "note_solidite": 4.8},
    {"nom": "COMAR — Compagnie Méditerranéenne d'Assurances et de Réassurances", "code": "COMAR", "note_solidite": 4.5},
    {"nom": "Maghrebia Assurances", "code": "MAGHREBIA", "note_solidite": 4.3},
    {"nom": "GAT Assurances", "code": "GAT", "note_solidite": 4.1},
    {"nom": "Assurances BIAT", "code": "BIAT", "note_solidite": 4.6},
]

async def main():
    await connect_db()
    for c_data in COMPAGNIES:
        existing = await Compagnie.find_one(Compagnie.code == c_data["code"])
        if existing:
            print(f"✓ {c_data['nom']} existe déjà")
            continue
        c = Compagnie(**c_data)
        await c.insert()
        print(f"✅ {c_data['nom']} créée")

if __name__ == "__main__":
    asyncio.run(main())
