import { analyserMarkdown } from '../utils/markdownChat.mjs'

// Rendu d'un message du chat : Markdown simple (gras, italique, code, listes) en éléments
// React — aucun HTML venant du modèle n'est injecté dans la page.
function Segments({ segments }) {
  return segments.map((s, i) => {
    let el = s.texte
    if (s.code) el = <code style={{ fontSize: '0.85em', padding: '0 0.25em', borderRadius: '4px', background: 'rgba(127,127,127,0.15)' }}>{el}</code>
    if (s.italique) el = <em>{el}</em>
    if (s.gras) el = <strong>{el}</strong>
    return <span key={i}>{el}</span>
  })
}

const espace = { margin: '0 0 0.45em' }

export default function TexteChat({ texte }) {
  const blocs = analyserMarkdown(texte)
  return blocs.map((bloc, i) => {
    const dernier = i === blocs.length - 1
    const style = dernier ? { ...espace, marginBottom: 0 } : espace
    if (bloc.type === 'puces' || bloc.type === 'numeros') {
      const Liste = bloc.type === 'puces' ? 'ul' : 'ol'
      return (
        <Liste key={i} style={{ ...style, paddingLeft: '1.25em' }}>
          {bloc.lignes.map((l, j) => <li key={j} style={{ margin: '0.1em 0' }}><Segments segments={l} /></li>)}
        </Liste>
      )
    }
    return (
      <p key={i} style={style}>
        {bloc.lignes.map((l, j) => (
          <span key={j}>{j > 0 && <br />}<Segments segments={l} /></span>
        ))}
      </p>
    )
  })
}
