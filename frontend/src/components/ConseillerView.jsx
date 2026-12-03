import { useState, useEffect, useCallback } from 'react'
import { usersAPI, contratsAPI, scoringAPI, piecesAPI } from '../api/index'
import { Badge, StatCard, EmptyState, LoadingCenter, Alert } from './UI'

const KYC_CONFIG = {
  pending:  { label: 'En attente',  color: '#f59e0b', next: ['verified', 'rejected'] },
  verified: { label: 'Vérifié',     color: '#10b981', next: ['rejected', 'pending']  },
  rejected: { label: 'Rejeté',      color: '#ef4444', next: ['verified', 'pending']  },
}

const KYC_ACTION_LABELS = {
  verified: { label: 'Valider KYC',  cls: 'btn-success' },
  rejected: { label: 'Rejeter KYC', cls: 'btn-danger'  },
  pending:  { label: 'Remettre en attente', cls: 'btn-ghost'  },
}

function LifecycleBadge({ step, kycStatus }) {
  const stages = [
    { max: 1, label: 'Nouveau', color: '#94a3b8' },
    { max: 2, label: 'KYC initié', color: '#f59e0b' },
    { max: 3, label: 'Identité vérifiée', color: '#3b82f6' },
    { max: 4, label: 'Documents fournis', color: '#3b82f6' },
    { max: 5, label: 'Devis créé', color: '#8b5cf6' },
    { max: 6, label: 'Paiement', color: '#f59e0b' },
    { max: 7, label: 'Signature', color: '#f59e0b' },
    { max: 8, label: 'Assuré', color: '#10b981' },
  ]
  const s = stages[Math.min((step || 1), 8) - 1]
  return (
    <span style={{ fontSize: '0.75rem', fontWeight: 600, color: s.color, whiteSpace: 'nowrap' }}>
      {s.label}
    </span>
  )
}

export default function ConseillerView({ tab }) {
  return (
    <div>
      {tab === 'dashboard' && <ConseillerDashboard />}
      {tab === 'clients' && <ConseillerClients />}
      {tab === 'contrats' && <ConseillerContrats />}
    </div>
  )
}

function ConseillerDashboard() {
  const [stats, setStats] = useState({ clients: 0, contrats: 0 })
  useEffect(() => {
    usersAPI.clients().then((r) => setStats((s) => ({ ...s, clients: r.data.total }))).catch(() => {})
    contratsAPI.list().then((r) => setStats((s) => ({ ...s, contrats: r.data.length }))).catch(() => {})
  }, [])

  return (
    <div>
      <div className="section-title">Tableau de bord Conseiller</div>
      <div className="stat-grid" style={{ marginBottom: '2rem' }}>
        <StatCard value={stats.clients} label="Clients" color="blue" />
        <StatCard value={stats.contrats} label="Contrats" color="green" />
      </div>
    </div>
  )
}

const OCR_LABELS = {
  cin: {
    title: 'Carte d\'Identité Nationale',
    fields: [
      { key: 'cin_numero',      label: 'Numéro CIN',         mono: true },
      { key: 'nom',             label: 'Nom (اللقب)' },
      { key: 'prenom',          label: 'Prénom (الاسم)' },
      { key: 'sexe',            label: 'Sexe' },
      { key: 'date_naissance',  label: 'Date de naissance' },
      { key: 'lieu_naissance',  label: 'Lieu de naissance' },
      { key: 'metier',          label: 'Métier (المهنة)' },
      { key: 'adresse',         label: 'Adresse',            wide: true },
      { key: 'date_delivrance', label: 'Date de délivrance' },
    ],
  },
  carte_grise: {
    title: 'Carte Grise',
    fields: [
      { key: 'immatriculation',       label: 'Immatriculation',         mono: true },
      { key: 'marque_vehicule',       label: 'Marque' },
      { key: 'modele_vehicule',       label: 'Modèle' },
      { key: 'annee_vehicule',        label: 'Année' },
      { key: 'carburant',             label: 'Carburant' },
      { key: 'puissance_fiscale',     label: 'Puissance fiscale (CV)' },
      { key: 'date_mise_circulation', label: '1ère mise en circulation' },
      { key: 'proprietaire',          label: 'Propriétaire' },
      { key: 'adresse_proprietaire',  label: 'Adresse propriétaire',    wide: true },
      { key: 'vin',                   label: 'N° châssis (VIN)',         mono: true },
    ],
  },
  permis: {
    title: 'Permis de conduire',
    fields: [
      { key: 'numero_permis',   label: 'N° Permis',          mono: true },
      { key: 'nom',             label: 'Nom' },
      { key: 'prenom',          label: 'Prénom' },
      { key: 'date_naissance',  label: 'Date de naissance' },
      { key: 'date_delivrance', label: 'Date de délivrance' },
      { key: 'date_expiration', label: "Date d'expiration" },
      { key: 'categories',      label: 'Catégories' },
      { key: 'lieu_delivrance', label: 'Lieu de délivrance' },
      { key: 'annees_permis',   label: 'Années de permis' },
    ],
  },
  vignette: {
    title: 'Vignette',
    fields: [
      { key: 'immatriculation', label: 'Immatriculation', mono: true },
      { key: 'annee_vehicule',  label: 'Année' },
    ],
  },
}

function DocViewerModal({ doc, onClose, onUpdated, clientId, clientKycStatus, onKycValidated }) {
  const isPdf = doc.mime_type === 'application/pdf' || doc.nom_fichier?.toLowerCase().endsWith('.pdf')
  const ocr = doc.ocr_extrait || {}
  const ocrConfig = OCR_LABELS[doc.type_document]
  const hasOcr = !!ocrConfig

  const [editMode, setEditMode] = useState(false)
  const [fields, setFields] = useState(() => {
    const init = {}
    ocrConfig?.fields.forEach(({ key }) => { init[key] = ocr[key] ?? '' })
    return init
  })
  const [saving, setSaving] = useState(false)
  const [saveError, setSaveError] = useState('')
  const [saved, setSaved] = useState(false)
  const [relancing, setRelancing] = useState(false)
  const [relanceError, setRelanceError] = useState('')
  const [currentOcr, setCurrentOcr] = useState(ocr)
  const [kycValidating, setKycValidating] = useState(false)
  const [kycValidated, setKycValidated] = useState(clientKycStatus === 'verified')
  const [kycError, setKycError] = useState('')

  const handleRelancerOcr = async () => {
    setRelancing(true)
    setRelanceError('')
    try {
      const { data } = await piecesAPI.relancerOcr(doc.id)
      const newOcr = data.ocr_extrait || {}
      setCurrentOcr(newOcr)
      setFields(() => {
        const r = {}
        ocrConfig?.fields.forEach(({ key }) => { r[key] = newOcr[key] ?? '' })
        return r
      })
      if (onUpdated) onUpdated({ ...doc, ocr_extrait: newOcr })
    } catch (e) {
      setRelanceError(e.response?.data?.detail || 'Erreur lors du relancement OCR')
    } finally {
      setRelancing(false)
    }
  }

  const handleValidateKyc = async () => {
    setKycValidating(true)
    setKycError('')
    try {
      await usersAPI.setKyc(clientId, 'verified')
      setKycValidated(true)
      if (onKycValidated) onKycValidated()
    } catch (e) {
      setKycError(e.response?.data?.detail || 'Erreur lors de la validation KYC')
    } finally {
      setKycValidating(false)
    }
  }

  const handleConfirm = async () => {
    setSaving(true)
    setSaveError('')
    try {
      await piecesAPI.updateOcr(doc.id, fields)
      setSaved(true)
      setEditMode(false)
      if (onUpdated) onUpdated({ ...doc, ocr_extrait: fields, valide: true })
    } catch (e) {
      setSaveError(e.response?.data?.detail || 'Erreur lors de la sauvegarde')
    } finally {
      setSaving(false)
    }
  }

  return (
    <div className="modal-overlay" onClick={(e) => e.target === e.currentTarget && onClose()}>
      <div style={{
        background: 'var(--bg-secondary)',
        border: '1px solid var(--border-color)',
        borderRadius: 'var(--radius)',
        width: '95vw',
        maxWidth: '1100px',
        maxHeight: '92vh',
        display: 'flex',
        flexDirection: 'column',
        overflow: 'hidden',
        boxShadow: 'var(--shadow-card-hover)',
      }}>

        {/* Header */}
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', padding: '1rem 1.25rem', borderBottom: '1px solid var(--border-color)', flexShrink: 0 }}>
          <div>
            <div style={{ fontWeight: 700, textTransform: 'capitalize', fontSize: '1rem', display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
              {ocrConfig?.title || doc.type_document.replace('_', ' ')}
              {doc.url_verso && <span style={{ fontSize: '0.7rem', background: 'var(--primary)', color: '#fff', borderRadius: '4px', padding: '2px 6px' }}>Recto / Verso</span>}
            </div>
            <div style={{ fontSize: '0.75rem', color: 'var(--text-muted)' }}>
              {doc.nom_fichier}{doc.url_verso ? ` · ${doc.url_verso.split('/').pop()}` : ''} {doc.taille_octets ? `· ${(doc.taille_octets / 1024).toFixed(0)} Ko` : ''}
            </div>
          </div>
          <div style={{ display: 'flex', gap: '0.5rem', alignItems: 'center' }}>
            <a href={doc.url} download={doc.nom_fichier} className="btn btn-primary btn-sm">⬇ Recto</a>
            {doc.url_verso && <a href={doc.url_verso} download className="btn btn-ghost btn-sm">⬇ Verso</a>}
            <button className="btn btn-ghost btn-sm" onClick={onClose}>✕</button>
          </div>
        </div>

        {/* Body — scrollable vertical */}
        <div style={{ flex: 1, overflowY: 'auto' }}>

          {/* ── Panneau OCR éditable ── */}
          {hasOcr && (
            <div style={{ padding: '1rem 1.25rem', borderBottom: '1px solid var(--border-color)', background: 'var(--bg-secondary)' }}>

              {/* Titre + boutons */}
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '1rem', flexWrap: 'wrap', gap: '0.5rem' }}>
                <div style={{ fontWeight: 700, color: 'var(--text-primary)', fontSize: '0.85rem' }}>
                  🔍 Données extraites (OCR)
                </div>
                <div style={{ display: 'flex', gap: '0.5rem', alignItems: 'center' }}>
                  <button
                    className="btn btn-ghost btn-sm"
                    onClick={handleRelancerOcr}
                    disabled={relancing}
                    title="Relancer l'analyse OCR sur ce document"
                  >
                    {relancing ? '⏳ Analyse…' : '🔄 Relancer l\'OCR'}
                  </button>
                  {!editMode && !saved && (
                    <button className="btn btn-ghost btn-sm" onClick={() => setEditMode(true)}>
                      ✏️ Modifier
                    </button>
                  )}
                </div>
              </div>

              {/* Erreur OCR */}
              {(currentOcr._ocr_error || relanceError) && (
                <div style={{
                  padding: '0.6rem 0.9rem',
                  background: 'rgba(239,68,68,0.1)',
                  border: '1px solid rgba(239,68,68,0.3)',
                  borderRadius: 'var(--radius-sm)',
                  fontSize: '0.78rem',
                  color: '#f87171',
                  marginBottom: '0.75rem',
                  fontFamily: 'monospace',
                }}>
                  ⚠ {relanceError || currentOcr._ocr_error}
                </div>
              )}

              {/* Champs */}
              <div style={{ display: 'flex', flexWrap: 'wrap', gap: '1rem' }}>
                {ocrConfig.fields.map(({ key, label, mono, wide }) => (
                  <div key={key} style={{ minWidth: wide ? '100%' : '180px', flex: wide ? '1 1 100%' : '1 1 180px' }}>
                    <div style={{ fontSize: '0.7rem', color: 'var(--text-muted)', fontWeight: 600, textTransform: 'uppercase', letterSpacing: '0.5px', marginBottom: '0.3rem' }}>
                      {label}
                    </div>
                    {editMode ? (
                      <input
                        className="form-input"
                        value={fields[key] ?? ''}
                        onChange={(e) => setFields(f => ({ ...f, [key]: e.target.value }))}
                        placeholder={`Saisir ${label.toLowerCase()}`}
                        style={{ fontSize: '0.9rem', fontFamily: mono ? 'monospace' : 'inherit' }}
                      />
                    ) : (
                      <div style={{
                        padding: '0.45rem 0.8rem',
                        background: fields[key] ? 'var(--bg-card)' : 'transparent',
                        border: '1px solid var(--border-color)',
                        borderRadius: 'var(--radius-sm)',
                        fontSize: '0.9rem',
                        fontWeight: fields[key] ? 600 : 400,
                        color: fields[key] ? 'var(--text-primary)' : 'var(--text-muted)',
                        letterSpacing: mono ? '2px' : 'normal',
                        fontStyle: fields[key] ? 'normal' : 'italic',
                      }}>
                        {fields[key] !== undefined && fields[key] !== null && fields[key] !== '' ? String(fields[key]) : '—'}
                      </div>
                    )}
                  </div>
                ))}
              </div>

              {/* Boutons confirmer / annuler */}
              {editMode && (
                <div style={{ display: 'flex', gap: '0.75rem', marginTop: '1.25rem', alignItems: 'center' }}>
                  <button className="btn btn-primary" onClick={handleConfirm} disabled={saving}>
                    {saving ? '…' : '✓ Confirmer les informations'}
                  </button>
                  <button className="btn btn-ghost" onClick={() => { setEditMode(false); setFields(() => { const r = {}; ocrConfig.fields.forEach(({ key }) => { r[key] = currentOcr[key] ?? '' }); return r }) }}>
                    Annuler
                  </button>
                  {saveError && <span style={{ color: 'var(--error)', fontSize: '0.8rem' }}>{saveError}</span>}
                </div>
              )}

              {/* Statut */}
              <div style={{ marginTop: '1rem', padding: '0.6rem 0.9rem', background: (saved || doc.valide) ? 'rgba(16,185,129,0.1)' : 'rgba(245,158,11,0.1)', borderRadius: 'var(--radius-sm)', border: `1px solid ${(saved || doc.valide) ? 'rgba(16,185,129,0.3)' : 'rgba(245,158,11,0.3)'}`, fontSize: '0.8rem', fontWeight: 600, color: (saved || doc.valide) ? '#34d399' : '#fbbf24' }}>
                {saved ? '✅ Informations confirmées et document validé' : doc.valide ? '✅ Document validé' : '⏳ En attente de validation'}
              </div>

              {/* Bouton validation KYC — CIN uniquement, après confirmation OCR */}
              {doc.type_document === 'cin' && clientId && (saved || doc.valide) && (
                <div style={{ marginTop: '0.75rem' }}>
                  {kycValidated ? (
                    <div style={{ padding: '0.6rem 0.9rem', background: 'rgba(16,185,129,0.12)', border: '1px solid rgba(16,185,129,0.35)', borderRadius: 'var(--radius-sm)', fontSize: '0.82rem', fontWeight: 700, color: '#34d399' }}>
                      🔒 KYC validé avec succès
                    </div>
                  ) : (
                    <div style={{ display: 'flex', gap: '0.5rem', alignItems: 'center' }}>
                      <button
                        className="btn btn-success"
                        onClick={handleValidateKyc}
                        disabled={kycValidating}
                      >
                        {kycValidating ? '⏳ Validation…' : '🔒 Valider le KYC du client'}
                      </button>
                      {kycError && <span style={{ color: 'var(--error)', fontSize: '0.8rem' }}>{kycError}</span>}
                    </div>
                  )}
                </div>
              )}

              {/* Texte brut OCR */}
              {currentOcr._raw_text && (
                <details style={{ marginTop: '0.75rem' }}>
                  <summary style={{ cursor: 'pointer', fontSize: '0.8rem', color: 'var(--text-muted)', userSelect: 'none' }}>Texte brut OCR (fallback)</summary>
                  <pre style={{ marginTop: '0.5rem', fontSize: '0.7rem', color: 'var(--text-muted)', whiteSpace: 'pre-wrap', wordBreak: 'break-all', background: 'var(--bg-card)', padding: '0.75rem', borderRadius: 'var(--radius-sm)', maxHeight: '120px', overflowY: 'auto' }}>
                    {currentOcr._raw_text}
                  </pre>
                </details>
              )}
            </div>
          )}

          {/* ── Section RECTO ── */}
          <div>
            <div style={{ padding: '0.6rem 1.25rem', background: 'var(--bg-card)', borderBottom: '1px solid var(--border-color)', fontSize: '0.75rem', fontWeight: 700, letterSpacing: '0.08em', color: 'var(--text-muted)' }}>
              {doc.url_verso ? 'RECTO' : 'DOCUMENT'}
            </div>
            <div style={{ background: '#111', display: 'flex', alignItems: 'center', justifyContent: 'center', padding: '1rem', minHeight: '300px' }}>
              {isPdf ? (
                <object data={doc.url} type="application/pdf" style={{ width: '100%', height: '70vh' }}>
                  <div style={{ color: '#fff', textAlign: 'center', padding: '3rem' }}>
                    <div style={{ fontSize: '3rem', marginBottom: '1rem' }}>📄</div>
                    <p style={{ marginBottom: '1rem' }}>PDF non affichable dans le navigateur.</p>
                    <a href={doc.url} download={doc.nom_fichier} className="btn btn-primary">⬇ Télécharger</a>
                  </div>
                </object>
              ) : (
                <img src={doc.url} alt="Recto" style={{ maxWidth: '100%', maxHeight: '70vh', objectFit: 'contain', borderRadius: '6px' }} />
              )}
            </div>
          </div>

          {/* ── Section VERSO ── */}
          {doc.url_verso && (
            <div style={{ borderTop: '2px solid var(--border-color)' }}>
              <div style={{ padding: '0.6rem 1.25rem', background: 'var(--bg-card)', borderBottom: '1px solid var(--border-color)', fontSize: '0.75rem', fontWeight: 700, letterSpacing: '0.08em', color: 'var(--text-muted)' }}>
                VERSO
              </div>
              <div style={{ background: '#111', display: 'flex', alignItems: 'center', justifyContent: 'center', padding: '1rem', minHeight: '300px' }}>
                <img src={doc.url_verso} alt="Verso" style={{ maxWidth: '100%', maxHeight: '70vh', objectFit: 'contain', borderRadius: '6px' }} />
              </div>
            </div>
          )}

        </div>
      </div>
    </div>
  )
}

const RISK_CONFIG = {
  standard: { label: 'Risque standard',  color: '#10b981', bg: 'rgba(16,185,129,0.1)',  border: 'rgba(16,185,129,0.3)'  },
  moyen:    { label: 'Risque moyen',     color: '#f59e0b', bg: 'rgba(245,158,11,0.1)', border: 'rgba(245,158,11,0.3)'  },
  élevé:    { label: 'Risque élevé',     color: '#ef4444', bg: 'rgba(239,68,68,0.1)',  border: 'rgba(239,68,68,0.3)'   },
}

const CIN_FIELDS = [
  { key: 'cin_numero',      label: 'N° CIN',            mono: true },
  { key: 'nom',             label: 'Nom' },
  { key: 'prenom',          label: 'Prénom' },
  { key: 'sexe',            label: 'Sexe' },
  { key: 'date_naissance',  label: 'Date de naissance' },
  { key: 'lieu_naissance',  label: 'Lieu de naissance' },
  { key: 'adresse',         label: 'Adresse' },
  { key: 'date_delivrance', label: 'Date de délivrance' },
]

function FicheKYCPanel({ client, data, onDecision, onClose }) {
  const [note, setNote] = useState('')
  const [deciding, setDeciding] = useState(false)

  const { score, cinDoc, loading } = data
  const ocr = cinDoc?.ocr_extrait || {}
  const risk = RISK_CONFIG[score?.classe_risque] || RISK_CONFIG.standard
  const kycAlreadyVerified = client.kyc_status === 'verified'

  const decide = async (decision) => {
    setDeciding(true)
    await onDecision(decision)
    setDeciding(false)
  }

  return (
    <div className="card" style={{ marginTop: '1.5rem', border: '1px solid var(--border-color)' }}>
      {/* En-tête */}
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '1.5rem' }}>
        <div>
          <h3 className="card-title" style={{ margin: 0 }}>
            🪪 Fiche KYC — {client.prenom} {client.nom}
          </h3>
          <div style={{ fontSize: '0.75rem', color: 'var(--text-muted)', marginTop: '0.25rem' }}>{client.email}</div>
        </div>
        <button className="btn btn-ghost btn-sm" onClick={onClose}>✕</button>
      </div>

      {loading ? (
        <LoadingCenter />
      ) : (
        <div style={{ display: 'flex', flexDirection: 'column', gap: '1.5rem' }}>

          {/* ── Section identité ── */}
          <div>
            <div style={{ fontWeight: 700, fontSize: '0.8rem', textTransform: 'uppercase', letterSpacing: '0.06em', color: 'var(--text-muted)', marginBottom: '0.75rem' }}>
              Identité — CIN
            </div>
            {!cinDoc ? (
              <div style={{ color: 'var(--text-muted)', fontSize: '0.875rem', fontStyle: 'italic' }}>
                Aucune CIN uploadée par le client.
              </div>
            ) : (
              <div style={{ display: 'flex', flexWrap: 'wrap', gap: '0.75rem' }}>
                {CIN_FIELDS.map(({ key, label, mono }) => {
                  const val = ocr[key]
                  if (!val) return null
                  return (
                    <div key={key} style={{ minWidth: '160px', flex: '1 1 160px' }}>
                      <div style={{ fontSize: '0.68rem', color: 'var(--text-muted)', fontWeight: 600, textTransform: 'uppercase', letterSpacing: '0.5px', marginBottom: '0.2rem' }}>
                        {label}
                      </div>
                      <div style={{ fontSize: '0.9rem', fontWeight: 600, fontFamily: mono ? 'monospace' : 'inherit', letterSpacing: mono ? '1.5px' : 'normal' }}>
                        {String(val)}
                      </div>
                    </div>
                  )
                })}
                {cinDoc.url && (
                  <div style={{ flex: '0 0 auto', alignSelf: 'flex-start' }}>
                    <a href={cinDoc.url} target="_blank" rel="noreferrer" className="btn btn-ghost btn-sm">
                      👁 Voir CIN
                    </a>
                  </div>
                )}
              </div>
            )}
          </div>

          {/* ── Score de risque ── */}
          {score && (
            <div>
              <div style={{ fontWeight: 700, fontSize: '0.8rem', textTransform: 'uppercase', letterSpacing: '0.06em', color: 'var(--text-muted)', marginBottom: '0.75rem' }}>
                Score de risque assurance
              </div>
              <div style={{ display: 'flex', gap: '1rem', flexWrap: 'wrap', marginBottom: '1rem' }}>
                {/* Badge risque */}
                <div style={{ padding: '0.75rem 1.25rem', background: risk.bg, border: `1px solid ${risk.border}`, borderRadius: 'var(--radius)', textAlign: 'center', minWidth: '140px' }}>
                  <div style={{ fontSize: '1.5rem', fontWeight: 800, color: risk.color }}>
                    {score.prime_recommandee_dt} DT
                  </div>
                  <div style={{ fontSize: '0.72rem', color: risk.color, fontWeight: 700, marginTop: '0.25rem' }}>
                    Prime recommandée
                  </div>
                </div>
                <div style={{ padding: '0.75rem 1.25rem', background: risk.bg, border: `1px solid ${risk.border}`, borderRadius: 'var(--radius)', textAlign: 'center', minWidth: '140px' }}>
                  <div style={{ fontSize: '1.1rem', fontWeight: 800, color: risk.color, textTransform: 'capitalize' }}>
                    {risk.label}
                  </div>
                  <div style={{ fontSize: '0.72rem', color: 'var(--text-muted)', marginTop: '0.25rem' }}>
                    Niveau de risque
                  </div>
                </div>
              </div>
              {score.facteurs?.length > 0 && (
                <div style={{ background: 'var(--bg-card)', borderRadius: 'var(--radius-sm)', padding: '0.75rem 1rem' }}>
                  <div style={{ fontSize: '0.75rem', fontWeight: 700, color: 'var(--text-muted)', marginBottom: '0.5rem' }}>FACTEURS DE RISQUE</div>
                  <ul style={{ margin: 0, paddingLeft: '1.25rem', color: 'var(--text-secondary)', fontSize: '0.85rem' }}>
                    {score.facteurs.map((f, i) => <li key={i}>{f}</li>)}
                  </ul>
                </div>
              )}
              {score.facteurs?.length === 0 && (
                <div style={{ fontSize: '0.85rem', color: '#10b981' }}>✓ Aucun facteur de risque aggravant détecté</div>
              )}
            </div>
          )}

          {/* ── Décision ── */}
          <div style={{ borderTop: '1px solid var(--border-color)', paddingTop: '1.25rem' }}>
            <div style={{ fontWeight: 700, fontSize: '0.8rem', textTransform: 'uppercase', letterSpacing: '0.06em', color: 'var(--text-muted)', marginBottom: '0.75rem' }}>
              Décision KYC
            </div>
            {kycAlreadyVerified ? (
              <div style={{ padding: '0.75rem 1rem', background: 'rgba(16,185,129,0.1)', border: '1px solid rgba(16,185,129,0.3)', borderRadius: 'var(--radius-sm)', color: '#34d399', fontWeight: 700, fontSize: '0.875rem' }}>
                ✅ KYC déjà validé pour ce client
              </div>
            ) : (
              <div style={{ display: 'flex', flexDirection: 'column', gap: '0.75rem' }}>
                <textarea
                  className="form-input"
                  rows={2}
                  placeholder="Note optionnelle (motif de refus, observations…)"
                  value={note}
                  onChange={(e) => setNote(e.target.value)}
                  style={{ resize: 'vertical', fontSize: '0.875rem' }}
                />
                <div style={{ display: 'flex', gap: '0.75rem' }}>
                  <button
                    className="btn btn-success"
                    onClick={() => decide('verified')}
                    disabled={deciding}
                    style={{ flex: 1 }}
                  >
                    {deciding ? '⏳…' : '✅ Valider le KYC'}
                  </button>
                  <button
                    className="btn btn-danger"
                    onClick={() => decide('rejected')}
                    disabled={deciding}
                    style={{ flex: 1 }}
                  >
                    {deciding ? '⏳…' : '❌ Rejeter le KYC'}
                  </button>
                </div>
              </div>
            )}
          </div>

        </div>
      )}
    </div>
  )
}

function ConseillerClients() {
  const [clients, setClients] = useState([])
  const [loading, setLoading] = useState(true)
  const [selectedClient, setSelectedClient] = useState(null)
  const [score, setScore] = useState(null)
  const [documents, setDocuments] = useState([])
  const [docsLoading, setDocsLoading] = useState(false)
  const [activePanel, setActivePanel] = useState(null) // 'score' | 'docs' | 'kyc'
  const [docPreview, setDocPreview] = useState(null)
  const [kycBusy, setKycBusy] = useState({}) // { clientId: true }
  const [kycMessage, setKycMessage] = useState('')
  const [ficheKycData, setFicheKycData] = useState({ score: null, cinDoc: null, loading: false })

  const reloadClients = () =>
    usersAPI.clients().then((r) => setClients(r.data.items)).catch(() => {})

  useEffect(() => {
    usersAPI.clients().then((r) => setClients(r.data.items)).finally(() => setLoading(false))
  }, [])

  const handleKycDecision = async (client, decision) => {
    setKycBusy((b) => ({ ...b, [client.id]: true }))
    setKycMessage('')
    try {
      await usersAPI.setKyc(client.id, decision)
      const label = KYC_CONFIG[decision]?.label ?? decision
      setKycMessage(`KYC de ${client.prenom} ${client.nom} → ${label}`)
      await reloadClients()
      // Si le panel de ce client est ouvert, mettre à jour selectedClient
      if (selectedClient?.id === client.id) {
        setSelectedClient((prev) => ({ ...prev, kyc_status: decision }))
      }
    } catch (e) {
      setKycMessage(e.response?.data?.detail || 'Erreur lors de la décision KYC')
    } finally {
      setKycBusy((b) => ({ ...b, [client.id]: false }))
    }
  }

  const viewScore = async (client) => {
    setSelectedClient(client)
    setActivePanel('score')
    setScore(null)
    const { data } = await scoringAPI.get(client.id)
    setScore(data)
  }

  const viewKyc = async (client) => {
    setSelectedClient(client)
    setActivePanel('kyc')
    setFicheKycData({ score: null, cinDoc: null, loading: true })
    try {
      const [scoreRes, piecesRes] = await Promise.all([
        scoringAPI.get(client.id),
        piecesAPI.listByClient(client.id),
      ])
      const cinDoc = piecesRes.data.find(p => p.type_document === 'cin') || null
      setFicheKycData({ score: scoreRes.data, cinDoc, loading: false })
    } catch {
      setFicheKycData({ score: null, cinDoc: null, loading: false })
    }
  }

  const viewDocs = async (client) => {
    setSelectedClient(client)
    setActivePanel('docs')
    setDocuments([])
    setDocsLoading(true)
    try {
      const { data } = await piecesAPI.listByClient(client.id)
      setDocuments(data)
    } finally {
      setDocsLoading(false)
    }
  }

  if (loading) return <LoadingCenter />

  return (
    <div>
      <div className="section-title">👥 Mes clients</div>
      {kycMessage && (
        <Alert type={kycMessage.includes('Erreur') ? 'error' : 'success'} style={{ marginBottom: '1rem' }}>
          {kycMessage}
        </Alert>
      )}
      <div className="card">
        <div className="table-wrapper">
          <table>
            <thead>
              <tr>
                <th>Nom</th><th>Email</th><th>KYC</th><th>Décision KYC</th><th>Étape</th><th>Dossier</th>
              </tr>
            </thead>
            <tbody>
              {clients.map((c) => {
                const kycCfg = KYC_CONFIG[c.kyc_status] ?? KYC_CONFIG.pending
                const busy = !!kycBusy[c.id]
                return (
                  <tr key={c.id} style={{ background: selectedClient?.id === c.id ? 'var(--bg-card-hover)' : '' }}>
                    <td><strong>{c.prenom} {c.nom}</strong></td>
                    <td style={{ fontSize: '0.8rem', color: 'var(--text-muted)' }}>{c.email}</td>
                    <td>
                      <span style={{ fontWeight: 700, fontSize: '0.8rem', color: kycCfg.color }}>
                        ● {kycCfg.label}
                      </span>
                    </td>
                    <td>
                      <div style={{ display: 'flex', gap: '0.3rem', flexWrap: 'wrap' }}>
                        {kycCfg.next.map((decision) => (
                          <button
                            key={decision}
                            className={`btn ${KYC_ACTION_LABELS[decision].cls} btn-sm`}
                            disabled={busy}
                            onClick={() => handleKycDecision(c, decision)}
                            style={{ fontSize: '0.72rem' }}
                          >
                            {busy ? '…' : KYC_ACTION_LABELS[decision].label}
                          </button>
                        ))}
                      </div>
                    </td>
                    <td><LifecycleBadge step={c.workflow_step} kycStatus={c.kyc_status} /></td>
                    <td style={{ display: 'flex', gap: '0.4rem' }}>
                      <button className="btn btn-primary btn-sm" onClick={() => viewKyc(c)} title="Fiche KYC complète">
                        🪪 Fiche KYC
                      </button>
                      <button className="btn btn-ghost btn-sm" onClick={() => viewDocs(c)} title="Voir les documents">
                        📁 Docs
                      </button>
                      <button className="btn btn-ghost btn-sm" onClick={() => viewScore(c)} title="Score de risque">
                        📊 Score
                      </button>
                    </td>
                  </tr>
                )
              })}
            </tbody>
          </table>
        </div>
      </div>

      {/* Panel documents du client */}
      {activePanel === 'docs' && selectedClient && (
        <div className="card" style={{ marginTop: '1.5rem' }}>
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '1rem' }}>
            <h3 className="card-title" style={{ margin: 0 }}>
              📁 Documents — {selectedClient.prenom} {selectedClient.nom}
            </h3>
            <button className="btn btn-ghost btn-sm" onClick={() => setActivePanel(null)}>✕</button>
          </div>
          {docsLoading ? (
            <LoadingCenter />
          ) : documents.length === 0 ? (
            <EmptyState icon="📂" message="Aucun document uploadé par ce client." />
          ) : (
            <div style={{ display: 'flex', flexDirection: 'column', gap: '0.5rem' }}>
              {documents.map((doc) => (
                <div key={doc.id} style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', padding: '0.75rem', background: 'var(--bg-card)', borderRadius: '8px', gap: '1rem' }}>
                  <div style={{ flex: 1 }}>
                    <div style={{ display: 'flex', alignItems: 'center', gap: '0.4rem', fontWeight: 600, fontSize: '0.875rem', textTransform: 'capitalize' }}>
                      {doc.type_document.replace('_', ' ')}
                      {doc.url_verso && <span style={{ fontSize: '0.65rem', background: 'var(--primary)', color: '#fff', borderRadius: '4px', padding: '1px 5px', fontWeight: 600 }}>R/V</span>}
                    </div>
                    <div style={{ fontSize: '0.75rem', color: 'var(--text-muted)' }}>
                      {doc.nom_fichier}{doc.url_verso ? ` · ${doc.url_verso.split('/').pop()}` : ''} · {(doc.taille_octets / 1024).toFixed(0)} Ko · {new Date(doc.created_at).toLocaleDateString('fr-FR')}
                    </div>
                  </div>
                  <div style={{ display: 'flex', gap: '0.4rem', alignItems: 'center' }}>
                    <Badge status={doc.valide ? 'actif' : 'pending'} />
                    <button className="btn btn-ghost btn-sm" title="Afficher" onClick={() => setDocPreview(doc)}>👁</button>
                    <a href={doc.url} download={doc.nom_fichier} className="btn btn-ghost btn-sm" title="Télécharger recto">⬇</a>
                    {doc.url_verso && <a href={doc.url_verso} download className="btn btn-ghost btn-sm" title="Télécharger verso">⬇V</a>}
                    <button
                      className="btn btn-success btn-sm"
                      title="Valider le document"
                      onClick={async () => {
                        await piecesAPI.valider(doc.id)
                        const { data } = await piecesAPI.listByClient(selectedClient.id)
                        setDocuments(data)
                      }}
                      disabled={doc.valide}
                    >✓ Valider</button>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      )}

      {/* Panel score risque */}
      {activePanel === 'score' && score && (
        <div className="card" style={{ marginTop: '1.5rem' }}>
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '1rem' }}>
            <h3 className="card-title" style={{ margin: 0 }}>📊 Score risque — {score.client_nom}</h3>
            <button className="btn btn-ghost btn-sm" onClick={() => setActivePanel(null)}>✕</button>
          </div>
          <div className="stat-grid">
            <StatCard value={`${score.prime_recommandee_dt} DT`} label="Prime recommandée" color="blue" />
            <StatCard value={score.classe_risque} label="Classe de risque" color="orange" />
            <StatCard value={score.nb_contrats_actifs ?? 0} label="Contrats actifs" color="green" />
          </div>
          <div style={{ marginTop: '1rem' }}>
            <strong>Facteurs :</strong>
            <ul style={{ marginTop: '0.5rem', paddingLeft: '1.5rem', color: 'var(--text-secondary)' }}>
              {score.facteurs?.map((f, i) => <li key={i}>{f}</li>)}
            </ul>
          </div>
        </div>
      )}

      {/* Panel Fiche KYC */}
      {activePanel === 'kyc' && selectedClient && (
        <FicheKYCPanel
          client={selectedClient}
          data={ficheKycData}
          onDecision={async (decision) => {
            await handleKycDecision(selectedClient, decision)
            setSelectedClient(prev => prev ? { ...prev, kyc_status: decision } : prev)
            setActivePanel(null)
          }}
          onClose={() => setActivePanel(null)}
        />
      )}

      {docPreview && (
        <DocViewerModal
          doc={docPreview}
          onClose={() => setDocPreview(null)}
          onUpdated={(updatedDoc) => {
            setDocuments(prev => prev.map(d => d.id === updatedDoc.id ? { ...d, ...updatedDoc } : d))
            setDocPreview(prev => ({ ...prev, ...updatedDoc }))
          }}
          clientId={selectedClient?.id}
          clientKycStatus={selectedClient?.kyc_status}
          onKycValidated={async () => {
            await reloadClients()
            setSelectedClient(prev => prev ? { ...prev, kyc_status: 'verified' } : prev)
          }}
        />
      )}
    </div>
  )
}

function ConseillerContrats() {
  const [contrats, setContrats] = useState([])
  const [loading, setLoading] = useState(true)
  const [message, setMessage] = useState('')

  useEffect(() => {
    contratsAPI.list().then((r) => setContrats(r.data)).finally(() => setLoading(false))
  }, [])

  const signer = async (id) => {
    try {
      await contratsAPI.signerConseiller(id)
      const r = await contratsAPI.list()
      setContrats(r.data)
      setMessage('Contrat signé — police générée automatiquement.')
    } catch (e) {
      setMessage(e.response?.data?.detail || 'Erreur')
    }
  }

  if (loading) return <LoadingCenter />

  return (
    <div>
      <div className="section-title">📋 Contrats à gérer</div>
      {message && <Alert type="success" style={{ marginBottom: '1rem' }}>{message}</Alert>}
      <div className="card">
        <div className="table-wrapper">
          <table>
            <thead>
              <tr><th>Numéro</th><th>Client ID</th><th>Type</th><th>Statut</th><th>Prime (DT)</th><th>Signature</th></tr>
            </thead>
            <tbody>
              {contrats.map((c) => (
                <tr key={c.id}>
                  <td><strong>{c.numero_contrat}</strong></td>
                  <td style={{ fontSize: '0.75rem', color: 'var(--text-muted)' }}>{c.client_id.slice(-8)}</td>
                  <td>{c.type_assurance}</td>
                  <td><Badge status={c.statut} /></td>
                  <td>{c.prime_annuelle}</td>
                  <td>
                    <div style={{ display: 'flex', gap: '4px', alignItems: 'center' }}>
                      <span style={{ fontSize: '0.75rem' }}>C:{c.signe_client ? '✅' : '⏳'} | M:{c.signe_conseiller ? '✅' : '⏳'}</span>
                      {c.signe_client && !c.signe_conseiller && (
                        <button className="btn btn-success btn-sm" onClick={() => signer(c.id)}>Signer</button>
                      )}
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  )
}
