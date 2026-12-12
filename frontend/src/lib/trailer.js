import { useEffect, useState } from 'react'

// Extraits vidéo (bandes-annonces YouTube via TMDB) qui se lancent seuls : survol des tuiles, fond de la fiche.
// Lecteur youtube-nocookie (autorisé par la CSP, voir backend/app/main.py), chargé seulement quand l'extrait démarre.

const YT_ORIGIN = 'https://www.youtube-nocookie.com'

/** Adresse du lecteur : sans le son, sans commandes, joué une fois ; start : secondes à sauter (logos des studios).
 * Pas de boucle : YouTube la traite comme une liste de lecture et affiche alors ⏮ ⏸ ⏭ par-dessus la vidéo. */
export function embedUrl(key, { start = 0 } = {}) {
  const p = new URLSearchParams({
    autoplay: '1', mute: '1', controls: '0', disablekb: '1', modestbranding: '1', playsinline: '1', rel: '0',
    iv_load_policy: '3', enablejsapi: '1', origin: window.location.origin,
  })
  if (start) p.set('start', String(start))
  return `${YT_ORIGIN}/embed/${encodeURIComponent(key)}?${p}`
}

/**
 * Un extrait peut-il démarrer tout seul ? Jamais en mode économie de données ni avec « réduire les animations ».
 * Ordinateur (souris) : oui. Téléphone ou tablette : seulement si le navigateur dit être en Wi-Fi (ou filaire) ;
 * hoverOnly : survol des tuiles, ordinateur seulement.
 */
export function canAutoplay({ hoverOnly = false } = {}) {
  if (typeof window === 'undefined' || !window.matchMedia) return false
  if (window.matchMedia('(prefers-reduced-motion: reduce)').matches) return false
  const c = navigator.connection
  if (c?.saveData) return false
  if (window.matchMedia('(hover: hover) and (pointer: fine)').matches) return true
  if (hoverOnly) return false
  return c?.type === 'wifi' || c?.type === 'ethernet'
}

/** Écran tactile sans souris (téléphone, tablette) : pas de survol, l'extrait se lance d'un toucher (bouton ▶).
 * Rien en mode économie de données. */
export function touchOnly() {
  if (typeof window === 'undefined' || !window.matchMedia) return false
  return !window.matchMedia('(hover: hover)').matches && !navigator.connection?.saveData
}

const SOUND_KEY = 'syncine.trailerSound'

/** Son des extraits : choix retenu dans le navigateur (aperçus des affiches et haut des fiches), coupé par défaut. */
export const trailerSound = {
  get: () => {
    try {
      return localStorage.getItem(SOUND_KEY) === '1'
    } catch {
      return false
    }
  },
  set: (on) => {
    try {
      localStorage.setItem(SOUND_KEY, on ? '1' : '0')
    } catch {
      // stockage indisponible (navigation privée) : le choix vaut pour cette page
    }
  },
}

/** Le lecteur démarre toujours sans le son (lecture automatique acceptée) ; le son est remis une fois la vidéo
 * partie si c'est le choix retenu. */
export function applySound(iframe, on) {
  ytCommand(iframe, on ? 'unMute' : 'mute')
  if (on) ytCommand(iframe, 'setVolume', [70])
}

/** Commande au lecteur (« mute », « unMute », « setVolume »…), par l'API de l'iframe (enablejsapi=1). */
export function ytCommand(iframe, func, args = []) {
  iframe?.contentWindow?.postMessage(JSON.stringify({ event: 'command', func, args }), YT_ORIGIN)
}

/**
 * Vrai une fois la vidéo partie depuis `delay` ms (le titre et les boutons que YouTube affiche au démarrage ont
 * disparu) : l'extrait apparaît en fondu à ce moment ; faux de nouveau à la fin de la vidéo (l'image revient).
 * Écoute l'état du lecteur (API de l'iframe) ; au plus tard après 8 s, au cas où le lecteur ne répond pas.
 */
export function usePlayerReady(frameRef, active, delay = 1500, onMuted = undefined) {
  const [ready, setReady] = useState(false)
  useEffect(() => {
    setReady(false)
    const el = frameRef.current
    if (!active || !el) return
    let shown = 0
    let fallback = 0
    const show = (ms) => {
      clearTimeout(shown)
      shown = setTimeout(() => setReady(true), ms)
    }
    const onMessage = (e) => {
      if (e.origin !== YT_ORIGIN || e.source !== el.contentWindow) return
      let data
      try {
        data = typeof e.data === 'string' ? JSON.parse(e.data) : e.data
      } catch {
        return
      }
      const state = data?.event === 'onStateChange' ? data.info : data?.event === 'infoDelivery' ? data.info?.playerState : undefined
      if (state === 1 && !shown) show(delay)
      // En pause alors qu'il n'y a pas de commandes : lecture avec le son refusée par le navigateur (aucun clic sur la
      // page avant) ; elle repart sans le son
      if (state === 2) {
        ytCommand(el, 'mute')
        ytCommand(el, 'playVideo')
        onMuted?.()
      }
      if (state === 0) {
        clearTimeout(shown)
        clearTimeout(fallback)
        setReady(false) // fin de la bande-annonce
      }
    }
    const onLoad = () => el.contentWindow?.postMessage(JSON.stringify({ event: 'listening', id: 1, channel: 'widget' }), YT_ORIGIN)
    window.addEventListener('message', onMessage)
    el.addEventListener('load', onLoad)
    fallback = setTimeout(() => setReady(true), 8000)
    return () => {
      window.removeEventListener('message', onMessage)
      el.removeEventListener('load', onLoad)
      clearTimeout(shown)
      clearTimeout(fallback)
    }
  }, [frameRef, active, delay])
  return ready
}
