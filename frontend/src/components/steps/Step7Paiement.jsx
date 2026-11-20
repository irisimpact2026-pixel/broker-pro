import { useState } from 'react'
import { contratsAPI } from '../../api/index'

const MODES = [
  { id: 'carte',    label: 'Carte bancaire',   icon: '💳', detail: 'Visa / Mastercard / CIB tunisien' },
  { id: 'virement', label: 'Virement bancaire', icon: '🏦', detail: 'RIB communiqué après confirmation' },
  { id: 'edinar',   label: 'e-Dinar Tunisie',  icon: '🇹🇳', detail: 'Paiement électronique BCT' },
]

export default function Step7Paiement({ sessionData, advanceStep }) {
  const [modePaiement, setModePaiement] = useState('carte')
  const [confirming, setConfirming] = useState(false)
  const [done, setDone] = useState(false)
  const [recuRef, setRecuRef] = useState('')
  const [error, setError] = useState('')

  const offre = sessionData.selectedOffre
  const contratId = sessionData.contratId

  const handleConfirmer = async () => {
    setConfirming(true)
    setError('')
    try {
      if (contratId) {
        // Signature client → contrat passe en attente de signature conseiller
        await contratsAPI.signerClient(contratId)
      }
      // Référence reçu simulée
      const ts = Date.now().toString(36).toUpperCase()
      setRecuRef(`RCU-${ts}`)
      setDone(true)
    } catch (e) {
      setError(e.response?.data?.detail || 'Erreur lors de la confirmation du paiement.')
    } finally {
      setConfirming(false)
    }
  }

  if (done) {
    return (
      <div>
        <div style={{ marginBottom: '1.5rem' }}>
          <div className="section-title">💳 Étape 7 — Paiement confirmé</div>
        </div>
        <div className="card" style={{ textAlign: 'center', padding: '3rem 2rem', border: '2px solid var(--accent-green)' }}>
          <div style={{ fontSize: '3rem', marginBottom: '1rem' }}>✅</div>
          <h2 style={{ color: 'var(--accent-green)', marginBottom: '0.5rem' }}>Paiement accepté</h2>
          <p style={{ color: 'var(--text-secondary)', marginBottom: '1.5rem' }}>
            Votre paiement a été enregistré avec succès par {MODES.find((m) => m.id === modePaiement)?.label}.
          </p>
          <div style={{
            background: 'var(--bg-secondary)',
            borderRadius: '8px',
            padding: '1rem 2rem',
            display: 'inline-block',
            marginBottom: '2rem',
          }}>
            <div style={{ fontSize: '0.7rem', color: 'var(--text-muted)', textTransform: 'uppercase', letterSpacing: '0.05em' }}>
              Référence reçu
            </div>
            <div style={{ fontSize: '1.4rem', fontWeight: 700, fontFamily: 'monospace' }}>{recuRef}</div>
          </div>
          <div style={{ fontSize: '0.8rem', color: 'var(--text-muted)', marginBottom: '2rem' }}>
            Archivage légal effectué (BCT/CGA) · Conservation 10 ans.
          </div>
          <button
            className="btn btn-primary"
            style={{ padding: '0.6rem 2.5rem' }}
            onClick={() => advanceStep(8)}
          >
            Accéder à mon contrat →
          </button>
        </div>
      </div>
    )
  }

  return (
    <div>
      <div style={{ marginBottom: '1.5rem' }}>
        <div className="section-title">💳 Étape 7 — Paiement</div>
        <p style={{ color: 'var(--text-secondary)', fontSize: '0.875rem', margin: 0 }}>
          Choisissez votre mode de paiement et confirmez votre souscription.
        </p>
      </div>

      {error && (
        <div style={{ color: 'var(--accent-red)', marginBottom: '1rem' }}>⚠ {error}</div>
      )}

      {/* Récap montant */}
      <div className="card" style={{ marginBottom: '1.25rem' }}>
        <h3 className="card-title">Montant à régler</h3>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
          <div>
            <div style={{ fontSize: '0.875rem', color: 'var(--text-secondary)' }}>
              {offre?.nom} — {offre?.compagnie}
            </div>
            <div style={{ fontSize: '0.8rem', color: 'var(--text-muted)' }}>
              Contrat {sessionData.numeroContrat}
            </div>
          </div>
          <div style={{ textAlign: 'right' }}>
            <div style={{ fontSize: '2rem', fontWeight: 800, color: 'var(--primary)' }}>
              {offre?.prime_estimee} DT
            </div>
            <div style={{ fontSize: '0.75rem', color: 'var(--text-muted)' }}>par an · TTC</div>
          </div>
        </div>
      </div>

      {/* Choix mode paiement */}
      <div className="card" style={{ marginBottom: '1.25rem' }}>
        <h3 className="card-title">Mode de paiement</h3>
        <div style={{ display: 'flex', flexDirection: 'column', gap: '0.75rem' }}>
          {MODES.map((m) => (
            <div
              key={m.id}
              onClick={() => setModePaiement(m.id)}
              style={{
                display: 'flex',
                alignItems: 'center',
                gap: '1rem',
                padding: '0.9rem 1rem',
                borderRadius: '8px',
                border: modePaiement === m.id
                  ? '2px solid var(--primary)'
                  : '2px solid var(--border-color)',
                cursor: 'pointer',
                background: modePaiement === m.id ? 'var(--bg-secondary)' : 'transparent',
                transition: 'all 0.15s',
              }}
            >
              <span style={{ fontSize: '1.5rem', flexShrink: 0 }}>{m.icon}</span>
              <div>
                <div style={{ fontWeight: 600, fontSize: '0.9rem' }}>{m.label}</div>
                <div style={{ fontSize: '0.75rem', color: 'var(--text-muted)' }}>{m.detail}</div>
              </div>
              {modePaiement === m.id && (
                <span style={{ marginLeft: 'auto', color: 'var(--primary)', fontWeight: 700 }}>✓</span>
              )}
            </div>
          ))}
        </div>
      </div>

      <div style={{
        fontSize: '0.75rem',
        color: 'var(--text-muted)',
        marginBottom: '1.25rem',
        lineHeight: 1.6,
        padding: '0.75rem',
        background: 'var(--bg-card)',
        borderRadius: '6px',
      }}>
        En confirmant, vous acceptez les conditions générales de souscription et autorisez le prélèvement
        de <strong>{offre?.prime_estimee} DT</strong> à titre de prime annuelle d'assurance automobile.
        Cette transaction sera archivée conformément aux exigences BCT/CGA (rétention 10 ans).
      </div>

      <button
        className="btn btn-primary"
        style={{ padding: '0.75rem 2.5rem', fontSize: '1rem' }}
        onClick={handleConfirmer}
        disabled={confirming}
      >
        {confirming ? 'Traitement en cours...' : '🔒 Confirmer et payer'}
      </button>
    </div>
  )
}
