// Synchronisation formulaire ↔ dossier collecté par le chat (module pur, testé par `npm test`).
//
// Règle : la donnée la plus récente gagne.
//  - Après chaque réponse du chat, le dossier du serveur est le plus récent (il intègre la
//    dernière phrase du client, ex. « Clio 2019, pas 2018 ») : il remplace les valeurs du
//    formulaire (appliquerContexteServeur).
//  - Avant chaque message, seuls les champs que l'utilisateur a modifiés dans le formulaire
//    depuis cette synchronisation sont envoyés (champsModifies) : ils sont plus récents que le
//    dossier du serveur. Une valeur périmée du formulaire n'est donc jamais renvoyée.

const SECTIONS = ['vehicule', 'conducteur_principal', 'souscription', 'voyage', 'client']

const vide = (v) => v === null || v === undefined || v === ''
const egal = (a, b) => JSON.stringify(a) === JSON.stringify(b)

/** Formulaire mis à jour avec le dossier du serveur (valeurs non vides du serveur prioritaires). */
export function appliquerContexteServeur(formulaire, contexte) {
  if (!contexte) return formulaire
  const suivant = { ...formulaire }
  for (const section of SECTIONS) {
    if (!(section in formulaire) || !contexte[section] || typeof contexte[section] !== 'object') continue
    const maj = { ...formulaire[section] }
    for (const [cle, valeur] of Object.entries(contexte[section])) {
      if (vide(valeur)) continue
      if (Array.isArray(valeur) && !valeur.length) continue
      // On ne crée pas de champ inconnu du formulaire, sauf pour les sections libres (voyage).
      if (cle in maj || section === 'voyage') maj[cle] = valeur
    }
    suivant[section] = maj
  }
  return suivant
}

/** Champs modifiés par l'utilisateur depuis la dernière synchronisation (format contexte_devis). */
export function champsModifies(formulaire, reference) {
  const diff = {}
  for (const section of SECTIONS) {
    const courant = formulaire?.[section]
    if (!courant || typeof courant !== 'object') continue
    const ancien = reference?.[section] || {}
    const modifies = {}
    for (const [cle, valeur] of Object.entries(courant)) {
      if (!egal(valeur, ancien[cle]) && !vide(valeur)) modifies[cle] = valeur
    }
    if (Object.keys(modifies).length) diff[section] = modifies
  }
  return diff
}
