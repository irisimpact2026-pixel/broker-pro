// npm test  (= node --test, Node ≥ 18, aucune dépendance)
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { appliquerContexteServeur, champsModifies } from './synchroDossier.mjs'

const formulaire = () => ({
  vehicule: { marque: 'Renault', modele: 'Clio', annee_fabrication: 2018, puissance_fiscale: 6, valeur_venale: null },
  conducteur_principal: { age: 29, antecedents_sinistres_5ans: 0 },
  souscription: { type_couverture: null, garanties_optionnelles_demandees: [] },
  conducteurs_secondaires: [],
})

test('une correction faite dans le chat remplace la valeur du formulaire (B20)', () => {
  const avant = formulaire()
  const serveur = { vehicule: { marque: 'Renault', modele: 'Clio', annee_fabrication: 2019 }, type_produit: 'auto' }
  const apres = appliquerContexteServeur(avant, serveur)
  assert.equal(apres.vehicule.annee_fabrication, 2019)
  assert.equal(apres.vehicule.puissance_fiscale, 6)          // valeur absente du serveur : conservée
  assert.equal(avant.vehicule.annee_fabrication, 2018)       // pas de mutation
})

test('après synchronisation, le formulaire ne renvoie pas une valeur périmée', () => {
  const synchro = appliquerContexteServeur(formulaire(), { vehicule: { annee_fabrication: 2019 } })
  assert.deepEqual(champsModifies(synchro, synchro), {})
})

test('seuls les champs saisis depuis la synchronisation sont envoyés (la saisie la plus récente gagne)', () => {
  const synchro = appliquerContexteServeur(formulaire(), { vehicule: { annee_fabrication: 2019 } })
  const saisi = { ...synchro, vehicule: { ...synchro.vehicule, valeur_venale: 32000 },
                  souscription: { ...synchro.souscription, type_couverture: 'tous_risques' } }
  assert.deepEqual(champsModifies(saisi, synchro), {
    vehicule: { valeur_venale: 32000 },
    souscription: { type_couverture: 'tous_risques' },
  })
})

test('une valeur vide du serveur n’efface pas une saisie ; un champ vidé n’est pas envoyé', () => {
  const synchro = appliquerContexteServeur(formulaire(), { vehicule: { marque: null, annee_fabrication: '' } })
  assert.equal(synchro.vehicule.marque, 'Renault')
  const vide = { ...synchro, vehicule: { ...synchro.vehicule, modele: '' } }
  assert.deepEqual(champsModifies(vide, synchro), {})
})
