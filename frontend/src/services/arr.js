import { api } from './api'

// Film : rien ; série : saison (et épisode facultatif)
const query = ({ season, episode } = {}) => {
  const q = new URLSearchParams()
  if (season != null) q.set('season', season)
  if (episode) q.set('episode', episode)
  return q.size ? `?${q}` : ''
}

// Radarr / Sonarr (administrateur principal) : réglages, qualité et dossier d'un titre, recherche interactive
export const arr = {
  options: (kind) => api.get(`/arr/${kind}/options`),
  // Recherche nocturne des manquants : dernières nuits, et ce que la prochaine chercherait (rien n'est lancé)
  night: (kind) => api.get(`/arr/${kind}/night`),
  nightPreview: (kind) => api.get(`/arr/${kind}/night/preview`),
  // Titre : qualité, catégorie (dossier) et fichiers actuels ; puis changement (fichiers remplacés si replace)
  title: (mediaType, id) => api.get(`/arr/title/${mediaType}/${id}`),
  changeQuality: (mediaType, id, body) => api.post(`/arr/title/${mediaType}/${id}/quality`, body),
  // Recherche interactive : ajout sans recherche automatique, épisodes d'une saison, sources, téléchargement
  add: (mediaType, id, body) => api.post(`/arr/title/${mediaType}/${id}/add`, body),
  episodes: (id, season) => api.get(`/arr/title/tv/${id}/episodes?season=${season}`),
  releases: (mediaType, id, where) => api.get(`/arr/title/${mediaType}/${id}/releases${query(where)}`),
  files: (mediaType, id, where) => api.get(`/arr/title/${mediaType}/${id}/files${query(where)}`), // fichiers déjà là
  // Après un ajout pour choisir la source, si aucune ne l'a été : recherche automatique, ou ajout annulé
  search: (mediaType, id) => api.post(`/arr/title/${mediaType}/${id}/search`),
  undo: (mediaType, id, body) => api.post(`/arr/title/${mediaType}/${id}/undo`, body),
  grab: (mediaType, id, release) => api.post(`/arr/title/${mediaType}/${id}/grab`, { guid: release.guid, indexer_id: release.indexer_id }),
}
