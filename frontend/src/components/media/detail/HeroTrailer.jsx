import { useEffect, useRef, useState } from 'react'
import { Music, Play, Square, Volume2, VolumeX } from 'lucide-react'
import { applySound, canAutoplay, embedUrl, trailerSound, usePlayerReady } from '../../../lib/trailer'
import { useT } from '../../../i18n'

const START_AFTER = 2000 // ms sur la fiche avant que l'extrait remplace l'image
const THEME_VOLUME = 0.25

/**
 * Haut de la fiche (et carrousel de Découvrir) : le thème musical du titre (Plex, séries de la bibliothèque ; réglage
 * « play_themes ») joue à volume bas dès l'arrivée. active (souris sur le haut de la fiche) : le thème s'arrête et,
 * après `delay` ms, la bande-annonce remplace l'image (réglage « autoplay_trailers », son retenu) ; elle s'arrête
 * quand active redevient faux. Boutons en haut à droite. Sans lancement automatique (téléphone, tablette, réglage
 * coupé, extrait arrêté) : bouton ▶ pour lancer l'extrait d'un toucher.
 */
export default function HeroTrailer({ d, settings, onVisible, delay = START_AFTER, hoverOnly = false, active = true }) {
  const t = useT()
  const key = d.trailer?.key
  const wantVideo = active && !!key && settings?.autoplay_trailers !== false && canAutoplay({ hoverOnly })
  const wantTheme = !!d.plex?.theme && settings?.play_themes !== false
  const [playing, setPlaying] = useState(false)
  const [stopped, setStopped] = useState(false) // arrêté à la main : ▶ pour le relancer
  const [sound, setSound] = useState(false)
  const frame = useRef(null)
  // Le navigateur met la vidéo en pause si on lui remet le son sans clic préalable sur la page : elle repart sans le son
  const ready = usePlayerReady(frame, playing, 1500, () => setSound(false))
  const visible = playing && ready
  // La fiche cache son image pendant que l'extrait est visible (sinon elle transparaît dans le dégradé du bas)
  useEffect(() => onVisible?.(visible), [visible, onVisible])
  useEffect(() => () => onVisible?.(false), [onVisible]) // retiré (fin du survol du carrousel) : l'image revient

  useEffect(() => setStopped(false), [key])
  useEffect(() => {
    setPlaying(false)
    setSound(trailerSound.get()) // son retenu (aperçus des affiches et fiches)
    if (!wantVideo) return
    const timer = setTimeout(() => setPlaying(true), delay)
    return () => clearTimeout(timer)
  }, [key, wantVideo, delay])

  // Coupé dès que la souris est sur le haut de la fiche, ou que l'extrait est lancé d'un toucher
  const theme = useTheme(wantTheme ? `/api/plex/theme/${d.media_type}/${d.id}` : null, active || playing)
  // ▶ : extrait qui ne se lance pas tout seul ici (pas de survol, réglage coupé), ou arrêté à la main
  const showPlay = !!key && !playing && (stopped || settings?.autoplay_trailers === false || !canAutoplay({ hoverOnly: true }))

  // La vidéo démarre sans le son ; le son retenu est remis une fois qu'elle est visible
  useEffect(() => {
    if (visible) applySound(frame.current, sound)
  }, [visible, sound])

  const toggleSound = () => {
    trailerSound.set(!sound)
    setSound(!sound)
  }

  return (
    <>
      {playing && (
        // Le lecteur couvre le cadre comme l'image (unités du conteneur), un peu agrandi : ni bandes noires ni
        // titre YouTube visibles
        <div className="fade-bottom pointer-events-none absolute inset-0 overflow-hidden [container-type:size]" aria-hidden="true">
          <iframe
            ref={frame}
            src={embedUrl(key, { start: 4 })}
            title={d.trailer?.name || d.title}
            allow="autoplay; encrypted-media"
            tabIndex={-1}
            style={{ width: 'max(115cqw, 204.4cqh)', height: 'max(115cqh, 64.7cqw)' }}
            className={`absolute left-1/2 top-1/2 -translate-x-1/2 -translate-y-1/2 transition-opacity duration-1000 ${visible ? 'opacity-100' : 'opacity-0'}`}
          />
        </div>
      )}
      <div className="absolute right-4 top-4 flex gap-2 md:right-8">
        {showPlay && <HeroButton onClick={() => setPlaying(true)} label={t("Lancer l'extrait")} icon={Play} />}
        {theme.available && (
          <HeroButton
            onClick={theme.toggle}
            label={theme.playing ? t('Couper le thème') : t('Jouer le thème')}
            icon={Music}
            active={theme.playing}
          />
        )}
        {visible && (
          <>
            <HeroButton onClick={toggleSound} label={sound ? t('Couper le son') : t('Activer le son')} icon={sound ? Volume2 : VolumeX} active={sound} />
            <HeroButton
              onClick={() => {
                setPlaying(false)
                setStopped(true)
              }}
              label={t("Arrêter l'extrait")}
              icon={Square}
            />
          </>
        )}
      </div>
    </>
  )
}

function HeroButton({ onClick, label, icon: Icon, active }) {
  return (
    <button
      onClick={onClick}
      title={label}
      aria-label={label}
      className={`rounded-full p-2 backdrop-blur-md transition ${active ? 'bg-white/25 text-white' : 'bg-black/40 text-white/80 hover:bg-black/60 hover:text-white'}`}
    >
      <Icon className="h-5 w-5" />
    </button>
  )
}

/** Thème musical : joué une fois à l'ouverture (volume bas), coupé quand l'extrait passe avec le son. Un navigateur
 * qui refuse la lecture automatique laisse le bouton « Jouer le thème ». */
function useTheme(src, videoSound) {
  const audio = useRef(null)
  const [playing, setPlaying] = useState(false)
  const [available, setAvailable] = useState(false)

  useEffect(() => {
    setAvailable(false)
    setPlaying(false)
    if (!src) return
    const a = new Audio(src)
    a.volume = THEME_VOLUME
    audio.current = a
    // Les événements d'un lecteur remplacé (autre fiche) sont ignorés : vider sa source déclenche une erreur différée
    let alive = true
    a.addEventListener('canplay', () => alive && setAvailable(true), { once: true })
    a.addEventListener('ended', () => alive && setPlaying(false))
    a.addEventListener('error', () => alive && setAvailable(false))
    a.play().then(() => alive && setPlaying(true)).catch(() => alive && setPlaying(false))
    return () => {
      alive = false
      a.pause()
      a.removeAttribute('src')
      a.load()
      audio.current = null
    }
  }, [src])

  useEffect(() => {
    if (videoSound && audio.current && !audio.current.paused) {
      audio.current.pause()
      setPlaying(false)
    }
  }, [videoSound])

  const toggle = () => {
    const a = audio.current
    if (!a) return
    if (a.paused) a.play().then(() => setPlaying(true)).catch(() => {})
    else {
      a.pause()
      setPlaying(false)
    }
  }
  return { available, playing, toggle }
}
