import { useState } from 'react'
import { tarificationAPI } from '../api/index'

const TABS = [
  { id: 'vehicule', label: '🚗 Véhicule', required: ['marque', 'modele', 'annee_fabrication', 'puissance_fiscale'] },
  { id: 'conducteur', label: '👤 Conducteur', required: ['age', 'annees_permis'] },
  { id: 'client', label: '🪪 Client', required: [] },
  { id: 'souscription', label: '📋 Souscription', required: ['type_couverture'] },
]

const GOUVERNORATS = [
  'Tunis', 'Ariana', 'Ben Arous', 'Manouba', 'Nabeul', 'Zaghouan', 'Bizerte',
  'Béja', 'Jendouba', 'Le Kef', 'Siliana', 'Sousse', 'Monastir', 'Mahdia',
  'Sfax', 'Kairouan', 'Kasserine', 'Sidi Bouzid', 'Gabès', 'Medenine',
  'Tataouine', 'Gafsa', 'Tozeur', 'Kébili',
]

const GARANTIES_OPTIONS = [
  { id: 'assistance_route', label: 'Assistance routière' },
  { id: 'protection_juridique', label: 'Protection juridique' },
  { id: 'bris_de_glace', label: 'Bris de glace' },
  { id: 'conducteur_exclusif', label: 'Conducteur exclusif' },
  { id: 'catastrophes_naturelles', label: 'Catastrophes naturelles' },
  { id: 'vehicule_pret', label: 'Véhicule de prêt' },
]

function Field({ label, required, children }) {
  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: '0.3rem' }}>
      <label style={{ fontSize: '0.72rem', color: 'var(--text-muted)', fontWeight: 600, textTransform: 'uppercase', letterSpacing: '0.04em' }}>
        {label}{required && <span style={{ color: 'var(--accent-red)', marginLeft: '2px' }}>*</span>}
      </label>
      {children}
    </div>
  )
}

const inputStyle = {
  width: '100%',
  padding: '0.5rem 0.65rem',
  background: 'var(--bg-card)',
  border: '1px solid var(--border-color)',
  borderRadius: '7px',
  color: 'var(--text-primary)',
  fontSize: '0.83rem',
  boxSizing: 'border-box',
  outline: 'none',
}

const selectStyle = { ...inputStyle }

function OffreCard({ offre, onSelect }) {
  const couvertureLabel = {
    tous_risques: 'Tous Risques',
    tiers_etendu: 'Tiers Étendu',
    tiers_simple: 'Tiers Simple',
  }
  const couvertureColor = {
    tous_risques: '#10b981',
    tiers_etendu: '#3b82f6',
    tiers_simple: '#8b5cf6',
  }
  const color = couvertureColor[offre.couverture] || 'var(--primary)'

  return (
    <div style={{
      background: 'var(--bg-card)',
      borderRadius: '10px',
      padding: '0.85rem 1rem',
      border: `1px solid ${color}40`,
      borderLeft: `3px solid ${color}`,
      display: 'flex',
      flexDirection: 'column',
      gap: '0.4rem',
    }}>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start' }}>
        <div>
          <div style={{ fontWeight: 700, fontSize: '0.88rem' }}>{offre.nom}</div>
          <div style={{ fontSize: '0.72rem', color: 'var(--text-muted)' }}>{offre.compagnie}</div>
        </div>
        <div style={{ textAlign: 'right' }}>
          <div style={{ fontWeight: 800, fontSize: '1.05rem', color }}>
            {offre.prime_estimee} DT
          </div>
          <div style={{ fontSize: '0.68rem', color: 'var(--text-muted)' }}>/ an</div>
        </div>
      </div>
      <div style={{ display: 'flex', gap: '0.5rem', flexWrap: 'wrap', alignItems: 'center' }}>
        <span style={{ fontSize: '0.65rem', background: `${color}18`, color, padding: '2px 8px', borderRadius: '20px', fontWeight: 700 }}>
          {couvertureLabel[offre.couverture] || offre.couverture}
        </span>
        <span style={{ fontSize: '0.7rem', color: 'var(--text-muted)' }}>
          Franchise {offre.franchise} DT
        </span>
        {offre.garanties?.slice(0, 2).map((g, i) => (
          <span key={i} style={{ fontSize: '0.65rem', color: 'var(--text-muted)', background: 'var(--bg-secondary)', padding: '2px 6px', borderRadius: '4px' }}>
            {g}
          </span>
        ))}
      </div>
      <button
        className="btn btn-sm"
        onClick={() => onSelect(offre)}
        style={{ marginTop: '0.25rem', background: color, color: '#fff', border: 'none', fontSize: '0.75rem', alignSelf: 'flex-start' }}
      >
        Je prends cette offre →
      </button>
    </div>
  )
}

export default function FormulaireDevis({ onClose, user, demandeDevis, onChange, onOffreSelected }) {
  const [activeTab, setActiveTab] = useState('vehicule')
  const [loading, setLoading] = useState(false)
  const [offres, setOffres] = useState(null)
  const [scoreRisque, setScoreRisque] = useState(null)
  const [error, setError] = useState(null)

  const set = (section, field, value) => {
    onChange({
      ...demandeDevis,
      [section]: { ...demandeDevis[section], [field]: value },
    })
  }

  const toggleGarantie = (id) => {
    const curr = demandeDevis.souscription.garanties_optionnelles_demandees || []
    const next = curr.includes(id) ? curr.filter((g) => g !== id) : [...curr, id]
    set('souscription', 'garanties_optionnelles_demandees', next)
  }

  const completionCount = () => {
    let filled = 0, total = 0
    const v = demandeDevis.vehicule
    const c = demandeDevis.conducteur_principal
    const s = demandeDevis.souscription
    const required = [
      v.marque, v.modele, v.annee_fabrication, v.puissance_fiscale, v.usage,
      v.carburant, v.valeur_venale, v.zone_circulation,
      c.age, c.annees_permis, c.antecedents_sinistres_5ans !== undefined,
      c.coefficient_bonus_malus,
      s.type_couverture,
    ]
    required.forEach((f) => {
      total++
      if (f !== null && f !== undefined && f !== '') filled++
    })
    return { filled, total, pct: Math.round((filled / total) * 100) }
  }

  const handleCalculer = async () => {
    setLoading(true)
    setError(null)
    try {
      const { data } = await tarificationAPI.devisComplet(demandeDevis)
      setOffres(data.offres)
      setScoreRisque(data.score_risque)
      setActiveTab('resultats')
    } catch (e) {
      setError('Erreur lors du calcul. Vérifiez les données saisies.')
    } finally {
      setLoading(false)
    }
  }

  const { filled, total, pct } = completionCount()
  const v = demandeDevis.vehicule
  const c = demandeDevis.conducteur_principal
  const cl = demandeDevis.client
  const s = demandeDevis.souscription

  const missingVehicule = !(v.marque && v.modele && v.annee_fabrication && v.puissance_fiscale)
  const missingConducteur = !(c.age && c.annees_permis)
  const missingSouscription = !s.type_couverture
  const canCalculer = !missingVehicule && !missingConducteur && !missingSouscription
  const missingTabs = [
    missingVehicule && { id: 'vehicule', label: '🚗 Véhicule' },
    missingConducteur && { id: 'conducteur', label: '👤 Conducteur' },
    missingSouscription && { id: 'souscription', label: '📋 Souscription' },
  ].filter(Boolean)

  const tabs = [
    ...TABS,
    ...(offres ? [{ id: 'resultats', label: `✨ Offres (${offres.length})`, required: [] }] : []),
  ]

  return (
    <div
      onClick={(e) => e.target === e.currentTarget && onClose()}
      style={{
        position: 'fixed', inset: 0, zIndex: 1000,
        background: 'rgba(0,0,0,0.55)',
        display: 'flex', alignItems: 'flex-end', justifyContent: 'flex-end',
        padding: '1rem',
      }}
    >
      <div style={{
        background: 'var(--bg-secondary)',
        border: '1px solid var(--border-color)',
        borderRadius: '16px',
        width: '520px',
        maxHeight: '90vh',
        display: 'flex',
        flexDirection: 'column',
        boxShadow: 'var(--shadow-card-hover)',
        overflow: 'hidden',
      }}>
        {/* Header */}
        <div style={{
          padding: '1rem 1.25rem 0.75rem',
          borderBottom: '1px solid var(--border-color)',
          flexShrink: 0,
        }}>
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start' }}>
            <div>
              <div style={{ fontWeight: 700, fontSize: '0.95rem' }}>📋 Formulaire de devis</div>
              <div style={{ fontSize: '0.72rem', color: 'var(--text-muted)', marginTop: '0.1rem' }}>
                {filled}/{total} champs remplis
              </div>
            </div>
            <button
              onClick={onClose}
              style={{ background: 'none', border: 'none', color: 'var(--text-muted)', cursor: 'pointer', fontSize: '1.1rem' }}
            >✕</button>
          </div>
          {/* Progress bar */}
          <div style={{ marginTop: '0.6rem', height: '4px', background: 'var(--border-color)', borderRadius: '2px', overflow: 'hidden' }}>
            <div style={{
              height: '100%',
              width: `${pct}%`,
              background: pct >= 80 ? 'var(--accent-green)' : pct >= 50 ? 'var(--accent-orange)' : 'var(--primary)',
              borderRadius: '2px',
              transition: 'width 0.3s',
            }} />
          </div>
        </div>

        {/* Tabs */}
        <div style={{ display: 'flex', borderBottom: '1px solid var(--border-color)', flexShrink: 0, overflowX: 'auto' }}>
          {tabs.map((t) => (
            <button
              key={t.id}
              onClick={() => setActiveTab(t.id)}
              style={{
                flexShrink: 0,
                padding: '0.6rem 0.9rem',
                background: 'none',
                border: 'none',
                borderBottom: activeTab === t.id ? '2px solid var(--primary)' : '2px solid transparent',
                color: activeTab === t.id ? 'var(--primary)' : 'var(--text-muted)',
                cursor: 'pointer',
                fontWeight: activeTab === t.id ? 600 : 400,
                fontSize: '0.78rem',
                whiteSpace: 'nowrap',
              }}
            >
              {t.label}
            </button>
          ))}
        </div>

        {/* Content */}
        <div style={{ flex: 1, overflowY: 'auto', padding: '1.1rem' }}>

          {/* TAB VÉHICULE */}
          {activeTab === 'vehicule' && (
            <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '0.75rem' }}>
              <Field label="Marque" required>
                <input style={inputStyle} value={v.marque || ''} onChange={(e) => set('vehicule', 'marque', e.target.value)} placeholder="Ex: Volkswagen" />
              </Field>
              <Field label="Modèle" required>
                <input style={inputStyle} value={v.modele || ''} onChange={(e) => set('vehicule', 'modele', e.target.value)} placeholder="Ex: Golf" />
              </Field>
              <Field label="Version">
                <input style={inputStyle} value={v.version || ''} onChange={(e) => set('vehicule', 'version', e.target.value)} placeholder="Ex: 1.6 TDI Confortline" />
              </Field>
              <Field label="Année fabrication" required>
                <input style={inputStyle} type="number" value={v.annee_fabrication || ''} onChange={(e) => set('vehicule', 'annee_fabrication', parseInt(e.target.value) || null)} placeholder="Ex: 2019" min="1970" max="2026" />
              </Field>
              <Field label="Puissance fiscale (CV)" required>
                <input style={inputStyle} type="number" value={v.puissance_fiscale || ''} onChange={(e) => set('vehicule', 'puissance_fiscale', parseInt(e.target.value) || null)} placeholder="Ex: 7" min="1" max="30" />
              </Field>
              <Field label="Puissance réelle (kW)">
                <input style={inputStyle} type="number" value={v.puissance_reelle_kw || ''} onChange={(e) => set('vehicule', 'puissance_reelle_kw', parseInt(e.target.value) || null)} placeholder="Ex: 85" />
              </Field>
              <Field label="Carburant">
                <select style={selectStyle} value={v.carburant || ''} onChange={(e) => set('vehicule', 'carburant', e.target.value)}>
                  <option value="">Sélectionner</option>
                  <option value="essence">Essence</option>
                  <option value="diesel">Diesel</option>
                  <option value="hybride">Hybride</option>
                  <option value="electrique">Électrique</option>
                  <option value="gpl">GPL</option>
                </select>
              </Field>
              <Field label="Carrosserie">
                <select style={selectStyle} value={v.carrosserie || ''} onChange={(e) => set('vehicule', 'carrosserie', e.target.value)}>
                  <option value="">Sélectionner</option>
                  <option value="berline">Berline</option>
                  <option value="suv">SUV / 4x4</option>
                  <option value="break">Break</option>
                  <option value="citadine">Citadine</option>
                  <option value="utilitaire">Utilitaire</option>
                  <option value="cabriolet">Cabriolet</option>
                  <option value="coupe">Coupé</option>
                </select>
              </Field>
              <Field label="Usage" required>
                <select style={selectStyle} value={v.usage} onChange={(e) => set('vehicule', 'usage', e.target.value)}>
                  <option value="perso">Personnel</option>
                  <option value="commercial">Commercial / Professionnel</option>
                </select>
              </Field>
              <Field label="Nombre de places">
                <input style={inputStyle} type="number" value={v.nombre_places || ''} onChange={(e) => set('vehicule', 'nombre_places', parseInt(e.target.value) || null)} placeholder="5" min="2" max="9" />
              </Field>
              <Field label="Valeur à neuf (DT)">
                <input style={inputStyle} type="number" value={v.valeur_a_neuf || ''} onChange={(e) => set('vehicule', 'valeur_a_neuf', parseFloat(e.target.value) || null)} placeholder="Ex: 75000" />
              </Field>
              <Field label="Valeur vénale (DT)">
                <input style={inputStyle} type="number" value={v.valeur_venale || ''} onChange={(e) => set('vehicule', 'valeur_venale', parseFloat(e.target.value) || null)} placeholder="Ex: 52000" />
              </Field>
              <Field label="N° immatriculation">
                <input style={inputStyle} value={v.numero_immatriculation || ''} onChange={(e) => set('vehicule', 'numero_immatriculation', e.target.value)} placeholder="Ex: 123 TUN 1234" />
              </Field>
              <Field label="N° châssis">
                <input style={inputStyle} value={v.numero_chassis || ''} onChange={(e) => set('vehicule', 'numero_chassis', e.target.value)} placeholder="Ex: WVWZZZ1K..." />
              </Field>
              <Field label="Zone de circulation">
                <select style={selectStyle} value={v.zone_circulation || ''} onChange={(e) => set('vehicule', 'zone_circulation', e.target.value)}>
                  <option value="">Sélectionner</option>
                  <option value="tunis">Tunis ville</option>
                  <option value="grand_tunis">Grand Tunis</option>
                  <option value="interieur">Intérieur du pays</option>
                  <option value="national">National (tout le pays)</option>
                </select>
              </Field>
              <Field label="Parking nuit">
                <select style={selectStyle} value={v.parking_nuit || ''} onChange={(e) => set('vehicule', 'parking_nuit', e.target.value)}>
                  <option value="">Sélectionner</option>
                  <option value="garage">Garage privé</option>
                  <option value="parking_prive">Parking sécurisé</option>
                  <option value="parking_public">Parking public</option>
                  <option value="rue">Rue / Voie publique</option>
                </select>
              </Field>
              <div style={{ gridColumn: '1 / -1', display: 'flex', alignItems: 'center', gap: '0.5rem', padding: '0.4rem 0' }}>
                <input
                  type="checkbox"
                  id="antivol"
                  checked={v.systeme_antivol}
                  onChange={(e) => set('vehicule', 'systeme_antivol', e.target.checked)}
                  style={{ width: '1rem', height: '1rem', cursor: 'pointer' }}
                />
                <label htmlFor="antivol" style={{ fontSize: '0.82rem', cursor: 'pointer' }}>Système antivol installé</label>
              </div>
            </div>
          )}

          {/* TAB CONDUCTEUR */}
          {activeTab === 'conducteur' && (
            <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '0.75rem' }}>
              <Field label="Âge du conducteur" required>
                <input style={inputStyle} type="number" value={c.age || ''} onChange={(e) => set('conducteur_principal', 'age', parseInt(e.target.value) || null)} placeholder="Ex: 35" min="18" max="90" />
              </Field>
              <Field label="Années de permis" required>
                <input style={inputStyle} type="number" value={c.annees_permis || ''} onChange={(e) => set('conducteur_principal', 'annees_permis', parseInt(e.target.value) || null)} placeholder="Ex: 10" min="0" max="60" />
              </Field>
              <Field label="Date délivrance permis">
                <input style={inputStyle} type="date" value={c.date_delivrance_permis || ''} onChange={(e) => set('conducteur_principal', 'date_delivrance_permis', e.target.value)} />
              </Field>
              <Field label="Catégorie permis">
                <select style={selectStyle} value={c.categorie_permis} onChange={(e) => set('conducteur_principal', 'categorie_permis', e.target.value)}>
                  <option value="A">A (moto)</option>
                  <option value="B">B (voiture)</option>
                  <option value="C">C (poids lourd)</option>
                  <option value="D">D (transport de personnes)</option>
                </select>
              </Field>
              <Field label="Sinistres sur 5 ans (0-5)" required>
                <select style={selectStyle} value={c.antecedents_sinistres_5ans} onChange={(e) => set('conducteur_principal', 'antecedents_sinistres_5ans', parseInt(e.target.value))}>
                  {[0, 1, 2, 3, 4, 5].map((n) => (
                    <option key={n} value={n}>{n} sinistre{n > 1 ? 's' : ''}</option>
                  ))}
                </select>
              </Field>
              <Field label="Responsabilité sinistres">
                <select style={selectStyle} value={c.responsabilite_sinistres} onChange={(e) => set('conducteur_principal', 'responsabilite_sinistres', e.target.value)}>
                  <option value="aucun">Aucun sinistre</option>
                  <option value="partiel">Responsabilité partielle</option>
                  <option value="total">Responsabilité totale</option>
                </select>
              </Field>
              <Field label="Coefficient Bonus-Malus">
                <input
                  style={inputStyle}
                  type="number"
                  step="0.01"
                  value={c.coefficient_bonus_malus}
                  onChange={(e) => set('conducteur_principal', 'coefficient_bonus_malus', parseFloat(e.target.value) || 1.0)}
                  placeholder="Ex: 0.80"
                  min="0.50"
                  max="3.50"
                />
              </Field>
              <Field label="Compagnie précédente">
                <input style={inputStyle} value={c.assureur_precedent || ''} onChange={(e) => set('conducteur_principal', 'assureur_precedent', e.target.value)} placeholder="Ex: STAR, GAT, Maghrebia..." />
              </Field>
              <Field label="Durée assurance continue (mois)">
                <input style={inputStyle} type="number" value={c.duree_assurance_continue_mois || ''} onChange={(e) => set('conducteur_principal', 'duree_assurance_continue_mois', parseInt(e.target.value) || null)} placeholder="Ex: 60" />
              </Field>
              <div style={{ gridColumn: '1 / -1' }}>
                <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem', padding: '0.4rem 0' }}>
                  <input
                    type="checkbox"
                    id="resiliation"
                    checked={c.resiliation_anterieure}
                    onChange={(e) => set('conducteur_principal', 'resiliation_anterieure', e.target.checked)}
                    style={{ width: '1rem', height: '1rem', cursor: 'pointer' }}
                  />
                  <label htmlFor="resiliation" style={{ fontSize: '0.82rem', cursor: 'pointer' }}>Résiliation antérieure par l'assureur</label>
                </div>
                {c.resiliation_anterieure && (
                  <Field label="Motif de résiliation">
                    <select style={{ ...selectStyle, marginTop: '0.5rem' }} value={c.motif_resiliation || ''} onChange={(e) => set('conducteur_principal', 'motif_resiliation', e.target.value)}>
                      <option value="">Sélectionner</option>
                      <option value="non_paiement">Non-paiement</option>
                      <option value="aggravation_risque">Aggravation du risque</option>
                      <option value="sinistralite">Sinistralité excessive</option>
                    </select>
                  </Field>
                )}
              </div>
            </div>
          )}

          {/* TAB CLIENT */}
          {activeTab === 'client' && (
            <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '0.75rem' }}>
              <Field label="Civilité">
                <select style={selectStyle} value={cl.civilite || ''} onChange={(e) => set('client', 'civilite', e.target.value)}>
                  <option value="">Sélectionner</option>
                  <option value="M">M.</option>
                  <option value="Mme">Mme</option>
                </select>
              </Field>
              <Field label="Type de client">
                <select style={selectStyle} value={cl.type_client} onChange={(e) => set('client', 'type_client', e.target.value)}>
                  <option value="particulier">Particulier</option>
                  <option value="professionnel">Professionnel</option>
                </select>
              </Field>
              <Field label="Nom">
                <input style={inputStyle} value={cl.nom || ''} onChange={(e) => set('client', 'nom', e.target.value)} placeholder="Nom de famille" />
              </Field>
              <Field label="Prénom">
                <input style={inputStyle} value={cl.prenom || ''} onChange={(e) => set('client', 'prenom', e.target.value)} placeholder="Prénom" />
              </Field>
              <Field label="CIN">
                <input style={inputStyle} value={cl.cin || ''} onChange={(e) => set('client', 'cin', e.target.value)} placeholder="Ex: 01234567" maxLength={8} />
              </Field>
              <Field label="Date de naissance">
                <input style={inputStyle} type="date" value={cl.date_naissance || ''} onChange={(e) => set('client', 'date_naissance', e.target.value)} />
              </Field>
              <Field label="Profession">
                <input style={inputStyle} value={cl.profession || ''} onChange={(e) => set('client', 'profession', e.target.value)} placeholder="Ex: Ingénieur, Médecin..." />
              </Field>
              <Field label="Situation familiale">
                <select style={selectStyle} value={cl.situation_familiale || ''} onChange={(e) => set('client', 'situation_familiale', e.target.value)}>
                  <option value="">Sélectionner</option>
                  <option value="celibataire">Célibataire</option>
                  <option value="marie">Marié(e)</option>
                  <option value="divorce">Divorcé(e)</option>
                  <option value="veuf">Veuf/Veuve</option>
                </select>
              </Field>
              <Field label="Gouvernorat">
                <select style={selectStyle} value={cl.gouvernorat || ''} onChange={(e) => set('client', 'gouvernorat', e.target.value)}>
                  <option value="">Sélectionner</option>
                  {GOUVERNORATS.map((g) => <option key={g} value={g}>{g}</option>)}
                </select>
              </Field>
              <Field label="Code postal">
                <input style={inputStyle} value={cl.code_postal || ''} onChange={(e) => set('client', 'code_postal', e.target.value)} placeholder="Ex: 1000" maxLength={4} />
              </Field>
              <div style={{ gridColumn: '1 / -1' }}>
                <Field label="Adresse">
                  <input style={inputStyle} value={cl.adresse || ''} onChange={(e) => set('client', 'adresse', e.target.value)} placeholder="Numéro, rue, ville..." />
                </Field>
              </div>
              <Field label="Téléphone">
                <input style={inputStyle} value={cl.telephone || ''} onChange={(e) => set('client', 'telephone', e.target.value)} placeholder="+216 XX XXX XXX" />
              </Field>
              <Field label="Email">
                <input style={inputStyle} type="email" value={cl.email || ''} onChange={(e) => set('client', 'email', e.target.value)} placeholder="email@exemple.com" />
              </Field>
            </div>
          )}

          {/* TAB SOUSCRIPTION */}
          {activeTab === 'souscription' && (
            <div style={{ display: 'flex', flexDirection: 'column', gap: '0.85rem' }}>
              <Field label="Type de couverture souhaité" required>
                <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr 1fr', gap: '0.5rem' }}>
                  {[
                    { val: 'tiers_simple', label: 'Tiers Simple', desc: 'RC obligatoire', color: '#8b5cf6' },
                    { val: 'tiers_etendu', label: 'Tiers Étendu', desc: 'RC + Vol & Incendie', color: '#3b82f6' },
                    { val: 'tous_risques', label: 'Tous Risques', desc: 'Protection maximale', color: '#10b981' },
                  ].map((opt) => (
                    <button
                      key={opt.val}
                      onClick={() => set('souscription', 'type_couverture', opt.val)}
                      style={{
                        padding: '0.7rem 0.5rem',
                        borderRadius: '8px',
                        border: `2px solid ${s.type_couverture === opt.val ? opt.color : 'var(--border-color)'}`,
                        background: s.type_couverture === opt.val ? `${opt.color}15` : 'var(--bg-card)',
                        cursor: 'pointer',
                        textAlign: 'center',
                      }}
                    >
                      <div style={{ fontWeight: 700, fontSize: '0.78rem', color: s.type_couverture === opt.val ? opt.color : 'var(--text-primary)' }}>{opt.label}</div>
                      <div style={{ fontSize: '0.65rem', color: 'var(--text-muted)', marginTop: '0.2rem' }}>{opt.desc}</div>
                    </button>
                  ))}
                </div>
              </Field>

              <Field label="Garanties optionnelles">
                <div style={{ display: 'flex', flexDirection: 'column', gap: '0.4rem' }}>
                  {GARANTIES_OPTIONS.map((g) => {
                    const checked = (s.garanties_optionnelles_demandees || []).includes(g.id)
                    return (
                      <div key={g.id} style={{ display: 'flex', alignItems: 'center', gap: '0.5rem', padding: '0.4rem 0.5rem', background: 'var(--bg-card)', borderRadius: '6px', border: `1px solid ${checked ? 'var(--primary)' : 'var(--border-color)'}`, cursor: 'pointer' }} onClick={() => toggleGarantie(g.id)}>
                        <input type="checkbox" checked={checked} onChange={() => {}} style={{ width: '0.9rem', height: '0.9rem' }} />
                        <span style={{ fontSize: '0.82rem' }}>{g.label}</span>
                      </div>
                    )
                  })}
                </div>
              </Field>

              <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '0.75rem' }}>
                <Field label="Franchise souhaitée (DT)">
                  <input style={inputStyle} type="number" value={s.franchise_souhaitee || ''} onChange={(e) => set('souscription', 'franchise_souhaitee', parseFloat(e.target.value) || null)} placeholder="Ex: 500" />
                </Field>
                <Field label="Date d'effet">
                  <input style={inputStyle} type="date" value={s.date_effet || ''} onChange={(e) => set('souscription', 'date_effet', e.target.value)} />
                </Field>
                <Field label="Durée (mois)">
                  <select style={selectStyle} value={s.duree_mois} onChange={(e) => set('souscription', 'duree_mois', parseInt(e.target.value))}>
                    <option value={12}>12 mois</option>
                    <option value={6}>6 mois</option>
                    <option value={3}>3 mois</option>
                    <option value={1}>1 mois</option>
                  </select>
                </Field>
                <Field label="Mode de paiement">
                  <select style={selectStyle} value={s.mode_paiement || ''} onChange={(e) => set('souscription', 'mode_paiement', e.target.value)}>
                    <option value="">Sélectionner</option>
                    <option value="annuel">Annuel (−5%)</option>
                    <option value="semestriel">Semestriel</option>
                    <option value="trimestriel">Trimestriel</option>
                    <option value="mensuel">Mensuel (+3%)</option>
                  </select>
                </Field>
              </div>

              <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
                <input
                  type="checkbox"
                  id="assurance_precedente"
                  checked={s.assurance_precedente_jointe}
                  onChange={(e) => set('souscription', 'assurance_precedente_jointe', e.target.checked)}
                  style={{ width: '1rem', height: '1rem', cursor: 'pointer' }}
                />
                <label htmlFor="assurance_precedente" style={{ fontSize: '0.82rem', cursor: 'pointer' }}>
                  J'ai une attestation d'assurance précédente à joindre
                </label>
              </div>
            </div>
          )}

          {/* TAB RÉSULTATS */}
          {activeTab === 'resultats' && offres && (
            <div style={{ display: 'flex', flexDirection: 'column', gap: '0.75rem' }}>
              {scoreRisque && (
                <div style={{
                  padding: '0.65rem 0.9rem',
                  borderRadius: '8px',
                  background: scoreRisque.niveau === 'faible' ? 'rgba(16,185,129,0.08)' : scoreRisque.niveau === 'moyen' ? 'rgba(245,158,11,0.08)' : 'rgba(239,68,68,0.08)',
                  border: `1px solid ${scoreRisque.niveau === 'faible' ? 'rgba(16,185,129,0.2)' : scoreRisque.niveau === 'moyen' ? 'rgba(245,158,11,0.2)' : 'rgba(239,68,68,0.2)'}`,
                  fontSize: '0.8rem',
                }}>
                  Profil de risque : <strong style={{ textTransform: 'capitalize' }}>{scoreRisque.niveau}</strong>
                  <span style={{ color: 'var(--text-muted)', marginLeft: '0.5rem' }}>({scoreRisque.score}/100)</span>
                </div>
              )}
              {offres.map((offre, i) => (
                <OffreCard
                  key={i}
                  offre={offre}
                  onSelect={(o) => {
                    if (onOffreSelected) onOffreSelected(o)
                    onClose()
                  }}
                />
              ))}
            </div>
          )}

          {error && (
            <div style={{ marginTop: '0.75rem', padding: '0.65rem 0.9rem', background: 'rgba(239,68,68,0.08)', border: '1px solid rgba(239,68,68,0.25)', borderRadius: '8px', fontSize: '0.8rem', color: '#fca5a5' }}>
              {error}
            </div>
          )}
        </div>

        {/* Footer */}
        {activeTab !== 'resultats' && (
          <div style={{
            padding: '0.9rem 1.25rem',
            borderTop: '1px solid var(--border-color)',
            flexShrink: 0,
            display: 'flex',
            alignItems: 'center',
            gap: '0.75rem',
          }}>
            <div style={{ fontSize: '0.72rem', color: 'var(--text-muted)', flex: 1 }}>
              {canCalculer ? (
                'Dossier complet — tarification possible.'
              ) : (
                <>
                  Il manque :{' '}
                  {missingTabs.map((t, i) => (
                    <span key={t.id}>
                      {i > 0 && ', '}
                      <span
                        onClick={() => setActiveTab(t.id)}
                        style={{ color: 'var(--primary)', cursor: 'pointer', fontWeight: 600, textDecoration: 'underline' }}
                      >
                        {t.label}
                      </span>
                    </span>
                  ))}
                </>
              )}
            </div>
            <button
              className="btn btn-primary btn-sm"
              onClick={handleCalculer}
              disabled={loading || !canCalculer}
              style={{ flexShrink: 0 }}
            >
              {loading ? '⏳ Calcul...' : '✨ Calculer le tarif'}
            </button>
          </div>
        )}
      </div>
    </div>
  )
}
