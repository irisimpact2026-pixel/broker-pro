// Analyse du Markdown simple produit par le LLM dans les réponses du chat (module pur,
// testé par `npm test`). Sous-ensemble volontairement réduit : **gras**, __gras__, *italique*,
// `code`, listes à puces (-, *, •), listes numérotées (1. / 1)), titres (#) rendus en gras.
// Aucun HTML n'est interprété : le rendu (TexteChat.jsx) produit des éléments React.

const PUCE = /^\s*[-*•]\s+(.*)$/
const NUMERO = /^\s*\d{1,3}[.)]\s+(.*)$/
const TITRE = /^\s*#{1,6}\s+(.*)$/
const EN_LIGNE = /(\*\*[^*\n]+?\*\*|__[^_\n]+?__|`[^`\n]+?`|\*(?![\s*])[^*\n]+?(?<!\s)\*)/g

/** Segments d'une ligne : [{ texte, gras?, italique?, code? }]. */
export function analyserEnLigne(ligne) {
  const segments = []
  for (const morceau of String(ligne).split(EN_LIGNE)) {
    if (!morceau) continue
    if ((morceau.startsWith('**') && morceau.endsWith('**') && morceau.length > 4) ||
        (morceau.startsWith('__') && morceau.endsWith('__') && morceau.length > 4)) {
      segments.push({ texte: morceau.slice(2, -2), gras: true })
    } else if (morceau.startsWith('`') && morceau.endsWith('`') && morceau.length > 2) {
      segments.push({ texte: morceau.slice(1, -1), code: true })
    } else if (morceau.startsWith('*') && morceau.endsWith('*') && morceau.length > 2) {
      segments.push({ texte: morceau.slice(1, -1), italique: true })
    } else {
      segments.push({ texte: morceau })
    }
  }
  return segments
}

/**
 * Blocs du message : [{ type: 'paragraphe' | 'puces' | 'numeros', lignes: [segments] }].
 * Un titre devient un paragraphe en gras ; une ligne vide sépare les paragraphes.
 */
export function analyserMarkdown(texte) {
  const blocs = []
  let courant = null
  const ajouter = (type, segments) => {
    if (!courant || courant.type !== type) {
      courant = { type, lignes: [] }
      blocs.push(courant)
    }
    courant.lignes.push(segments)
  }
  for (const ligne of String(texte ?? '').replace(/\r\n?/g, '\n').split('\n')) {
    let m
    if (!ligne.trim()) {
      courant = null
    } else if ((m = ligne.match(TITRE))) {
      courant = null
      ajouter('paragraphe', analyserEnLigne(m[1]).map((s) => ({ ...s, gras: true })))
      courant = null
    } else if ((m = ligne.match(PUCE))) {
      ajouter('puces', analyserEnLigne(m[1]))
    } else if ((m = ligne.match(NUMERO))) {
      ajouter('numeros', analyserEnLigne(m[1]))
    } else {
      ajouter('paragraphe', analyserEnLigne(ligne.trim()))
    }
  }
  return blocs
}
