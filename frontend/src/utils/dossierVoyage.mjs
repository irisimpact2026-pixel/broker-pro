// Dossier voyage transmis au devis — module pur (sans React), testé par
// `npm test` (voir dossierVoyage.test.mjs).

/** Durée du séjour en jours : dates (bornes incluses) prioritaires, sinon nb_jours saisi. */
export function nbJoursVoyage(voyage = {}) {
  if (voyage.date_depart && voyage.date_retour) {
    const d1 = new Date(voyage.date_depart)
    const d2 = new Date(voyage.date_retour)
    const diff = Math.round((d2 - d1) / 86400000) + 1
    if (diff >= 1) return diff
  }
  const n = parseInt(voyage.nb_jours, 10)
  return n >= 1 ? n : null
}

/**
 * Dossier envoyé avec le choix d'une offre voyage (contexte_devis du chat, qui crée le devis) :
 * dates ou nombre de jours, destination, voyageurs, âge, options et niveau de l'offre retenue.
 * Les champs inconnus sont omis plutôt qu'envoyés à null, pour ne pas effacer côté serveur
 * une valeur déjà collectée par le chat.
 */
export function dossierDevisVoyage(demandeVoyage, offre = null) {
  const v = demandeVoyage?.voyage || {}
  const s = demandeVoyage?.souscription || {}
  const sansVides = (o) => Object.fromEntries(Object.entries(o).filter(([, val]) => val !== null && val !== undefined && val !== ''))

  const voyage = sansVides({
    zone: v.zone,
    pays_destination: v.pays_destination,
    date_depart: v.date_depart,
    date_retour: v.date_retour,
    nb_jours: nbJoursVoyage(v),
    nb_voyageurs: v.nb_voyageurs,
    age_voyageur_principal: v.age_voyageur_principal,
    motif: v.motif,
  })
  const souscription = sansVides({
    niveau_couverture: offre?.niveau || s.niveau_couverture,
    options: s.options || [],
    date_effet: s.date_effet,
  })
  return {
    ...demandeVoyage,
    type_produit: 'voyage',
    voyage,
    souscription,
  }
}
