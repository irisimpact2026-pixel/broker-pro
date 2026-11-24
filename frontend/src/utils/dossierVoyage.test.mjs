// npm test  (= node --test, Node ≥ 18, aucune dépendance)
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { dossierDevisVoyage, nbJoursVoyage } from './dossierVoyage.mjs'

const demande = (voyage, souscription = {}) => ({
  voyage: { zone: null, pays_destination: null, date_depart: null, date_retour: null, nb_jours: null,
            nb_voyageurs: 1, age_voyageur_principal: null, motif: null, ...voyage },
  client: { nom: 'Test' },
  souscription: { niveau_couverture: null, options: [], date_effet: null, ...souscription },
})

test('dates : la durée envoyée au devis est celle du séjour (bornes incluses)', () => {
  const d = dossierDevisVoyage(demande({ zone: 'europe', pays_destination: 'Italie', date_depart: '2027-07-10',
                                         date_retour: '2027-07-24', nb_voyageurs: 2, age_voyageur_principal: 45 }),
                               { niveau: 'confort' })
  assert.deepEqual(d.voyage, { zone: 'europe', pays_destination: 'Italie', date_depart: '2027-07-10',
                               date_retour: '2027-07-24', nb_jours: 15, nb_voyageurs: 2, age_voyageur_principal: 45 })
  assert.equal(d.souscription.niveau_couverture, 'confort')
  assert.equal(d.type_produit, 'voyage')
})

test('sans date de retour : le nombre de jours saisi est envoyé (pas de 15 jours par défaut)', () => {
  const d = dossierDevisVoyage(demande({ zone: 'europe', pays_destination: 'Espagne', date_depart: '2027-08-05', nb_jours: 10 }))
  assert.equal(d.voyage.nb_jours, 10)
  assert.equal(d.voyage.date_depart, '2027-08-05')
  assert.ok(!('date_retour' in d.voyage))
})

test('options et voyageurs sont transmis ; les champs inconnus ne sont pas envoyés à null', () => {
  const d = dossierDevisVoyage(demande({ zone: 'maghreb', date_depart: '2027-05-01', date_retour: '2027-05-07', nb_voyageurs: 3 },
                                       { niveau_couverture: 'premium', options: ['annulation', 'bagages'] }))
  assert.deepEqual(d.souscription.options, ['annulation', 'bagages'])
  assert.equal(d.souscription.niveau_couverture, 'premium')
  assert.equal(d.voyage.nb_voyageurs, 3)
  assert.ok(!Object.values(d.voyage).includes(null))
  assert.ok(!('pays_destination' in d.voyage))
})

test('nbJoursVoyage : dates prioritaires, sinon nb_jours, sinon inconnu', () => {
  assert.equal(nbJoursVoyage({ date_depart: '2027-08-05', date_retour: '2027-08-14', nb_jours: 3 }), 10)
  assert.equal(nbJoursVoyage({ date_depart: '2027-08-05', nb_jours: '7' }), 7)
  assert.equal(nbJoursVoyage({}), null)
})
