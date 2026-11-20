import { useState, useEffect } from 'react'
import { contratsAPI, documentsAPI } from '../../api/index'

export default function Step8Contrat({ sessionData, setSessionData, user }) {
  const [contrat, setContrat] = useState(null)
  const [loading, setLoading] = useState(true)
  const [genLoading, setGenLoading] = useState(false)
  const [error, setError] = useState('')

  useEffect(() => {
    if (!sessionData.contratId) {
      setLoading(false)
      return
    }
    contratsAPI.get(sessionData.contratId)
      .then(({ data }) => setContrat(data))
      .catch(() => setError('Impossible de charger le contrat.'))
      .finally(() => setLoading(false))
  }, [])

  const handleGenererPolice = async () => {
    if (!sessionData.contratId) return
    setGenLoading(true)
    try {
      const { data } = await documentsAPI.genererPolice(sessionData.contratId)
      setSessionData((prev) => ({ ...prev, policeUrl: data.police_url }))
      window.open(data.police_url, '_blank')
    } catch {
      setError('Erreur lors de la génération de la police.')
    } finally {
      setGenLoading(false)
    }
  }

  const offre = sessionData.selectedOffre
  const vehicule = sessionData.vehiculeData || {}

  if (loading) {
    return (
      <div style={{ textAlign: 'center', padding: '3rem', color: 'var(--text-muted)' }}>
        <div style={{ fontSize: '2rem', marginBottom: '0.75rem' }}>✅</div>
        <div>Chargement de votre contrat…</div>
      </div>
    )
  }

  return (
    <div>
      <div style={{ marginBottom: '1.5rem' }}>
        <div className="section-title">✅ Étape 8 — Votre contrat est actif</div>
        <p style={{ color: 'var(--text-secondary)', fontSize: '0.875rem', margin: 0 }}>
          Félicitations ! Votre police d'assurance automobile est en vigueur.
        </p>
      </div>

      {error && (
        <div style={{ color: 'var(--accent-red)', marginBottom: '1rem' }}>⚠ {error}</div>
      )}

      {/* Bandeau de succès */}
      <div style={{
        background: 'linear-gradient(135deg, var(--primary) 0%, var(--accent-green) 100%)',
        borderRadius: '12px',
        padding: '2rem',
        color: '#fff',
        marginBottom: '1.5rem',
        display: 'flex',
        alignItems: 'center',
        gap: '1.5rem',
      }}>
        <span style={{ fontSize: '3.5rem' }}>🛡</span>
        <div>
          <div style={{ fontSize: '0.85rem', opacity: 0.85, marginBottom: '0.25rem' }}>Police d'assurance</div>
          <div style={{ fontSize: '1.8rem', fontWeight: 800, fontFamily: 'monospace', letterSpacing: '0.05em' }}>
            {contrat?.numero_contrat || sessionData.numeroContrat}
          </div>
          <div style={{ fontSize: '0.85rem', opacity: 0.85, marginTop: '0.25rem' }}>
            Statut : <strong>{contrat?.statut === 'actif' ? 'ACTIF' : contrat?.statut?.toUpperCase() || 'EN COURS'}</strong>
          </div>
        </div>
      </div>

      <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '1.25rem', marginBottom: '1.5rem' }}>
        {/* Détails contrat */}
        <div className="card">
          <h3 className="card-title">Détails du contrat</h3>
          <div style={{ display: 'flex', flexDirection: 'column', gap: '0.6rem', fontSize: '0.875rem' }}>
            <Row label="Offre" value={offre?.nom || contrat?.type_assurance} />
            <Row label="Compagnie" value={offre?.compagnie} />
            <Row label="Prime annuelle" value={`${contrat?.prime_annuelle || offre?.prime_estimee} DT`} />
            <Row label="Franchise" value={`${contrat?.franchise || offre?.franchise} DT`} />
            <Row
              label="Début"
              value={contrat?.date_debut ? new Date(contrat.date_debut).toLocaleDateString('fr-FR') : '—'}
            />
            <Row
              label="Fin"
              value={contrat?.date_fin ? new Date(contrat.date_fin).toLocaleDateString('fr-FR') : '—'}
            />
          </div>
        </div>

        {/* Garanties */}
        <div className="card">
          <h3 className="card-title">Garanties souscrites</h3>
          <div style={{ display: 'flex', flexDirection: 'column', gap: '0.4rem' }}>
            {(contrat?.garanties_souscrites || offre?.garanties || []).map((g, i) => (
              <div key={i} style={{ display: 'flex', alignItems: 'center', gap: '0.5rem', fontSize: '0.875rem' }}>
                <span style={{ color: 'var(--accent-green)', fontWeight: 700 }}>✓</span>
                <span>{g}</span>
              </div>
            ))}
          </div>

          {vehicule.marque && (
            <div style={{ marginTop: '1rem', paddingTop: '0.75rem', borderTop: '1px solid var(--border-color)', fontSize: '0.8rem', color: 'var(--text-secondary)' }}>
              <div style={{ fontWeight: 600, marginBottom: '0.25rem' }}>Véhicule assuré</div>
              <div>{vehicule.marque} {vehicule.modele} {vehicule.annee && `(${vehicule.annee})`}</div>
              {vehicule.immatriculation && <div style={{ fontFamily: 'monospace' }}>{vehicule.immatriculation}</div>}
            </div>
          )}
        </div>
      </div>

      {/* Actions */}
      <div className="card">
        <h3 className="card-title">Documents & actions</h3>
        <div style={{ display: 'flex', gap: '0.75rem', flexWrap: 'wrap' }}>
          <button
            className="btn btn-primary"
            onClick={handleGenererPolice}
            disabled={genLoading}
          >
            {genLoading ? 'Génération...' : '⬇ Télécharger la police PDF'}
          </button>
          {sessionData.policeUrl && (
            <a href={sessionData.policeUrl} target="_blank" rel="noreferrer" className="btn btn-ghost">
              Ré-ouvrir la police
            </a>
          )}
          {sessionData.devisUrl && (
            <a href={sessionData.devisUrl} target="_blank" rel="noreferrer" className="btn btn-ghost">
              Voir le devis original
            </a>
          )}
        </div>
        <div style={{ marginTop: '1rem', fontSize: '0.75rem', color: 'var(--text-muted)' }}>
          Archivage légal BCT/CGA effectué · Conservation 10 ans · Conforme au code des assurances tunisien
        </div>
      </div>

      {/* Message final */}
      <div style={{
        marginTop: '1.5rem',
        padding: '1rem 1.25rem',
        background: 'var(--bg-card)',
        borderRadius: '8px',
        fontSize: '0.875rem',
        color: 'var(--text-secondary)',
        borderLeft: '3px solid var(--primary)',
      }}>
        <strong>Bienvenue dans la famille BrokerPro !</strong> Votre conseiller vous contactera sous 24h
        pour un point de démarrage. Pour toute question sur votre contrat, utilisez le chat IA.
      </div>
    </div>
  )
}

function Row({ label, value }) {
  return (
    <div style={{ display: 'flex', justifyContent: 'space-between', borderBottom: '1px solid var(--border-color)', paddingBottom: '0.4rem' }}>
      <span style={{ color: 'var(--text-muted)' }}>{label}</span>
      <strong>{value || '—'}</strong>
    </div>
  )
}
