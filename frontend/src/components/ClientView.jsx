import { useState, useEffect } from 'react'
import { contratsAPI, sinistresAPI, alertesAPI, documentsAPI, piecesAPI } from '../api/index'
import { useAuth } from '../contexts/AuthContext'
import { Badge, WorkflowSteps, StatCard, EmptyState, LoadingCenter, Alert } from './UI'
import KYCUpload from './KYCUpload'

export default function ClientView({ tab }) {
  const { user, refreshUser } = useAuth()

  return (
    <div>
      {tab === 'dashboard' && <ClientDashboard user={user} refreshUser={refreshUser} />}
      {tab === 'contrats' && <ClientContrats />}
      {tab === 'sinistres' && <ClientSinistres />}
      {tab === 'documents' && <ClientDocuments user={user} refreshUser={refreshUser} />}
      {tab === 'alertes' && <ClientAlertes />}
    </div>
  )
}

function ClientDashboard({ user, refreshUser }) {
  const [contrats, setContrats] = useState([])
  const [sinistres, setSinistres] = useState([])
  const [alertCount, setAlertCount] = useState(0)

  useEffect(() => {
    contratsAPI.list().then((r) => setContrats(r.data)).catch(() => {})
    sinistresAPI.list().then((r) => setSinistres(r.data)).catch(() => {})
    alertesAPI.countNonLues().then((r) => setAlertCount(r.data.count)).catch(() => {})
  }, [])

  const actifs = contrats.filter((c) => c.statut === 'actif')

  return (
    <div>
      <div className="section-title">Bonjour, {user?.prenom} 👋</div>
      <WorkflowSteps current={user?.workflow_step || 1} />

      {user?.kyc_status !== 'verified' && (
        <Alert type="info" style={{ marginBottom: '1.5rem' }}>
          ⚠ Votre identité n'est pas encore vérifiée. Rendez-vous dans <strong>Documents</strong> pour compléter votre KYC.
        </Alert>
      )}

      <div className="stat-grid" style={{ marginBottom: '2rem' }}>
        <StatCard value={actifs.length} label="Contrats actifs" color="blue" />
        <StatCard value={sinistres.filter((s) => s.statut !== 'clos').length} label="Sinistres en cours" color="orange" />
        <StatCard value={alertCount} label="Alertes non lues" color="red" />
        <StatCard value={user?.workflow_step || 1} label="Étape workflow" color="green" />
      </div>

      <div className="card-grid">
        {actifs.slice(0, 3).map((c) => (
          <div key={c.id} className="card">
            <div className="card-title">{c.numero_contrat}</div>
            <div style={{ display: 'flex', gap: '0.5rem', flexWrap: 'wrap', marginBottom: '0.5rem' }}>
              <Badge status={c.statut} />
              <span className="badge badge-grey">{c.type_assurance}</span>
            </div>
            <div style={{ color: 'var(--text-secondary)', fontSize: '0.875rem' }}>
              Prime : <strong>{c.prime_annuelle} DT</strong> / an
            </div>
            <div style={{ color: 'var(--text-muted)', fontSize: '0.8rem', marginTop: '0.25rem' }}>
              Expire le {new Date(c.date_fin).toLocaleDateString('fr-FR')}
            </div>
          </div>
        ))}
      </div>
    </div>
  )
}

function ClientContrats() {
  const [contrats, setContrats] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')

  useEffect(() => {
    contratsAPI.list().then((r) => setContrats(r.data)).catch(() => setError('Erreur de chargement')).finally(() => setLoading(false))
  }, [])

  const signerClient = async (id) => {
    try {
      await contratsAPI.signerClient(id)
      const r = await contratsAPI.list()
      setContrats(r.data)
    } catch (e) {
      alert(e.response?.data?.detail || 'Erreur')
    }
  }

  const genererDevis = async (id) => {
    try {
      const { data } = await documentsAPI.genererDevis(id)
      window.open(data.devis_url, '_blank')
    } catch (e) {
      alert(e.response?.data?.detail || 'Erreur génération devis')
    }
  }

  if (loading) return <LoadingCenter />
  if (error) return <Alert type="error">{error}</Alert>

  return (
    <div>
      <div className="section-title">📋 Mes contrats</div>
      {contrats.length === 0 ? (
        <EmptyState icon="📋" message="Aucun contrat pour le moment. Démarrez une conversation avec l'assistant pour souscrire." />
      ) : (
        <div className="card">
          <div className="table-wrapper">
            <table>
              <thead>
                <tr>
                  <th>Numéro</th><th>Type</th><th>Statut</th>
                  <th>Prime (DT/an)</th><th>Franchise (DT)</th><th>Expire le</th><th>Actions</th>
                </tr>
              </thead>
              <tbody>
                {contrats.map((c) => (
                  <tr key={c.id}>
                    <td><strong>{c.numero_contrat}</strong></td>
                    <td>{c.type_assurance}</td>
                    <td><Badge status={c.statut} /></td>
                    <td>{c.prime_annuelle}</td>
                    <td>{c.franchise}</td>
                    <td>{new Date(c.date_fin).toLocaleDateString('fr-FR')}</td>
                    <td style={{ display: 'flex', gap: '0.5rem' }}>
                      {!c.signe_client && c.statut !== 'resilie' && (
                        <button className="btn btn-primary btn-sm" onClick={() => signerClient(c.id)}>Signer</button>
                      )}
                      <button className="btn btn-ghost btn-sm" onClick={() => genererDevis(c.id)}>Devis PDF</button>
                      {c.police_url && (
                        <a className="btn btn-success btn-sm" href={c.police_url} target="_blank" rel="noreferrer">Police</a>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  )
}

function ClientSinistres() {
  const [sinistres, setSinistres] = useState([])
  const [loading, setLoading] = useState(true)
  const [showForm, setShowForm] = useState(false)
  const [contrats, setContrats] = useState([])
  const [form, setForm] = useState({ contrat_id: '', type_sinistre: 'accident', date_sinistre: '', description: '', lieu: '', montant_declare: '' })

  useEffect(() => {
    sinistresAPI.list().then((r) => setSinistres(r.data)).finally(() => setLoading(false))
    contratsAPI.list({ statut: 'actif' }).then((r) => setContrats(r.data)).catch(() => {})
  }, [])

  const declarer = async (e) => {
    e.preventDefault()
    try {
      await sinistresAPI.declare({ ...form, montant_declare: form.montant_declare ? Number(form.montant_declare) : undefined })
      const r = await sinistresAPI.list()
      setSinistres(r.data)
      setShowForm(false)
    } catch (err) {
      alert(err.response?.data?.detail || 'Erreur déclaration')
    }
  }

  if (loading) return <LoadingCenter />

  return (
    <div>
      <div className="page-header">
        <div className="section-title">🚗 Mes sinistres</div>
        <button className="btn btn-primary" onClick={() => setShowForm(true)}>+ Déclarer un sinistre</button>
      </div>

      {showForm && (
        <div className="card" style={{ marginBottom: '1.5rem' }}>
          <h3 className="card-title">Nouvelle déclaration</h3>
          <form onSubmit={declarer}>
            <div className="form-group">
              <label className="form-label">Contrat concerné</label>
              <select className="form-select" value={form.contrat_id} onChange={(e) => setForm({ ...form, contrat_id: e.target.value })} required>
                <option value="">Sélectionner un contrat</option>
                {contrats.map((c) => <option key={c.id} value={c.id}>{c.numero_contrat} — {c.type_assurance}</option>)}
              </select>
            </div>
            <div className="form-group">
              <label className="form-label">Type de sinistre</label>
              <select className="form-select" value={form.type_sinistre} onChange={(e) => setForm({ ...form, type_sinistre: e.target.value })}>
                <option value="accident">Accident</option>
                <option value="vol">Vol</option>
                <option value="incendie">Incendie</option>
                <option value="catastrophe_naturelle">Catastrophe naturelle</option>
                <option value="autre">Autre</option>
              </select>
            </div>
            <div className="form-group">
              <label className="form-label">Date du sinistre</label>
              <input type="datetime-local" className="form-input" value={form.date_sinistre} onChange={(e) => setForm({ ...form, date_sinistre: e.target.value })} required />
            </div>
            <div className="form-group">
              <label className="form-label">Description</label>
              <textarea className="form-textarea" value={form.description} onChange={(e) => setForm({ ...form, description: e.target.value })} required />
            </div>
            <div className="form-group">
              <label className="form-label">Lieu</label>
              <input type="text" className="form-input" value={form.lieu} onChange={(e) => setForm({ ...form, lieu: e.target.value })} />
            </div>
            <div className="form-group">
              <label className="form-label">Montant déclaré (DT)</label>
              <input type="number" className="form-input" value={form.montant_declare} onChange={(e) => setForm({ ...form, montant_declare: e.target.value })} />
            </div>
            <div style={{ display: 'flex', gap: '0.75rem' }}>
              <button type="submit" className="btn btn-primary">Déclarer</button>
              <button type="button" className="btn btn-ghost" onClick={() => setShowForm(false)}>Annuler</button>
            </div>
          </form>
        </div>
      )}

      {sinistres.length === 0 ? (
        <EmptyState icon="✅" message="Aucun sinistre déclaré." />
      ) : (
        <div className="card">
          <div className="table-wrapper">
            <table>
              <thead>
                <tr><th>Numéro</th><th>Type</th><th>Date</th><th>Statut</th><th>Montant déclaré (DT)</th></tr>
              </thead>
              <tbody>
                {sinistres.map((s) => (
                  <tr key={s.id}>
                    <td><strong>{s.numero_sinistre}</strong></td>
                    <td>{s.type_sinistre}</td>
                    <td>{new Date(s.date_sinistre).toLocaleDateString('fr-FR')}</td>
                    <td><Badge status={s.statut} /></td>
                    <td>{s.montant_declare ? `${s.montant_declare} DT` : '—'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  )
}

function DocViewerModal({ doc, onClose }) {
  const isPdf = doc.mime_type === 'application/pdf' || doc.nom_fichier?.toLowerCase().endsWith('.pdf')

  return (
    <div className="modal-overlay" onClick={(e) => e.target === e.currentTarget && onClose()}>
      <div style={{
        background: 'var(--bg-secondary)',
        border: '1px solid var(--border-color)',
        borderRadius: 'var(--radius)',
        width: '90vw',
        maxWidth: '900px',
        maxHeight: '92vh',
        display: 'flex',
        flexDirection: 'column',
        overflow: 'hidden',
        boxShadow: 'var(--shadow-card-hover)',
      }}>
        {/* Header */}
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', padding: '1rem 1.25rem', borderBottom: '1px solid var(--border-color)', flexShrink: 0 }}>
          <div>
            <div style={{ fontWeight: 600, textTransform: 'capitalize' }}>{doc.type_document.replace('_', ' ')}</div>
            <div style={{ fontSize: '0.75rem', color: 'var(--text-muted)' }}>{doc.nom_fichier} {doc.taille_octets ? `· ${(doc.taille_octets / 1024).toFixed(0)} Ko` : ''}</div>
          </div>
          <div style={{ display: 'flex', gap: '0.5rem' }}>
            <a href={doc.url} download={doc.nom_fichier} className="btn btn-primary btn-sm">⬇ Télécharger</a>
            <button className="btn btn-ghost btn-sm" onClick={onClose}>✕</button>
          </div>
        </div>

        {/* Contenu */}
        <div style={{ flex: 1, overflow: 'auto', background: '#111', display: 'flex', alignItems: 'center', justifyContent: 'center' }}>
          {isPdf ? (
            <object
              data={doc.url}
              type="application/pdf"
              style={{ width: '100%', height: '75vh' }}
            >
              {/* Fallback si le navigateur ne supporte pas l'affichage inline */}
              <div style={{ color: '#fff', textAlign: 'center', padding: '3rem' }}>
                <div style={{ fontSize: '3rem', marginBottom: '1rem' }}>📄</div>
                <p style={{ marginBottom: '1rem' }}>Votre navigateur ne peut pas afficher ce PDF directement.</p>
                <a href={doc.url} download={doc.nom_fichier} className="btn btn-primary">
                  ⬇ Télécharger le PDF
                </a>
              </div>
            </object>
          ) : (
            <img
              src={doc.url}
              alt={doc.nom_fichier}
              style={{ maxWidth: '100%', maxHeight: '75vh', objectFit: 'contain' }}
              onError={(e) => { e.target.style.display = 'none'; e.target.nextSibling.style.display = 'flex' }}
            />
          )}
          {!isPdf && (
            <div style={{ display: 'none', flexDirection: 'column', alignItems: 'center', color: '#fff', padding: '3rem' }}>
              <div style={{ fontSize: '3rem', marginBottom: '1rem' }}>🖼️</div>
              <p style={{ marginBottom: '1rem' }}>Impossible d'afficher l'image.</p>
              <a href={doc.url} download={doc.nom_fichier} className="btn btn-primary">⬇ Télécharger</a>
            </div>
          )}
        </div>
      </div>
    </div>
  )
}

function ClientDocuments({ user, refreshUser }) {
  const [pieces, setPieces] = useState([])
  const [preview, setPreview] = useState(null)

  const loadPieces = () => {
    piecesAPI.list().then((r) => setPieces(r.data)).catch(() => {})
  }

  useEffect(() => { loadPieces() }, [])

  return (
    <div>
      <div className="section-title">📁 Mes documents</div>
      <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '1.5rem' }}>
        <div className="card">
          <h3 className="card-title">Uploader un document</h3>
          <KYCUpload onUploaded={() => { loadPieces(); refreshUser() }} />
        </div>
        <div className="card">
          <h3 className="card-title">Documents uploadés</h3>
          {pieces.length === 0 ? (
            <p style={{ color: 'var(--text-muted)', fontSize: '0.875rem' }}>Aucun document pour le moment.</p>
          ) : (
            <div style={{ display: 'flex', flexDirection: 'column', gap: '0.5rem' }}>
              {pieces.map((p) => (
                <div key={p.id} style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', padding: '0.75rem', background: 'var(--bg-card)', borderRadius: '8px', gap: '0.5rem' }}>
                  <div style={{ flex: 1, minWidth: 0 }}>
                    <div style={{ fontSize: '0.875rem', fontWeight: 600, textTransform: 'capitalize' }}>{p.type_document.replace('_', ' ')}</div>
                    <div style={{ fontSize: '0.75rem', color: 'var(--text-muted)', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>{p.nom_fichier}</div>
                    <div style={{ fontSize: '0.7rem', color: 'var(--text-muted)' }}>{new Date(p.created_at).toLocaleDateString('fr-FR')}</div>
                  </div>
                  <div style={{ display: 'flex', gap: '0.4rem', alignItems: 'center', flexShrink: 0 }}>
                    <Badge status={p.valide ? 'actif' : 'pending'} />
                    <button
                      className="btn btn-ghost btn-sm"
                      title="Afficher"
                      onClick={() => setPreview(p)}
                    >👁</button>
                    <a
                      href={p.url}
                      download={p.nom_fichier}
                      className="btn btn-ghost btn-sm"
                      title="Télécharger"
                    >⬇</a>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>

      {preview && <DocViewerModal doc={preview} onClose={() => setPreview(null)} />}
    </div>
  )
}

function ClientAlertes() {
  const [alertes, setAlertes] = useState([])
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    alertesAPI.list().then((r) => setAlertes(r.data)).finally(() => setLoading(false))
  }, [])

  const marquerLue = async (id) => {
    await alertesAPI.marquerLue(id)
    setAlertes((prev) => prev.map((a) => a.id === id ? { ...a, lue: true } : a))
  }

  if (loading) return <LoadingCenter />

  return (
    <div>
      <div className="page-header">
        <div className="section-title">🔔 Mes alertes</div>
        <button className="btn btn-ghost btn-sm" onClick={() => alertesAPI.marquerToutes().then(() => setAlertes((p) => p.map((a) => ({ ...a, lue: true }))))}>
          Tout marquer comme lu
        </button>
      </div>
      {alertes.length === 0 ? (
        <EmptyState icon="🔔" message="Aucune alerte." />
      ) : (
        <div style={{ display: 'flex', flexDirection: 'column', gap: '0.75rem' }}>
          {alertes.map((a) => (
            <div key={a.id} className="card" style={{ opacity: a.lue ? 0.6 : 1 }}>
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start' }}>
                <div>
                  <div style={{ fontWeight: 600 }}>{a.titre}</div>
                  <div style={{ color: 'var(--text-secondary)', fontSize: '0.875rem', marginTop: '0.25rem' }}>{a.message}</div>
                  <div style={{ color: 'var(--text-muted)', fontSize: '0.75rem', marginTop: '0.5rem' }}>{new Date(a.created_at).toLocaleDateString('fr-FR')}</div>
                </div>
                {!a.lue && (
                  <button className="btn btn-ghost btn-sm" onClick={() => marquerLue(a.id)}>Marquer comme lu</button>
                )}
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  )
}
