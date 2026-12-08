import { useQuery } from '@tanstack/react-query'
import { Clock, Download, Loader2, X } from 'lucide-react'
import { useIsAdmin } from '../../hooks/useAuth'
import { useStatus } from '../../hooks/useMedia'
import { useCancelRequest, useRequestTitle } from '../../hooks/useRequestTitle'
import { requests } from '../../services/requests'
import { useT } from '../../i18n'

const OPEN = ['pending', 'sent']

/**
 * Administrateur : « Demander l'ajout » depuis l'affiche, sous les logos des plateformes. Seulement pour un titre
 * absent de la bibliothèque, quand Radarr / Sonarr (ou Seerr) peut le recevoir. Titre déjà demandé : horloge ; un
 * clic annule la demande (après confirmation).
 * Comme les autres raccourcis de l'affiche : au survol sur ordinateur, toujours visible sur écran tactile.
 */
export default function RequestShortcut({ item }) {
  const isAdmin = useIsAdmin()
  const { data: status } = useStatus()
  const arr = item.media_type === 'movie' ? status?.radarr : status?.sonarr
  const usable = isAdmin && !item.in_plex && (arr?.ready || status?.seerr?.configured)
  if (!usable) return null
  return <Shortcut item={item} />
}

function Shortcut({ item }) {
  const t = useT()
  const { ask, busy, dialog } = useRequestTitle(item)
  // Même liste que le compteur de la barre latérale : une seule requête pour toutes les affiches
  const { data: queue } = useQuery({ queryKey: ['requests', 'all'], queryFn: () => requests.list('all'), staleTime: 60_000 })
  const { cancel, busy: cancelling } = useCancelRequest()
  const request = (queue?.results || []).find((r) => r.media_type === item.media_type && Number(r.tmdb_id) === Number(item.id) && OPEN.includes(r.status))
  const requested = !!request
  const label = requested ? t('Déjà demandé') : t("Demander l'ajout")
  const Icon = busy || cancelling ? Loader2 : requested ? Clock : Download
  return (
    <>
      <button
        type="button"
        onClick={(e) => {
          // Le bouton est dans le lien de la carte : pas d'ouverture de la fiche
          e.preventDefault()
          e.stopPropagation()
          if (busy || cancelling) return
          if (requested) cancel(request, item.title)
          else ask()
        }}
        title={requested ? t('Déjà demandé : cliquer pour annuler') : label}
        aria-label={label}
        className={`absolute left-2 top-8 flex h-6 w-6 items-center justify-center rounded-full backdrop-blur-md transition-opacity duration-200 [@media(hover:hover)]:opacity-0 [@media(hover:hover)]:group-focus-within:opacity-100 [@media(hover:hover)]:group-hover:opacity-100 ${
          requested ? 'group/req bg-black/60 text-amber-400 hover:bg-red-500/80 hover:text-white' : 'bg-black/60 text-white hover:bg-accent'
        }`}
      >
        {/* Déjà demandé : la croix d'annulation remplace l'horloge au survol */}
        <Icon className={`h-3.5 w-3.5 ${busy || cancelling ? 'animate-spin' : ''} ${requested && !cancelling ? 'group-hover/req:hidden' : ''}`} />
        {requested && !cancelling && <X className="hidden h-3.5 w-3.5 group-hover/req:block" />}
      </button>
      {/* Fenêtre affichée hors de la carte (portail) ; ses clics ne doivent pas remonter jusqu'au lien de la carte */}
      {dialog && <span onClick={(e) => e.stopPropagation()}>{dialog}</span>}
    </>
  )
}
