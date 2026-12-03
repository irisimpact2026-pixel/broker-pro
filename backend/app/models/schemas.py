from datetime import datetime
from typing import List, Optional, Any
from beanie import Document, PydanticObjectId
from pydantic import BaseModel, Field, EmailStr, field_validator
from pymongo import ASCENDING, IndexModel


class VehiculeData(BaseModel):
    immatriculation: Optional[str] = None
    marque: Optional[str] = None
    modele: Optional[str] = None
    annee: Optional[int] = None
    puissance_fiscale: Optional[int] = None
    usage: str = "perso"          # "perso" | "commercial"
    antecedents: int = 0          # 0 à 5 sinistres déclarés


# ─── Modèles pour la collecte complète (API assureur) ────────────────────────

class VehiculeDataExtended(BaseModel):
    marque: Optional[str] = None
    modele: Optional[str] = None
    version: Optional[str] = None
    annee_fabrication: Optional[int] = None
    date_premiere_mise_circulation: Optional[str] = None
    puissance_fiscale: Optional[int] = None
    puissance_reelle_kw: Optional[int] = None
    carrosserie: Optional[str] = None       # berline | SUV | break | utilitaire | citadine
    genre: str = "VP"                        # VP | VU | CTTE
    usage: str = "perso"                     # perso | commercial
    carburant: Optional[str] = None          # essence | diesel | hybride | electrique | gpl
    nombre_places: Optional[int] = None
    nombre_portes: Optional[int] = None
    valeur_a_neuf: Optional[float] = None   # En DT
    valeur_venale: Optional[float] = None   # En DT
    poids_a_vide: Optional[int] = None      # En kg
    numero_chassis: Optional[str] = None
    numero_immatriculation: Optional[str] = None
    zone_circulation: Optional[str] = None  # tunis | grand_tunis | interieur | national
    systeme_antivol: bool = False
    parking_nuit: Optional[str] = None      # garage | parking_prive | rue | parking_public
    immatriculation_provisoire: bool = False
    usage_professionnel_details: Optional[str] = None
    antecedents: int = 0                    # compatibilité interne


class ConducteurPrincipal(BaseModel):
    age: Optional[int] = None
    date_delivrance_permis: Optional[str] = None
    categorie_permis: str = "B"
    annees_permis: Optional[int] = None
    antecedents_sinistres_5ans: int = 0
    responsabilite_sinistres: str = "aucun"  # aucun | partiel | total
    coefficient_bonus_malus: float = 1.0     # 0.50 (bonus max) → 3.50 (malus max)
    assureur_precedent: Optional[str] = None
    duree_assurance_continue_mois: Optional[int] = None
    resiliation_anterieure: bool = False
    motif_resiliation: Optional[str] = None  # non_paiement | aggravation_risque | sinistralite


class ConducteurSecondaire(BaseModel):
    age: Optional[int] = None
    annees_permis: Optional[int] = None
    lien_avec_principal: Optional[str] = None  # conjoint | enfant | employe


class ClientDevisData(BaseModel):
    type_client: str = "particulier"         # particulier | professionnel
    civilite: Optional[str] = None           # M | Mme
    nom: Optional[str] = None
    prenom: Optional[str] = None
    cin: Optional[str] = None
    date_naissance: Optional[str] = None
    profession: Optional[str] = None
    situation_familiale: Optional[str] = None  # celibataire | marie | divorce | veuf
    adresse: Optional[str] = None
    gouvernorat: Optional[str] = None
    code_postal: Optional[str] = None
    telephone: Optional[str] = None
    email: Optional[str] = None


class SouscriptionData(BaseModel):
    type_couverture: Optional[str] = None    # tiers_simple | tiers_etendu | tous_risques
    formule_souhaitee: Optional[str] = None  # offre nommée par le client (ex. « Tous Risques Standard »)
    garanties_optionnelles_demandees: List[str] = []
    franchise_souhaitee: Optional[float] = None
    date_effet: Optional[str] = None
    duree_mois: int = 12
    mode_paiement: Optional[str] = None     # annuel | semestriel | trimestriel | mensuel
    fractionnement_prime: int = 1
    assurance_precedente_jointe: bool = False


class DemandeDevis(BaseModel):
    """Payload complet pour l'API assureur (collecte IA + formulaire)."""
    vehicule: VehiculeDataExtended = Field(default_factory=VehiculeDataExtended)
    client: ClientDevisData = Field(default_factory=ClientDevisData)
    conducteur_principal: ConducteurPrincipal = Field(default_factory=ConducteurPrincipal)
    conducteurs_secondaires: List[ConducteurSecondaire] = []
    souscription: SouscriptionData = Field(default_factory=SouscriptionData)


# ─── Modèles assurance VOYAGE ────────────────────────────────────────────────

class VoyageData(BaseModel):
    zone: Optional[str] = None               # maghreb | europe | monde_hors_us | monde
    pays_destination: Optional[str] = None
    date_depart: Optional[str] = None        # "YYYY-MM-DD"
    date_retour: Optional[str] = None        # "YYYY-MM-DD"
    nb_jours: Optional[int] = None           # calculé si dates fournies
    nb_voyageurs: int = 1
    age_voyageur_principal: Optional[int] = None  # âge du voyageur le plus âgé (pilote le risque médical)
    motif: Optional[str] = None              # tourisme | affaires | etudes | pelerinage


class SouscriptionVoyageData(BaseModel):
    niveau_couverture: Optional[str] = None  # essentiel | confort | premium
    options: List[str] = []                  # annulation | bagages | sports | covid
    date_effet: Optional[str] = None


class DemandeDevisVoyage(BaseModel):
    """Payload de tarification pour l'assurance voyage."""
    voyage: VoyageData = Field(default_factory=VoyageData)
    client: ClientDevisData = Field(default_factory=ClientDevisData)
    souscription: SouscriptionVoyageData = Field(default_factory=SouscriptionVoyageData)


class User(Document):
    email: EmailStr
    password_hash: str
    role: str = "client"                    # "admin" | "conseiller" | "client"
    prenom: str
    nom: str
    telephone: Optional[str] = None
    adresse: Optional[str] = None
    date_naissance: Optional[datetime] = None
    cin_numero: Optional[str] = None
    cin_valide: bool = False
    kyc_status: str = "pending"             # "pending" | "verified" | "rejected"
    kyc_provider: Optional[str] = None      # "veriff"
    kyc_reference: Optional[str] = None     # session ID Veriff
    conseiller_id: Optional[PydanticObjectId] = None
    workflow_step: int = 1                  # 1 à 8
    is_active: bool = True
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)

    @field_validator("date_naissance", mode="before")
    @classmethod
    def parse_date_naissance(cls, v):
        if isinstance(v, str) and v:
            for fmt in ("%d/%m/%Y", "%Y-%m-%d", "%d-%m-%Y"):
                try:
                    return datetime.strptime(v, fmt)
                except ValueError:
                    continue
            return None
        return v

    class Settings:
        name = "users"
        indexes = [IndexModel([("email", ASCENDING)], unique=True)]


class Compagnie(Document):
    nom: str
    code: str
    logo_url: Optional[str] = None
    note_solidite: float = 0.0
    is_active: bool = True

    class Settings:
        name = "compagnies"
        indexes = [IndexModel([("code", ASCENDING)], unique=True)]


class Offre(Document):
    compagnie_id: PydanticObjectId
    nom: str
    type_assurance: str                     # "auto" | "voyage" | "habitation" | "vie" | "sante" | "pro"
    description: str
    garanties: List[str] = []
    prime_annuelle_min: float               # En DT
    prime_annuelle_max: float               # En DT
    franchise: float = 0.0                  # En DT
    tarif_jour: Optional[float] = None      # Tarif journalier de base (voyage uniquement), en DT
    niveau: Optional[str] = None            # essentiel | confort | premium (voyage)
    conditions_eligibilite: List[str] = []
    documents_requis: List[str] = []        # ["CIN", "Carte grise", "Vignette"]
    conformite_dda: bool = True
    is_active: bool = True

    class Settings:
        name = "offres"


class Contrat(Document):
    client_id: PydanticObjectId
    conseiller_id: PydanticObjectId
    offre_id: PydanticObjectId
    compagnie_id: PydanticObjectId
    numero_contrat: str                     # "BRK-2024-00123"
    type_assurance: str
    statut: str = "devis"                   # "devis" | "en_attente_signature" | "actif" | "resilie" | "expire"
    date_debut: datetime
    date_fin: datetime
    prime_annuelle: float                   # En DT
    franchise: float = 0.0                  # En DT
    garanties_souscrites: List[str] = []
    # Données véhicule (auto)
    immatriculation: Optional[str] = None
    marque_vehicule: Optional[str] = None
    modele_vehicule: Optional[str] = None
    annee_vehicule: Optional[int] = None
    puissance_fiscale: Optional[int] = None
    valeur_venale: Optional[float] = None   # En DT
    # Données voyage
    destination: Optional[str] = None       # pays / libellé destination
    zone_voyage: Optional[str] = None       # maghreb | europe | monde_hors_us | monde
    date_depart: Optional[datetime] = None
    date_retour: Optional[datetime] = None
    nb_voyageurs: Optional[int] = None
    # Signatures
    signe_client: bool = False
    signe_conseiller: bool = False
    date_signature: Optional[datetime] = None
    # Documents
    devis_url: Optional[str] = None
    police_url: Optional[str] = None
    created_at: datetime = Field(default_factory=datetime.utcnow)

    class Settings:
        name = "contrats"
        indexes = [IndexModel([("numero_contrat", ASCENDING)], unique=True)]


class Paiement(Document):
    client_id: PydanticObjectId
    contrat_id: PydanticObjectId
    montant: float                          # En DT
    date_echeance: datetime
    date_paiement: Optional[datetime] = None
    statut: str = "en_attente"             # "en_attente" | "paye" | "retard" | "annule"
    mode_paiement: Optional[str] = None    # "virement" | "cheque" | "especes" | "carte"
    reference: Optional[str] = None

    class Settings:
        name = "paiements"


class Alerte(Document):
    user_id: PydanticObjectId
    type_alerte: str                        # "echeance_contrat" | "echeance_paiement" | "renouvellement"
    titre: str
    message: str
    contrat_id: Optional[PydanticObjectId] = None
    date_echeance: Optional[datetime] = None
    lue: bool = False
    created_at: datetime = Field(default_factory=datetime.utcnow)

    class Settings:
        name = "alertes"


class Conversation(Document):
    client_id: PydanticObjectId
    messages: List[Any] = []               # [{"role": str, "content": str, "timestamp": datetime, "agent": str}]
    contrat_en_cours_id: Optional[PydanticObjectId] = None
    contexte_collecte: dict = {}
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)

    class Settings:
        name = "conversations"


class FicheConseil(Document):
    """Trace du devoir de conseil (DDA) : besoins exprimés → offre recommandée → justification.
    Générée automatiquement (code déterministe, jamais le LLM) à chaque souscription, pour
    rester opposable en cas de contrôle réglementaire ou de réclamation client.
    """
    client_id: PydanticObjectId
    contrat_id: PydanticObjectId
    conseiller_id: Optional[PydanticObjectId] = None
    type_produit: str                       # "auto" | "voyage"
    canal: str = "agent_ia"                  # "agent_ia" | "conseiller"
    besoins_exprimes: dict = {}
    offre_recommandee: dict = {}
    offres_alternatives: List[dict] = []
    justification: List[str] = []
    conformite_dda: bool = True
    created_at: datetime = Field(default_factory=datetime.utcnow)

    class Settings:
        name = "fiches_conseil"


class PieceJointe(Document):
    user_id: PydanticObjectId
    type_document: str                      # "cin" | "carte_grise" | "vignette" | "constat" | "facture" | "autre"
    nom_fichier: str
    url: str
    url_verso: Optional[str] = None
    taille_octets: int
    mime_type: str
    ocr_extrait: Optional[dict] = None
    valide: bool = False
    created_at: datetime = Field(default_factory=datetime.utcnow)

    class Settings:
        name = "pieces_jointes"


# Liste de tous les documents pour l'init Beanie
ALL_DOCUMENTS = [
    User,
    Compagnie,
    Offre,
    Contrat,
    Paiement,
    Alerte,
    Conversation,
    PieceJointe,
    FicheConseil,
]
