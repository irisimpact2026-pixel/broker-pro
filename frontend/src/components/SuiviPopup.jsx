import { useState, useEffect } from 'react'
import { contratsAPI, alertesAPI, documentsAPI } from '../api/index'

const STEPS = [
  { num: 1, label: 'Connexion',    icon: '🔑' },
  { num: 2, label: 'Véhicule',     icon: '🚗' },
  { num: 3, label: 'KYC',          icon: '🪪' },
  { num: 4, label: 'Tarification', icon: '💰' },
  { num: 5, label: 'Comparatif',   icon: '📊' },
  { num: 6, label: 'Devis',        icon: '📄' },
  { num: 7, label: 'Paiement',     icon: '💳' },
  { num: 8, label: 'Contrat',      icon: '✅' },
]

const STATUS_COLOR = {
  actif: 'var(--accent-green)',
  devis: '#3b82f6',
  en_attente_signature: 'var(--accent-orange)',
  resilie: 'var(--accent-red)',
  expire: 'var(--text-muted)',
}
const STATUS_LABEL = {
  actif: 'Actif',
  devis: 'Devis',
  en_attente_signature: 'En attente signature',
  resilie: 'Résilié',
  expire: 'Expiré',
}

function MiniStepper({ current }) {
  return (
    <div style={{ display: 'flex', alignItems: 'center', gap: 0, overflowX: 'auto', paddingBottom: '0.25rem' }}>
      {STEPS.map((step, idx) => {
        const done = step.num < current
        const active = step.num === current
        return (
          <div key={step.num} style={{ display: 'flex', alignItems: 'center', flexShrink: 0 }}>
            <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'center', gap: '0.25rem' }}>
              <div style={{
                width: '1.7rem', height: '1.7rem',
                borderRadius: '50%',
                display: 'flex', alignItems: 'center', justifyContent: 'center',
                fontSize: done ? '0.7rem' : '0.65rem',
                fontWeight: 700,
                background: done ? 'var(--accent-green)' : active ? 'var(--primary)' : 'var(--bg-card)',
                color: done || active ? '#fff' : 'var(--text-muted)',
                border: !done && !active ? '1.5px solid var(--border-color)' : 'none',
              }}>
                {done ? '✓' : step.icon}
              </div>
              <span style={{
                fontSize: '0.55rem',
                color: active ? 'var(--primary)' : done ? 'var(--accent-green)' : 'var(--text-muted)',
                fontWeight: active ? 700 : 400,
                whiteSpace: 'nowrap',
              }}>
                {step.label}
              </span>
            </div>
            {idx < STEPS.length - 1 && (
              <div style={{
                width: '1.5rem', height: '1.5px',
                background: done ? 'var(--accent-green)' : 'var(--border-color)',
                margin: '0 0.1rem',
                marginBottom: '1rem',
              }} />
            )}
          </div>
        )
      })}
    </div>
  )
}

export default function SuiviPopup({ onClose, user }) {
  const [contrats, setContrats] = useState([])
  const [alertes, setAlertes] = useState([])
  const [activeTab, setActiveTab] = useState('dossier')
  const [genLoading, setGenLoading] = useState(null)

  useEffect(() => {
    contratsAPI.list().then((r) => setContrats(r.data)).catch(() => {})
    alertesAPI.list().then((r) => setAlertes(r.data)).catch(() => {})
  }, [])

  const nonLues = alertes.filter((a) => !a.lue).length
  const currentStep = user?.workflow_step || 1

  const handleGenererDevis = async (id) => {
    setGenLoading(id)
    try {
      const { data } = await documentsAPI.genererDevis(id)
      window.open(data.devis_url, '_blank')
    } catch {
      alert('Erreur lors de la génération du devis.')
    } finally {
      setGenLoading(null)
    }
  }

  const marquerLue = async (id) => {
    await alertesAPI.marquerLue(id)
    setAlertes((prev) => prev.map((a) => a.id === id ? { ...a, lue: true } : a))
  }

  const tabs = [
    { id: 'dossier', label: 'Dossier' },
    { id: 'contrats', label: `Contrats (${contrats.length})` },
    { id: 'alertes', label: `Alertes${nonLues ? ` · ${nonLues}` : ''}` },
  ]

  return (
    <div
      onClick={(e) => e.target === e.currentTarget && onClose()}
      style={{
        position: 'fixed', inset: 0, zIndex: 1000,
        background: 'rgba(0,0,0,0.5)',
        display: 'flex', alignItems: 'flex-end', justifyContent: 'flex-end',
        padding: '1rem',
      }}
    >
      <div style={{
        background: 'var(--bg-secondary)',
        border: '1px solid var(--border-color)',
        borderRadius: '16px',
        width: '480px',
        maxHeight: '85vh',
        display: 'flex',
        flexDirection: 'column',
        boxShadow: 'var(--shadow-card-hover)',
        overflow: 'hidden',
      }}>
        {/* Header */}
        <div style={{
          padding: '1rem 1.25rem',
          borderBottom: '1px solid var(--border-color)',
          display: 'flex', justifyContent: 'space-between', alignItems: 'center',
          flexShrink: 0,
        }}>
          <div>
            <div style={{ fontWeight: 700, fontSize: '0.95rem' }}>📊 Mon dossier</div>
            <div style={{ fontSize: '0.72rem', color: 'var(--text-muted)', marginTop: '0.1rem' }}>
              {user?.prenom} {user?.nom} · Étape {currentStep}/8
            </div>
          </div>
          <button
            onClick={onClose}
            style={{ background: 'none', border: 'none', color: 'var(--text-muted)', cursor: 'pointer', fontSize: '1.1rem', padding: '0.25rem' }}
          >✕</button>
        </div>

        {/* Tabs */}
        <div style={{ display: 'flex', borderBottom: '1px solid var(--border-color)', flexShrink: 0 }}>
          {tabs.map((t) => (
            <button
              key={t.id}
              onClick={() => setActiveTab(t.id)}
              style={{
                flex: 1,
                padding: '0.65rem',
                background: 'none',
                border: 'none',
                borderBottom: activeTab === t.id ? '2px solid var(--primary)' : '2px solid transparent',
                color: activeTab === t.id ? 'var(--primary)' : 'var(--text-muted)',
                cursor: 'pointer',
                fontWeight: activeTab === t.id ? 600 : 400,
                fontSize: '0.78rem',
                transition: 'all 0.15s',
                position: 'relative',
              }}
            >
              {t.label}
              {t.id === 'alertes' && nonLues > 0 && (
                <span style={{
                  display: 'inline-block',
                  width: '6px', height: '6px',
                  borderRadius: '50%',
                  background: 'var(--accent-red)',
                  marginLeft: '4px',
                  verticalAlign: 'middle',
                }} />
              )}
            </button>
          ))}
        </div>

        {/* Contenu */}
        <div style={{ flex: 1, overflowY: 'auto', padding: '1.1rem' }}>

          {/* TAB: Dossier */}
          {activeTab === 'dossier' && (
            <div>
              {/* Progression */}
              <div style={{
                background: 'var(--bg-card)',
                borderRadius: '10px',
                padding: '1rem',
                marginBottom: '1rem',
                border: '1px solid var(--border-color)',
              }}>
                <div style={{ fontSize: '0.7rem', color: 'var(--text-muted)', marginBottom: '0.75rem', textTransform: 'uppercase', letterSpacing: '0.05em', fontWeight: 600 }}>
                  Progression de votre souscription
                </div>
                <MiniStepper current={currentStep} />
              </div>

              {/* Infos profil */}
              <div style={{ display: 'flex', flexDirection: 'column', gap: '0.5rem', marginBottom: '1rem' }}>
                <InfoRow icon="✉" label="Email" value={user?.email} />
                <InfoRow icon="🪪" label="Identité" value={
                  user?.kyc_status === 'verified' ? '✓ Vérifiée' :
                  user?.kyc_status === 'rejected' ? '✗ Rejetée' : '⏳ En attente'
                } valueColor={
                  user?.kyc_status === 'verified' ? 'var(--accent-green)' :
                  user?.kyc_status === 'rejected' ? 'var(--accent-red)' : 'var(--accent-orange)'
                } />
                {user?.cin_numero && <InfoRow icon="🔢" label="CIN" value={user.cin_numero} mono />}
                {user?.telephone && <InfoRow icon="📞" label="Téléphone" value={user.telephone} />}
              </div>

              {/* Contrats actifs résumé */}
              {contrats.filter((c) => c.statut === 'actif').length > 0 && (
                <div style={{ background: 'rgba(16,185,129,0.08)', border: '1px solid rgba(16,185,129,0.2)', borderRadius: '10px', padding: '0.9rem' }}>
                  <div style={{ fontSize: '0.7rem', color: 'var(--accent-green)', fontWeight: 700, marginBottom: '0.5rem', textTransform: 'uppercase', letterSpacing: '0.05em' }}>
                    ✓ Contrats actifs
                  </div>
                  {contrats.filter((c) => c.statut === 'actif').map((c) => (
                    <div key={c.id} style={{ fontSize: '0.82rem', color: 'var(--text-secondary)', display: 'flex', justifyContent: 'space-between' }}>
                      <span style={{ fontFamily: 'monospace', fontWeight: 600 }}>{c.numero_contrat}</span>
                      <span>{c.prime_annuelle} DT/an · expire {new Date(c.date_fin).toLocaleDateString('fr-FR')}</span>
                    </div>
                  ))}
                </div>
              )}
            </div>
          )}

          {/* TAB: Contrats */}
          {activeTab === 'contrats' && (
            <div style={{ display: 'flex', flexDirection: 'column', gap: '0.75rem' }}>
              {contrats.length === 0 ? (
                <div style={{ textAlign: 'center', padding: '2rem', color: 'var(--text-muted)' }}>
                  <div style={{ fontSize: '2rem', marginBottom: '0.5rem' }}>📋</div>
                  <div style={{ fontSize: '0.875rem' }}>Aucun contrat pour le moment.</div>
                  <div style={{ fontSize: '0.8rem', color: 'var(--text-muted)', marginTop: '0.5rem' }}>
                    Utilisez le chat pour souscrire une offre.
                  </div>
                </div>
              ) : contrats.map((c) => (
                <div key={c.id} style={{
                  background: 'var(--bg-card)',
                  borderRadius: '10px',
                  padding: '0.9rem',
                  border: `1px solid ${STATUS_COLOR[c.statut] || 'var(--border-color)'}40`,
                  borderLeft: `3px solid ${STATUS_COLOR[c.statut] || 'var(--border-color)'}`,
                }}>
                  <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', marginBottom: '0.5rem' }}>
                    <span style={{ fontFamily: 'monospace', fontWeight: 700, fontSize: '0.85rem' }}>{c.numero_contrat}</span>
                    <span style={{
                      fontSize: '0.65rem', fontWeight: 700,
                      color: STATUS_COLOR[c.statut] || 'var(--text-muted)',
                      background: `${STATUS_COLOR[c.statut] || 'var(--text-muted)'}18`,
                      padding: '2px 8px', borderRadius: '20px',
                    }}>
                      {STATUS_LABEL[c.statut] || c.statut}
                    </span>
                  </div>
                  <div style={{ fontSize: '0.78rem', color: 'var(--text-secondary)', display: 'flex', flexWrap: 'wrap', gap: '0.5rem 1rem' }}>
                    {c.type_assurance === 'voyage' ? (
                      <>
                        <span>✈️ Voyage</span>
                        <span>{c.prime_annuelle} DT / séjour</span>
                        {c.destination && <span>Destination : {c.destination}</span>}
                        <span>Retour {new Date(c.date_fin).toLocaleDateString('fr-FR')}</span>
                      </>
                    ) : (
                      <>
                        <span>🚗 {c.type_assurance}</span>
                        <span>{c.prime_annuelle} DT/an</span>
                        <span>Franchise {c.franchise} DT</span>
                        <span>Expire {new Date(c.date_fin).toLocaleDateString('fr-FR')}</span>
                      </>
                    )}
                  </div>
                  <div style={{ display: 'flex', gap: '0.5rem', marginTop: '0.75rem', flexWrap: 'wrap' }}>
                    <button
                      className="btn btn-ghost btn-sm"
                      style={{ fontSize: '0.72rem' }}
                      onClick={() => handleGenererDevis(c.id)}
                      disabled={genLoading === c.id}
                    >
                      {genLoading === c.id ? '...' : '📄 Devis PDF'}
                    </button>
                    {c.police_url && (
                      <a className="btn btn-ghost btn-sm" style={{ fontSize: '0.72rem' }} href={c.police_url} target="_blank" rel="noreferrer">
                        🛡 Police
                      </a>
                    )}
                    {!c.signe_client && c.statut !== 'resilie' && (
                      <span style={{ fontSize: '0.72rem', color: 'var(--accent-orange)', alignSelf: 'center' }}>
                        ✍ Signature client requise
                      </span>
                    )}
                  </div>
                </div>
              ))}
            </div>
          )}

          {/* TAB: Alertes */}
          {activeTab === 'alertes' && (
            <div style={{ display: 'flex', flexDirection: 'column', gap: '0.6rem' }}>
              {alertes.length === 0 ? (
                <div style={{ textAlign: 'center', padding: '2rem', color: 'var(--text-muted)' }}>
                  <div style={{ fontSize: '2rem', marginBottom: '0.5rem' }}>🔔</div>
                  <div style={{ fontSize: '0.875rem' }}>Aucune alerte.</div>
                </div>
              ) : alertes.map((a) => (
                <div key={a.id} style={{
                  background: 'var(--bg-card)',
                  borderRadius: '10px',
                  padding: '0.9rem',
                  border: '1px solid var(--border-color)',
                  opacity: a.lue ? 0.55 : 1,
                  borderLeft: a.lue ? '3px solid var(--border-color)' : '3px solid var(--primary)',
                }}>
                  <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', gap: '0.5rem' }}>
                    <div>
                      <div style={{ fontWeight: 600, fontSize: '0.82rem', marginBottom: '0.2rem' }}>{a.titre}</div>
                      <div style={{ color: 'var(--text-secondary)', fontSize: '0.78rem' }}>{a.message}</div>
                      <div style={{ color: 'var(--text-muted)', fontSize: '0.7rem', marginTop: '0.3rem' }}>
                        {new Date(a.created_at).toLocaleDateString('fr-FR')}
                      </div>
                    </div>
                    {!a.lue && (
                      <button
                        className="btn btn-ghost btn-sm"
                        style={{ fontSize: '0.7rem', flexShrink: 0 }}
                        onClick={() => marquerLue(a.id)}
                      >
                        Lu
                      </button>
                    )}
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
  )
}

function InfoRow({ icon, label, value, mono, valueColor }) {
  return (
    <div style={{
      display: 'flex', justifyContent: 'space-between', alignItems: 'center',
      padding: '0.45rem 0.75rem',
      background: 'var(--bg-card)',
      borderRadius: '8px',
      fontSize: '0.8rem',
    }}>
      <span style={{ color: 'var(--text-muted)' }}>{icon} {label}</span>
      <span style={{ fontWeight: 600, fontFamily: mono ? 'monospace' : 'inherit', color: valueColor || 'inherit' }}>
        {value || '—'}
      </span>
    </div>
  )
}
