import { useState } from 'react'
import { useAuth } from './contexts/AuthContext'
import { LoadingCenter, Alert } from './components/UI'
import Layout from './components/Layout'
import ClientView from './components/ClientView'
import ConseillerView from './components/ConseillerView'
import AdminView from './components/AdminView'
import ChatWidget from './components/ChatWidget'

function AuthPage() {
  const { login, register } = useAuth()
  const [mode, setMode] = useState('login')
  const [form, setForm] = useState({ email: '', password: '', prenom: '', nom: '' })
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')

  const submit = async (e) => {
    e.preventDefault()
    setLoading(true)
    setError('')
    try {
      if (mode === 'login') {
        await login(form.email, form.password)
      } else {
        await register(form)
      }
    } catch (err) {
      setError(err.response?.data?.detail || 'Une erreur est survenue')
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="auth-page">
      <div className="auth-card">
        <div className="auth-title">🛡 BrokerPro</div>
        <div className="auth-subtitle">
          Plateforme de courtage en assurance — Marché tunisien
        </div>

        {error && <Alert type="error">{error}</Alert>}

        <form onSubmit={submit}>
          {mode === 'register' && (
            <>
              <div className="form-group">
                <label className="form-label">Prénom</label>
                <input className="form-input" value={form.prenom} onChange={(e) => setForm({ ...form, prenom: e.target.value })} required />
              </div>
              <div className="form-group">
                <label className="form-label">Nom</label>
                <input className="form-input" value={form.nom} onChange={(e) => setForm({ ...form, nom: e.target.value })} required />
              </div>
            </>
          )}
          <div className="form-group">
            <label className="form-label">Email</label>
            <input className="form-input" type="email" value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} required />
          </div>
          <div className="form-group">
            <label className="form-label">Mot de passe</label>
            <input className="form-input" type="password" value={form.password} onChange={(e) => setForm({ ...form, password: e.target.value })} required />
          </div>

          <button className="btn btn-primary btn-full" type="submit" disabled={loading}>
            {loading ? 'Chargement...' : mode === 'login' ? 'Se connecter' : 'Créer mon compte'}
          </button>
        </form>

        <div style={{ textAlign: 'center', marginTop: '1rem', fontSize: '0.875rem', color: 'var(--text-muted)' }}>
          {mode === 'login' ? (
            <>Pas encore de compte ?{' '}
              <span style={{ color: 'var(--accent-blue)', cursor: 'pointer' }} onClick={() => setMode('register')}>S'inscrire</span>
            </>
          ) : (
            <>Déjà un compte ?{' '}
              <span style={{ color: 'var(--accent-blue)', cursor: 'pointer' }} onClick={() => setMode('login')}>Se connecter</span>
            </>
          )}
        </div>

        <div style={{ marginTop: '1.5rem', padding: '1rem', background: 'var(--bg-card)', borderRadius: '8px', fontSize: '0.75rem', color: 'var(--text-muted)' }}>
          <strong>Comptes démo :</strong><br />
          Admin : admin@brokerpro.tn / Admin2024!<br />
          Conseiller : conseiller@brokerpro.tn / Conseiller2024!<br />
          Client : client@brokerpro.tn / Client2024!
        </div>
      </div>
    </div>
  )
}

function App() {
  const { user, loading } = useAuth()
  const [tab, setTab] = useState('dashboard')

  if (loading) return <LoadingCenter />
  if (!user) return <AuthPage />

  const View = { client: ClientView, conseiller: ConseillerView, admin: AdminView }[user.role]

  return (
    <Layout tab={tab} setTab={setTab}>
      {View && <View tab={tab} />}
      <ChatWidget />
    </Layout>
  )
}

export default App
