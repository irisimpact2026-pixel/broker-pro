import { useState, useEffect, useRef } from 'react'
import { usersAPI, offresAPI, contratsAPI, monitoringAPI } from '../api/index'
import { Badge, StatCard, EmptyState, LoadingCenter, Alert } from './UI'

export default function AdminView({ tab }) {
  return (
    <div>
      {tab === 'dashboard' && <AdminDashboard />}
      {tab === 'users' && <AdminUsers />}
      {tab === 'offres' && <AdminOffres />}
      {tab === 'contrats' && <AdminContrats />}
    </div>
  )
}

function MonitoringPanel() {
  const [m, setM] = useState(null)
  const [lastUpdate, setLastUpdate] = useState(null)
  const timerRef = useRef(null)

  const refresh = () => {
    monitoringAPI.metrics()
      .then((data) => { setM(data); setLastUpdate(new Date()) })
      .catch(() => {})
  }

  useEffect(() => {
    refresh()
    timerRef.current = setInterval(refresh, 10000)
    return () => clearInterval(timerRef.current)
  }, [])

  if (!m) return <div style={{ color: 'var(--text-muted)', fontSize: '0.85rem' }}>Chargement des métriques...</div>

  const upMin = Math.floor(m.uptime_seconds / 60)
  const upSec = Math.floor(m.uptime_seconds % 60)
  const errRate = m.total_requests > 0 ? ((m.total_errors_5xx / m.total_requests) * 100).toFixed(1) : '0.0'

  return (
    <div style={{ marginBottom: '2rem' }}>
      <div style={{ display: 'flex', alignItems: 'center', gap: '0.75rem', marginBottom: '1rem' }}>
        <div className="section-title" style={{ margin: 0 }}>Monitoring API</div>
        <span style={{
          fontSize: '0.7rem', padding: '2px 8px', borderRadius: '99px',
          background: 'rgba(16,185,129,0.15)', color: '#34d399', border: '1px solid rgba(16,185,129,0.3)'
        }}>
          LIVE · maj {lastUpdate?.toLocaleTimeString('fr-FR', { hour: '2-digit', minute: '2-digit', second: '2-digit' })}
        </span>
      </div>

      {/* Modèle IA */}
      <div style={{
        marginBottom: '1rem', padding: '0.6rem 1rem',
        background: 'rgba(99,102,241,0.08)', border: '1px solid rgba(99,102,241,0.25)',
        borderRadius: '8px', fontSize: '0.82rem', color: 'var(--text-secondary)',
        display: 'flex', gap: '1.5rem', flexWrap: 'wrap',
      }}>
        <span>Modèle LLM : <strong style={{ color: '#a5b4fc' }}>{m.model}</strong></span>
        <span>Vision : <strong style={{ color: '#a5b4fc' }}>{m.vision_model}</strong></span>
        <span>Uptime : <strong style={{ color: 'var(--text-primary)' }}>{upMin}m {upSec}s</strong></span>
      </div>

      {/* Stats cards */}
      <div className="stat-grid" style={{ marginBottom: '1rem' }}>
        <StatCard value={m.total_requests} label="Requêtes totales" color="blue" />
        <StatCard value={`${m.response_time_ms.avg} ms`} label="Temps moy." color="green" />
        <StatCard value={m.total_errors_5xx} label="Erreurs 5xx" color="orange" />
        <StatCard value={`${errRate}%`} label="Taux d'erreur" color={m.total_errors_5xx > 0 ? 'orange' : 'green'} />
      </div>

      {/* Temps de réponse détail + top paths */}
      <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '1rem' }}>
        <div style={{
          background: 'var(--bg-card)', borderRadius: '10px',
          padding: '1rem', border: '1px solid var(--border)',
        }}>
          <div style={{ fontWeight: 600, marginBottom: '0.75rem', fontSize: '0.85rem' }}>Temps de réponse (ms)</div>
          {[
            ['Min', m.response_time_ms.min],
            ['Moy', m.response_time_ms.avg],
            ['Max', m.response_time_ms.max],
            ['Dernier', m.response_time_ms.last],
          ].map(([label, val]) => (
            <div key={label} style={{ display: 'flex', justifyContent: 'space-between', marginBottom: '0.4rem', fontSize: '0.82rem' }}>
              <span style={{ color: 'var(--text-muted)' }}>{label}</span>
              <span style={{ color: val > 1000 ? '#f59e0b' : '#34d399', fontWeight: 600 }}>{val} ms</span>
            </div>
          ))}
          <div style={{ borderTop: '1px solid var(--border)', marginTop: '0.5rem', paddingTop: '0.5rem', fontSize: '0.82rem' }}>
            {Object.entries(m.requests_by_status).map(([k, v]) => (
              <div key={k} style={{ display: 'flex', justifyContent: 'space-between', marginBottom: '0.25rem' }}>
                <span style={{ color: 'var(--text-muted)' }}>{k}</span>
                <span style={{ fontWeight: 600 }}>{v}</span>
              </div>
            ))}
          </div>
        </div>

        <div style={{
          background: 'var(--bg-card)', borderRadius: '10px',
          padding: '1rem', border: '1px solid var(--border)',
        }}>
          <div style={{ fontWeight: 600, marginBottom: '0.75rem', fontSize: '0.85rem' }}>Top routes</div>
          {Object.entries(m.top_paths).slice(0, 8).map(([path, count]) => (
            <div key={path} style={{ display: 'flex', justifyContent: 'space-between', marginBottom: '0.35rem', fontSize: '0.78rem' }}>
              <span style={{ color: 'var(--text-secondary)', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap', maxWidth: '75%' }}>
                {path}
              </span>
              <span style={{ color: 'var(--accent-blue)', fontWeight: 600, flexShrink: 0 }}>{count}</span>
            </div>
          ))}
        </div>
      </div>
    </div>
  )
}

function AdminDashboard() {
  const [stats, setStats] = useState({ users: 0, contrats: 0, actifs: 0 })
  useEffect(() => {
    usersAPI.list().then((r) => setStats((s) => ({ ...s, users: r.data.total }))).catch(() => {})
    contratsAPI.list().then((r) => {
      const all = r.data
      setStats((s) => ({ ...s, contrats: all.length, actifs: all.filter((c) => c.statut === 'actif').length }))
    }).catch(() => {})
  }, [])

  return (
    <div>
      <div className="section-title">Administration BrokerPro</div>
      <div className="stat-grid" style={{ marginBottom: '2rem' }}>
        <StatCard value={stats.users} label="Utilisateurs" color="blue" />
        <StatCard value={stats.actifs} label="Contrats actifs" color="green" />
        <StatCard value={stats.contrats} label="Contrats total" color="blue" />
      </div>
      <MonitoringPanel />
    </div>
  )
}

function AdminUsers() {
  const [users, setUsers] = useState([])
  const [loading, setLoading] = useState(true)
  const [filter, setFilter] = useState('')

  useEffect(() => {
    usersAPI.list(filter ? { role: filter } : {}).then((r) => setUsers(r.data.items)).finally(() => setLoading(false))
  }, [filter])

  const deactivate = async (id) => {
    if (!confirm('Désactiver cet utilisateur ?')) return
    await usersAPI.deactivate(id)
    setUsers((prev) => prev.filter((u) => u.id !== id))
  }

  if (loading) return <LoadingCenter />

  return (
    <div>
      <div className="page-header">
        <div className="section-title">👥 Utilisateurs</div>
        <select className="form-select" style={{ width: 'auto' }} value={filter} onChange={(e) => setFilter(e.target.value)}>
          <option value="">Tous les rôles</option>
          <option value="admin">Admin</option>
          <option value="conseiller">Conseiller</option>
          <option value="client">Client</option>
        </select>
      </div>
      <div className="card">
        <div className="table-wrapper">
          <table>
            <thead>
              <tr><th>Nom</th><th>Email</th><th>Rôle</th><th>KYC</th><th>Créé le</th><th>Action</th></tr>
            </thead>
            <tbody>
              {users.map((u) => (
                <tr key={u.id}>
                  <td><strong>{u.prenom} {u.nom}</strong></td>
                  <td>{u.email}</td>
                  <td><span className="badge badge-blue">{u.role}</span></td>
                  <td><Badge status={u.kyc_status} /></td>
                  <td>{new Date(u.created_at).toLocaleDateString('fr-FR')}</td>
                  <td>
                    {u.role !== 'admin' && (
                      <button className="btn btn-danger btn-sm" onClick={() => deactivate(u.id)}>Désactiver</button>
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

function AdminOffres() {
  const [offres, setOffres] = useState([])
  const [compagnies, setCompagnies] = useState([])
  const [loading, setLoading] = useState(true)
  const [showForm, setShowForm] = useState(false)
  const [form, setForm] = useState({ compagnie_id: '', nom: '', type_assurance: 'auto', description: '', prime_annuelle_min: '', prime_annuelle_max: '', franchise: '0' })

  useEffect(() => {
    Promise.all([
      offresAPI.list().then((r) => setOffres(r.data)),
      offresAPI.compagnies().then((r) => setCompagnies(r.data)),
    ]).finally(() => setLoading(false))
  }, [])

  const create = async (e) => {
    e.preventDefault()
    try {
      await offresAPI.create({
        ...form,
        prime_annuelle_min: Number(form.prime_annuelle_min),
        prime_annuelle_max: Number(form.prime_annuelle_max),
        franchise: Number(form.franchise),
        garanties: [],
        documents_requis: ['CIN'],
      })
      const r = await offresAPI.list()
      setOffres(r.data)
      setShowForm(false)
    } catch (err) {
      alert(err.response?.data?.detail || 'Erreur')
    }
  }

  if (loading) return <LoadingCenter />

  return (
    <div>
      <div className="page-header">
        <div className="section-title">🏢 Offres & Compagnies</div>
        <button className="btn btn-primary" onClick={() => setShowForm(true)}>+ Nouvelle offre</button>
      </div>

      {showForm && (
        <div className="card" style={{ marginBottom: '1.5rem' }}>
          <h3 className="card-title">Créer une offre</h3>
          <form onSubmit={create}>
            <div className="form-group">
              <label className="form-label">Compagnie</label>
              <select className="form-select" value={form.compagnie_id} onChange={(e) => setForm({ ...form, compagnie_id: e.target.value })} required>
                <option value="">Sélectionner</option>
                {compagnies.map((c) => <option key={c.id} value={c.id}>{c.nom}</option>)}
              </select>
            </div>
            <div className="form-group">
              <label className="form-label">Nom de l'offre</label>
              <input className="form-input" value={form.nom} onChange={(e) => setForm({ ...form, nom: e.target.value })} required />
            </div>
            <div className="form-group">
              <label className="form-label">Type d'assurance</label>
              <select className="form-select" value={form.type_assurance} onChange={(e) => setForm({ ...form, type_assurance: e.target.value })}>
                <option value="auto">Auto</option>
                <option value="habitation">Habitation</option>
                <option value="vie">Vie</option>
                <option value="sante">Santé</option>
                <option value="pro">Professionnelle</option>
              </select>
            </div>
            <div className="form-group">
              <label className="form-label">Description</label>
              <textarea className="form-textarea" value={form.description} onChange={(e) => setForm({ ...form, description: e.target.value })} required />
            </div>
            <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr 1fr', gap: '1rem' }}>
              <div className="form-group">
                <label className="form-label">Prime min (DT)</label>
                <input type="number" className="form-input" value={form.prime_annuelle_min} onChange={(e) => setForm({ ...form, prime_annuelle_min: e.target.value })} required />
              </div>
              <div className="form-group">
                <label className="form-label">Prime max (DT)</label>
                <input type="number" className="form-input" value={form.prime_annuelle_max} onChange={(e) => setForm({ ...form, prime_annuelle_max: e.target.value })} required />
              </div>
              <div className="form-group">
                <label className="form-label">Franchise (DT)</label>
                <input type="number" className="form-input" value={form.franchise} onChange={(e) => setForm({ ...form, franchise: e.target.value })} />
              </div>
            </div>
            <div style={{ display: 'flex', gap: '0.75rem' }}>
              <button type="submit" className="btn btn-primary">Créer</button>
              <button type="button" className="btn btn-ghost" onClick={() => setShowForm(false)}>Annuler</button>
            </div>
          </form>
        </div>
      )}

      <div className="card">
        <div className="table-wrapper">
          <table>
            <thead>
              <tr><th>Offre</th><th>Compagnie</th><th>Type</th><th>Prime min (DT)</th><th>Prime max (DT)</th><th>Franchise (DT)</th><th>DDA</th></tr>
            </thead>
            <tbody>
              {offres.map((o) => (
                <tr key={o.id}>
                  <td><strong>{o.nom}</strong></td>
                  <td>{o.compagnie_nom || '—'}</td>
                  <td>{o.type_assurance}</td>
                  <td>{o.prime_annuelle_min}</td>
                  <td>{o.prime_annuelle_max}</td>
                  <td>{o.franchise}</td>
                  <td>{o.conformite_dda ? '✅' : '❌'}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  )
}

function AdminContrats() {
  const [contrats, setContrats] = useState([])
  const [loading, setLoading] = useState(true)
  useEffect(() => {
    contratsAPI.list().then((r) => setContrats(r.data)).finally(() => setLoading(false))
  }, [])
  if (loading) return <LoadingCenter />
  return (
    <div>
      <div className="section-title">📋 Tous les contrats</div>
      <div className="card">
        <div className="table-wrapper">
          <table>
            <thead>
              <tr><th>Numéro</th><th>Type</th><th>Statut</th><th>Prime (DT)</th><th>Signatures</th><th>Créé le</th></tr>
            </thead>
            <tbody>
              {contrats.map((c) => (
                <tr key={c.id}>
                  <td><strong>{c.numero_contrat}</strong></td>
                  <td>{c.type_assurance}</td>
                  <td><Badge status={c.statut} /></td>
                  <td>{c.prime_annuelle}</td>
                  <td>C:{c.signe_client ? '✅' : '⏳'} M:{c.signe_conseiller ? '✅' : '⏳'}</td>
                  <td>{new Date(c.created_at).toLocaleDateString('fr-FR')}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  )
}
