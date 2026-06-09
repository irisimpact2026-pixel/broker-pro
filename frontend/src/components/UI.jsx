// Composants UI réutilisables

export function Spinner() {
  return <div className="spinner" />
}

export function LoadingCenter() {
  return <div className="loading-center"><Spinner /></div>
}

export function Alert({ type = 'info', children }) {
  return <div className={`alert alert-${type}`}>{children}</div>
}

export function Badge({ status }) {
  const map = {
    actif: 'green', active: 'green', verified: 'green', paye: 'green', accepte: 'green',
    devis: 'blue', pending: 'orange', en_attente: 'orange', en_attente_signature: 'orange',
    en_instruction: 'orange', declare: 'orange',
    resilie: 'red', expire: 'red', rejected: 'red', refuse: 'red', retard: 'red',
    clos: 'grey',
  }
  const color = map[status] || 'grey'
  const labels = {
    actif: 'Actif', devis: 'Devis', en_attente_signature: 'En attente signature',
    resilie: 'Résilié', expire: 'Expiré', verified: 'Vérifié', pending: 'En attente',
    rejected: 'Rejeté', en_attente: 'En attente', paye: 'Payé', retard: 'Retard',
    annule: 'Annulé', declare: 'Déclaré', en_instruction: 'En instruction',
    accepte: 'Accepté', refuse: 'Refusé', clos: 'Clôturé',
  }
  return <span className={`badge badge-${color}`}>{labels[status] || status}</span>
}

export function Modal({ title, onClose, children }) {
  return (
    <div className="modal-overlay" onClick={(e) => e.target === e.currentTarget && onClose()}>
      <div className="modal">
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '1rem' }}>
          <h2 className="modal-title" style={{ margin: 0 }}>{title}</h2>
          <button className="btn btn-ghost btn-sm" onClick={onClose}>✕</button>
        </div>
        {children}
      </div>
    </div>
  )
}

export function WorkflowSteps({ current }) {
  const steps = [
    'Connexion', 'KYC/CIN', 'Collecte IA', 'Documents',
    'Devis', 'Paiement', 'Signature', 'Police',
  ]
  return (
    <div className="workflow-steps">
      {steps.map((label, i) => {
        const num = i + 1
        const cls = num < current ? 'done' : num === current ? 'active' : ''
        return (
          <div key={num} className={`step ${cls}`}>
            <div className="step-num">{num < current ? '✓' : num}</div>
            <div className="step-label">{label}</div>
          </div>
        )
      })}
    </div>
  )
}

export function StatCard({ value, label, color = 'blue' }) {
  return (
    <div className="stat-card">
      <div className="stat-value" style={{ color: `var(--accent-${color})` }}>{value}</div>
      <div className="stat-label">{label}</div>
    </div>
  )
}

export function EmptyState({ icon = '📭', message }) {
  return (
    <div style={{ textAlign: 'center', padding: '3rem', color: 'var(--text-muted)' }}>
      <div style={{ fontSize: '3rem', marginBottom: '1rem' }}>{icon}</div>
      <p>{message}</p>
    </div>
  )
}
