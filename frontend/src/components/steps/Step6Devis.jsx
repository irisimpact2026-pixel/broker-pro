import { useState, useEffect } from 'react'
import { contratsAPI, documentsAPI } from '../../api/index'

export default function Step5Devis({ sessionData, setSessionData, advanceStep, user }) {
  const [loading, setLoading] = useState(!sessionData.contratId)
  const [genLoading, setGenLoading] = useState(false)
  const [error, setError] = useState('')
  const offre = sessionData.selectedOffre
  const vehicule = sessionData.vehiculeData || {}

  useEffect(() => {
    if (sessionData.contratId) {
      setLoading(false)
      return
    }
    if (!offre) {
      setError("Aucune offre sélectionnée. Retournez à l'étape précédente.")
      setLoading(false)
      return
    }
    // Estimation indicative calculée (sans ID réel) → devis simulé (pas de création en base)
    if (!offre.offre_id) {
      const ts = Date.now().toString(36).toUpperCase()
      const fakeNum = `BRK-${new Date().getFullYear()}-${ts}`
      setSessionData((prev) => ({
        ...prev,
        contratId: null,
        numeroContrat: fakeNum,
      }))
      setLoading(false)
      return
    }
    const createDevis = async () => {
      try {
        const payload = {
          offre_id: offre.offre_id,
          immatriculation: vehicule.immatriculation || null,
          marque_vehicule: vehicule.marque || null,
          modele_vehicule: vehicule.modele || null,
          annee_vehicule: vehicule.annee || null,
          puissance_fiscale: vehicule.puissance_fiscale || null,
          garanties_souscrites: offre.garanties || [],
        }
        const { data } = await contratsAPI.createDevis(payload)
        setSessionData((prev) => ({
          ...prev,
          contratId: data.id,
          numeroContrat: data.numero_contrat,
        }))
      } catch (e) {
        setError(e.response?.data?.detail || 'Erreur lors de la création du devis.')
      } finally {
        setLoading(false)
      }
    }
    createDevis()
  }, [])

  const handleGenererPdf = async () => {
    if (!sessionData.contratId) return
    setGenLoading(true)
    try {
      const { data } = await documentsAPI.genererDevis(sessionData.contratId)
      setSessionData((prev) => ({ ...prev, devisUrl: data.devis_url }))
      window.open(data.devis_url, '_blank')
    } catch {
      setError('Erreur lors de la génération du PDF.')
    } finally {
      setGenLoading(false)
    }
  }

  return (
    <div>
      <div style={{ marginBottom: '1.5rem' }}>
        <div className="section-title">📄 Étape 5 — Votre devis</div>
        <p style={{ color: 'var(--text-secondary)', fontSize: '0.875rem', margin: 0 }}>
          Votre devis a été généré. Téléchargez-le et conservez-le.
        </p>
      </div>

      {loading && (
        <div style={{ textAlign: 'center', padding: '3rem', color: 'var(--text-muted)' }}>
          <div style={{ fontSize: '2rem', marginBottom: '0.75rem' }}>📄</div>
          <div>Création du devis en cours…</div>
        </div>
      )}

      {error && (
        <div style={{ color: 'var(--accent-red)', marginBottom: '1rem' }}>⚠ {error}</div>
      )}

      {!loading && !error && sessionData.contratId && (
        <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '1.25rem', marginBottom: '1.5rem' }}>
          {/* Récapitulatif devis */}
          <div className="card">
            <h3 className="card-title">Récapitulatif du devis</h3>
            <div style={{ display: 'flex', flexDirection: 'column', gap: '0.6rem', fontSize: '0.875rem' }}>
              <Row label="Référence" value={sessionData.numeroContrat} mono />
              <Row label="Offre" value={offre?.nom} />
              <Row label="Compagnie" value={offre?.compagnie} />
              <Row label="Prime annuelle" value={`${offre?.prime_estimee} DT`} />
              <Row label="Franchise" value={`${offre?.franchise} DT`} />
              <Row label="Validité" value="30 jours" />
            </div>

            <div style={{ marginTop: '1.25rem', display: 'flex', gap: '0.75rem', flexWrap: 'wrap' }}>
              <button
                className="btn btn-primary"
                onClick={handleGenererPdf}
                disabled={genLoading}
              >
                {genLoading ? 'Génération...' : '⬇ Télécharger le devis PDF'}
              </button>
              {sessionData.devisUrl && (
                <a
                  href={sessionData.devisUrl}
                  target="_blank"
                  rel="noreferrer"
                  className="btn btn-ghost"
                >
                  Ré-ouvrir le PDF
                </a>
              )}
            </div>
          </div>

          {/* Véhicule */}
          <div className="card">
            <h3 className="card-title">Véhicule assuré</h3>
            <div style={{ display: 'flex', flexDirection: 'column', gap: '0.6rem', fontSize: '0.875rem' }}>
              {vehicule.immatriculation && <Row label="Immatriculation" value={vehicule.immatriculation} mono />}
              {vehicule.marque && <Row label="Marque / Modèle" value={`${vehicule.marque} ${vehicule.modele || ''}`} />}
              {vehicule.annee && <Row label="Année" value={vehicule.annee} />}
              {vehicule.puissance_fiscale && <Row label="Puissance" value={`${vehicule.puissance_fiscale} CV`} />}
              <Row label="Usage" value={vehicule.usage === 'commercial' ? 'Commercial' : 'Personnel'} />
            </div>
          </div>
        </div>
      )}

      {!loading && !error && sessionData.contratId && (
        <div style={{ display: 'flex', gap: '0.75rem', alignItems: 'center' }}>
          <button
            className="btn btn-primary"
            style={{ padding: '0.6rem 2rem' }}
            onClick={() => advanceStep(6)}
          >
            Procéder à la vérification d'identité →
          </button>
          <span style={{ fontSize: '0.8rem', color: 'var(--text-muted)' }}>
            Le devis reste valable 30 jours
          </span>
        </div>
      )}
    </div>
  )
}

function Row({ label, value, mono }) {
  return (
    <div style={{ display: 'flex', justifyContent: 'space-between', borderBottom: '1px solid var(--border-color)', paddingBottom: '0.4rem' }}>
      <span style={{ color: 'var(--text-muted)' }}>{label}</span>
      <strong style={{ fontFamily: mono ? 'monospace' : 'inherit' }}>{value || '—'}</strong>
    </div>
  )
}
