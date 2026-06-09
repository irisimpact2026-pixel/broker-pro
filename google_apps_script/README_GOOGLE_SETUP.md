# Configuration Google Apps Script — BrokerPro PDF

## Étape 1 — Créer les templates Google Docs

### Template Devis (`TEMPLATE_DEVIS`)

Créer un nouveau Google Doc avec ce contenu (les balises `{{CHAMP}}` seront remplacées automatiquement) :

```
BrokerPro
DEVIS D'ASSURANCE N° {{NUMERO_CONTRAT}}
Généré le {{DATE_GENERATION}}

═══════════════════════════════════════

INFORMATIONS CLIENT
Nom : {{CLIENT_PRENOM_NOM}}
Email : {{CLIENT_EMAIL}}

DÉTAILS DU CONTRAT
Type d'assurance : {{TYPE_ASSURANCE}}
Compagnie : {{COMPAGNIE_NOM}}
Prime annuelle : {{PRIME_ANNUELLE}}
Franchise : {{FRANCHISE}}
Début de couverture : {{DATE_DEBUT}}
Fin de couverture : {{DATE_FIN}}

VÉHICULE ASSURÉ
Immatriculation : {{IMMATRICULATION}}
Marque / Modèle : {{MARQUE_VEHICULE}} {{MODELE_VEHICULE}} ({{ANNEE_VEHICULE}})

GARANTIES SOUSCRITES
• {{GARANTIES_LISTE}}

═══════════════════════════════════════
{{CONFORMITE_DDA}}
Devise : {{DEVISE}}
```

### Template Police (`TEMPLATE_POLICE`)

Même structure que le devis, avec en plus la section signatures :

```
SIGNATURES
Client : {{SIGNATURE_CLIENT_DATE}}
Conseiller : {{SIGNATURE_CONSEILLER_DATE}}
```

## Étape 2 — Récupérer les IDs

- Ouvrir chaque Google Doc
- L'ID est dans l'URL : `docs.google.com/document/d/**ID_ICI**/edit`
- Copier chaque ID dans `Code.gs` :
  ```javascript
  var TEMPLATE_IDS = {
    devis: "1ABCdef123...",
    police: "1XYZabc456..."
  };
  ```

## Étape 3 — Créer le dossier output

- Créer un dossier Google Drive (ex: "BrokerPro_PDFs")
- L'ID du dossier est dans l'URL : `drive.google.com/drive/folders/**ID_ICI**`
- Mettre à jour `OUTPUT_FOLDER_ID` dans `Code.gs`

## Étape 4 — Déployer le script

1. Ouvrir [script.google.com](https://script.google.com)
2. Créer un nouveau projet "BrokerPro PDF Generator"
3. Coller le contenu de `Code.gs`
4. Mettre à jour les IDs (étapes 2 et 3)
5. **Déployer** → **Nouveau déploiement**
   - Type : **Application Web**
   - Exécuter en tant que : **Moi**
   - Accès : **Tout le monde** (ou "Tous les utilisateurs de Google" pour plus de sécurité)
6. Autoriser les permissions demandées
7. Copier l'URL de déploiement

## Étape 5 — Configurer le backend

Dans le fichier `.env` du backend :
```env
APPS_SCRIPT_URL=https://script.google.com/macros/s/VOTRE_DEPLOYMENT_ID/exec
```

## Test

Depuis l'éditeur Apps Script, exécuter la fonction `testGenerateDevis()` pour vérifier que tout fonctionne.

## Notes importantes

- Le script génère des PDFs à partir de copies temporaires du template
- Les copies sont automatiquement supprimées après génération
- En cas d'échec, le backend bascule automatiquement sur le générateur `reportlab` local
- Les montants sont toujours en **DT (Dinars Tunisiens)**
