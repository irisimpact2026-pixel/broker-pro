import { useState, useRef } from 'react'
import { piecesAPI } from '../api/index'
import { Alert, Spinner } from './UI'

const DOC_TYPES = [
  { value: 'cin',         label: "Carte d'Identité Nationale (CIN)" },
  { value: 'carte_grise', label: 'Carte grise (immatriculation)' },
  { value: 'permis',      label: 'Permis de conduire' },
  { value: 'vignette',    label: 'Vignette' },
  { value: 'constat',     label: 'Constat amiable' },
  { value: 'facture',     label: 'Facture' },
  { value: 'autre',       label: 'Autre document' },
]

const DOC_HINTS = {
  cin:         { icon: '🪪', hint: 'Carte d\'identité nationale tunisienne — les deux faces' },
  carte_grise: { icon: '🚗', hint: 'Certificat d\'immatriculation tunisien — les deux faces' },
  permis:      { icon: '🚘', hint: 'Permis de conduire — les deux faces' },
  vignette:    { icon: '🏷️', hint: 'Vignette apposée sur le véhicule' },
  constat:     { icon: '📋', hint: 'Constat amiable rempli et signé' },
  facture:     { icon: '🧾', hint: 'Facture ou reçu' },
  autre:       { icon: '📄', hint: 'Tout type de document accepté' },
}

const TWO_SIDED = ['cin', 'carte_grise', 'permis']

function _fileSignature(f) {
  return f ? `${f.name}|${f.size}|${f.lastModified}` : null
}

function DropZone({ label, sublabel, file, preview, dragOver, inputRef, onDragOver, onDragLeave, onDrop, onClick, onChange, warn }) {
  return (
    <div style={{ flex: 1 }}>
      <p style={{ textAlign: 'center', fontWeight: 600, marginBottom: '0.2rem', fontSize: '0.85rem', opacity: 0.8 }}>
        {label}
      </p>
      {sublabel && (
        <p style={{ textAlign: 'center', fontSize: '0.68rem', color: 'var(--text-muted)', marginBottom: '0.35rem' }}>
          {sublabel}
        </p>
      )}
      <div
        className={`drop-zone${dragOver ? ' drag-over' : ''}`}
        style={{ minHeight: '120px', borderColor: warn ? 'var(--accent-orange)' : undefined }}
        onDragOver={onDragOver}
        onDragLeave={onDragLeave}
        onDrop={onDrop}
        onClick={onClick}
      >
        <div className="drop-zone-icon">{preview ? '🖼️' : '📁'}</div>
        {preview ? (
          <img src={preview} alt={label} style={{ maxHeight: '90px', borderRadius: '8px', marginTop: '0.4rem' }} />
        ) : (
          <p className="drop-zone-text">
            {file ? file.name : 'Glisser ou cliquer'}
            <br />
            <small>JPEG, PNG, WebP — max 5 MB</small>
          </p>
        )}
        <input
          ref={inputRef}
          type="file"
          accept="image/jpeg,image/png,image/webp,application/pdf"
          style={{ display: 'none' }}
          onChange={onChange}
        />
      </div>
    </div>
  )
}

export default function KYCUpload({ onUploaded }) {
  const [docType, setDocType] = useState('cin')
  const [fileRecto, setFileRecto] = useState(null)
  const [fileVerso, setFileVerso] = useState(null)
  const [previewRecto, setPreviewRecto] = useState(null)
  const [previewVerso, setPreviewVerso] = useState(null)
  const [dragOverRecto, setDragOverRecto] = useState(false)
  const [dragOverVerso, setDragOverVerso] = useState(false)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const [warning, setWarning] = useState('')
  const [success, setSuccess] = useState('')
  const rectoRef = useRef()
  const versoRef = useRef()

  const isTwoSided = TWO_SIDED.includes(docType)
  const hint = DOC_HINTS[docType] || DOC_HINTS.autre

  const sameFile = isTwoSided && fileRecto && fileVerso &&
    _fileSignature(fileRecto) === _fileSignature(fileVerso)

  const applyFile = (f, setFile, setPreview, isVerso = false) => {
    if (!f) return
    if (f.size > 5 * 1024 * 1024) { setError('Fichier trop lourd (max 5 MB)'); return }
    setError('')
    setWarning('')
    setFile(f)
    if (f.type.startsWith('image/')) setPreview(URL.createObjectURL(f))
    else setPreview(null)

    // Détection recto = verso (même fichier)
    if (isVerso && fileRecto && _fileSignature(fileRecto) === _fileSignature(f)) {
      setWarning('⚠ Le recto et le verso semblent être le même fichier. Veuillez uploader les deux faces distinctes du document.')
    }
    if (!isVerso && fileVerso && _fileSignature(f) === _fileSignature(fileVerso)) {
      setWarning('⚠ Le recto et le verso semblent être le même fichier. Veuillez uploader les deux faces distinctes du document.')
    }
  }

  const handleDocTypeChange = (val) => {
    setDocType(val)
    setFileRecto(null)
    setFileVerso(null)
    setPreviewRecto(null)
    setPreviewVerso(null)
    setError('')
    setWarning('')
    setSuccess('')
  }

  const upload = async () => {
    if (!fileRecto) { setError('Veuillez sélectionner le recto'); return }
    if (isTwoSided && !fileVerso) { setError(`Veuillez sélectionner le verso — les deux faces du ${docType.replace('_', ' ')} sont requises`); return }
    if (sameFile) { setError('Le recto et le verso sont identiques. Uploadez les deux faces distinctes.'); return }

    setLoading(true)
    setError('')
    setWarning('')
    setSuccess('')
    const fd = new FormData()
    fd.append('type_document', docType)
    fd.append('file', fileRecto)
    if (isTwoSided && fileVerso) fd.append('file_verso', fileVerso)
    try {
      const { data } = await piecesAPI.upload(fd)
      setSuccess('Document uploadé avec succès !')
      setFileRecto(null)
      setFileVerso(null)
      setPreviewRecto(null)
      setPreviewVerso(null)
      if (onUploaded) onUploaded(data)
    } catch (err) {
      setError(err.response?.data?.detail || "Erreur lors de l'upload")
    } finally {
      setLoading(false)
    }
  }

  return (
    <div>
      <div className="form-group">
        <label className="form-label">Type de document</label>
        <select className="form-select" value={docType} onChange={(e) => handleDocTypeChange(e.target.value)}>
          {DOC_TYPES.map((t) => (
            <option key={t.value} value={t.value}>{t.label}</option>
          ))}
        </select>
      </div>

      {/* Hint document */}
      <div style={{
        padding: '0.5rem 0.75rem',
        background: 'rgba(59,130,246,0.08)',
        border: '1px solid rgba(59,130,246,0.2)',
        borderRadius: '8px',
        fontSize: '0.76rem',
        color: '#93c5fd',
        marginBottom: '0.85rem',
        display: 'flex',
        alignItems: 'center',
        gap: '0.5rem',
      }}>
        <span style={{ fontSize: '1rem' }}>{hint.icon}</span>
        <span>{hint.hint}</span>
        {isTwoSided && <span style={{ marginLeft: 'auto', opacity: 0.7 }}>Recto + Verso obligatoires</span>}
      </div>

      {isTwoSided ? (
        <div style={{ display: 'flex', gap: '0.75rem' }}>
          <DropZone
            label="Recto"
            sublabel="Face avant"
            file={fileRecto}
            preview={previewRecto}
            dragOver={dragOverRecto}
            inputRef={rectoRef}
            warn={sameFile}
            onDragOver={(e) => { e.preventDefault(); setDragOverRecto(true) }}
            onDragLeave={() => setDragOverRecto(false)}
            onDrop={(e) => { e.preventDefault(); setDragOverRecto(false); applyFile(e.dataTransfer.files[0], setFileRecto, setPreviewRecto, false) }}
            onClick={() => rectoRef.current?.click()}
            onChange={(e) => applyFile(e.target.files[0], setFileRecto, setPreviewRecto, false)}
          />
          <DropZone
            label="Verso"
            sublabel="Face arrière"
            file={fileVerso}
            preview={previewVerso}
            dragOver={dragOverVerso}
            inputRef={versoRef}
            warn={sameFile}
            onDragOver={(e) => { e.preventDefault(); setDragOverVerso(true) }}
            onDragLeave={() => setDragOverVerso(false)}
            onDrop={(e) => { e.preventDefault(); setDragOverVerso(false); applyFile(e.dataTransfer.files[0], setFileVerso, setPreviewVerso, true) }}
            onClick={() => versoRef.current?.click()}
            onChange={(e) => applyFile(e.target.files[0], setFileVerso, setPreviewVerso, true)}
          />
        </div>
      ) : (
        <div
          className={`drop-zone${dragOverRecto ? ' drag-over' : ''}`}
          onDragOver={(e) => { e.preventDefault(); setDragOverRecto(true) }}
          onDragLeave={() => setDragOverRecto(false)}
          onDrop={(e) => { e.preventDefault(); setDragOverRecto(false); applyFile(e.dataTransfer.files[0], setFileRecto, setPreviewRecto) }}
          onClick={() => rectoRef.current?.click()}
        >
          <div className="drop-zone-icon">{previewRecto ? '🖼️' : '📁'}</div>
          {previewRecto ? (
            <img src={previewRecto} alt="Aperçu" style={{ maxHeight: '120px', borderRadius: '8px', marginTop: '0.5rem' }} />
          ) : (
            <p className="drop-zone-text">
              {fileRecto ? fileRecto.name : 'Glissez-déposez ou cliquez pour sélectionner'}
              <br />
              <small>JPEG, PNG, WebP ou PDF — max 5 MB</small>
            </p>
          )}
          <input
            ref={rectoRef}
            type="file"
            accept="image/jpeg,image/png,image/webp,application/pdf"
            style={{ display: 'none' }}
            onChange={(e) => applyFile(e.target.files[0], setFileRecto, setPreviewRecto)}
          />
        </div>
      )}

      {warning && (
        <Alert type="warning" style={{ marginTop: '0.75rem' }}>{warning}</Alert>
      )}
      {error && <Alert type="error" style={{ marginTop: '0.75rem' }}>{error}</Alert>}
      {success && <Alert type="success" style={{ marginTop: '0.75rem' }}>{success}</Alert>}

      <div style={{ display: 'flex', gap: '0.75rem', marginTop: '1rem' }}>
        <button
          className="btn btn-primary btn-full"
          onClick={upload}
          disabled={loading || !fileRecto || (isTwoSided && !fileVerso) || sameFile}
        >
          {loading ? <Spinner /> : '⬆ Uploader le document'}
        </button>
      </div>
    </div>
  )
}
