import { useEffect, useState } from 'react'
import { tarificationAPI } from '../../api/index'

export default function Step3Tarification({ sessionData, setSessionData, advanceStep }) {
  const [loading, setLoading] = useState(!sessionData.offres?.length)
  const [error, setError] = useState('')

  useEffect(() => {
    // Si les offres sont déjà chargées (depuis Step2), on n'appelle pas l'API à nouveau
    if (sessionData.offres?.length) {
      setLoading(false)
      return
    }
    if (!sessionData.vehiculeData) {
      setError('Données véhicule manquantes.')
      setLoading(false)
      return
    }
    tarificationAPI.calculer(sessionData.vehiculeData)
      .then(({ data }) => {
        setSessionData((prev) => ({ ...prev, offres: data.offres || [] }))
      })
      .catch(() => setError('Erreur lors du calcul de la tarification.'))
      .finally(() => setLoading(false))
  }, [])

  const offres = sessionData.offres || []
  const vehicule = sessionData.vehiculeData || {}

  return (
    <div>
      <div style={{ marginBottom: '1.5rem' }}>
        <div className="section-title">💰 Étape 3 — Tarification personnalisée</div>
        <p style={{ color: 'var(--text-secondary)', fontSize: '0.875rem', margin: 0 }}>
          Analyse de votre profil et calcul des primes par l'agent IA.
        </p>
      </div>

      {/* Récap véhicule */}
      <div className="card" style={{ marginBottom: '1.5rem', background: 'var(--bg-card)' }}>
        <div style={{ display: 'flex', gap: '2rem', flexWrap: 'wrap' }}>
          {vehicule.marque && <Kv label="Marque" value={`${vehicule.marque} ${vehicule.modele || ''}`} />}
          {vehicule.annee && <Kv label="Année" value={vehicule.annee} />}
          {vehicule.puissance_fiscale && <Kv label="Puissance" value={`${vehicule.puissance_fiscale} CV`} />}
          <Kv label="Usage" value={vehicule.usage === 'commercial' ? 'Commercial' : 'Personnel'} />
          <Kv label="Antécédents" value={`${vehicule.antecedents} sinistre(s)`} />
        </div>
      </div>

      {loading && (
        <div style={{ textAlign: 'center', padding: '3rem', color: 'var(--text-muted)' }}>
          <div style={{ fontSize: '2rem', marginBottom: '0.75rem' }}>⚙️</div>
          <div>Analyse de votre profil par l'agent IA…</div>
        </div>
      )}

      {error && (
        <div style={{ color: 'var(--accent-red)', marginBottom: '1rem' }}>⚠ {error}</div>
      )}

      {!loading && offres.length > 0 && (
        <>
          <div className="card" style={{ marginBottom: '1.5rem' }}>
            <h3 className="card-title" style={{ marginBottom: '1rem' }}>
              {offres.length} offre(s) trouvée(s) — classées par rapport qualité/prix
            </h3>
            <div style={{ display: 'flex', flexDirection: 'column', gap: '0.75rem' }}>
              {offres.map((o, i) => (
                <div key={o.offre_id || i} style={{
                  display: 'flex',
                  justifyContent: 'space-between',
                  alignItems: 'center',
                  padding: '0.9rem 1rem',
                  background: 'var(--bg-secondary)',
                  borderRadius: '8px',
                  border: i === 0 ? '2px solid var(--primary)' : '1px solid var(--border-color)',
                }}>
                  <div>
                    {i === 0 && (
                      <span style={{ fontSize: '0.65rem', background: 'var(--primary)', color: '#fff', borderRadius: '4px', padding: '2px 6px', marginRight: '0.5rem', fontWeight: 700 }}>
                        MEILLEUR RAPPORT
                      </span>
                    )}
                    <strong>{o.nom}</strong>
                    <div style={{ fontSize: '0.8rem', color: 'var(--text-muted)' }}>{o.compagnie}</div>
                    <div style={{ fontSize: '0.75rem', color: 'var(--text-secondary)', marginTop: '0.25rem' }}>
                      {o.garanties?.slice(0, 3).join(' · ')}
                    </div>
                  </div>
                  <div style={{ textAlign: 'right', flexShrink: 0 }}>
                    <div style={{ fontSize: '1.2rem', fontWeight: 700, color: 'var(--primary)' }}>
                      {o.prime_estimee} DT/an
                    </div>
                    <div style={{ fontSize: '0.75rem', color: 'var(--text-muted)' }}>
                      Franchise : {o.franchise} DT
                    </div>
                  </div>
                </div>
              ))}
            </div>
          </div>

          <button
            className="btn btn-primary"
            style={{ padding: '0.6rem 2rem' }}
            onClick={() => advanceStep(4)}
          >
            Voir le comparatif détaillé →
          </button>
        </>
      )}
    </div>
  )
}

function Kv({ label, value }) {
  return (
    <div>
      <div style={{ fontSize: '0.7rem', color: 'var(--text-muted)', textTransform: 'uppercase', letterSpacing: '0.04em' }}>{label}</div>
      <div style={{ fontWeight: 600, fontSize: '0.9rem' }}>{value}</div>
    </div>
  )
}
