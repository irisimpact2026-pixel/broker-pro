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

// ─── Sinistres ────────────────────────────────────────────────────────────
export const sinistresAPI = {
  list: (params) => api.get('/sinistres', { params }),
  get: (id) => api.get(`/sinistres/${id}`),
  declare: (data) => api.post('/sinistres', data),
  update: (id, data) => api.put(`/sinistres/${id}`, data),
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
}

// ─── Scoring ──────────────────────────────────────────────────────────────
export const scoringAPI = {
  calculer: (data) => api.post('/scoring/calculer', data),
  get: (clientId) => api.get(`/scoring/${clientId}`),
}
