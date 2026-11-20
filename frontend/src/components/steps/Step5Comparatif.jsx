import { useState } from 'react'

const MEDAL = ['🥇', '🥈', '🥉']

export default function Step4Comparatif({ sessionData, setSessionData, advanceStep }) {
  const offres = (sessionData.offres || []).slice(0, 3)
  const [selected, setSelected] = useState(sessionData.selectedOffre?.offre_id || null)

  const handleSelect = async (offre) => {
    setSelected(offre.offre_id)
    setSessionData((prev) => ({ ...prev, selectedOffre: offre }))
  }

  const handleNext = async () => {
    if (!selected) return
    await advanceStep(5)
  }

  if (!offres.length) {
    return (
      <div className="card" style={{ textAlign: 'center', padding: '3rem' }}>
        <div style={{ fontSize: '2rem', marginBottom: '1rem' }}>📊</div>
        <p style={{ color: 'var(--text-muted)' }}>
          Aucune offre disponible. Retournez à l'étape précédente.
        </p>
      </div>
    )
  }

  return (
    <div>
      <div style={{ marginBottom: '1.5rem' }}>
        <div className="section-title">📊 Étape 4 — Choisissez votre offre</div>
        <p style={{ color: 'var(--text-secondary)', fontSize: '0.875rem', margin: 0 }}>
          Sélectionnez l'offre qui correspond le mieux à vos besoins.
        </p>
      </div>

      <div style={{
        display: 'grid',
        gridTemplateColumns: `repeat(${offres.length}, 1fr)`,
        gap: '1.25rem',
        marginBottom: '2rem',
      }}>
        {offres.map((offre, i) => {
          const isSelected = selected === offre.offre_id
          return (
            <div
              key={offre.offre_id || i}
              onClick={() => handleSelect(offre)}
              style={{
                background: 'var(--bg-card)',
                border: isSelected
                  ? '2px solid var(--primary)'
                  : '2px solid var(--border-color)',
                borderRadius: '12px',
                padding: '1.5rem',
                cursor: 'pointer',
                transition: 'all 0.2s',
                transform: isSelected ? 'translateY(-4px)' : 'none',
                boxShadow: isSelected ? 'var(--shadow-card-hover)' : 'var(--shadow-card)',
                display: 'flex',
                flexDirection: 'column',
                gap: '0.75rem',
              }}
            >
              {/* Médaille + label */}
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start' }}>
                <span style={{ fontSize: '1.5rem' }}>{MEDAL[i] || '🏅'}</span>
                {isSelected && (
                  <span style={{
                    fontSize: '0.7rem',
                    background: 'var(--primary)',
                    color: '#fff',
                    borderRadius: '4px',
                    padding: '2px 8px',
                    fontWeight: 700,
                  }}>
                    ✓ Sélectionné
                  </span>
                )}
              </div>

              {/* Nom + compagnie */}
              <div>
                <div style={{ fontWeight: 700, fontSize: '1rem', marginBottom: '0.15rem' }}>{offre.nom}</div>
                <div style={{ fontSize: '0.8rem', color: 'var(--text-muted)' }}>{offre.compagnie}</div>
              </div>

              {/* Prix */}
              <div style={{
                background: isSelected ? 'var(--primary)' : 'var(--bg-secondary)',
                color: isSelected ? '#fff' : 'inherit',
                borderRadius: '8px',
                padding: '0.75rem',
                textAlign: 'center',
              }}>
                <div style={{ fontSize: '1.6rem', fontWeight: 800 }}>{offre.prime_estimee} DT</div>
                <div style={{ fontSize: '0.75rem', opacity: 0.8 }}>par an</div>
              </div>

              {/* Franchise */}
              <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '0.8rem' }}>
                <span style={{ color: 'var(--text-muted)' }}>Franchise</span>
                <strong>{offre.franchise} DT</strong>
              </div>

              {/* Garanties */}
              <div>
                <div style={{ fontSize: '0.7rem', color: 'var(--text-muted)', marginBottom: '0.4rem', textTransform: 'uppercase', letterSpacing: '0.05em' }}>
                  Garanties incluses
                </div>
                <div style={{ display: 'flex', flexDirection: 'column', gap: '0.25rem' }}>
                  {(offre.garanties || []).map((g, gi) => (
                    <div key={gi} style={{ fontSize: '0.78rem', display: 'flex', alignItems: 'center', gap: '0.4rem' }}>
                      <span style={{ color: 'var(--accent-green)', flexShrink: 0 }}>✓</span>
                      <span>{g}</span>
                    </div>
                  ))}
                </div>
              </div>
            </div>
          )
        })}
      </div>

      <button
        className="btn btn-primary"
        style={{ padding: '0.6rem 2rem' }}
        onClick={handleNext}
        disabled={!selected}
      >
        Générer mon devis →
      </button>
      {!selected && (
        <span style={{ marginLeft: '1rem', color: 'var(--text-muted)', fontSize: '0.8rem' }}>
          Sélectionnez une offre pour continuer
        </span>
      )}
    </div>
  )
}
