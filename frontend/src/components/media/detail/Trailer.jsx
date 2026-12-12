import { useState } from 'react'
import { Play } from 'lucide-react'
import { useT } from '../../../i18n'

/** Étiquette d'une version : « local » = langue de l'utilisateur (VF en français), « original » = VO, sinon le code. */
export function versionLabel(version, t) {
  return version === 'local' ? t('VF') : version === 'original' ? t('VO') : version || ''
}

/**
 * Bandes-annonces YouTube, chargées seulement au clic (vie privée + performance) : celle dans la langue de
 * l'utilisateur et, à côté, celle en VO quand elle existe. Au repos, des vignettes à la taille du reste de la fiche ;
 * au clic, la vidéo choisie s'agrandit sur toute la largeur et se lance (bouton pour passer à l'autre version).
 */
export default function Trailer({ trailers, trailer, backdrop }) {
  const t = useT()
  const list = trailers?.length ? trailers : trailer ? [trailer] : []
  const [playing, setPlaying] = useState(null) // index de la vidéo lancée
  if (!list.length) return null
  const current = playing != null ? list[playing] : null
  const two = list.length > 1
  return (
    <section className="mb-10" id="trailer">
      <div className="mb-4 flex items-center gap-3">
        <h2 className="text-lg font-semibold">{two ? t('Bandes-annonces') : t('Bande-annonce')}</h2>
        {current && two && (
          <div className="flex gap-1">
            {list.map((v, i) => (
              <button
                key={v.key}
                onClick={() => setPlaying(i)}
                className={`rounded-md px-2 py-0.5 text-xs font-semibold transition ${i === playing ? 'bg-accent text-white' : 'bg-bg3 text-text2 hover:text-text'}`}
              >
                {versionLabel(v.version, t)}
              </button>
            ))}
          </div>
        )}
      </div>
      {current ? (
        <div className="relative aspect-video w-full overflow-hidden rounded-2xl bg-black">
          <iframe
            key={current.key}
            className="absolute inset-0 h-full w-full"
            src={`https://www.youtube-nocookie.com/embed/${encodeURIComponent(current.key)}?autoplay=1&rel=0`}
            title={current.name || t('Bande-annonce')}
            allow="autoplay; encrypted-media; picture-in-picture; fullscreen"
            allowFullScreen
          />
        </div>
      ) : (
        <div className={`grid gap-3 ${two ? 'max-w-4xl sm:grid-cols-2' : 'max-w-xl'}`}>
          {list.map((v, i) => (
            <button
              key={v.key}
              onClick={() => setPlaying(i)}
              className="group relative aspect-video overflow-hidden rounded-2xl bg-black"
              aria-label={`${t('Lire la bande-annonce')}${v.version ? ` (${versionLabel(v.version, t)})` : ''}`}
            >
              <img
                src={`https://i.ytimg.com/vi/${encodeURIComponent(v.key)}/hqdefault.jpg`}
                onError={(e) => backdrop && (e.currentTarget.src = backdrop)}
                alt=""
                className="h-full w-full object-cover opacity-80 transition group-hover:opacity-100"
              />
              <span className="absolute inset-0 flex items-center justify-center">
                <span className="flex h-14 w-14 items-center justify-center rounded-full bg-white/20 backdrop-blur-md transition group-hover:scale-110">
                  <Play className="ml-1 h-6 w-6 fill-white text-white" />
                </span>
              </span>
              {v.version && (
                <span className="absolute left-3 top-3 rounded-md bg-black/60 px-1.5 py-0.5 text-[11px] font-semibold text-white backdrop-blur-md">
                  {versionLabel(v.version, t)}
                </span>
              )}
              <span className="absolute inset-x-4 bottom-3 truncate text-left text-sm font-medium text-white drop-shadow">{v.name}</span>
            </button>
          ))}
        </div>
      )}
    </section>
  )
}
