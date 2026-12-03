import { useState } from 'react'
import { tarificationAPI } from '../api/index'
import { dossierDevisVoyage, nbJoursVoyage } from '../utils/dossierVoyage.mjs'

const TABS = [
  { id: 'voyage', label: '✈️ Voyage' },
  { id: 'couverture', label: '🛡 Couverture' },
]

const ZONES = [
  { val: 'maghreb', label: 'Maghreb' },
  { val: 'europe', label: 'Europe / Schengen' },
  { val: 'monde_hors_us', label: 'Monde sauf USA-Canada' },
  { val: 'monde', label: 'Monde entier' },
]

const MOTIFS = [
  { val: 'tourisme', label: 'Tourisme / vacances' },
  { val: 'affaires', label: 'Affaires' },
  { val: 'etudes', label: 'Études' },
  { val: 'pelerinage', label: 'Hajj / Omra' },
]

const NIVEAUX = [
  { val: 'essentiel', label: 'Essentiel', desc: '100 000 DT — visa Schengen', color: '#8b5cf6' },
  { val: 'confort', label: 'Confort', desc: '150 000 DT + bagages', color: '#3b82f6' },
  { val: 'premium', label: 'Premium', desc: '250 000 DT + annulation', color: '#10b981' },
]

const OPTIONS_VOYAGE = [
  { id: 'annulation', label: 'Annulation de voyage' },
  { id: 'bagages', label: 'Bagages renforcés' },
  { id: 'sports', label: 'Sports & loisirs' },
  { id: 'covid', label: 'Garantie COVID-19' },
]

const NIVEAU_LABEL = { essentiel: 'Essentiel', confort: 'Confort', premium: 'Premium' }
const NIVEAU_COLOR = { essentiel: '#8b5cf6', confort: '#3b82f6', premium: '#10b981' }

function Field({ label, required, children }) {
  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: '0.3rem' }}>
      <label style={{ fontSize: '0.72rem', color: 'var(--text-muted)', fontWeight: 600, textTransform: 'uppercase', letterSpacing: '0.04em' }}>
        {label}{required && <span style={{ color: 'var(--accent-red)', marginLeft: '2px' }}>*</span>}
      </label>
      {children}
    </div>
  )
}

const inputStyle = {
  width: '100%',
  padding: '0.5rem 0.65rem',
  background: 'var(--bg-card)',
  border: '1px solid var(--border-color)',
  borderRadius: '7px',
  color: 'var(--text-primary)',
  fontSize: '0.83rem',
  boxSizing: 'border-box',
  outline: 'none',
}
const selectStyle = { ...inputStyle }

function OffreCard({ offre, onSelect }) {
  const color = NIVEAU_COLOR[offre.niveau] || 'var(--primary)'
  return (
    <div style={{
      background: 'var(--bg-card)',
      borderRadius: '10px',
      padding: '0.85rem 1rem',
      border: `1px solid ${color}40`,
      borderLeft: `3px solid ${color}`,
      display: 'flex',
      flexDirection: 'column',
      gap: '0.4rem',
    }}>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start' }}>
        <div>
          <div style={{ fontWeight: 700, fontSize: '0.88rem' }}>{offre.nom}</div>
          <div style={{ fontSize: '0.72rem', color: 'var(--text-muted)' }}>{offre.compagnie}</div>
        </div>
        <div style={{ textAlign: 'right' }}>
          <div style={{ fontWeight: 800, fontSize: '1.05rem', color }}>
            {offre.prime_estimee} DT
          </div>
          <div style={{ fontSize: '0.68rem', color: 'var(--text-muted)' }}>le séjour</div>
        </div>
      </div>
      <div style={{ display: 'flex', gap: '0.5rem', flexWrap: 'wrap', alignItems: 'center' }}>
        <span style={{ fontSize: '0.65rem', background: `${color}18`, color, padding: '2px 8px', borderRadius: '20px', fontWeight: 700 }}>
          {NIVEAU_LABEL[offre.niveau] || offre.niveau}
        </span>
        {offre.plafond_medical && (
          <span style={{ fontSize: '0.7rem', color: 'var(--text-muted)' }}>
            Plafond médical {offre.plafond_medical}
          </span>
        )}
      </div>
      <div style={{ display: 'flex', gap: '0.35rem', flexWrap: 'wrap' }}>
        {offre.garanties?.slice(0, 4).map((g, i) => (
          <span key={i} style={{ fontSize: '0.65rem', color: 'var(--text-muted)', background: 'var(--bg-secondary)', padding: '2px 6px', borderRadius: '4px' }}>
            {g}
          </span>
        ))}
      </div>
      <button
        className="btn btn-sm"
        onClick={() => onSelect(offre)}
        style={{ marginTop: '0.25rem', background: color, color: '#fff', border: 'none', fontSize: '0.75rem', alignSelf: 'flex-start' }}
      >
        Je prends cette offre →
      </button>
    </div>
  )
}

export default function FormulaireDevisVoyage({ onClose, user, demandeVoyage, onChange, onOffreSelected }) {
  const [activeTab, setActiveTab] = useState('voyage')
  const [loading, setLoading] = useState(false)
  const [offres, setOffres] = useState(null)
  const [details, setDetails] = useState(null)
  const [error, setError] = useState(null)

  const set = (section, field, value) => {
    onChange({
      ...demandeVoyage,
      [section]: { ...demandeVoyage[section], [field]: value },
    })
  }

  const toggleOption = (id) => {
    const curr = demandeVoyage.souscription.options || []
    const next = curr.includes(id) ? curr.filter((o) => o !== id) : [...curr, id]
    set('souscription', 'options', next)
  }

  const v = demandeVoyage.voyage
  const s = demandeVoyage.souscription
  const nbJours = nbJoursVoyage(v)

  const missingVoyage = !((v.zone || v.pays_destination) && nbJours)
  const missingCouverture = !s.niveau_couverture
  const canCalculer = !missingVoyage && !missingCouverture

  const handleCalculer = async () => {
    setLoading(true)
    setError(null)
    try {
      const payload = {
        ...demandeVoyage,
        voyage: { ...v, nb_jours: nbJours },
      }
      const { data } = await tarificationAPI.voyage(payload)
      setOffres(data.offres)
      setDetails(data.details)
      setActiveTab('resultats')
    } catch (e) {
      setError('Erreur lors du calcul. Vérifiez les données saisies.')
    } finally {
      setLoading(false)
    }
  }

  const tabs = [
    ...TABS,
    ...(offres ? [{ id: 'resultats', label: `✨ Offres (${offres.length})` }] : []),
  ]

  return (
    <div
      onClick={(e) => e.target === e.currentTarget && onClose()}
      style={{
        position: 'fixed', inset: 0, zIndex: 1000,
        background: 'rgba(0,0,0,0.55)',
        display: 'flex', alignItems: 'flex-end', justifyContent: 'flex-end',
        padding: '1rem',
      }}
    >
      <div style={{
        background: 'var(--bg-secondary)',
        border: '1px solid var(--border-color)',
        borderRadius: '16px',
        width: '520px',
        maxHeight: '90vh',
        display: 'flex',
        flexDirection: 'column',
        boxShadow: 'var(--shadow-card-hover)',
        overflow: 'hidden',
      }}>
        {/* Header */}
        <div style={{ padding: '1rem 1.25rem 0.75rem', borderBottom: '1px solid var(--border-color)', flexShrink: 0 }}>
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start' }}>
            <div>
              <div style={{ fontWeight: 700, fontSize: '0.95rem' }}>✈️ Devis assurance voyage</div>
              <div style={{ fontSize: '0.72rem', color: 'var(--text-muted)', marginTop: '0.1rem' }}>
                {nbJours ? `${nbJours} jour${nbJours > 1 ? 's' : ''}` : 'Durée non définie'}
                {v.nb_voyageurs ? ` · ${v.nb_voyageurs} voyageur${v.nb_voyageurs > 1 ? 's' : ''}` : ''}
              </div>
            </div>
            <button onClick={onClose} style={{ background: 'none', border: 'none', color: 'var(--text-muted)', cursor: 'pointer', fontSize: '1.1rem' }}>✕</button>
          </div>
        </div>

        {/* Tabs */}
        <div style={{ display: 'flex', borderBottom: '1px solid var(--border-color)', flexShrink: 0, overflowX: 'auto' }}>
          {tabs.map((t) => (
            <button
              key={t.id}
              onClick={() => setActiveTab(t.id)}
              style={{
                flexShrink: 0,
                padding: '0.6rem 0.9rem',
                background: 'none',
                border: 'none',
                borderBottom: activeTab === t.id ? '2px solid var(--primary)' : '2px solid transparent',
                color: activeTab === t.id ? 'var(--primary)' : 'var(--text-muted)',
                cursor: 'pointer',
                fontWeight: activeTab === t.id ? 600 : 400,
                fontSize: '0.78rem',
                whiteSpace: 'nowrap',
              }}
            >
              {t.label}
            </button>
          ))}
        </div>

        {/* Content */}
        <div style={{ flex: 1, overflowY: 'auto', padding: '1.1rem' }}>

          {/* TAB VOYAGE */}
          {activeTab === 'voyage' && (
            <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '0.75rem' }}>
              <Field label="Zone de destination" required>
                <select style={selectStyle} value={v.zone || ''} onChange={(e) => set('voyage', 'zone', e.target.value)}>
                  <option value="">Sélectionner</option>
                  {ZONES.map((z) => <option key={z.val} value={z.val}>{z.label}</option>)}
                </select>
              </Field>
              <Field label="Pays précis (optionnel)">
                <input style={inputStyle} value={v.pays_destination || ''} onChange={(e) => set('voyage', 'pays_destination', e.target.value)} placeholder="Ex: France" />
              </Field>
              <Field label="Date de départ" required>
                <input style={inputStyle} type="date" value={v.date_depart || ''} onChange={(e) => set('voyage', 'date_depart', e.target.value)} />
              </Field>
              <Field label="Date de retour">
                <input style={inputStyle} type="date" value={v.date_retour || ''} onChange={(e) => set('voyage', 'date_retour', e.target.value)} />
              </Field>
              <Field label="Ou durée du séjour (jours)">
                <input style={inputStyle} type="number" value={v.nb_jours || ''} onChange={(e) => set('voyage', 'nb_jours', parseInt(e.target.value) || null)} placeholder="Ex: 10" min="1" max="365" disabled={!!(v.date_depart && v.date_retour)} />
              </Field>
              <Field label="Nombre de voyageurs" required>
                <input style={inputStyle} type="number" value={v.nb_voyageurs || ''} onChange={(e) => set('voyage', 'nb_voyageurs', parseInt(e.target.value) || 1)} placeholder="1" min="1" max="20" />
              </Field>
              <Field label="Âge du voyageur le plus âgé" required>
                <input style={inputStyle} type="number" value={v.age_voyageur_principal || ''} onChange={(e) => set('voyage', 'age_voyageur_principal', parseInt(e.target.value) || null)} placeholder="Ex: 35" min="0" max="100" />
              </Field>
              <div style={{ gridColumn: '1 / -1' }}>
                <Field label="Motif du voyage">
                  <select style={selectStyle} value={v.motif || ''} onChange={(e) => set('voyage', 'motif', e.target.value)}>
                    <option value="">Sélectionner</option>
                    {MOTIFS.map((m) => <option key={m.val} value={m.val}>{m.label}</option>)}
                  </select>
                </Field>
              </div>
            </div>
          )}

          {/* TAB COUVERTURE */}
          {activeTab === 'couverture' && (
            <div style={{ display: 'flex', flexDirection: 'column', gap: '0.85rem' }}>
              <Field label="Niveau de couverture" required>
                <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr 1fr', gap: '0.5rem' }}>
                  {NIVEAUX.map((opt) => (
                    <button
                      key={opt.val}
                      onClick={() => set('souscription', 'niveau_couverture', opt.val)}
                      style={{
                        padding: '0.7rem 0.5rem',
                        borderRadius: '8px',
                        border: `2px solid ${s.niveau_couverture === opt.val ? opt.color : 'var(--border-color)'}`,
                        background: s.niveau_couverture === opt.val ? `${opt.color}15` : 'var(--bg-card)',
                        cursor: 'pointer',
                        textAlign: 'center',
                      }}
                    >
                      <div style={{ fontWeight: 700, fontSize: '0.78rem', color: s.niveau_couverture === opt.val ? opt.color : 'var(--text-primary)' }}>{opt.label}</div>
                      <div style={{ fontSize: '0.63rem', color: 'var(--text-muted)', marginTop: '0.2rem' }}>{opt.desc}</div>
                    </button>
                  ))}
                </div>
              </Field>

              <Field label="Options supplémentaires">
                <div style={{ display: 'flex', flexDirection: 'column', gap: '0.4rem' }}>
                  {OPTIONS_VOYAGE.map((o) => {
                    const checked = (s.options || []).includes(o.id)
                    return (
                      <div key={o.id} style={{ display: 'flex', alignItems: 'center', gap: '0.5rem', padding: '0.4rem 0.5rem', background: 'var(--bg-card)', borderRadius: '6px', border: `1px solid ${checked ? 'var(--primary)' : 'var(--border-color)'}`, cursor: 'pointer' }} onClick={() => toggleOption(o.id)}>
                        <input type="checkbox" checked={checked} onChange={() => {}} style={{ width: '0.9rem', height: '0.9rem' }} />
                        <span style={{ fontSize: '0.82rem' }}>{o.label}</span>
                      </div>
                    )
                  })}
                </div>
              </Field>
            </div>
          )}

          {/* TAB RÉSULTATS */}
          {activeTab === 'resultats' && offres && (
            <div style={{ display: 'flex', flexDirection: 'column', gap: '0.75rem' }}>
              {details && (
                <div style={{
                  padding: '0.65rem 0.9rem',
                  borderRadius: '8px',
                  background: 'rgba(59,130,246,0.08)',
                  border: '1px solid rgba(59,130,246,0.2)',
                  fontSize: '0.8rem',
                }}>
                  Séjour de <strong>{details.nb_jours} jours</strong> · {details.nb_voyageurs} voyageur{details.nb_voyageurs > 1 ? 's' : ''}
                  {details.age_voyageur_principal ? ` · âge max ${details.age_voyageur_principal} ans` : ''}
                </div>
              )}
              {offres.map((offre, i) => (
                <OffreCard
                  key={i}
                  offre={offre}
                  onSelect={(o) => {
                    // Le devis reçoit le dossier voyage complet (dates ou durée, destination,
                    // voyageurs, options) ; le serveur complète encore avec la collecte du chat.
                    if (onOffreSelected) onOffreSelected(o, dossierDevisVoyage(demandeVoyage, o))
                    onClose()
                  }}
                />
              ))}
            </div>
          )}

          {error && (
            <div style={{ marginTop: '0.75rem', padding: '0.65rem 0.9rem', background: 'rgba(239,68,68,0.08)', border: '1px solid rgba(239,68,68,0.25)', borderRadius: '8px', fontSize: '0.8rem', color: '#fca5a5' }}>
              {error}
            </div>
          )}
        </div>

        {/* Footer */}
        {activeTab !== 'resultats' && (
          <div style={{
            padding: '0.9rem 1.25rem',
            borderTop: '1px solid var(--border-color)',
            flexShrink: 0,
            display: 'flex',
            alignItems: 'center',
            gap: '0.75rem',
          }}>
            <div style={{ fontSize: '0.72rem', color: 'var(--text-muted)', flex: 1 }}>
              {canCalculer ? (
                'Dossier complet — tarification possible.'
              ) : missingVoyage && missingCouverture ? (
                'Renseignez la destination, les dates et le niveau de couverture.'
              ) : missingCouverture ? (
                <>
                  Il ne manque que le niveau de couverture —{' '}
                  <span
                    onClick={() => setActiveTab('couverture')}
                    style={{ color: 'var(--primary)', cursor: 'pointer', fontWeight: 600, textDecoration: 'underline' }}
                  >
                    choisissez-le dans l'onglet 🛡 Couverture
                  </span>.
                </>
              ) : (
                'Renseignez la destination, la date de départ et la date de retour ou la durée.'
              )}
            </div>
            <button
              className="btn btn-primary btn-sm"
              onClick={handleCalculer}
              disabled={loading || !canCalculer}
              style={{ flexShrink: 0 }}
            >
              {loading ? '⏳ Calcul...' : '✨ Calculer le tarif'}
            </button>
          </div>
        )}
      </div>
    </div>
  )
}
