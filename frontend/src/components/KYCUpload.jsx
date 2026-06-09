import { useState, useRef } from 'react'
import { piecesAPI } from '../api/index'
import { Alert, Spinner } from './UI'

const DOC_TYPES = [
  { value: 'cin', label: 'Carte d\'Identité Nationale (CIN)' },
  { value: 'carte_grise', label: 'Carte grise' },
  { value: 'vignette', label: 'Vignette' },
  { value: 'constat', label: 'Constat amiable' },
  { value: 'facture', label: 'Facture' },
  { value: 'autre', label: 'Autre document' },
]

export default function KYCUpload({ onUploaded }) {
  const [docType, setDocType] = useState('cin')
  const [file, setFile] = useState(null)
  const [preview, setPreview] = useState(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const [success, setSuccess] = useState('')
  const [dragOver, setDragOver] = useState(false)
  const inputRef = useRef()

  const handleFile = (f) => {
    if (!f) return
    if (f.size > 5 * 1024 * 1024) { setError('Fichier trop lourd (max 5 MB)'); return }
    setFile(f)
    setError('')
    if (f.type.startsWith('image/')) {
      setPreview(URL.createObjectURL(f))
    } else {
      setPreview(null)
    }
  }

  const handleDrop = (e) => {
    e.preventDefault()
    setDragOver(false)
    const f = e.dataTransfer.files[0]
    if (f) handleFile(f)
  }

  const upload = async () => {
    if (!file) { setError('Veuillez sélectionner un fichier'); return }
    setLoading(true)
    setError('')
    setSuccess('')
    const fd = new FormData()
    fd.append('type_document', docType)
    fd.append('file', file)
    try {
      const { data } = await piecesAPI.upload(fd)
      setSuccess('Document uploadé avec succès !')
      setFile(null)
      setPreview(null)
      if (onUploaded) onUploaded(data)
    } catch (err) {
      setError(err.response?.data?.detail || 'Erreur lors de l\'upload')
    } finally {
      setLoading(false)
    }
  }

  const initKYC = async () => {
    setLoading(true)
    setError('')
    try {
      const { data } = await piecesAPI.initierKYC()
      if (data.session_url) {
        window.open(data.session_url, '_blank')
        setSuccess('Session KYC ouverte. Completez la vérification dans l\'onglet ouvert.')
      } else {
        setSuccess(data.message || 'KYC initié')
      }
    } catch (err) {
      setError(err.response?.data?.detail || 'Erreur KYC')
    } finally {
      setLoading(false)
    }
  }

  return (
    <div>
      <div className="form-group">
        <label className="form-label">Type de document</label>
        <select className="form-select" value={docType} onChange={(e) => setDocType(e.target.value)}>
          {DOC_TYPES.map((t) => (
            <option key={t.value} value={t.value}>{t.label}</option>
          ))}
        </select>
      </div>

      <div
        className={`drop-zone${dragOver ? ' drag-over' : ''}`}
        onDragOver={(e) => { e.preventDefault(); setDragOver(true) }}
        onDragLeave={() => setDragOver(false)}
        onDrop={handleDrop}
        onClick={() => inputRef.current?.click()}
      >
        <div className="drop-zone-icon">{preview ? '🖼️' : '📁'}</div>
        {preview ? (
          <img src={preview} alt="Aperçu" style={{ maxHeight: '120px', borderRadius: '8px', marginTop: '0.5rem' }} />
        ) : (
          <p className="drop-zone-text">
            {file ? file.name : 'Glissez-déposez ou cliquez pour sélectionner'}
            <br />
            <small>JPEG, PNG, WebP ou PDF — max 5 MB</small>
          </p>
        )}
        <input
          ref={inputRef}
          type="file"
          accept="image/jpeg,image/png,image/webp,application/pdf"
          style={{ display: 'none' }}
          onChange={(e) => handleFile(e.target.files[0])}
        />
      </div>

      {error && <Alert type="error" style={{ marginTop: '0.75rem' }}>{error}</Alert>}
      {success && <Alert type="success" style={{ marginTop: '0.75rem' }}>{success}</Alert>}

      <div style={{ display: 'flex', gap: '0.75rem', marginTop: '1rem' }}>
        <button className="btn btn-primary btn-full" onClick={upload} disabled={loading || !file}>
          {loading ? <Spinner /> : '⬆ Uploader le document'}
        </button>
        {docType === 'cin' && (
          <button className="btn btn-ghost" onClick={initKYC} disabled={loading} title="Vérification Veriff">
            🔒 KYC
          </button>
        )}
      </div>
    </div>
  )
}
