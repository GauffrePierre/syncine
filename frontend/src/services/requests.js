import { api } from './api'
import { formatDate, relativeTime } from '../lib/format'

// Demandes d'ajout à la bibliothèque : en attente pour l'administrateur, puis envoyées à Radarr / Sonarr (ou Seerr)
export const requests = {
  list: (scope = 'mine') => api.get(`/requests${scope === 'all' ? '?scope=all' : ''}`),
  // choice : catégorie et qualité Radarr / Sonarr (demande de l'administrateur, envoyée tout de suite)
  create: (item, choice) =>
    api.post('/requests', {
      tmdb_id: Number(item.id),
      media_type: item.media_type,
      title: item.title,
      year: item.year,
      poster: item.poster_small || item.poster,
      ...(choice || {}),
    }),
  choices: (mediaType, tmdbId) => api.get(`/requests/choices/${mediaType}/${tmdbId}`),
  acceptOptions: (id) => api.get(`/requests/${id}/accept`),
  accept: (id, choice) => api.post(`/requests/${id}/send`, choice || undefined),
  setStatus: (id, status) => api.patch(`/requests/${id}`, { status }),
  remove: (id) => api.del(`/requests/${id}`),
  // Annuler en recliquant : retirée aussi de Radarr / Sonarr si rien n'est encore téléchargé (administrateur principal)
  cancel: (id) => api.post(`/requests/${id}/cancel`),
  // Avancement en direct des demandes suivies (Radarr / Sonarr), par titre : { 'movie:603': { stage, percent, … } }
  progress: () => api.get('/requests/progress'),
}

export const REQUEST_STATUS = {
  pending: { label: 'En attente', cls: 'bg-amber-500/15 text-amber-500' },
  sent: { label: 'Envoyée à Seerr', cls: 'bg-seerr/15 text-seerr' },
  sent_radarr: { label: 'Envoyée à Radarr', cls: 'bg-seerr/15 text-seerr' },
  sent_sonarr: { label: 'Envoyée à Sonarr', cls: 'bg-seerr/15 text-seerr' },
  declined: { label: 'Refusée', cls: 'bg-red-500/15 text-red-400' },
  available: { label: 'Disponible', cls: 'bg-emerald-500/15 text-emerald-500' },
}

// Étapes suivies en direct après l'envoi à Radarr / Sonarr (services/arr_track.py côté serveur)
const STAGES = {
  searching: { label: 'En recherche', cls: 'bg-seerr/15 text-seerr' },
  no_match: { label: 'Pas de version qui convient', cls: 'bg-amber-500/15 text-amber-500' },
  not_released: { label: 'Sortie à venir', cls: 'bg-seerr/15 text-seerr' },
  downloading: { label: 'En téléchargement', cls: 'bg-sky-500/15 text-sky-400' },
  stuck: { label: 'À vérifier', cls: 'bg-red-500/15 text-red-400' },
  arriving: { label: 'Arrive sur {server}', cls: 'bg-sky-500/15 text-sky-400' },
  available: REQUEST_STATUS.available,
}

// Statut affiché d'une demande : son étape en direct si elle est suivie, sinon « envoyée » selon sa destination.
// progress : avancement plus récent (requête légère des affiches) que celui de la demande, s'il est connu.
export function requestStatus(r, progress) {
  const p = progress || r?.progress
  if (p?.stage && STAGES[p.stage] && (r?.status === 'sent' || r?.status === 'available')) {
    return { ...STAGES[p.stage], params: { server: p.server || 'Plex' } }
  }
  return REQUEST_STATUS[r?.status === 'sent' && r.sent_to && r.sent_to !== 'seerr' ? `sent_${r.sent_to}` : r?.status] || REQUEST_STATUS.pending
}

// Précisions de l'étape : « 45 % · ≈ 20 min », « 8/10 épisodes », « sortie le 15 janvier 2027 »
export function progressDetail(p, t) {
  if (!p) return ''
  const parts = []
  if (p.stage === 'not_released') parts.push(p.date ? t('sortie le {date}', { date: formatDate(p.date) }) : t('date inconnue'))
  if (p.percent != null) parts.push(`${p.percent} %`)
  if (p.eta) {
    const min = Math.round((Date.parse(p.eta) - Date.now()) / 60000)
    if (min > 0) parts.push(min < 60 ? t('≈ {n} min', { n: min }) : t('≈ {n} h', { n: Math.round(min / 60) }))
  }
  if (p.episodes) parts.push(p.episodes[1] > 1 ? t('{have}/{total} épisodes', { have: p.episodes[0], total: p.episodes[1] }) : t('{have}/{total} épisode', { have: p.episodes[0], total: p.episodes[1] }))
  return parts.join(' · ')
}

// Groupe de l'onglet Demandes : à valider, en cours, à regarder, sans version qui convient, pas encore sortis, terminées
export function requestGroup(r) {
  if (r.status === 'pending') return 'review'
  if (r.status !== 'sent') return 'done'
  const stage = r.progress?.stage
  if (stage === 'stuck') return 'stuck'
  if (stage === 'no_match') return 'no_match'
  if (stage === 'not_released') return 'upcoming'
  if (stage === 'available') return 'done'
  return 'active'
}

// Pas de version qui convient : « sorti le 3 nov. · cherché il y a 2 j · nouvelle recherche cette nuit »
export function waitingDetail(r, t) {
  const p = r.progress
  if (p?.stage !== 'no_match') return ''
  const parts = []
  if (p.since) parts.push(r.media_type === 'tv' ? t('diffusé le {date}', { date: formatDate(p.since) }) : t('sorti le {date}', { date: formatDate(p.since) }))
  if (p.last_search) parts.push(t('cherché {when}', { when: relativeTime(p.last_search) }))
  parts.push(p.night ? t('nouvelle recherche cette nuit') : t('pas de recherche automatique (recherche de nuit désactivée)'))
  return parts.join(' · ')
}

// Raisons des refus (administrateur) : une ou deux formes selon le nombre (n > 1)
const WHY = {
  language: ['{n} pas en français', '{n} pas en français'],
  unknown: ['{n} au titre non reconnu', '{n} au titre non reconnu'],
  quality: ['{n} en qualité non voulue', '{n} en qualité non voulue'],
  too_big: ['{n} trop grosse', '{n} trop grosses'],
  too_small: ['{n} trop petite', '{n} trop petites'],
  blocklisted: ['{n} sur liste noire', '{n} sur liste noire'],
  seeders: ['{n} sans sources', '{n} sans sources'],
  have: ['{n} pas mieux que le fichier actuel', '{n} pas mieux que le fichier actuel'],
  score: ['{n} aux formats insuffisants', '{n} aux formats insuffisants'],
  delay: ['{n} en délai d’attente', '{n} en délai d’attente'],
  other: ['{n} pour une autre raison', '{n} pour d’autres raisons'],
}

// « 12 versions trouvées : 8 pas en français, 4 trop grosses · au 12 déc. »
export function whyDetail(why, t) {
  if (!why) return ''
  const when = t('au {date}', { date: formatDate(why.at) })
  if (!why.total) return `${t('Aucune version trouvée')} · ${when}`
  const found = why.total > 1 ? t('{n} versions trouvées', { n: why.total }) : t('{n} version trouvée', { n: why.total })
  const parts = Object.entries(why.counts || {}).map(([k, n]) => t((WHY[k] || WHY.other)[n > 1 ? 1 : 0], { n }))
  if (why.accepted) parts.push(why.accepted > 1 ? t('{n} acceptées', { n: why.accepted }) : t('{n} acceptée', { n: why.accepted }))
  return `${found} : ${parts.join(', ')} · ${when}`
}
