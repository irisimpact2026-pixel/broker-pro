import { useState, useRef, useEffect } from 'react'
import { chatAPI } from '../api/index'
import { Spinner } from './UI'

const AGENT_LABELS = {
  agent_1: 'Conseiller',
  agent_2: 'Comparateur',
  agent_3: 'Tarification',
  agent_4: 'Documents',
  agent_5: 'Suivi',
  agent_6: 'Sinistre',
  agent_7: 'Reporting',
}

export default function ChatWidget() {
  const [open, setOpen] = useState(false)
  const [messages, setMessages] = useState([
    { role: 'assistant', content: 'Bonjour ! Je suis votre assistant BrokerPro. Comment puis-je vous aider aujourd\'hui ?', agent: 'agent_1' }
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
                  <div className="msg-agent-label">{AGENT_LABELS[msg.agent] || msg.agent}</div>
                )}
                <div style={{ whiteSpace: 'pre-wrap' }}>{msg.content}</div>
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
              placeholder="Écrivez votre message..."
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
