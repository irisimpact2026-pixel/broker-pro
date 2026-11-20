import { useState } from 'react'
import { piecesAPI, tarificationAPI } from '../../api/index'

const CURRENT_YEAR = new Date().getFullYear()

const EMPTY_FORM = {
  immatriculation: '',
  marque: '',
  modele: '',
  annee: '',
  puissance_fiscale: '',
  usage: 'perso',
  antecedents: 0,
}

export default function Step2VehiculeForm({ sessionData, setSessionData, advanceStep }) {
  const [mode, setMode] = useState('manual')  // 'manual' | 'ocr'
  const [form, setForm] = useState(EMPTY_FORM)
  const [ocrFile, setOcrFile] = useState(null)
  const [ocrLoading, setOcrLoading] = useState(false)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const [ocrStatus, setOcrStatus] = useState('')

  const handleOcrUpload = async () => {
    if (!ocrFile) return
    setOcrLoading(true)
    setOcrStatus('')
    setError('')
    try {
      const fd = new FormData()
      fd.append('type_document', 'carte_grise')
      fd.append('file', ocrFile)
      const { data } = await piecesAPI.upload(fd)
      const ocr = data.ocr_extrait || {}
      setForm({
        immatriculation: ocr.immatriculation || '',
        marque: ocr.marque || '',
        modele: ocr.modele || '',
        annee: ocr.annee ? String(ocr.annee) : '',
        puissance_fiscale: ocr.puissance_fiscale ? String(ocr.puissance_fiscale) : '',
        usage: ocr.usage || 'perso',
        antecedents: 0,
      })
      setOcrStatus('Données extraites — vérifiez et complétez si nécessaire.')
      setMode('manual')
    } catch {
      setError("Échec de l'extraction OCR. Vérifiez l'image et réessayez.")
    } finally {
      setOcrLoading(false)
    }
  }

  const handleSubmit = async (e) => {
    e.preventDefault()
    setError('')
    setLoading(true)
    try {
      const vehiculeData = {
        immatriculation: form.immatriculation || null,
        marque: form.marque || null,
        modele: form.modele || null,
        annee: form.annee ? parseInt(form.annee) : null,
        puissance_fiscale: form.puissance_fiscale ? parseInt(form.puissance_fiscale) : null,
        usage: form.usage,
        antecedents: parseInt(form.antecedents) || 0,
      }

      // Récupérer les offres tarifées directement (pour step 3)
      const { data } = await tarificationAPI.calculer(vehiculeData)

      setSessionData((prev) => ({
        ...prev,
        vehiculeData: data.vehicule || vehiculeData,
        offres: data.offres || [],
      }))
      await advanceStep(3)
    } catch {
      setError('Erreur lors de la validation. Vérifiez les données et réessayez.')
    } finally {
      setLoading(false)
    }
  }

  const set = (field) => (e) => setForm((f) => ({ ...f, [field]: e.target.value }))

  return (
    <div>
      <div style={{ marginBottom: '1.5rem' }}>
        <div className="section-title">🚗 Étape 2 — Données véhicule & conducteur</div>
        <p style={{ color: 'var(--text-secondary)', fontSize: '0.875rem', margin: 0 }}>
          Renseignez les informations de votre véhicule pour obtenir une tarification personnalisée.
        </p>
      </div>

      {/* Mode selector */}
      <div style={{ display: 'flex', gap: '0.75rem', marginBottom: '1.5rem' }}>
        <button
          className={`btn ${mode === 'manual' ? 'btn-primary' : 'btn-ghost'}`}
          onClick={() => setMode('manual')}
          type="button"
        >
          ✏️ Saisie manuelle
        </button>
        <button
          className={`btn ${mode === 'ocr' ? 'btn-primary' : 'btn-ghost'}`}
          onClick={() => setMode('ocr')}
          type="button"
        >
          📷 OCR carte grise
        </button>
      </div>

      {mode === 'ocr' && (
        <div className="card" style={{ marginBottom: '1.5rem' }}>
          <h3 className="card-title">Scanner votre carte grise</h3>
          <p style={{ color: 'var(--text-secondary)', fontSize: '0.875rem', marginBottom: '1rem' }}>
            Uploadez une photo claire de votre carte grise. Les données seront extraites automatiquement.
          </p>
          <div className="form-group">
            <label className="form-label">Image de la carte grise (JPEG, PNG)</label>
            <input
              type="file"
              className="form-input"
              accept="image/jpeg,image/png,image/webp"
              onChange={(e) => setOcrFile(e.target.files[0])}
            />
          </div>
          <button
            className="btn btn-primary"
            onClick={handleOcrUpload}
            disabled={!ocrFile || ocrLoading}
            type="button"
          >
            {ocrLoading ? 'Extraction en cours...' : '🔍 Extraire les données'}
          </button>
          {ocrStatus && (
            <div style={{ marginTop: '0.75rem', color: 'var(--accent-green)', fontSize: '0.875rem' }}>
              ✓ {ocrStatus}
            </div>
          )}
        </div>
      )}

      <div className="card">
        <h3 className="card-title">
          {mode === 'ocr' ? 'Données extraites — vérification' : 'Formulaire véhicule'}
        </h3>

        {error && (
          <div style={{ color: 'var(--accent-red)', marginBottom: '1rem', fontSize: '0.875rem' }}>
            ⚠ {error}
          </div>
        )}

        <form onSubmit={handleSubmit}>
          <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '1rem' }}>
            <div className="form-group">
              <label className="form-label">Immatriculation</label>
              <input
                className="form-input"
                placeholder="Ex : 123 TU 4567"
                value={form.immatriculation}
                onChange={set('immatriculation')}
              />
            </div>
            <div className="form-group">
              <label className="form-label">Marque</label>
              <input
                className="form-input"
                placeholder="Ex : Renault"
                value={form.marque}
                onChange={set('marque')}
                required
              />
            </div>
            <div className="form-group">
              <label className="form-label">Modèle</label>
              <input
                className="form-input"
                placeholder="Ex : Clio"
                value={form.modele}
                onChange={set('modele')}
              />
            </div>
            <div className="form-group">
              <label className="form-label">Année de mise en circulation</label>
              <input
                className="form-input"
                type="number"
                min="1970"
                max={CURRENT_YEAR + 1}
                placeholder={String(CURRENT_YEAR)}
                value={form.annee}
                onChange={set('annee')}
                required
              />
            </div>
            <div className="form-group">
              <label className="form-label">Puissance fiscale (CV)</label>
              <input
                className="form-input"
                type="number"
                min="1"
                max="30"
                placeholder="Ex : 7"
                value={form.puissance_fiscale}
                onChange={set('puissance_fiscale')}
                required
              />
            </div>
            <div className="form-group">
              <label className="form-label">Usage</label>
              <select className="form-select" value={form.usage} onChange={set('usage')}>
                <option value="perso">Personnel</option>
                <option value="commercial">Commercial / professionnel</option>
              </select>
            </div>
          </div>

          <div className="form-group" style={{ marginTop: '0.5rem' }}>
            <label className="form-label">
              Antécédents sinistres — {form.antecedents} sinistre(s) déclaré(s) sur 5 ans
            </label>
            <input
              type="range"
              min="0"
              max="5"
              value={form.antecedents}
              onChange={set('antecedents')}
              style={{ width: '100%' }}
            />
            <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '0.7rem', color: 'var(--text-muted)' }}>
              <span>0</span><span>1</span><span>2</span><span>3</span><span>4</span><span>5</span>
            </div>
          </div>

          <div style={{ marginTop: '1.5rem', display: 'flex', gap: '0.75rem' }}>
            <button
              type="submit"
              className="btn btn-primary"
              disabled={loading}
              style={{ padding: '0.6rem 2rem' }}
            >
              {loading ? 'Calcul en cours...' : 'Obtenir ma tarification →'}
            </button>
          </div>
        </form>
      </div>
    </div>
  )
}
