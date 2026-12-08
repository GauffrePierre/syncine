import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { Search, SlidersHorizontal } from 'lucide-react'
import ChangeQuality from './ChangeQuality'
import Releases from './Releases'
import { plex } from '../../../services/plex'
import { useStatus } from '../../../hooks/useMedia'
import { useT } from '../../../i18n'

const chip = 'rounded-md border border-line bg-bg2/80 px-1.5 py-0.5 text-[11px] font-medium text-text2 backdrop-blur-md'
const HDR_CLS = { 'Dolby Vision': 'border-fuchsia-500/40 text-fuchsia-300', HDR10: 'border-amber-500/40 text-amber-300', HLG: 'border-amber-500/40 text-amber-300' }

// Boutons d'administration (Radarr / Sonarr) : détourés pour se voir sur l'image de fond
const action =
  'inline-flex items-center gap-1.5 rounded-lg border border-accent/40 bg-accent/10 px-2.5 py-1 text-xs font-medium text-text backdrop-blur-md transition duration-200 hover:-translate-y-0.5 hover:border-accent hover:bg-accent/20 hover:shadow-lg hover:shadow-black/25 active:translate-y-0 active:scale-[0.97]'

const unique = (list) => [...new Set(list.filter(Boolean))]
const seasonsText = (t, seasons) =>
  seasons.length === 1 ? t('saison {n}', { n: seasons[0] }) : seasons.length > 1 ? t('saisons {from} à {to}', { from: seasons[0], to: seasons[seasons.length - 1] }) : ''

// Une version (film) ou un groupe d'épisodes (série) : définition, HDR, codec, audio principal, langues, taille
function Line({ v, multiple }) {
  const t = useT()
  const a = v.audio?.[0]
  const audio = a && [a.codec, a.channels, a.atmos && 'Atmos'].filter(Boolean).join(' ')
  const languages = unique((v.audio || []).map((x) => x.language))
  return (
    <div className="flex flex-wrap items-center gap-1.5">
      {v.resolution && <span className={`${chip} border-accent/50 text-text`}>{v.resolution}</span>}
      {v.hdr && <span className={`${chip} ${HDR_CLS[v.hdr] || ''}`}>{v.hdr}</span>}
      {v.video_codec && <span className={chip}>{v.video_codec}</span>}
      {audio && <span className={chip}>{audio}</span>}
      {languages.length > 0 && <span className={chip}>{t('Audio : {list}', { list: languages.join(', ') })}</span>}
      {v.subtitles?.length > 0 && <span className={chip}>{t('Sous-titres : {list}', { list: v.subtitles.join(', ') })}</span>}
      {v.episodes != null && multiple && (
        <span className="text-[11px] text-text3">
          {[t('{n} épisodes', { n: v.episodes }), seasonsText(t, v.seasons || [])].filter(Boolean).join(' · ')}
        </span>
      )}
      {v.size_gb && <span className="text-[11px] text-text3">{t('{n} Go', { n: v.size_gb })}</span>}
    </div>
  )
}

/**
 * Qualité des fichiers du titre dans la bibliothèque Plex, près du haut de la fiche. Administrateur avec Radarr /
 * Sonarr : boutons « Qualité et dossier » (changer, relancer le téléchargement) et « Choix de la source » (recherche interactive).
 */
export default function FileQuality({ d, mediaType }) {
  const t = useT()
  const [open, setOpen] = useState(null) // 'quality' | 'sources'
  const { data: status } = useStatus()
  const inPlex = d.plex?.available && d.plex?.server === 'plex'
  const { data } = useQuery({ queryKey: ['file-quality', mediaType, String(d.id)], queryFn: () => plex.quality(mediaType, d.id), enabled: !!inPlex, staleTime: 10 * 60_000 })
  const arr = mediaType === 'movie' ? status?.radarr : status?.sonarr // présent seulement pour l'administrateur principal
  const canChange = !!arr?.configured
  const versions = data?.available ? data.versions || [] : []
  if (!versions.length && !canChange) return null
  return (
    <div className="mt-2 space-y-1.5">
      {versions.map((v, i) => (
        <Line key={i} v={v} multiple={versions.length > 1} />
      ))}
      {canChange && (
        <div className="flex flex-wrap gap-2 pt-0.5">
          <button onClick={() => setOpen('quality')} className={action}>
            <SlidersHorizontal className="h-3.5 w-3.5 text-accent" /> {t('Qualité et dossier')}
          </button>
          <button onClick={() => setOpen('sources')} className={action}>
            <Search className="h-3.5 w-3.5 text-accent" /> {t('Choix de la source')}
          </button>
        </div>
      )}
      {open === 'quality' && <ChangeQuality d={d} mediaType={mediaType} onClose={() => setOpen(null)} />}
      {open === 'sources' && <Releases d={d} mediaType={mediaType} onClose={() => setOpen(null)} />}
    </div>
  )
}
