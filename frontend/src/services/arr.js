import { api } from './api'

// Radarr / Sonarr : dossiers de destination et profils de qualité proposés (administrateur principal)
export const arr = {
  options: (kind) => api.get(`/arr/${kind}/options`),
  // Titre déjà présent : qualité actuelle, puis changement de qualité (fichiers remplacés si replace)
  title: (mediaType, id) => api.get(`/arr/title/${mediaType}/${id}`),
  changeQuality: (mediaType, id, body) => api.post(`/arr/title/${mediaType}/${id}/quality`, body),
}
