// npm test  (= node --test, Node ≥ 18, aucune dépendance)
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { analyserEnLigne, analyserMarkdown } from './markdownChat.mjs'

test('le gras ** est interprété, les astérisques ne restent pas visibles', () => {
  assert.deepEqual(analyserEnLigne('La formule **Tous Risques Standard** coûte 1 008 DT'), [
    { texte: 'La formule ' },
    { texte: 'Tous Risques Standard', gras: true },
    { texte: ' coûte 1 008 DT' },
  ])
})

test('italique, __gras__ et code', () => {
  assert.deepEqual(analyserEnLigne('*Note* : __important__ et `BRK-2026`'), [
    { texte: 'Note', italique: true },
    { texte: ' : ' },
    { texte: 'important', gras: true },
    { texte: ' et ' },
    { texte: 'BRK-2026', code: true },
  ])
})

test('un astérisque isolé (multiplication, note) reste du texte', () => {
  assert.deepEqual(analyserEnLigne('2 * 3 = 6'), [{ texte: '2 * 3 = 6' }])
})

test('listes à puces et numérotées, paragraphes et titres', () => {
  const blocs = analyserMarkdown(
    '### Comparatif\nVoici les offres :\n- **Standard** : 1 008 DT\n* Premium : 1 512 DT\n\n1. Choisir\n2) Signer\nMerci.')
  assert.deepEqual(blocs.map((b) => [b.type, b.lignes.length]), [
    ['paragraphe', 1], ['paragraphe', 1], ['puces', 2], ['numeros', 2], ['paragraphe', 1],
  ])
  assert.deepEqual(blocs[0].lignes[0], [{ texte: 'Comparatif', gras: true }])
  assert.deepEqual(blocs[2].lignes[0][0], { texte: 'Standard', gras: true })
})

test('le message d’accueil (puces •) devient une liste', () => {
  const blocs = analyserMarkdown('Je peux vous aider à :\n• Trouver une assurance\n• Comparer les offres')
  assert.equal(blocs[1].type, 'puces')
  assert.equal(blocs[1].lignes.length, 2)
})
