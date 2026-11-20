import api from './axios'

// ─── Auth ─────────────────────────────────────────────────────────────────
export const authAPI = {
  login: (data) => api.post('/auth/login', data),
  register: (data) => api.post('/auth/register', data),
  me: () => api.get('/auth/me'),
  logout: () => api.post('/auth/logout'),
}

// ─── Chat ─────────────────────────────────────────────────────────────────
export const chatAPI = {
  send: (data) => api.post('/chat/message', data),
  history: (id) => api.get(`/chat/history/${id}`),
  conversations: () => api.get('/chat/conversations'),
}

// ─── Contrats ─────────────────────────────────────────────────────────────
export const contratsAPI = {
  list: (params) => api.get('/contrats', { params }),
  get: (id) => api.get(`/contrats/${id}`),
  createDevis: (data) => api.post('/contrats/devis', data),
  signerClient: (id) => api.put(`/contrats/${id}/signer-client`),
  signerConseiller: (id) => api.put(`/contrats/${id}/signer-conseiller`),
  resilier: (id) => api.put(`/contrats/${id}/resilier`),
}

// ─── Offres ───────────────────────────────────────────────────────────────
export const offresAPI = {
  list: (params) => api.get('/offres', { params }),
  get: (id) => api.get(`/offres/${id}`),
  compagnies: () => api.get('/offres/compagnies'),
  create: (data) => api.post('/offres', data),
  update: (id, data) => api.put(`/offres/${id}`, data),
}

// ─── Documents ────────────────────────────────────────────────────────────
export const documentsAPI = {
  genererDevis: (id) => api.post(`/documents/generer-devis/${id}`),
  genererPolice: (id) => api.post(`/documents/generer-police/${id}`),
}

// ─── Pièces jointes & KYC ────────────────────────────────────────────────
export const piecesAPI = {
  upload: (formData) => api.post('/pieces-jointes/upload', formData, {
    headers: { 'Content-Type': 'multipart/form-data' },
  }),
  list: () => api.get('/pieces-jointes'),
  listByClient: (clientId) => api.get(`/pieces-jointes/client/${clientId}`),
  initierKYC: () => api.post('/pieces-jointes/kyc/initier'),
  updateOcr: (pieceId, ocrExtrait) => api.put(`/pieces-jointes/${pieceId}/ocr`, { ocr_extrait: ocrExtrait }),
  valider: (pieceId) => api.put(`/pieces-jointes/${pieceId}/valider`),
  relancerOcr: (pieceId) => api.post(`/pieces-jointes/${pieceId}/relancer-ocr`),
}

// ─── Alertes ──────────────────────────────────────────────────────────────
export const alertesAPI = {
  list: () => api.get('/alertes'),
  marquerLue: (id) => api.put(`/alertes/${id}/lire`),
  marquerToutes: () => api.put('/alertes/lire-toutes'),
  countNonLues: () => api.get('/alertes/non-lues/count'),
}

// ─── Paiements ───────────────────────────────────────────────────────────
export const paiementsAPI = {
  list: (params) => api.get('/paiements', { params }),
  confirmer: (id, data) => api.put(`/paiements/${id}/confirmer`, data),
}

// ─── Users ────────────────────────────────────────────────────────────────
export const usersAPI = {
  list: (params) => api.get('/users', { params }),
  clients: (params) => api.get('/users/clients', { params }),
  get: (id) => api.get(`/users/${id}`),
  updateMe: (data) => api.put('/users/me', data),
  update: (id, data) => api.put(`/users/${id}`, data),
  deactivate: (id) => api.delete(`/users/${id}`),
  setKyc: (id, decision, note) => api.put(`/users/${id}/kyc`, { decision, note }),
}

// ─── Scoring ──────────────────────────────────────────────────────────────
export const scoringAPI = {
  calculer: (data) => api.post('/scoring/calculer', data),
  get: (clientId) => api.get(`/scoring/${clientId}`),
}

// ─── Workflow step ─────────────────────────────────────────────────────────
export const workflowAPI = {
  advance: (step) => api.patch('/users/me/workflow_step', { step }),
}

// ─── Tarification ─────────────────────────────────────────────────────────
export const tarificationAPI = {
  calculer: (vehiculeData) => api.post('/tarification/calculer', vehiculeData),
  devisComplet: (demandeDevis) => api.post('/tarification/devis-complet', demandeDevis),
  voyage: (demandeDevisVoyage) => api.post('/tarification/voyage', demandeDevisVoyage),
}

// ─── Monitoring (endpoint racine, pas sous /api/v1) ───────────────────────
export const monitoringAPI = {
  metrics: () => fetch('/metrics').then((r) => r.json()),
}
