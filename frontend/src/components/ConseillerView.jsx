import { useState, useEffect } from 'react'
import { usersAPI, contratsAPI, sinistresAPI, scoringAPI, piecesAPI } from '../api/index'
import { Badge, StatCard, EmptyState, LoadingCenter, Alert } from './UI'

export default function ConseillerView({ tab }) {
  return (
    <div>
      {tab === 'dashboard' && <ConseillerDashboard />}
      {tab === 'clients' && <ConseillerClients />}
      {tab === 'contrats' && <ConseillerContrats />}
      {tab === 'sinistres' && <ConseillerSinistres />}
    </div>
  )
}

function ConseillerDashboard() {
  const [stats, setStats] = useState({ clients: 0, contrats: 0, sinistres: 0 })
  useEffect(() => {
    usersAPI.clients().then((r) => setStats((s) => ({ ...s, clients: r.data.total }))).catch(() => {})
    contratsAPI.list().then((r) => setStats((s) => ({ ...s, contrats: r.data.length }))).catch(() => {})
    sinistresAPI.list().then((r) => setStats((s) => ({ ...s, sinistres: r.data.filter((x) => x.statut !== 'clos').length }))).catch(() => {})
  }, [])

  return (
    <div>
      <div className="section-title">Tableau de bord Conseiller</div>
      <div className="stat-grid" style={{ marginBottom: '2rem' }}>
        <StatCard value={stats.clients} label="Clients" color="blue" />
        <StatCard value={stats.contrats} label="Contrats" color="green" />
        <StatCard value={stats.sinistres} label="Sinistres actifs" color="orange" />
      </div>
    </div>
  )
}

function DocViewerModal({ doc, onClose }) {
  const isPdf = doc.mime_type === 'application/pdf' || doc.nom_fichier?.toLowerCase().endsWith('.pdf')
  return (
    <div className="modal-overlay" onClick={(e) => e.target === e.currentTarget && onClose()}>
      <div style={{ background: 'var(--bg-secondary)', border: '1px solid var(--border-color)', borderRadius: 'var(--radius)', width: '90vw', maxWidth: '900px', maxHeight: '92vh', display: 'flex', flexDirection: 'column', overflow: 'hidden', boxShadow: 'var(--shadow-card-hover)' }}>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', padding: '1rem 1.25rem', borderBottom: '1px solid var(--border-color)', flexShrink: 0 }}>
          <div>
            <div style={{ fontWeight: 600, textTransform: 'capitalize' }}>{doc.type_document.replace('_', ' ')}</div>
            <div style={{ fontSize: '0.75rem', color: 'var(--text-muted)' }}>{doc.nom_fichier}</div>
          </div>
          <div style={{ display: 'flex', gap: '0.5rem' }}>
            <a href={doc.url} download={doc.nom_fichier} className="btn btn-primary btn-sm">⬇ Télécharger</a>
            <button className="btn btn-ghost btn-sm" onClick={onClose}>✕</button>
          </div>
        </div>
        <div style={{ flex: 1, background: '#111', display: 'flex', alignItems: 'center', justifyContent: 'center' }}>
          {isPdf ? (
            <object data={doc.url} type="application/pdf" style={{ width: '100%', height: '75vh' }}>
              <div style={{ color: '#fff', textAlign: 'center', padding: '3rem' }}>
                <div style={{ fontSize: '3rem', marginBottom: '1rem' }}>📄</div>
                <p style={{ marginBottom: '1rem' }}>Votre navigateur ne peut pas afficher ce PDF directement.</p>
                <a href={doc.url} download={doc.nom_fichier} className="btn btn-primary">⬇ Télécharger le PDF</a>
              </div>
            </object>
          ) : (
            <img src={doc.url} alt={doc.nom_fichier} style={{ maxWidth: '100%', maxHeight: '75vh', objectFit: 'contain' }} />
          )}
        </div>
      </div>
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
  const [activePanel, setActivePanel] = useState(null) // 'score' | 'docs'
  const [docPreview, setDocPreview] = useState(null)

  useEffect(() => {
    usersAPI.clients().then((r) => setClients(r.data.items)).finally(() => setLoading(false))
  }, [])

  const viewScore = async (client) => {
    setSelectedClient(client)
    setActivePanel('score')
    setScore(null)
    const { data } = await scoringAPI.get(client.id)
    setScore(data)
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
      <div className="card">
        <div className="table-wrapper">
          <table>
            <thead>
              <tr>
                <th>Nom</th><th>Email</th><th>KYC</th><th>Étape</th><th>Actions</th>
              </tr>
            </thead>
            <tbody>
              {clients.map((c) => (
                <tr key={c.id} style={{ background: selectedClient?.id === c.id ? 'var(--bg-card-hover)' : '' }}>
                  <td><strong>{c.prenom} {c.nom}</strong></td>
                  <td>{c.email}</td>
                  <td><Badge status={c.kyc_status} /></td>
                  <td>{c.workflow_step}/8</td>
                  <td style={{ display: 'flex', gap: '0.4rem' }}>
                    <button className="btn btn-ghost btn-sm" onClick={() => viewDocs(c)} title="Voir les documents">
                      📁 Docs
                    </button>
                    <button className="btn btn-ghost btn-sm" onClick={() => viewScore(c)} title="Score de risque">
                      📊 Score
                    </button>
                  </td>
                </tr>
              ))}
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
                    <div style={{ fontWeight: 600, fontSize: '0.875rem', textTransform: 'capitalize' }}>
                      {doc.type_document.replace('_', ' ')}
                    </div>
                    <div style={{ fontSize: '0.75rem', color: 'var(--text-muted)' }}>
                      {doc.nom_fichier} · {(doc.taille_octets / 1024).toFixed(0)} Ko · {new Date(doc.created_at).toLocaleDateString('fr-FR')}
                    </div>
                  </div>
                  <div style={{ display: 'flex', gap: '0.4rem', alignItems: 'center' }}>
                    <Badge status={doc.valide ? 'actif' : 'pending'} />
                    <button className="btn btn-ghost btn-sm" title="Afficher" onClick={() => setDocPreview(doc)}>👁</button>
                    <a href={doc.url} download={doc.nom_fichier} className="btn btn-ghost btn-sm" title="Télécharger">⬇</a>
                    <button
                      className="btn btn-success btn-sm"
                      title="Valider le document"
                      onClick={async () => {
                        // Validation manuelle par le conseiller (appel direct API)
                        await fetch(`/api/v1/pieces-jointes/${doc.id}/valider`, { method: 'PUT', headers: { Authorization: `Bearer ${localStorage.getItem('access_token')}` } })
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
            <StatCard value={score.nb_sinistres_historique} label="Sinistres historique" color="red" />
          </div>
          <div style={{ marginTop: '1rem' }}>
            <strong>Facteurs :</strong>
            <ul style={{ marginTop: '0.5rem', paddingLeft: '1.5rem', color: 'var(--text-secondary)' }}>
              {score.facteurs?.map((f, i) => <li key={i}>{f}</li>)}
            </ul>
          </div>
        </div>
      )}

      {docPreview && <DocViewerModal doc={docPreview} onClose={() => setDocPreview(null)} />}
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

function ConseillerSinistres() {
  const [sinistres, setSinistres] = useState([])
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    sinistresAPI.list().then((r) => setSinistres(r.data)).finally(() => setLoading(false))
  }, [])

  const updateStatut = async (id, statut) => {
    await sinistresAPI.update(id, { statut })
    const r = await sinistresAPI.list()
    setSinistres(r.data)
  }

  if (loading) return <LoadingCenter />

  return (
    <div>
      <div className="section-title">🚗 Sinistres</div>
      <div className="card">
        <div className="table-wrapper">
          <table>
            <thead>
              <tr><th>Numéro</th><th>Type</th><th>Date</th><th>Statut</th><th>Fraude</th><th>Montant (DT)</th><th>Action</th></tr>
            </thead>
            <tbody>
              {sinistres.map((s) => (
                <tr key={s.id}>
                  <td><strong>{s.numero_sinistre}</strong></td>
                  <td>{s.type_sinistre}</td>
                  <td>{new Date(s.date_sinistre).toLocaleDateString('fr-FR')}</td>
                  <td><Badge status={s.statut} /></td>
                  <td>
                    <span style={{ color: s.score_fraude > 0.7 ? 'var(--accent-red)' : s.score_fraude > 0.4 ? 'var(--accent-orange)' : 'var(--accent-green)', fontWeight: 700, fontSize: '0.8rem' }}>
                      {s.score_fraude !== undefined ? `${Math.round(s.score_fraude * 100)}%` : '—'}
                    </span>
                  </td>
                  <td>{s.montant_declare ? `${s.montant_declare}` : '—'}</td>
                  <td>
                    {s.statut === 'declare' && (
                      <button className="btn btn-ghost btn-sm" onClick={() => updateStatut(s.id, 'en_instruction')}>Instruire</button>
                    )}
                    {s.statut === 'en_instruction' && (
                      <div style={{ display: 'flex', gap: '4px' }}>
                        <button className="btn btn-success btn-sm" onClick={() => updateStatut(s.id, 'accepte')}>Accepter</button>
                        <button className="btn btn-danger btn-sm" onClick={() => updateStatut(s.id, 'refuse')}>Refuser</button>
                      </div>
                    )}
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
