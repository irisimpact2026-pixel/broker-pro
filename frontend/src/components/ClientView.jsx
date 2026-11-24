import { useState, useRef, useEffect } from 'react'
import { useAuth } from '../contexts/AuthContext'
import { chatAPI } from '../api/index'
import { Spinner } from './UI'
import DocumentsPopup from './DocumentsPopup'
import SuiviPopup from './SuiviPopup'
import FormulaireDevis from './FormulaireDevis'
import FormulaireDevisVoyage from './FormulaireDevisVoyage'

const AGENT_LABELS = {
  agent_1: 'Conseiller',
  agent_2: 'Comparateur',
  agent_3: 'Tarification',
  agent_4: 'Documents',
  agent_5: 'Suivi',
  agent_6: 'Reporting',
}

const AGENT_COLORS = {
  agent_1: '#3b82f6',
  agent_2: '#8b5cf6',
  agent_3: '#f59e0b',
  agent_4: '#10b981',
  agent_5: '#06b6d4',
  agent_6: '#6b7280',
}

const WELCOME_MSG = {
  role: 'assistant',
  agent: 'agent_1',
  content: "Bonjour ! Je suis votre assistant BrokerPro 🛡\n\nJe peux vous aider à :\n• Trouver la meilleure assurance auto 🚗\n• Assurer un voyage à l'étranger ✈️\n• Comparer les offres du marché tunisien\n• Générer un devis personnalisé\n• Suivre vos contrats et échéances\n\nDécrivez votre besoin (véhicule ou voyage) pour commencer.",
}

function ActionCard({ action, onOpenSuivi }) {
  if (action.action === 'devis_cree') {
    return (
      <div style={{
        marginTop: '0.6rem',
        padding: '0.9rem',
        background: 'rgba(16,185,129,0.1)',
        border: '1px solid rgba(16,185,129,0.3)',
        borderRadius: '10px',
        fontSize: '0.82rem',
      }}>
        <div style={{ fontWeight: 700, color: '#34d399', marginBottom: '0.4rem' }}>✓ Devis créé</div>
        <div style={{ color: 'var(--text-secondary)', marginBottom: '0.7rem' }}>
          <strong>{action.numero_contrat}</strong> · {action.prime_annuelle} DT/an · Franchise {action.franchise} DT
        </div>
        <button className="btn btn-sm" style={{ background: '#10b981', color: '#fff', border: 'none', fontSize: '0.75rem' }} onClick={onOpenSuivi}>
          Voir dans Mon dossier →
        </button>
      </div>
    )
  }
  if (action.action === 'kyc_required') {
    return (
      <div style={{
        marginTop: '0.5rem',
        padding: '0.6rem 0.9rem',
        background: 'rgba(245,158,11,0.1)',
        border: '1px solid rgba(245,158,11,0.3)',
        borderRadius: '8px',
        fontSize: '0.82rem',
        color: '#fbbf24',
        fontWeight: 600,
      }}>
        ⚠ Identité non vérifiée — ouvrez <strong>📁 Documents</strong> pour uploader votre CIN
      </div>
    )
  }
  if (action.action === 'devis_existant') {
    return (
      <div style={{
        marginTop: '0.5rem',
        padding: '0.6rem 0.9rem',
        background: 'rgba(59,130,246,0.1)',
        border: '1px solid rgba(59,130,246,0.3)',
        borderRadius: '8px',
        fontSize: '0.82rem',
        color: '#93c5fd',
      }}>
        ℹ Devis existant : <strong>{action.numero_contrat}</strong> — consultez <strong>📊 Mon dossier</strong>
      </div>
    )
  }
  return null
}

function QuickReplies({ onSelect }) {
  const replies = [
    "Je veux assurer mon véhicule 🚗",
    "Assurer un voyage à l'étranger ✈️",
    "Comparer les offres disponibles",
    "Suivre mes contrats et échéances",
  ]
  return (
    <div style={{ display: 'flex', flexWrap: 'wrap', gap: '0.5rem', padding: '0 1.25rem', marginBottom: '0.75rem' }}>
      {replies.map((r) => (
        <button
          key={r}
          onClick={() => onSelect(r)}
          style={{
            padding: '0.4rem 0.9rem',
            borderRadius: '20px',
            border: '1px solid var(--border-color)',
            background: 'var(--bg-card)',
            color: 'var(--text-secondary)',
            fontSize: '0.78rem',
            cursor: 'pointer',
            transition: 'all 0.15s',
          }}
          onMouseEnter={(e) => { e.target.style.borderColor = 'var(--primary)'; e.target.style.color = 'var(--primary)' }}
          onMouseLeave={(e) => { e.target.style.borderColor = 'var(--border-color)'; e.target.style.color = 'var(--text-secondary)' }}
        >
          {r}
        </button>
      ))}
    </div>
  )
}

// ─── Mapping OCR → demandeDevis ──────────────────────────────────────────────

function titleCase(str) {
  if (!str) return null
  return str.split(' ').map((w) => w.charAt(0).toUpperCase() + w.slice(1).toLowerCase()).join(' ')
}

function ocnDateToIso(ddmmyyyy) {
  if (!ddmmyyyy) return null
  const parts = ddmmyyyy.split('/')
  if (parts.length !== 3) return null
  const [d, m, y] = parts
  return `${y}-${m.padStart(2, '0')}-${d.padStart(2, '0')}`
}

function calcAnneesPermis(dateDelivranceDdMmYyyy) {
  if (!dateDelivranceDdMmYyyy) return null
  const parts = dateDelivranceDdMmYyyy.split('/')
  if (parts.length !== 3) return null
  const year = parseInt(parts[2])
  if (isNaN(year)) return null
  return new Date().getFullYear() - year
}

function applyOcr(type, ocrData, prev) {
  if (!ocrData) return prev
  const next = {
    vehicule: { ...prev.vehicule },
    client: { ...prev.client },
    conducteur_principal: { ...prev.conducteur_principal },
    conducteurs_secondaires: prev.conducteurs_secondaires,
    souscription: { ...prev.souscription },
  }

  if (type === 'carte_grise') {
    const v = next.vehicule
    if (ocrData.marque_vehicule && !v.marque)
      v.marque = titleCase(ocrData.marque_vehicule)
    if (ocrData.modele_vehicule && !v.modele)
      v.modele = ocrData.modele_vehicule
    if (ocrData.annee_vehicule && !v.annee_fabrication)
      v.annee_fabrication = ocrData.annee_vehicule
    if (ocrData.immatriculation && !v.numero_immatriculation)
      v.numero_immatriculation = ocrData.immatriculation
    if (ocrData.puissance_fiscale && !v.puissance_fiscale)
      v.puissance_fiscale = ocrData.puissance_fiscale
    if (ocrData.carburant && !v.carburant)
      v.carburant = ocrData.carburant.toLowerCase()
    if (ocrData.vin && !v.numero_chassis)
      v.numero_chassis = ocrData.vin
    if (ocrData.date_mise_circulation && !v.date_premiere_mise_circulation)
      v.date_premiere_mise_circulation = ocrData.date_mise_circulation
  }

  if (type === 'cin') {
    const cl = next.client
    if (ocrData.cin_numero && !cl.cin)
      cl.cin = ocrData.cin_numero
    if (ocrData.nom && !cl.nom)
      cl.nom = titleCase(ocrData.nom)
    if (ocrData.prenom && !cl.prenom)
      cl.prenom = titleCase(ocrData.prenom)
    if (ocrData.date_naissance && !cl.date_naissance)
      cl.date_naissance = ocnDateToIso(ocrData.date_naissance)
    if (ocrData.adresse && !cl.adresse)
      cl.adresse = ocrData.adresse
    if (ocrData.metier && !cl.profession)
      cl.profession = ocrData.metier
  }

  if (type === 'permis') {
    const cp = next.conducteur_principal
    if (ocrData.date_delivrance && !cp.date_delivrance_permis)
      cp.date_delivrance_permis = ocnDateToIso(ocrData.date_delivrance)
    if (ocrData.date_delivrance && !cp.annees_permis)
      cp.annees_permis = calcAnneesPermis(ocrData.date_delivrance)
    if (ocrData.categories?.length && !cp.categorie_permis) {
      const cats = ocrData.categories
      cp.categorie_permis = cats.includes('B') ? 'B' : cats[0]
    }
  }

  return next
}

const CONDUCTEUR_SENTINELS = [null, undefined, 0, 1.0, 'aucun', 'B', false]

function mergeContexteIntoDevis(prev, contexte) {
  if (!contexte) return prev
  const next = {
    vehicule: { ...prev.vehicule },
    client: { ...prev.client },
    conducteur_principal: { ...prev.conducteur_principal },
    conducteurs_secondaires: prev.conducteurs_secondaires,
    souscription: { ...prev.souscription },
  }
  const v = contexte.vehicule || {}
  Object.entries(v).forEach(([k, val]) => {
    if (val !== null && val !== undefined && !next.vehicule[k]) next.vehicule[k] = val
  })
  const cp = contexte.conducteur_principal || {}
  Object.entries(cp).forEach(([k, val]) => {
    if (val !== null && val !== undefined && CONDUCTEUR_SENTINELS.includes(next.conducteur_principal[k]))
      next.conducteur_principal[k] = val
  })
  const so = contexte.souscription || {}
  Object.entries(so).forEach(([k, val]) => {
    if (val === null || val === undefined) return
    if (Array.isArray(val)) {
      if (!(next.souscription[k] || []).length) next.souscription[k] = val
    } else if (!next.souscription[k]) {
      next.souscription[k] = val
    }
  })
  return next
}

function buildEmptyDemandeDevis(user) {
  return {
    vehicule: {
      marque: null, modele: null, version: null,
      annee_fabrication: null, puissance_fiscale: null, puissance_reelle_kw: null,
      carrosserie: null, genre: 'VP', usage: 'perso',
      carburant: null, nombre_places: null, nombre_portes: null,
      valeur_a_neuf: null, valeur_venale: null, poids_a_vide: null,
      numero_chassis: null, numero_immatriculation: null,
      zone_circulation: null, systeme_antivol: false,
      parking_nuit: null, immatriculation_provisoire: false,
      usage_professionnel_details: null, antecedents: 0,
    },
    client: {
      type_client: 'particulier',
      civilite: null,
      nom: user?.nom || null,
      prenom: user?.prenom || null,
      cin: user?.cin_numero || null,
      date_naissance: null,
      profession: null,
      situation_familiale: null,
      adresse: user?.adresse || null,
      gouvernorat: null,
      code_postal: null,
      telephone: user?.telephone || null,
      email: user?.email || null,
    },
    conducteur_principal: {
      age: null, date_delivrance_permis: null,
      categorie_permis: 'B', annees_permis: null,
      antecedents_sinistres_5ans: 0,
      responsabilite_sinistres: 'aucun',
      coefficient_bonus_malus: 1.0,
      assureur_precedent: null,
      duree_assurance_continue_mois: null,
      resiliation_anterieure: false, motif_resiliation: null,
    },
    conducteurs_secondaires: [],
    souscription: {
      type_couverture: null,
      garanties_optionnelles_demandees: [],
      franchise_souhaitee: null,
      date_effet: null,
      duree_mois: 12,
      mode_paiement: 'annuel',
      fractionnement_prime: 1,
      assurance_precedente_jointe: false,
    },
  }
}

function buildEmptyDemandeVoyage(user) {
  return {
    voyage: {
      zone: null,
      pays_destination: null,
      date_depart: null,
      date_retour: null,
      nb_jours: null,
      nb_voyageurs: 1,
      age_voyageur_principal: null,
      motif: null,
    },
    client: {
      type_client: 'particulier',
      nom: user?.nom || null,
      prenom: user?.prenom || null,
      cin: user?.cin_numero || null,
      telephone: user?.telephone || null,
      email: user?.email || null,
    },
    souscription: {
      niveau_couverture: null,
      options: [],
      date_effet: null,
    },
  }
}

function mergeContexteIntoVoyage(prev, contexte) {
  if (!contexte) return prev
  const next = {
    voyage: { ...prev.voyage },
    client: { ...prev.client },
    souscription: { ...prev.souscription },
  }
  const vy = contexte.voyage || {}
  Object.entries(vy).forEach(([k, val]) => {
    if (val !== null && val !== undefined && !next.voyage[k]) next.voyage[k] = val
  })
  const so = contexte.souscription || {}
  if (so.niveau_couverture && !next.souscription.niveau_couverture)
    next.souscription.niveau_couverture = so.niveau_couverture
  if (Array.isArray(so.options) && so.options.length && !(next.souscription.options || []).length)
    next.souscription.options = so.options
  return next
}

export default function ClientView() {
  const { user } = useAuth()
  const [messages, setMessages] = useState([WELCOME_MSG])
  const [input, setInput] = useState('')
  const [loading, setLoading] = useState(false)
  const [conversationId, setConversationId] = useState(null)
  const [showDocs, setShowDocs] = useState(false)
  const [showSuivi, setShowSuivi] = useState(false)
  const [showFormulaire, setShowFormulaire] = useState(false)
  const [showQuick, setShowQuick] = useState(true)
  const [produit, setProduit] = useState('auto')
  const [demandeDevis, setDemandeDevis] = useState(() => buildEmptyDemandeDevis(user))
  const [demandeVoyage, setDemandeVoyage] = useState(() => buildEmptyDemandeVoyage(user))
  const [ocrToast, setOcrToast] = useState(null)
  const messagesEndRef = useRef(null)
  const inputRef = useRef(null)

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [messages])

  const send = async (text, opts = {}) => {
    const msg = (text || input).trim()
    if (!msg || loading) return
    setInput('')
    setShowQuick(false)
    setMessages((prev) => [...prev, { role: 'user', content: msg }])
    setLoading(true)
    const contexte = opts.contexte || (produit === 'voyage' ? demandeVoyage : demandeDevis)
    try {
      const { data } = await chatAPI.send({
        message: msg,
        conversation_id: conversationId,
        contexte_devis: contexte,
      })
      setConversationId(data.conversation_id)
      setMessages((prev) => [...prev, {
        role: 'assistant',
        content: data.response,
        agent: data.agent,
        model: data.model || null,
        action_result: data.action_result || null,
      }])
      // Produit détecté par l'IA (auto vs voyage) → bascule le bon formulaire
      const detecte = data.contexte_collecte?.type_produit
      if (detecte === 'auto' || detecte === 'voyage') setProduit(detecte)
      // Mise à jour du dossier depuis l'extraction du message
      if (data.contexte_collecte) {
        if (detecte === 'voyage') {
          setDemandeVoyage((prev) => mergeContexteIntoVoyage(prev, data.contexte_collecte))
        } else {
          setDemandeDevis((prev) => mergeContexteIntoDevis(prev, data.contexte_collecte))
        }
      }
    } catch {
      setMessages((prev) => [...prev, {
        role: 'assistant',
        content: 'Désolé, une erreur est survenue. Veuillez réessayer.',
        agent: 'agent_1',
      }])
    } finally {
      setLoading(false)
      inputRef.current?.focus()
    }
  }

  const handleOcrExtracted = (type, ocrData) => {
    setDemandeDevis((prev) => applyOcr(type, ocrData, prev))
    const labels = { carte_grise: 'véhicule', cin: 'identité', permis: 'permis de conduire' }
    setOcrToast(`✓ Données ${labels[type] || type} extraites automatiquement dans le formulaire`)
    setTimeout(() => setOcrToast(null), 5000)
  }

  const handleOffreSelected = (offre) => {
    const couvertureLabel = { tous_risques: 'Tous Risques', tiers_etendu: 'Tiers Étendu', tiers_simple: 'Tiers Simple' }
    const msg = `Je prends le ${offre.nom} — ${offre.prime_estimee} DT/an (${couvertureLabel[offre.couverture] || offre.couverture})`
    send(msg)
  }

  const handleOffreVoyageSelected = (offre, dossier) => {
    const niveauLabel = { essentiel: 'Essentiel', confort: 'Confort', premium: 'Premium' }
    const msg = `Je prends le ${offre.nom} — ${offre.prime_estimee} DT (${niveauLabel[offre.niveau] || offre.niveau})`
    setProduit('voyage')
    // Dossier construit par FormulaireDevisVoyage (dossierDevisVoyage) : durée comprise.
    send(msg, { contexte: dossier || demandeVoyage })
  }

  const handleKey = (e) => {
    if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); send() }
  }

  return (
    <div style={{
      display: 'flex',
      flexDirection: 'column',
      height: 'calc(100vh - 62px)',
      background: 'var(--bg-primary)',
      position: 'relative',
    }}>
      {/* ── Barre supérieure chat ─────────────────────────── */}
      <div style={{
        display: 'flex',
        alignItems: 'center',
        justifyContent: 'space-between',
        padding: '0.75rem 1.25rem',
        borderBottom: '1px solid var(--border-color)',
        background: 'var(--bg-secondary)',
        flexShrink: 0,
      }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: '0.75rem' }}>
          <div style={{
            width: '2.25rem', height: '2.25rem',
            borderRadius: '50%',
            background: 'var(--primary)',
            display: 'flex', alignItems: 'center', justifyContent: 'center',
            fontSize: '1rem', flexShrink: 0,
          }}>🤖</div>
          <div>
            <div style={{ fontWeight: 700, fontSize: '0.9rem' }}>Assistant BrokerPro</div>
            <div style={{ fontSize: '0.7rem', color: 'var(--accent-green)', display: 'flex', alignItems: 'center', gap: '0.3rem' }}>
              <span style={{ width: '6px', height: '6px', borderRadius: '50%', background: 'var(--accent-green)', display: 'inline-block' }} />
              En ligne · 7 agents IA disponibles
            </div>
          </div>
        </div>

        <div style={{ display: 'flex', gap: '0.6rem' }}>
          <button
            onClick={() => setShowDocs(true)}
            style={{
              display: 'flex', alignItems: 'center', gap: '0.4rem',
              padding: '0.45rem 0.9rem',
              borderRadius: '20px',
              border: '1px solid var(--border-color)',
              background: 'var(--bg-card)',
              color: 'var(--text-secondary)',
              fontSize: '0.8rem',
              cursor: 'pointer',
              fontWeight: 500,
              transition: 'all 0.15s',
            }}
            onMouseEnter={(e) => e.currentTarget.style.borderColor = 'var(--primary)'}
            onMouseLeave={(e) => e.currentTarget.style.borderColor = 'var(--border-color)'}
          >
            📁 <span>Documents</span>
          </button>
          <button
            onClick={() => setShowFormulaire(true)}
            style={{
              display: 'flex', alignItems: 'center', gap: '0.4rem',
              padding: '0.45rem 0.9rem',
              borderRadius: '20px',
              border: '1px solid var(--border-color)',
              background: 'var(--bg-card)',
              color: 'var(--text-secondary)',
              fontSize: '0.8rem',
              cursor: 'pointer',
              fontWeight: 500,
              transition: 'all 0.15s',
            }}
            onMouseEnter={(e) => e.currentTarget.style.borderColor = 'var(--accent-green)'}
            onMouseLeave={(e) => e.currentTarget.style.borderColor = 'var(--border-color)'}
          >
            📋 <span>Devis</span>
          </button>
          <button
            onClick={() => setShowSuivi(true)}
            style={{
              display: 'flex', alignItems: 'center', gap: '0.4rem',
              padding: '0.45rem 0.9rem',
              borderRadius: '20px',
              border: '1px solid var(--border-color)',
              background: 'var(--bg-card)',
              color: 'var(--text-secondary)',
              fontSize: '0.8rem',
              cursor: 'pointer',
              fontWeight: 500,
              transition: 'all 0.15s',
            }}
            onMouseEnter={(e) => e.currentTarget.style.borderColor = 'var(--primary)'}
            onMouseLeave={(e) => e.currentTarget.style.borderColor = 'var(--border-color)'}
          >
            📊 <span>Mon dossier</span>
          </button>
        </div>
      </div>

      {/* ── Toast OCR ────────────────────────────────────── */}
      {ocrToast && (
        <div style={{
          position: 'absolute',
          top: '70px',
          left: '50%',
          transform: 'translateX(-50%)',
          zIndex: 500,
          background: 'rgba(16,185,129,0.95)',
          color: '#fff',
          padding: '0.55rem 1.1rem',
          borderRadius: '20px',
          fontSize: '0.82rem',
          fontWeight: 600,
          boxShadow: '0 4px 12px rgba(0,0,0,0.25)',
          whiteSpace: 'nowrap',
          pointerEvents: 'none',
        }}>
          {ocrToast}
        </div>
      )}

      {/* ── Zone messages ─────────────────────────────────── */}
      <div style={{
        flex: 1,
        overflowY: 'auto',
        padding: '1.25rem 0',
        display: 'flex',
        flexDirection: 'column',
        gap: '0.25rem',
      }}>
        {messages.map((msg, i) => {
          const isUser = msg.role === 'user'
          const agentColor = AGENT_COLORS[msg.agent] || 'var(--primary)'
          return (
            <div key={i} style={{
              display: 'flex',
              flexDirection: isUser ? 'row-reverse' : 'row',
              alignItems: 'flex-end',
              gap: '0.6rem',
              padding: '0.2rem 1.25rem',
            }}>
              {/* Avatar bot */}
              {!isUser && (
                <div style={{
                  width: '1.8rem', height: '1.8rem',
                  borderRadius: '50%',
                  background: agentColor,
                  display: 'flex', alignItems: 'center', justifyContent: 'center',
                  fontSize: '0.8rem', flexShrink: 0, marginBottom: '0.1rem',
                  opacity: 0.9,
                }}>
                  🤖
                </div>
              )}

              <div style={{ maxWidth: '70%', display: 'flex', flexDirection: 'column', alignItems: isUser ? 'flex-end' : 'flex-start' }}>
                {/* Label agent */}
                {!isUser && msg.agent && (
                  <div style={{
                    fontSize: '0.65rem',
                    color: agentColor,
                    fontWeight: 600,
                    marginBottom: '0.25rem',
                    paddingLeft: '0.25rem',
                    letterSpacing: '0.03em',
                    textTransform: 'uppercase',
                  }}>
                    {AGENT_LABELS[msg.agent] || msg.agent}
                    {msg.model && <span style={{ fontWeight: 400, opacity: 0.6 }}> · {msg.model.split('/').pop()}</span>}
                  </div>
                )}

                {/* Bulle */}
                <div style={{
                  padding: '0.7rem 1rem',
                  borderRadius: isUser ? '18px 18px 4px 18px' : '18px 18px 18px 4px',
                  background: isUser ? 'var(--primary)' : 'var(--bg-card)',
                  color: isUser ? '#fff' : 'var(--text-primary)',
                  fontSize: '0.875rem',
                  lineHeight: 1.55,
                  boxShadow: '0 1px 3px rgba(0,0,0,0.12)',
                  border: isUser ? 'none' : '1px solid var(--border-color)',
                  whiteSpace: 'pre-wrap',
                  wordBreak: 'break-word',
                }}>
                  {msg.content}
                  {msg.action_result && (
                    <ActionCard action={msg.action_result} onOpenSuivi={() => setShowSuivi(true)} />
                  )}
                </div>
              </div>
            </div>
          )
        })}

        {/* Typing indicator */}
        {loading && (
          <div style={{ display: 'flex', alignItems: 'flex-end', gap: '0.6rem', padding: '0.2rem 1.25rem' }}>
            <div style={{ width: '1.8rem', height: '1.8rem', borderRadius: '50%', background: 'var(--primary)', display: 'flex', alignItems: 'center', justifyContent: 'center', fontSize: '0.8rem', flexShrink: 0 }}>🤖</div>
            <div style={{
              padding: '0.7rem 1rem',
              borderRadius: '18px 18px 18px 4px',
              background: 'var(--bg-card)',
              border: '1px solid var(--border-color)',
              display: 'flex', alignItems: 'center', gap: '0.5rem',
            }}>
              <Spinner />
              <span style={{ fontSize: '0.8rem', color: 'var(--text-muted)' }}>En train de répondre…</span>
            </div>
          </div>
        )}
        <div ref={messagesEndRef} />
      </div>

      {/* ── Réponses rapides ──────────────────────────────── */}
      {showQuick && <QuickReplies onSelect={send} />}

      {/* ── Barre de saisie ───────────────────────────────── */}
      <div style={{
        padding: '0.75rem 1.25rem',
        borderTop: '1px solid var(--border-color)',
        background: 'var(--bg-secondary)',
        display: 'flex',
        alignItems: 'flex-end',
        gap: '0.6rem',
        flexShrink: 0,
      }}>
        {/* Bouton Documents (icône) */}
        <button
          title="Documents & KYC"
          onClick={() => setShowDocs(true)}
          style={{
            width: '2.4rem', height: '2.4rem',
            borderRadius: '50%',
            border: '1px solid var(--border-color)',
            background: 'var(--bg-card)',
            cursor: 'pointer',
            fontSize: '1rem',
            display: 'flex', alignItems: 'center', justifyContent: 'center',
            flexShrink: 0, transition: 'all 0.15s',
          }}
          onMouseEnter={(e) => e.currentTarget.style.borderColor = 'var(--primary)'}
          onMouseLeave={(e) => e.currentTarget.style.borderColor = 'var(--border-color)'}
        >
          📎
        </button>

        {/* Bouton Formulaire devis */}
        <button
          title="Formulaire de devis complet"
          onClick={() => setShowFormulaire(true)}
          style={{
            width: '2.4rem', height: '2.4rem',
            borderRadius: '50%',
            border: '1px solid var(--border-color)',
            background: 'var(--bg-card)',
            cursor: 'pointer',
            fontSize: '1rem',
            display: 'flex', alignItems: 'center', justifyContent: 'center',
            flexShrink: 0, transition: 'all 0.15s',
          }}
          onMouseEnter={(e) => e.currentTarget.style.borderColor = 'var(--accent-green)'}
          onMouseLeave={(e) => e.currentTarget.style.borderColor = 'var(--border-color)'}
        >
          📋
        </button>

        {/* Bouton Suivi (icône) */}
        <button
          title="Mon dossier"
          onClick={() => setShowSuivi(true)}
          style={{
            width: '2.4rem', height: '2.4rem',
            borderRadius: '50%',
            border: '1px solid var(--border-color)',
            background: 'var(--bg-card)',
            cursor: 'pointer',
            fontSize: '1rem',
            display: 'flex', alignItems: 'center', justifyContent: 'center',
            flexShrink: 0, transition: 'all 0.15s',
          }}
          onMouseEnter={(e) => e.currentTarget.style.borderColor = 'var(--primary)'}
          onMouseLeave={(e) => e.currentTarget.style.borderColor = 'var(--border-color)'}
        >
          📊
        </button>

        {/* Champ de saisie */}
        <textarea
          ref={inputRef}
          value={input}
          onChange={(e) => {
            setInput(e.target.value)
            e.target.style.height = 'auto'
            e.target.style.height = Math.min(e.target.scrollHeight, 120) + 'px'
          }}
          onKeyDown={handleKey}
          placeholder="Décrivez votre besoin ou posez une question…"
          disabled={loading}
          rows={1}
          style={{
            flex: 1,
            resize: 'none',
            border: '1px solid var(--border-color)',
            borderRadius: '22px',
            padding: '0.6rem 1rem',
            background: 'var(--bg-card)',
            color: 'var(--text-primary)',
            fontSize: '0.875rem',
            outline: 'none',
            fontFamily: 'inherit',
            lineHeight: 1.5,
            overflowY: 'auto',
            maxHeight: '120px',
            transition: 'border-color 0.15s',
          }}
          onFocus={(e) => e.target.style.borderColor = 'var(--primary)'}
          onBlur={(e) => e.target.style.borderColor = 'var(--border-color)'}
        />

        {/* Bouton Envoyer */}
        <button
          onClick={() => send()}
          disabled={loading || !input.trim()}
          style={{
            width: '2.4rem', height: '2.4rem',
            borderRadius: '50%',
            border: 'none',
            background: input.trim() && !loading ? 'var(--primary)' : 'var(--border-color)',
            color: '#fff',
            cursor: input.trim() && !loading ? 'pointer' : 'default',
            fontSize: '1rem',
            display: 'flex', alignItems: 'center', justifyContent: 'center',
            flexShrink: 0,
            transition: 'all 0.15s',
          }}
        >
          ➤
        </button>
      </div>

      {/* ── Popups ───────────────────────────────────────── */}
      {showDocs && <DocumentsPopup onClose={() => setShowDocs(false)} user={user} onOcrExtracted={handleOcrExtracted} />}
      {showSuivi && <SuiviPopup onClose={() => setShowSuivi(false)} user={user} />}
      {showFormulaire && produit === 'voyage' && (
        <FormulaireDevisVoyage
          onClose={() => setShowFormulaire(false)}
          user={user}
          demandeVoyage={demandeVoyage}
          onChange={setDemandeVoyage}
          onOffreSelected={handleOffreVoyageSelected}
        />
      )}
      {showFormulaire && produit !== 'voyage' && (
        <FormulaireDevis
          onClose={() => setShowFormulaire(false)}
          user={user}
          demandeDevis={demandeDevis}
          onChange={setDemandeDevis}
          onOffreSelected={handleOffreSelected}
        />
      )}
    </div>
  )
}
