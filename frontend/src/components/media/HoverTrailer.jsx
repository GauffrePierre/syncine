import { useEffect, useRef, useState } from 'react'
import { createPortal } from 'react-dom'
import { useNavigate } from 'react-router'
import { useQuery } from '@tanstack/react-query'
import { Play, Volume2, VolumeX, X } from 'lucide-react'
import { tmdb } from '../../services/tmdb'
import { useSettings } from '../../hooks/useMedia'
import { detailPath } from '../../lib/format'
import { applySound, canAutoplay, embedUrl, touchOnly, trailerSound, usePlayerReady } from '../../lib/trailer'
import { toast } from '../../store/uiStore'
import { useT } from '../../i18n'

const DELAY = 900 // ms de survol avant de lancer l'extrait (un simple passage de la souris ne charge rien)
const TOLERANCE = 80 // px (≈ 2 cm) : la souris peut sortir de l'aperçu de cette distance sans le fermer

/**
 * Extrait au survol d'une affiche (ordinateur seulement, réglage « autoplay_trailers ») : après DELAY ms sur la bande
 * centrale de l'affiche (pas sur le haut, où sont les logos et « Demander l'ajout », ni sur le bas, où sont les quatre
 * boutons), la bande-annonce s'ouvre dans un aperçu 16:9 posé sur l'affiche (portail : hors des rangées qui
 * défilent). Un clic sur l'aperçu ouvre la fiche ; bouton son en haut à droite (choix retenu). L'aperçu se ferme
 * quand la souris s'en éloigne de plus de TOLERANCE px, ou quand la page défile.
 * Écran tactile : pas de survol ; petit bouton ▶ en haut à droite de l'affiche, le même aperçu s'ouvre d'un toucher
 * (fermé en touchant ailleurs, avec ✕, ou quand la page défile).
 * Renvoie ref (l'affiche, pour placer l'aperçu), zone (la bande qui déclenche), button (▶, écran tactile) et preview.
 */
export function useHoverTrailer(item) {
  const t = useT()
  const { data: settings } = useSettings()
  const allowed = !!item?.id && settings?.autoplay_trailers !== false
  const hover = allowed && canAutoplay({ hoverOnly: true })
  const touch = allowed && !hover && touchOnly()
  const enabled = hover || touch
  const ref = useRef(null)
  const timer = useRef(0)
  const [armed, setArmed] = useState(false)
  const { data } = useQuery({
    queryKey: ['trailer', item?.media_type, item?.id],
    queryFn: () => tmdb.trailer(item.media_type, item.id),
    enabled: enabled && armed,
    staleTime: Infinity,
  })
  const open = armed && !!data?.key
  useEffect(() => () => clearTimeout(timer.current), [])
  // Lancé d'un toucher, mais pas de bande-annonce pour ce titre
  useEffect(() => {
    if (armed && data && !data.key) {
      toast(t('Pas de bande-annonce pour ce titre'))
      setArmed(false)
    }
  }, [armed, data, t])
  useEffect(() => {
    if (!armed) return
    const close = () => setArmed(false)
    window.addEventListener('scroll', close, { passive: true, capture: true })
    window.addEventListener('blur', close)
    return () => {
      window.removeEventListener('scroll', close, { capture: true })
      window.removeEventListener('blur', close)
    }
  }, [armed])
  if (!enabled) return { ref, zone: null, button: null, preview: null }
  const button = touch ? (
    <button
      type="button"
      onClick={(e) => {
        e.preventDefault() // dans le lien de la carte : pas d'ouverture de la fiche
        e.stopPropagation()
        setArmed(true)
      }}
      title={t('Voir l’extrait')}
      aria-label={t('Voir l’extrait')}
      className="flex h-6 w-6 items-center justify-center rounded-full bg-black/60 text-white backdrop-blur-md"
    >
      <Play className="h-3 w-3 translate-x-px fill-current" />
    </button>
  ) : null
  const zone = !hover ? null : (
    <div
      className="absolute inset-x-0 bottom-[72px] top-14"
      aria-hidden="true"
      onMouseEnter={() => {
        clearTimeout(timer.current)
        timer.current = setTimeout(() => setArmed(true), DELAY)
      }}
      onMouseLeave={() => {
        clearTimeout(timer.current)
        if (!open) setArmed(false) // aperçu ouvert : c'est lui qui décide de se fermer (TOLERANCE)
      }}
    />
  )
  const preview = open && ref.current ? <TrailerPopup anchor={ref.current} trailerKey={data.key} item={item} touch={touch} onClose={() => setArmed(false)} /> : null
  return { ref, zone, button, preview }
}

function TrailerPopup({ anchor, trailerKey, item, touch, onClose }) {
  const t = useT()
  const navigate = useNavigate()
  const frame = useRef(null)
  const box = useRef(null)
  const [sound, setSound] = useState(trailerSound.get)
  const ready = usePlayerReady(frame, true, 1500, () => setSound(false)) // son refusé par le navigateur : repart sans

  // Écran tactile : fermé en touchant en dehors de l'aperçu
  useEffect(() => {
    if (!touch) return
    const onDown = (e) => {
      if (!box.current?.contains(e.target)) onClose()
    }
    document.addEventListener('pointerdown', onDown, true)
    return () => document.removeEventListener('pointerdown', onDown, true)
  }, [touch, onClose])
  // Fermé quand la souris s'éloigne de l'aperçu de plus de TOLERANCE px
  useEffect(() => {
    if (touch) return
    const onMove = (e) => {
      const r = box.current?.getBoundingClientRect()
      if (!r) return
      const dx = Math.max(r.left - e.clientX, 0, e.clientX - r.right)
      const dy = Math.max(r.top - e.clientY, 0, e.clientY - r.bottom)
      if (Math.hypot(dx, dy) > TOLERANCE) onClose()
    }
    window.addEventListener('mousemove', onMove)
    return () => window.removeEventListener('mousemove', onMove)
  }, [touch, onClose])
  // Son retenu : remis une fois la vidéo partie (elle démarre toujours sans le son)
  useEffect(() => {
    if (ready) applySound(frame.current, sound)
  }, [ready, sound])

  const toggle = (e) => {
    e.stopPropagation()
    trailerSound.set(!sound)
    setSound(!sound)
  }

  const close = (e) => {
    e.stopPropagation()
    onClose()
  }

  const r = anchor.getBoundingClientRect()
  // 400 px au moins : en dessous, YouTube passe à l'interface « petit lecteur » (boutons par-dessus la vidéo)
  const w = Math.min(Math.max(400, r.width * 2.6), window.innerWidth - 16)
  const h = (w * 9) / 16
  const left = Math.min(Math.max(8, r.left + r.width / 2 - w / 2), window.innerWidth - w - 8)
  const top = Math.min(Math.max(8, r.top + r.height / 2 - h / 2), window.innerHeight - h - 8)
  return createPortal(
    <div
      ref={box}
      style={{ left, top, width: w, height: h }}
      onClick={() => navigate(detailPath(item))}
      role="link"
      title={item.title}
      className="fixed z-50 cursor-pointer overflow-hidden rounded-2xl bg-black shadow-2xl shadow-black/60 ring-1 ring-white/10"
    >
      {item.backdrop && <img src={item.backdrop} alt="" className="absolute inset-0 h-full w-full object-cover" />}
      <iframe
        ref={frame}
        src={embedUrl(trailerKey, { start: 6 })}
        title={item.title}
        allow="autoplay; encrypted-media"
        tabIndex={-1}
        className={`pointer-events-none absolute -left-[17.5%] -top-[17.5%] h-[135%] w-[135%] transition-opacity duration-500 ${ready ? 'opacity-100' : 'opacity-0'}`}
      />
      <div className="absolute inset-x-0 bottom-0 bg-gradient-to-t from-black/80 to-transparent px-3 pb-2 pt-6">
        <p className="truncate text-sm font-semibold text-white drop-shadow">{item.title}</p>
      </div>
      <button
        type="button"
        onClick={toggle}
        title={sound ? t('Couper le son') : t('Activer le son')}
        aria-label={sound ? t('Couper le son') : t('Activer le son')}
        className="absolute right-2 top-2 rounded-full bg-black/50 p-1.5 text-white backdrop-blur-md transition hover:bg-black/70"
      >
        {sound ? <Volume2 className="h-4 w-4" /> : <VolumeX className="h-4 w-4" />}
      </button>
      {touch && (
        <button
          type="button"
          onClick={close}
          title={t('Fermer')}
          aria-label={t('Fermer')}
          className="absolute left-2 top-2 rounded-full bg-black/50 p-1.5 text-white backdrop-blur-md"
        >
          <X className="h-4 w-4" />
        </button>
      )}
    </div>,
    document.body,
  )
}
