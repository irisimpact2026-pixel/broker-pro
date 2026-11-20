import { useState } from 'react'
import { piecesAPI } from '../../api/index'

export default function Step3KYC({ user, advanceStep }) {
  const [rectoFile, setRectoFile]   = useState(null)
  const [versoFile, setVersoFile]   = useState(null)
  const [uploading, setUploading]   = useState(false)
  const [uploadDone, setUploadDone] = useState(false)
  const [ocrData, setOcrData]       = useState(null)
  const [error, setError]           = useState('')

  const alreadyVerified = user?.kyc_status === 'verified'

  const handleUploadCIN = async () => {
    if (!rectoFile) return
    setUploading(true)
    setError('')
    try {
      const fd = new FormData()
      fd.append('type_document', 'cin')
      fd.append('file', rectoFile)
      if (versoFile) fd.append('file_verso', versoFile)
      const { data } = await piecesAPI.upload(fd)
      setOcrData(data.ocr_extrait || {})
      setUploadDone(true)
    } catch {
      setError("Erreur lors de l'upload de la CIN. Vérifiez l'image et réessayez.")
    } finally {
      setUploading(false)
    }
  }

  if (alreadyVerified) {
    return (
      <div>
        <div style={{ marginBottom: '1.5rem' }}>
          <div className="section-title">🪪 Étape 3 — Vérification d'identité (KYC)</div>
        </div>
        <div className="card" style={{ border: '2px solid var(--accent-green)' }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: '1rem', padding: '0.5rem 0' }}>
            <span style={{ fontSize: '2.5rem' }}>✅</span>
            <div>
              <div style={{ fontWeight: 700, color: 'var(--accent-green)', fontSize: '1.1rem' }}>
                Identité vérifiée par votre conseiller
              </div>
              <div style={{ color: 'var(--text-secondary)', fontSize: '0.875rem' }}>
                Votre dossier KYC est validé. Vous pouvez accéder à la tarification.
              </div>
            </div>
          </div>
          <div style={{ marginTop: '1.25rem' }}>
            <button className="btn btn-primary" style={{ padding: '0.6rem 2rem' }} onClick={() => advanceStep(4)}>
              Voir la tarification →
            </button>
          </div>
        </div>
      </div>
    )
  }

  return (
    <div>
      <div style={{ marginBottom: '1.5rem' }}>
        <div className="section-title">🪪 Étape 3 — Vérification d'identité (KYC)</div>
        <p style={{ color: 'var(--text-secondary)', fontSize: '0.875rem', margin: 0 }}>
          Uploadez votre CIN. Votre conseiller examinera les informations et validera votre dossier.
        </p>
      </div>

      {error && (
        <div style={{ color: 'var(--accent-red)', marginBottom: '1rem', fontSize: '0.875rem' }}>⚠ {error}</div>
      )}

      {!uploadDone ? (
        <div className="card">
          <h3 className="card-title">📄 Upload de la CIN (recto / verso)</h3>
          <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '1rem', marginBottom: '1rem' }}>
            <div className="form-group" style={{ margin: 0 }}>
              <label className="form-label">Recto CIN *</label>
              <input
                type="file"
                className="form-input"
                accept="image/jpeg,image/png,image/webp"
                onChange={(e) => setRectoFile(e.target.files[0])}
              />
            </div>
            <div className="form-group" style={{ margin: 0 }}>
              <label className="form-label">Verso CIN (recommandé)</label>
              <input
                type="file"
                className="form-input"
                accept="image/jpeg,image/png,image/webp"
                onChange={(e) => setVersoFile(e.target.files[0])}
              />
            </div>
          </div>
          <button
            className="btn btn-primary"
            onClick={handleUploadCIN}
            disabled={!rectoFile || uploading}
          >
            {uploading ? '⏳ Analyse OCR en cours…' : '📤 Envoyer ma pièce d\'identité'}
          </button>
        </div>
      ) : (
        <div style={{ display: 'flex', flexDirection: 'column', gap: '1rem' }}>
          <div className="card" style={{ borderLeft: '4px solid var(--accent-green)' }}>
            <div style={{ display: 'flex', alignItems: 'center', gap: '0.75rem' }}>
              <span style={{ fontSize: '1.5rem' }}>✅</span>
              <div>
                <div style={{ fontWeight: 600 }}>CIN uploadée et analysée</div>
                {ocrData && (
                  <div style={{ color: 'var(--text-secondary)', fontSize: '0.8rem', marginTop: '0.2rem' }}>
                    {[ocrData.prenom, ocrData.nom].filter(Boolean).join(' ')}
                    {ocrData.cin_numero ? ` · CIN ${ocrData.cin_numero}` : ''}
                    {ocrData.date_naissance ? ` · né(e) le ${ocrData.date_naissance}` : ''}
                  </div>
                )}
              </div>
            </div>
          </div>

          <div className="card" style={{ borderLeft: '4px solid var(--accent-orange)' }}>
            <div style={{ display: 'flex', alignItems: 'center', gap: '0.75rem' }}>
              <span style={{ fontSize: '1.5rem' }}>⏳</span>
              <div>
                <div style={{ fontWeight: 600, color: 'var(--accent-orange)' }}>
                  En attente de validation par votre conseiller
                </div>
                <div style={{ color: 'var(--text-secondary)', fontSize: '0.8rem', marginTop: '0.2rem' }}>
                  Votre conseiller va examiner votre dossier et vous notifier de la décision.
                  Rechargez la page pour vérifier l'avancement.
                </div>
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}
