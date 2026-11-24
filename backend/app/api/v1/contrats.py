"""
Module Contrats — Workflow 8 étapes BrokerPro.
Numérotation : BRK-YYYY-NNNNN
"""
from datetime import datetime, timedelta
from typing import Optional, List
from fastapi import APIRouter, HTTPException, status, Depends, Query
from pydantic import BaseModel
from beanie import PydanticObjectId

from app.models.schemas import (
    Contrat, Offre, User, Paiement, FicheConseil, Conversation, ConducteurPrincipal,
)
from app.core.dependencies import get_current_user, require_conseiller_or_admin
from app.services.agent import (
    compute_voyage_prime, compute_auto_prime, resolve_nb_jours, niveau_from_offre, build_fiche_conseil,
)

router = APIRouter()


# ─── Schémas ─────────────────────────────────────────────────────────────────

class DevisCreate(BaseModel):
    offre_id: str
    client_id: Optional[str] = None        # Admin/conseiller peut créer pour un client
    date_debut: Optional[datetime] = None  # Défaut = maintenant
    garanties_souscrites: List[str] = []
    # Données véhicule (auto)
    immatriculation: Optional[str] = None
    marque_vehicule: Optional[str] = None
    modele_vehicule: Optional[str] = None
    annee_vehicule: Optional[int] = None
    puissance_fiscale: Optional[int] = None
    valeur_venale: Optional[float] = None
    # Données voyage
    destination: Optional[str] = None
    zone_voyage: Optional[str] = None
    date_depart: Optional[datetime] = None
    date_retour: Optional[datetime] = None
    nb_voyageurs: Optional[int] = None
    age_voyageur_principal: Optional[int] = None
    options_voyage: List[str] = []
    nb_jours: Optional[int] = None          # durée tarifée, si pas de date de retour
    # Dossier de tarification auto (facteurs de risque). Absent → dossier collecté par le chat.
    conducteur_principal: Optional[ConducteurPrincipal] = None
    usage: Optional[str] = None             # perso | commercial
    type_couverture: Optional[str] = None   # tiers_simple | tiers_etendu | tous_risques


async def _dossier_collecte(client_id) -> dict:
    """Dossier collecté par le chat pour ce client (conversation la plus récente), ou {}."""
    conv = await Conversation.find(Conversation.client_id == client_id).sort("-updated_at").first_or_none()
    return dict(conv.contexte_collecte or {}) if conv else {}


def _sans_vides(d: dict) -> dict:
    return {k: v for k, v in d.items() if v is not None}


async def _next_numero_contrat() -> str:
    import secrets
    year = datetime.utcnow().year
    # Timestamp milliseconde + 3 octets aléatoires → collision quasi-impossible
    from datetime import timezone
    ts = int(datetime.now(timezone.utc).timestamp() * 1000) % 100000
    rand = secrets.token_hex(2).upper()
    return f"BRK-{year}-{ts:05d}{rand}"


def _serialize(c: Contrat) -> dict:
    return {
        "id": str(c.id),
        "client_id": str(c.client_id),
        "conseiller_id": str(c.conseiller_id),
        "offre_id": str(c.offre_id),
        "compagnie_id": str(c.compagnie_id),
        "numero_contrat": c.numero_contrat,
        "type_assurance": c.type_assurance,
        "statut": c.statut,
        "date_debut": c.date_debut.isoformat(),
        "date_fin": c.date_fin.isoformat(),
        "prime_annuelle": c.prime_annuelle,
        "franchise": c.franchise,
        "garanties_souscrites": c.garanties_souscrites,
        "immatriculation": c.immatriculation,
        "marque_vehicule": c.marque_vehicule,
        "modele_vehicule": c.modele_vehicule,
        "annee_vehicule": c.annee_vehicule,
        "puissance_fiscale": c.puissance_fiscale,
        "valeur_venale": c.valeur_venale,
        "destination": c.destination,
        "zone_voyage": c.zone_voyage,
        "date_depart": c.date_depart.isoformat() if c.date_depart else None,
        "date_retour": c.date_retour.isoformat() if c.date_retour else None,
        "nb_voyageurs": c.nb_voyageurs,
        "signe_client": c.signe_client,
        "signe_conseiller": c.signe_conseiller,
        "date_signature": c.date_signature.isoformat() if c.date_signature else None,
        "devis_url": c.devis_url,
        "police_url": c.police_url,
        "created_at": c.created_at.isoformat(),
    }


# ─── Endpoints ───────────────────────────────────────────────────────────────

@router.post("/devis", status_code=status.HTTP_201_CREATED)

async def create_devis(body: DevisCreate, current_user: User = Depends(get_current_user)):
    # Déterminer le client
    if body.client_id and current_user.role in ("admin", "conseiller"):
        client = await User.get(PydanticObjectId(body.client_id))
    else:
        client = current_user

    if not client:
        raise HTTPException(status_code=404, detail="Client introuvable")

    offre = await Offre.get(PydanticObjectId(body.offre_id))
    if not offre or not offre.is_active:
        raise HTTPException(status_code=404, detail="Offre introuvable ou inactive")

    # Le conseiller par défaut est celui assigné au client
    conseiller_id = client.conseiller_id
    if not conseiller_id:
        # Assigner le premier conseiller disponible ou l'admin
        fallback = await User.find_one(User.role == "conseiller", User.is_active == True)
        if fallback:
            conseiller_id = fallback.id
        else:
            admin = await User.find_one(User.role == "admin")
            conseiller_id = admin.id if admin else client.id

    # Dossier collecté par le chat : complète les champs absents de la requête, pour que
    # la prime facturée soit celle que la tarification a affichée au client.
    collecte = await _dossier_collecte(client.id)

    if offre.type_assurance == "voyage":
        voyage_c = collecte.get("voyage") or {}
        sous_c = collecte.get("souscription") or {}
        date_debut = body.date_depart or body.date_debut or datetime.utcnow()
        if body.date_retour:
            date_fin = body.date_retour
            nb_jours = max(1, (date_fin - date_debut).days + 1)
        else:
            # Durée réellement tarifée : nb_jours de la requête, sinon dates ou durée
            # collectées ; 15 jours seulement si aucune durée n'est connue.
            duree = ({"nb_jours": body.nb_jours} if body.nb_jours else {
                k: voyage_c.get(k) for k in ("date_depart", "date_retour", "nb_jours")})
            nb_jours = resolve_nb_jours(duree)
            date_fin = date_debut + timedelta(days=nb_jours)
        prime = compute_voyage_prime(
            niveau=niveau_from_offre(offre),
            zone=body.zone_voyage or voyage_c.get("zone") or "europe",
            nb_jours=nb_jours,
            nb_voyageurs=body.nb_voyageurs or voyage_c.get("nb_voyageurs") or 1,
            age_max=body.age_voyageur_principal or voyage_c.get("age_voyageur_principal"),
            options=body.options_voyage or sous_c.get("options") or [],
            tarif_jour=offre.tarif_jour,
        )
        contrat = Contrat(
            client_id=client.id,
            conseiller_id=conseiller_id,
            offre_id=offre.id,
            compagnie_id=offre.compagnie_id,
            numero_contrat=await _next_numero_contrat(),
            type_assurance="voyage",
            statut="devis",
            date_debut=date_debut,
            date_fin=date_fin,
            prime_annuelle=prime,
            franchise=offre.franchise,
            garanties_souscrites=body.garanties_souscrites or offre.garanties,
            destination=body.destination or body.zone_voyage,
            zone_voyage=body.zone_voyage,
            date_depart=date_debut,
            date_retour=date_fin,
            nb_voyageurs=body.nb_voyageurs or 1,
        )
        contexte_manuel = {
            "voyage": {
                "zone": body.zone_voyage,
                "pays_destination": body.destination,
                "age_voyageur_principal": body.age_voyageur_principal,
            },
            "souscription": {
                "niveau_couverture": niveau_from_offre(offre),
                "options": body.options_voyage,
            },
        }
    else:
        date_debut = body.date_debut or datetime.utcnow()
        date_fin = date_debut + timedelta(days=365)
        # Prime calculée par le moteur de tarification (facteurs de risque inclus),
        # identique à celle affichée par /tarification/devis-complet.
        vehicule = {**(collecte.get("vehicule") or {}), **_sans_vides({
            "marque": body.marque_vehicule, "modele": body.modele_vehicule,
            "annee_fabrication": body.annee_vehicule, "puissance_fiscale": body.puissance_fiscale,
            "valeur_venale": body.valeur_venale, "usage": body.usage,
        })}
        conducteur = (body.conducteur_principal.model_dump() if body.conducteur_principal
                      else (collecte.get("conducteur_principal") or {}))
        souscription = {**(collecte.get("souscription") or {}),
                        **_sans_vides({"type_couverture": body.type_couverture})}
        prime = compute_auto_prime(offre.prime_annuelle_min, vehicule, conducteur, souscription)
        contrat = Contrat(
            client_id=client.id,
            conseiller_id=conseiller_id,
            offre_id=offre.id,
            compagnie_id=offre.compagnie_id,
            numero_contrat=await _next_numero_contrat(),
            type_assurance=offre.type_assurance,
            statut="devis",
            date_debut=date_debut,
            date_fin=date_fin,
            prime_annuelle=prime,
            franchise=offre.franchise,
            garanties_souscrites=body.garanties_souscrites or offre.garanties,
            immatriculation=body.immatriculation,
            marque_vehicule=body.marque_vehicule,
            modele_vehicule=body.modele_vehicule,
            annee_vehicule=body.annee_vehicule,
            puissance_fiscale=body.puissance_fiscale,
            valeur_venale=body.valeur_venale,
        )
        contexte_manuel = {
            "vehicule": {
                "marque": body.marque_vehicule,
                "modele": body.modele_vehicule,
                "valeur_venale": body.valeur_venale,
            },
            "conducteur_principal": {},
            "souscription": {},
        }
    await contrat.insert()

    # Avancer le workflow client à l'étape 5 si étape < 5
    if client.workflow_step < 5:
        await client.set({"workflow_step": 5, "updated_at": datetime.utcnow()})

    # Trace du devoir de conseil (DDA) — créée par un conseiller/admin, donc sans
    # alternatives catalogue (l'offre a été choisie directement, hors comparatif IA).
    fiche = build_fiche_conseil(
        produit="voyage" if offre.type_assurance == "voyage" else "auto",
        contexte_collecte=contexte_manuel, offre=offre, candidates=[offre],
    )
    await FicheConseil(
        client_id=client.id, contrat_id=contrat.id, conseiller_id=conseiller_id,
        type_produit=offre.type_assurance, canal="conseiller", **fiche,
    ).insert()

    return _serialize(contrat)


@router.get("")
async def list_contrats(
    statut: Optional[str] = Query(None),
    current_user: User = Depends(get_current_user),
):
    if current_user.role == "client":
        contrats = await Contrat.find(Contrat.client_id == current_user.id).to_list()
    elif current_user.role == "conseiller":
        contrats = await Contrat.find(Contrat.conseiller_id == current_user.id).to_list()
    else:
        contrats = await Contrat.find_all().to_list()

    if statut:
        contrats = [c for c in contrats if c.statut == statut]
    return [_serialize(c) for c in contrats]


@router.get("/{contrat_id}")
async def get_contrat(contrat_id: str, current_user: User = Depends(get_current_user)):
    contrat = await Contrat.get(PydanticObjectId(contrat_id))
    if not contrat:
        raise HTTPException(status_code=404, detail="Contrat introuvable")
    # Vérification d'accès
    if current_user.role == "client" and str(contrat.client_id) != str(current_user.id):
        raise HTTPException(status_code=403, detail="Accès refusé")
    if current_user.role == "conseiller" and str(contrat.conseiller_id) != str(current_user.id):
        raise HTTPException(status_code=403, detail="Accès refusé")
    return _serialize(contrat)


@router.put("/{contrat_id}/signer-client")
async def signer_client(contrat_id: str, current_user: User = Depends(get_current_user)):
    contrat = await Contrat.get(PydanticObjectId(contrat_id))
    if not contrat or str(contrat.client_id) != str(current_user.id):
        raise HTTPException(status_code=404, detail="Contrat introuvable")
    if contrat.signe_client:
        raise HTTPException(status_code=400, detail="Déjà signé par le client")

    updates = {"signe_client": True, "statut": "en_attente_signature"}
    if contrat.signe_conseiller:
        updates["statut"] = "actif"
        updates["date_signature"] = datetime.utcnow()

    await contrat.set(updates)

    # Avancer le workflow
    if current_user.workflow_step < 7:
        await current_user.set({"workflow_step": 7, "updated_at": datetime.utcnow()})

    return _serialize(contrat)


@router.put("/{contrat_id}/signer-conseiller")
async def signer_conseiller(
    contrat_id: str,
    current_user: User = Depends(require_conseiller_or_admin),
):
    contrat = await Contrat.get(PydanticObjectId(contrat_id))
    if not contrat:
        raise HTTPException(status_code=404, detail="Contrat introuvable")
    if current_user.role == "conseiller" and str(contrat.conseiller_id) != str(current_user.id):
        raise HTTPException(status_code=403, detail="Accès refusé")
    if contrat.signe_conseiller:
        raise HTTPException(status_code=400, detail="Déjà signé par le conseiller")

    # Un contrat ne peut être signé (donc activé) côté courtier qu'après la vérification
    # d'identité du client.
    client_contrat = await User.get(contrat.client_id)
    if not client_contrat or client_contrat.kyc_status != "verified":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="KYC du client non validé : la signature du conseiller est impossible",
        )

    updates = {"signe_conseiller": True}
    if contrat.signe_client:
        updates["statut"] = "actif"
        updates["date_signature"] = datetime.utcnow()
        # Avancer le client à l'étape 8
        client = await User.get(contrat.client_id)
        if client and client.workflow_step < 8:
            await client.set({"workflow_step": 8, "updated_at": datetime.utcnow()})
        # Échéance de paiement : seulement pour la part de prime ni payée ni déjà
        # attendue (sinon le client verrait une seconde échéance pour une prime réglée).
        existants = await Paiement.find(Paiement.contrat_id == contrat.id).to_list()
        couvert = sum(p.montant for p in existants if p.statut in ("paye", "en_attente", "retard"))
        reste = round(contrat.prime_annuelle - couvert, 2)
        if reste > 0:
            await Paiement(
                client_id=contrat.client_id,
                contrat_id=contrat.id,
                montant=reste,
                date_echeance=contrat.date_debut + timedelta(days=30),
                statut="en_attente",
            ).insert()

    await contrat.set(updates)
    return _serialize(contrat)


@router.get("/{contrat_id}/fiche-conseil")
async def get_fiche_conseil(contrat_id: str, current_user: User = Depends(get_current_user)):
    contrat = await Contrat.get(PydanticObjectId(contrat_id))
    if not contrat:
        raise HTTPException(status_code=404, detail="Contrat introuvable")
    if current_user.role == "client" and str(contrat.client_id) != str(current_user.id):
        raise HTTPException(status_code=403, detail="Accès refusé")
    if current_user.role == "conseiller" and str(contrat.conseiller_id) != str(current_user.id):
        raise HTTPException(status_code=403, detail="Accès refusé")

    fiche = await FicheConseil.find_one(FicheConseil.contrat_id == contrat.id)
    if not fiche:
        raise HTTPException(status_code=404, detail="Fiche de conseil introuvable pour ce contrat")

    return {
        "id": str(fiche.id),
        "contrat_id": str(fiche.contrat_id),
        "type_produit": fiche.type_produit,
        "canal": fiche.canal,
        "besoins_exprimes": fiche.besoins_exprimes,
        "offre_recommandee": fiche.offre_recommandee,
        "offres_alternatives": fiche.offres_alternatives,
        "justification": fiche.justification,
        "conformite_dda": fiche.conformite_dda,
        "created_at": fiche.created_at.isoformat(),
    }


@router.put("/{contrat_id}/resilier")
async def resilier_contrat(
    contrat_id: str,
    current_user: User = Depends(require_conseiller_or_admin),
):
    contrat = await Contrat.get(PydanticObjectId(contrat_id))
    if not contrat:
        raise HTTPException(status_code=404, detail="Contrat introuvable")
    await contrat.set({"statut": "resilie"})
    return {"message": "Contrat résilié", "numero_contrat": contrat.numero_contrat}
