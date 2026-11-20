import { useState, useEffect } from 'react'
import { piecesAPI } from '../api/index'
import KYCUpload from './KYCUpload'

function DocPreviewModal({ doc, onClose }) {
  const isPdf = doc.nom_fichier?.toLowerCase().endsWith('.pdf')
  return (
    <div
      onClick={(e) => e.target === e.currentTarget && onClose()}
      style={{
        position: 'fixed', inset: 0, zIndex: 1100,
        background: 'rgba(0,0,0,0.85)',
        display: 'flex', alignItems: 'center', justifyContent: 'center',
        padding: '1rem',
      }}
    >
      <div style={{
        background: 'var(--bg-secondary)',
        borderRadius: '12px',
        width: '90vw', maxWidth: '900px',
        maxHeight: '90vh',
        display: 'flex', flexDirection: 'column',
        overflow: 'hidden',
        border: '1px solid var(--border-color)',
      }}>
        <div style={{
          display: 'flex', justifyContent: 'space-between', alignItems: 'center',
          padding: '0.9rem 1.25rem',
          borderBottom: '1px solid var(--border-color)',
        }}>
          <div>
            <strong style={{ textTransform: 'capitalize' }}>{doc.type_document?.replace('_', ' ')}</strong>
            <span style={{ color: 'var(--text-muted)', fontSize: '0.75rem', marginLeft: '0.5rem' }}>{doc.nom_fichier}</span>
          </div>
          <div style={{ display: 'flex', gap: '0.5rem' }}>
            <a href={doc.url} download={doc.nom_fichier} className="btn btn-ghost btn-sm">⬇ Télécharger</a>
            <button className="btn btn-ghost btn-sm" onClick={onClose}>✕</button>
          </div>
        </div>
        <div style={{ flex: 1, overflow: 'auto', background: '#0a0a0a', display: 'flex', gap: '1rem', alignItems: 'center', justifyContent: 'center', padding: '1rem' }}>
          {isPdf ? (
            <object data={doc.url} type="application/pdf" style={{ width: '100%', height: '70vh' }}>
              <a href={doc.url} download className="btn btn-primary">Télécharger le PDF</a>
            </object>
          ) : (
            <div style={{ display: 'flex', gap: '1rem', width: '100%', justifyContent: 'center' }}>
              <img src={doc.url} alt="recto" style={{ maxWidth: doc.url_verso ? '48%' : '80%', maxHeight: '70vh', objectFit: 'contain', borderRadius: '6px' }} />
              {doc.url_verso && (
                <img src={doc.url_verso} alt="verso" style={{ maxWidth: '48%', maxHeight: '70vh', objectFit: 'contain', borderRadius: '6px' }} />
              )}
            </div>
          )}
        </div>
      </div>
    </div>
  )
}

export default function DocumentsPopup({ onClose, user, onOcrExtracted }) {
  const [pieces, setPieces] = useState([])
  const [preview, setPreview] = useState(null)
  const [activeTab, setActiveTab] = useState('upload')
  const [lastOcr, setLastOcr] = useState(null)

  const loadPieces = () => {
    piecesAPI.list().then((r) => setPieces(r.data)).catch(() => {})
  }

  useEffect(() => { loadPieces() }, [])

  const kycStatus = user?.kyc_status
  const kycColor = kycStatus === 'verified' ? 'var(--accent-green)' : kycStatus === 'rejected' ? 'var(--accent-red)' : 'var(--accent-orange)'
  const kycLabel = kycStatus === 'verified' ? '✓ Identité vérifiée' : kycStatus === 'rejected' ? '✗ Rejeté' : '⏳ En attente de validation'

  return (
    <>
      <div
        onClick={(e) => e.target === e.currentTarget && onClose()}
        style={{
          position: 'fixed', inset: 0, zIndex: 1000,
          background: 'rgba(0,0,0,0.5)',
          display: 'flex', alignItems: 'flex-end', justifyContent: 'flex-end',
          padding: '1rem',
        }}
      >
        <div style={{
          background: 'var(--bg-secondary)',
          border: '1px solid var(--border-color)',
          borderRadius: '16px',
          width: '480px',
          maxHeight: '85vh',
          display: 'flex',
          flexDirection: 'column',
          boxShadow: 'var(--shadow-card-hover)',
          overflow: 'hidden',
        }}>
          {/* Header */}
          <div style={{
            padding: '1rem 1.25rem',
            borderBottom: '1px solid var(--border-color)',
            display: 'flex', justifyContent: 'space-between', alignItems: 'center',
            flexShrink: 0,
          }}>
            <div>
              <div style={{ fontWeight: 700, fontSize: '0.95rem' }}>📁 Documents & KYC</div>
              <div style={{ fontSize: '0.72rem', color: kycColor, marginTop: '0.1rem', fontWeight: 600 }}>
                {kycLabel}
              </div>
            </div>
            <button
              onClick={onClose}
              style={{ background: 'none', border: 'none', color: 'var(--text-muted)', cursor: 'pointer', fontSize: '1.1rem', padding: '0.25rem' }}
            >✕</button>
          </div>

          {/* Tabs */}
          <div style={{ display: 'flex', borderBottom: '1px solid var(--border-color)', flexShrink: 0 }}>
            {[{ id: 'upload', label: 'Uploader' }, { id: 'liste', label: `Mes documents (${pieces.length})` }].map((t) => (
              <button
                key={t.id}
                onClick={() => setActiveTab(t.id)}
                style={{
                  flex: 1,
                  padding: '0.65rem',
                  background: 'none',
                  border: 'none',
                  borderBottom: activeTab === t.id ? '2px solid var(--primary)' : '2px solid transparent',
                  color: activeTab === t.id ? 'var(--primary)' : 'var(--text-muted)',
                  cursor: 'pointer',
                  fontWeight: activeTab === t.id ? 600 : 400,
                  fontSize: '0.82rem',
                  transition: 'all 0.15s',
                }}
              >
                {t.label}
              </button>
            ))}
          </div>

          {/* Contenu */}
          <div style={{ flex: 1, overflowY: 'auto', padding: '1.1rem' }}>
            {lastOcr && (
              <div style={{
                padding: '0.6rem 0.9rem',
                background: 'rgba(16,185,129,0.1)',
                border: '1px solid rgba(16,185,129,0.25)',
                borderRadius: '8px',
                fontSize: '0.8rem',
                color: '#34d399',
                marginBottom: '0.85rem',
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'space-between',
                gap: '0.5rem',
              }}>
                <span>
                  ✓ Données {lastOcr.type === 'carte_grise' ? 'véhicule' : lastOcr.type === 'cin' ? 'identité' : 'permis'} extraites et transférées dans le formulaire de devis.
                </span>
                <button onClick={() => setLastOcr(null)} style={{ background: 'none', border: 'none', color: '#34d399', cursor: 'pointer', fontSize: '0.85rem', flexShrink: 0 }}>✕</button>
              </div>
            )}

            {activeTab === 'upload' && (
              <div>
                {kycStatus !== 'verified' && (
                  <div style={{
                    padding: '0.75rem',
                    background: 'rgba(245,158,11,0.08)',
                    border: '1px solid rgba(245,158,11,0.25)',
                    borderRadius: '8px',
                    fontSize: '0.8rem',
                    color: '#fbbf24',
                    marginBottom: '1rem',
                  }}>
                    ⚠ Uploadez votre CIN (recto + verso) pour valider votre identité avant la souscription.
                  </div>
                )}
                <KYCUpload
                  onUploaded={(data) => {
                    loadPieces()
                    setActiveTab('liste')
                    if (data?.ocr_extrait && data.type_document) {
                      setLastOcr({ type: data.type_document, data: data.ocr_extrait })
                      if (onOcrExtracted) onOcrExtracted(data.type_document, data.ocr_extrait)
                    }
                  }}
                />
              </div>
            )}

            {activeTab === 'liste' && (
              <div>
                {pieces.length === 0 ? (
                  <div style={{ textAlign: 'center', padding: '2rem', color: 'var(--text-muted)' }}>
                    <div style={{ fontSize: '2rem', marginBottom: '0.5rem' }}>📂</div>
                    <div style={{ fontSize: '0.875rem' }}>Aucun document uploadé.</div>
                    <button className="btn btn-ghost btn-sm" style={{ marginTop: '0.75rem' }} onClick={() => setActiveTab('upload')}>
                      Uploader un document
                    </button>
                  </div>
                ) : (
                  <div style={{ display: 'flex', flexDirection: 'column', gap: '0.6rem' }}>
                    {pieces.map((p) => (
                      <div key={p.id} style={{
                        display: 'flex', alignItems: 'center', gap: '0.75rem',
                        padding: '0.75rem',
                        background: 'var(--bg-card)',
                        borderRadius: '10px',
                        border: '1px solid var(--border-color)',
                      }}>
                        <div style={{
                          width: '2.2rem', height: '2.2rem',
                          borderRadius: '8px',
                          background: 'var(--bg-secondary)',
                          display: 'flex', alignItems: 'center', justifyContent: 'center',
                          fontSize: '1.1rem', flexShrink: 0,
                        }}>
                          {p.type_document === 'cin' ? '🪪' : p.type_document === 'carte_grise' ? '🚗' : '📄'}
                        </div>
                        <div style={{ flex: 1, minWidth: 0 }}>
                          <div style={{ display: 'flex', alignItems: 'center', gap: '0.4rem', flexWrap: 'wrap' }}>
                            <span style={{ fontWeight: 600, fontSize: '0.82rem', textTransform: 'capitalize' }}>
                              {p.type_document.replace('_', ' ')}
                            </span>
                            {p.url_verso && (
                              <span style={{ fontSize: '0.6rem', background: 'var(--primary)', color: '#fff', borderRadius: '4px', padding: '1px 5px', fontWeight: 600 }}>R/V</span>
                            )}
                            <span style={{
                              fontSize: '0.65rem',
                              padding: '1px 6px',
                              borderRadius: '4px',
                              background: p.valide ? 'rgba(16,185,129,0.15)' : 'rgba(245,158,11,0.15)',
                              color: p.valide ? 'var(--accent-green)' : 'var(--accent-orange)',
                              fontWeight: 600,
                            }}>
                              {p.valide ? '✓ Validé' : '⏳ En attente'}
                            </span>
                          </div>
                          <div style={{ fontSize: '0.7rem', color: 'var(--text-muted)', marginTop: '0.15rem', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                            {new Date(p.created_at).toLocaleDateString('fr-FR')} · {p.nom_fichier}
                          </div>
                        </div>
                        <button
                          className="btn btn-ghost btn-sm"
                          style={{ flexShrink: 0, fontSize: '0.8rem' }}
                          onClick={() => setPreview(p)}
                        >
                          👁
                        </button>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            )}
          </div>
        </div>
      </div>

      {preview && <DocPreviewModal doc={preview} onClose={() => setPreview(null)} />}
    </>
  )
}
