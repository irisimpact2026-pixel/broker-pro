/**
 * BrokerPro — Google Apps Script
 * Génération de PDF (Devis & Police d'assurance) à partir d'un template Google Docs.
 *
 * DÉPLOIEMENT :
 * 1. Ouvrir script.google.com et créer un nouveau projet
 * 2. Coller ce code dans Code.gs
 * 3. Créer deux Google Docs templates (voir README_GOOGLE_SETUP.md)
 * 4. Mettre à jour les IDs de template ci-dessous
 * 5. Déployer > Nouveau déploiement > Application Web
 *    - Exécuter en tant que : Moi
 *    - Accès : Tout le monde
 * 6. Copier l'URL de déploiement dans APPS_SCRIPT_URL dans le .env backend
 */

// ── IDs des templates Google Docs ────────────────────────────────────────────
var TEMPLATE_IDS = {
  devis: "REMPLACER_PAR_ID_TEMPLATE_DEVIS",
  police: "REMPLACER_PAR_ID_TEMPLATE_POLICE"
};

// Dossier Google Drive où les PDFs générés seront temporairement stockés
var OUTPUT_FOLDER_ID = "REMPLACER_PAR_ID_DOSSIER_OUTPUT";


/**
 * Point d'entrée HTTP POST
 * Reçoit : { template: "devis"|"police", data: { ... } }
 * Retourne : { status: "success", pdf_base64: "..." }
 */
function doPost(e) {
  try {
    var payload = JSON.parse(e.postData.contents);
    var template = payload.template || "devis";
    var data = payload.data || {};

    var pdfBase64 = generatePDF(template, data);

    return ContentService
      .createTextOutput(JSON.stringify({ status: "success", pdf_base64: pdfBase64 }))
      .setMimeType(ContentService.MimeType.JSON);

  } catch (err) {
    return ContentService
      .createTextOutput(JSON.stringify({ status: "error", message: err.message }))
      .setMimeType(ContentService.MimeType.JSON);
  }
}


/**
 * Génère un PDF à partir du template Google Docs correspondant.
 * Remplace les balises {{CHAMP}} par les valeurs de data.
 * Retourne le PDF encodé en base64.
 */
function generatePDF(template, data) {
  var templateId = TEMPLATE_IDS[template];
  if (!templateId || templateId.startsWith("REMPLACER")) {
    // Mode fallback : générer un PDF minimal sans template
    return generateFallbackPDF(template, data);
  }

  // Copier le template dans le dossier output
  var templateFile = DriveApp.getFileById(templateId);
  var folder = DriveApp.getFolderById(OUTPUT_FOLDER_ID);
  var fileName = template + "_" + (data.numero_contrat || "draft") + "_" + new Date().getTime();
  var copy = templateFile.makeCopy(fileName, folder);
  var docId = copy.getId();

  try {
    // Ouvrir le document copié
    var doc = DocumentApp.openById(docId);
    var body = doc.getBody();

    // Remplacement des variables {{CHAMP}}
    var replacements = buildReplacements(data);
    for (var key in replacements) {
      body.replaceText("{{" + key + "}}", replacements[key] || "—");
    }

    doc.saveAndClose();

    // Exporter en PDF
    var pdfBlob = DriveApp.getFileById(docId).getAs("application/pdf");
    var pdfBytes = pdfBlob.getBytes();
    var base64 = Utilities.base64Encode(pdfBytes);

    return base64;
  } finally {
    // Nettoyer la copie temporaire
    DriveApp.getFileById(docId).setTrashed(true);
  }
}


/**
 * Construit le dictionnaire de remplacement des variables du template.
 */
function buildReplacements(data) {
  var now = new Date();
  var dateGeneration = Utilities.formatDate(now, "Africa/Tunis", "dd/MM/yyyy HH:mm");

  return {
    // En-tête
    "NUMERO_CONTRAT": data.numero_contrat || "",
    "DATE_GENERATION": dateGeneration,
    "TYPE_ASSURANCE": (data.type_assurance || "").toUpperCase(),

    // Client
    "CLIENT_PRENOM": data.prenom || "",
    "CLIENT_NOM": data.nom || "",
    "CLIENT_PRENOM_NOM": (data.prenom || "") + " " + (data.nom || ""),
    "CLIENT_EMAIL": data.email || "",

    // Compagnie
    "COMPAGNIE_NOM": data.compagnie_nom || "",

    // Contrat
    "PRIME_ANNUELLE": (data.prime_annuelle || 0) + " DT",
    "FRANCHISE": (data.franchise || 0) + " DT",
    "DATE_DEBUT": data.date_debut || "",
    "DATE_FIN": data.date_fin || "",

    // Véhicule
    "IMMATRICULATION": data.immatriculation || "—",
    "MARQUE_VEHICULE": data.marque_vehicule || "—",
    "MODELE_VEHICULE": data.modele_vehicule || "—",
    "ANNEE_VEHICULE": data.annee_vehicule ? String(data.annee_vehicule) : "—",

    // Garanties
    "GARANTIES_LISTE": data.garanties ? data.garanties.join("\n• ") : "—",

    // Signatures
    "SIGNATURE_CLIENT_DATE": data.signature_client_date || "Non signé",
    "SIGNATURE_CONSEILLER_DATE": data.signature_conseiller_date || "Non signé",

    // Mentions légales
    "DEVISE": "DT (Dinars Tunisiens)",
    "CONFORMITE_DDA": "Conforme à la Directive sur la Distribution d'Assurances",
  };
}


/**
 * Génère un PDF minimal (HTML → PDF) sans template Google Docs.
 * Utilisé quand les IDs de template ne sont pas configurés.
 */
function generateFallbackPDF(template, data) {
  var titre = template === "devis" ? "DEVIS D'ASSURANCE" : "POLICE D'ASSURANCE";
  var now = new Date();

  var html = "<html><head><style>" +
    "body { font-family: Arial, sans-serif; margin: 40px; color: #1a1a1a; }" +
    "h1 { color: #1a3c5e; border-bottom: 3px solid #1a3c5e; padding-bottom: 10px; }" +
    "h2 { color: #1a3c5e; margin-top: 25px; font-size: 14px; }" +
    "table { width: 100%; border-collapse: collapse; margin-top: 15px; }" +
    "th { background: #1a3c5e; color: white; padding: 8px 12px; text-align: left; font-size: 13px; }" +
    "td { padding: 8px 12px; border-bottom: 1px solid #ddd; font-size: 13px; }" +
    "tr:nth-child(even) td { background: #f5f8fa; }" +
    ".footer { margin-top: 40px; font-size: 11px; color: #666; border-top: 1px solid #ddd; padding-top: 15px; }" +
    ".amount { font-weight: bold; color: #1a3c5e; }" +
    ".header-info { display: flex; justify-content: space-between; margin-bottom: 20px; }" +
    "</style></head><body>";

  html += "<div class='header-info'>" +
    "<div><strong>BrokerPro</strong><br/>Plateforme de courtage en assurance</div>" +
    "<div style='text-align:right;'>" +
    "<strong>N° " + (data.numero_contrat || "—") + "</strong><br/>" +
    "Généré le " + Utilities.formatDate(now, "Africa/Tunis", "dd/MM/yyyy") +
    "</div></div>";

  html += "<h1>" + titre + "</h1>";

  html += "<h2>INFORMATIONS DU CONTRAT</h2>" +
    "<table><tr><th>Champ</th><th>Valeur</th></tr>" +
    "<tr><td>Client</td><td><strong>" + (data.prenom || "") + " " + (data.nom || "") + "</strong></td></tr>" +
    "<tr><td>Email</td><td>" + (data.email || "—") + "</td></tr>" +
    "<tr><td>Type d'assurance</td><td>" + (data.type_assurance || "—") + "</td></tr>" +
    "<tr><td>Compagnie</td><td>" + (data.compagnie_nom || "—") + "</td></tr>" +
    "<tr><td>Prime annuelle</td><td class='amount'>" + (data.prime_annuelle || 0) + " DT</td></tr>" +
    "<tr><td>Franchise</td><td class='amount'>" + (data.franchise || 0) + " DT</td></tr>" +
    "<tr><td>Période</td><td>" + (data.date_debut || "—") + " → " + (data.date_fin || "—") + "</td></tr>" +
    "</table>";

  if (data.immatriculation) {
    html += "<h2>VÉHICULE ASSURÉ</h2>" +
      "<table><tr><th>Champ</th><th>Valeur</th></tr>" +
      "<tr><td>Immatriculation</td><td>" + data.immatriculation + "</td></tr>" +
      "<tr><td>Marque / Modèle</td><td>" + (data.marque_vehicule || "—") + " " + (data.modele_vehicule || "") + "</td></tr>" +
      "<tr><td>Année</td><td>" + (data.annee_vehicule || "—") + "</td></tr>" +
      "</table>";
  }

  if (data.garanties && data.garanties.length > 0) {
    html += "<h2>GARANTIES SOUSCRITES</h2><ul>";
    data.garanties.forEach(function(g) { html += "<li>" + g + "</li>"; });
    html += "</ul>";
  }

  if (template === "police") {
    html += "<h2>SIGNATURES</h2>" +
      "<table><tr><th>Signature Client</th><th>Signature Conseiller</th></tr>" +
      "<tr><td style='height:60px;'>" + (data.signature_client_date || "Non signé") + "</td>" +
      "<td style='height:60px;'>" + (data.signature_conseiller_date || "Non signé") + "</td></tr></table>";
  }

  html += "<div class='footer'>" +
    "Document conforme à la Directive sur la Distribution d'Assurances (DDA). " +
    "Tous les montants sont exprimés en Dinars Tunisiens (DT). " +
    "BrokerPro — Plateforme de courtage en assurance — Marché tunisien." +
    "</div></body></html>";

  var blob = HtmlService.createHtmlOutput(html).getAs("application/pdf");
  // Note : HtmlService ne supporte pas directement getAs PDF en Apps Script.
  // La méthode correcte est via Drive :
  var tempDoc = DocumentApp.create("temp_brokerpro_" + new Date().getTime());
  var body = tempDoc.getBody();
  body.appendParagraph("BrokerPro — " + titre)
    .setHeading(DocumentApp.ParagraphHeading.HEADING1);
  body.appendParagraph("Numéro : " + (data.numero_contrat || "—"));
  body.appendParagraph("Client : " + (data.prenom || "") + " " + (data.nom || ""));
  body.appendParagraph("Type : " + (data.type_assurance || "—"));
  body.appendParagraph("Compagnie : " + (data.compagnie_nom || "—"));
  body.appendParagraph("Prime annuelle : " + (data.prime_annuelle || 0) + " DT");
  body.appendParagraph("Franchise : " + (data.franchise || 0) + " DT");
  body.appendParagraph("Période : " + (data.date_debut || "—") + " → " + (data.date_fin || "—"));
  if (data.immatriculation) {
    body.appendParagraph("Véhicule : " + data.immatriculation + " — " + (data.marque_vehicule || "") + " " + (data.modele_vehicule || ""));
  }
  tempDoc.saveAndClose();

  var pdfBlob = DriveApp.getFileById(tempDoc.getId()).getAs("application/pdf");
  var pdfBytes = pdfBlob.getBytes();
  var base64 = Utilities.base64Encode(pdfBytes);
  DriveApp.getFileById(tempDoc.getId()).setTrashed(true);

  return base64;
}


/**
 * Test manuel depuis l'éditeur Apps Script.
 */
function testGenerateDevis() {
  var testData = {
    numero_contrat: "BRK-2024-00001",
    prenom: "Amel",
    nom: "Trabelsi",
    email: "client@brokerpro.tn",
    type_assurance: "auto",
    compagnie_nom: "Star Assurances",
    prime_annuelle: 850,
    franchise: 500,
    date_debut: "01/01/2025",
    date_fin: "31/12/2025",
    immatriculation: "123TU4567",
    marque_vehicule: "Peugeot",
    modele_vehicule: "208",
    annee_vehicule: 2020,
    garanties: ["Responsabilité civile", "Dommages tous accidents", "Vol"],
  };

  var result = generatePDF("devis", testData);
  Logger.log("PDF généré, longueur base64 : " + result.length);
}
