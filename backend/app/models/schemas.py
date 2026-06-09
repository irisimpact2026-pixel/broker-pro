from datetime import datetime
from typing import List, Optional, Any
from beanie import Document, PydanticObjectId
from pydantic import Field, EmailStr
from pymongo import ASCENDING, IndexModel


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
    type_assurance: str                     # "auto" | "habitation" | "vie" | "sante" | "pro"
    description: str
    garanties: List[str] = []
    prime_annuelle_min: float               # En DT
    prime_annuelle_max: float               # En DT
    franchise: float = 0.0                  # En DT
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


class Sinistre(Document):
    client_id: PydanticObjectId
    contrat_id: PydanticObjectId
    conseiller_id: Optional[PydanticObjectId] = None
    numero_sinistre: str                    # "SIN-2024-00456"
    type_sinistre: str                      # "accident" | "vol" | "incendie" | "catastrophe_naturelle" | "autre"
    date_sinistre: datetime
    description: str
    lieu: Optional[str] = None
    statut: str = "declare"                 # "declare" | "en_instruction" | "accepte" | "refuse" | "clos"
    montant_declare: Optional[float] = None # En DT
    montant_indemnise: Optional[float] = None
    score_fraude: float = 0.0              # 0 à 1, interne uniquement
    pieces_jointes: List[str] = []
    commentaires_conseiller: Optional[str] = None
    created_at: datetime = Field(default_factory=datetime.utcnow)

    class Settings:
        name = "sinistres"
        indexes = [IndexModel([("numero_sinistre", ASCENDING)], unique=True)]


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
    type_alerte: str                        # "echeance_contrat" | "echeance_paiement" | "renouvellement" | "sinistre_update"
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


class PieceJointe(Document):
    user_id: PydanticObjectId
    type_document: str                      # "cin" | "carte_grise" | "vignette" | "constat" | "facture" | "autre"
    nom_fichier: str
    url: str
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
    Sinistre,
    Paiement,
    Alerte,
    Conversation,
    PieceJointe,
]
