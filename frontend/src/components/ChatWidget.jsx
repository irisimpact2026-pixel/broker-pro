import { useState, useRef, useEffect } from 'react'
import { chatAPI } from '../api/index'
import { Spinner } from './UI'
import TexteChat from './TexteChat'

const AGENT_LABELS = {
  agent_1: 'Conseiller',
  agent_2: 'Comparateur',
  agent_3: 'Tarification',
  agent_4: 'Documents',
  agent_5: 'Suivi',
  agent_6: 'Reporting',
  hors_sujet: 'Assistant',
}

function ActionCard({ action, onGoToContrats }) {
  if (action.action === 'devis_cree') {
    return (
      <div style={{
        marginTop: '0.5rem',
        padding: '0.75rem',
        background: 'rgba(16,185,129,0.12)',
        border: '1px solid rgba(16,185,129,0.35)',
        borderRadius: '8px',
        fontSize: '0.8rem',
      }}>
        <div style={{ fontWeight: 700, color: '#34d399', marginBottom: '0.4rem' }}>Devis créé</div>
        <div style={{ color: 'var(--text-secondary)', marginBottom: '0.6rem' }}>
          {action.numero_contrat} · {action.prime_annuelle} DT/an · Franchise {action.franchise} DT
        </div>
        <button
          className="btn btn-success btn-sm"
          onClick={onGoToContrats}
          style={{ fontSize: '0.75rem' }}
        >
          Voir mes contrats →
        </button>
      </div>
    )
  }
  if (action.action === 'kyc_required') {
    return (
      <div style={{
        marginTop: '0.5rem',
        padding: '0.6rem 0.75rem',
        background: 'rgba(245,158,11,0.12)',
        border: '1px solid rgba(245,158,11,0.35)',
        borderRadius: '8px',
        fontSize: '0.8rem',
        color: '#fbbf24',
        fontWeight: 600,
      }}>
        Identité non vérifiée — uploadez votre CIN dans Documents
      </div>
    )
  }
  return null
}

export default function ChatWidget({ onNavigate }) {
  const [open, setOpen] = useState(false)
  const [messages, setMessages] = useState([
    {
      role: 'assistant',
      content: 'Bonjour ! Je suis l’assistant BrokerPro. Je suis un assistant automatisé (IA) ; un conseiller valide les étapes importantes. Décrivez-moi votre véhicule et le type d\'assurance souhaité, je vous propose les meilleures offres.',
      agent: 'agent_1',
    }
  ])
  const [input, setInput] = useState('')
  const [loading, setLoading] = useState(false)
  const [conversationId, setConversationId] = useState(null)
  const messagesEndRef = useRef(null)

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [messages])

  const send = async () => {
    if (!input.trim() || loading) return
    const text = input.trim()
    setInput('')
    setMessages((prev) => [...prev, { role: 'user', content: text }])
    setLoading(true)
    try {
      const { data } = await chatAPI.send({ message: text, conversation_id: conversationId })
      setConversationId(data.conversation_id)
      setMessages((prev) => [...prev, {
        role: 'assistant',
        content: data.response,
        agent: data.agent,
        model: data.model || null,
        action_result: data.action_result || null,
      }])
    } catch (err) {
      setMessages((prev) => [...prev, {
        role: 'assistant',
        content: 'Désolé, une erreur est survenue. Veuillez réessayer.',
        agent: 'agent_1',
      }])
    } finally {
      setLoading(false)
    }
  }

  const handleKey = (e) => {
    if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); send() }
  }

  const goToContrats = () => {
    setOpen(false)
    if (onNavigate) onNavigate('contrats')
  }

  return (
    <div className="chat-widget">
      {open && (
        <div className="chat-panel">
          <div className="chat-header">
            <span>🤖 Assistant BrokerPro</span>
            <button
              onClick={() => setOpen(false)}
              style={{ background: 'none', border: 'none', color: 'white', cursor: 'pointer', fontSize: '1.1rem' }}
            >✕</button>
          </div>
          <div className="chat-messages">
            {messages.map((msg, i) => (
              <div key={i} className={`msg msg-${msg.role}`}>
                {msg.role === 'assistant' && msg.agent && (
                  <div className="msg-agent-label">
                    {AGENT_LABELS[msg.agent] || msg.agent}
                    {msg.model && (
                      <span style={{ marginLeft: '0.4rem', fontWeight: 400, opacity: 0.6, fontSize: '0.7rem' }}>
                        · {msg.model.split('/').pop()}
                      </span>
                    )}
                  </div>
                )}
                <div style={{ whiteSpace: 'pre-wrap' }}>
                  {msg.role === 'user' ? msg.content : <TexteChat texte={msg.content} />}
                </div>
                {msg.action_result && (
                  <ActionCard action={msg.action_result} onGoToContrats={goToContrats} />
                )}
              </div>
            ))}
            {loading && (
              <div className="msg msg-assistant">
                <div style={{ display: 'flex', gap: '4px', alignItems: 'center' }}>
                  <Spinner /> <span style={{ fontSize: '0.8rem', color: 'var(--text-muted)' }}>En train de répondre...</span>
                </div>
              </div>
            )}
            <div ref={messagesEndRef} />
          </div>
          <div className="chat-input-bar">
            <input
              value={input}
              onChange={(e) => setInput(e.target.value)}
              onKeyDown={handleKey}
              placeholder="Ex : Je prends le Standard..."
              disabled={loading}
            />
            <button className="btn btn-primary btn-sm" onClick={send} disabled={loading || !input.trim()}>
              ➤
            </button>
          </div>
        </div>
      )}
      <button className="chat-toggle-btn" onClick={() => setOpen((o) => !o)}>
        {open ? '✕' : '💬'}
      </button>
    </div>
  )
}
