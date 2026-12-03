import { useAuth } from '../contexts/AuthContext'

const ROLE_LABELS = { admin: 'Administrateur', conseiller: 'Conseiller', client: 'Client' }

export default function Layout({ children, tab, setTab }) {
  const { user, logout, theme, toggleTheme } = useAuth()

  const navItems = {
    client: [
      { id: 'dashboard', label: '🏠 Tableau de bord' },
      { id: 'contrats', label: '📋 Mes contrats' },
      { id: 'documents', label: '📁 Documents' },
      { id: 'alertes', label: '🔔 Alertes' },
    ],
    conseiller: [
      { id: 'dashboard', label: '🏠 Tableau de bord' },
      { id: 'clients', label: '👥 Mes clients' },
      { id: 'contrats', label: '📋 Contrats' },
    ],
    admin: [
      { id: 'dashboard', label: '🏠 Tableau de bord' },
      { id: 'users', label: '👥 Utilisateurs' },
      { id: 'offres', label: '🏢 Offres & Compagnies' },
      { id: 'contrats', label: '📋 Contrats' },
    ],
  }

  const items = navItems[user?.role] || []

  return (
    <div className="app-shell">
      <header className="header">
        <a className="header-logo" href="#">BrokerPro</a>
        {user?.role !== 'client' && (
          <nav className="header-nav">
            {items.map((item) => (
              <span
                key={item.id}
                className={`nav-link${tab === item.id ? ' active' : ''}`}
                onClick={() => setTab(item.id)}
              >
                {item.label}
              </span>
            ))}
          </nav>
        )}
        <div style={{ display: 'flex', gap: '1rem', alignItems: 'center' }}>
          <span style={{ fontSize: '0.8rem', color: 'var(--text-muted)' }}>
            {user?.prenom} · <strong>{ROLE_LABELS[user?.role]}</strong>
          </span>
          <button className="btn btn-ghost btn-sm" onClick={toggleTheme} title="Changer le thème">
            {theme === 'dark' ? '☀️' : '🌙'}
          </button>
          <button className="btn btn-ghost btn-sm" onClick={logout}>Déconnexion</button>
        </div>
      </header>
      <main className="main-content" style={user?.role === 'client' ? { padding: 0, overflow: 'hidden' } : {}}>
        {children}
      </main>
    </div>
  )
}
