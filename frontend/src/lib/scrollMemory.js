// Position de défilement de chaque page visitée (clé de l'entrée d'historique), pour la retrouver au retour arrière.
// Gardée en sessionStorage : elle survit au rechargement de l'onglet, pas à sa fermeture.
const KEY = 'syncine.scroll'
const MAX = 50

const read = () => {
  try {
    return JSON.parse(sessionStorage.getItem(KEY) || '{}')
  } catch {
    return {}
  }
}

export function saveScroll(key, y) {
  const all = read()
  all[key] = Math.round(y)
  const keys = Object.keys(all)
  if (keys.length > MAX) keys.slice(0, keys.length - MAX).forEach((k) => delete all[k])
  try {
    sessionStorage.setItem(KEY, JSON.stringify(all))
  } catch {
    /* stockage indisponible : pas de mémoire du défilement */
  }
}

export const savedScroll = (key) => read()[key]

/**
 * Revient à la position y une fois la page assez haute (données encore en cours d'affichage) : essais à chaque image
 * pendant 1,5 s au plus, arrêtés si l'utilisateur fait défiler entre-temps.
 */
export function restoreScroll(y) {
  const until = performance.now() + 1500
  let cancelled = false
  const stop = () => (cancelled = true)
  window.addEventListener('wheel', stop, { once: true, passive: true })
  window.addEventListener('touchstart', stop, { once: true, passive: true })
  const step = () => {
    if (cancelled) return
    const reachable = document.documentElement.scrollHeight - window.innerHeight >= y
    window.scrollTo(0, y)
    if (!reachable && performance.now() < until) requestAnimationFrame(step)
    else {
      window.removeEventListener('wheel', stop)
      window.removeEventListener('touchstart', stop)
    }
  }
  requestAnimationFrame(step)
}
