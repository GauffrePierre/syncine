import { useState } from 'react'
import { Link } from 'react-router'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { ArrowRight, Check, ChevronDown, Download, Inbox, Search, SlidersHorizontal, Trash2, X } from 'lucide-react'
import Poster from '../media/Poster'
import Button from '../ui/Button'
import AcceptRequest from './AcceptRequest'
import ChangeQuality from '../media/detail/ChangeQuality'
import Releases from '../media/detail/Releases'
import { progressDetail, requestGroup, requestStatus, requests, waitingDetail, whyDetail } from '../../services/requests'
import { useIsAdmin } from '../../hooks/useAuth'
import { useStatus } from '../../hooks/useMedia'
import { relativeTime } from '../../lib/format'
import { toast } from '../../store/uiStore'
import { useT } from '../../i18n'

const DEST_LABELS = { radarr: 'Radarr', sonarr: 'Sonarr', seerr: 'Seerr' }

/**
 * Demandes d'ajout à la bibliothèque du serveur (Plex, Jellyfin ou Emby).
 * scope="mine" (Profil) : les demandes du compte ; il peut retirer celles encore en attente.
 * scope="all" (Espace admin) : la file de tous les comptes, avec les actions de l'administrateur.
 */
export default function RequestsPanel({ scope = 'mine' }) {
  const t = useT()
  const qc = useQueryClient()
  const isAdmin = useIsAdmin()
  const manage = scope === 'all'
  const [accepting, setAccepting] = useState(null) // demande à accepter (catégorie et qualité Radarr / Sonarr)
  const [editing, setEditing] = useState(null) // demande envoyée : { r, what: 'quality' | 'sources' }
  const { data: status } = useStatus()
  // Demande envoyée à Radarr / Sonarr : qualité, dossier et sources modifiables (administrateur principal seulement)
  const editable = (r) => manage && r.status === 'sent' && (r.sent_to === 'radarr' || r.sent_to === 'sonarr') && !!status?.[r.sent_to]?.configured
  // Avancement en direct : relue toutes les 30 s tant qu'une demande est suivie dans Radarr / Sonarr
  const { data, isLoading } = useQuery({
    queryKey: ['requests', scope],
    queryFn: () => requests.list(scope),
    refetchInterval: (q) => ((q.state.data?.results || []).some((r) => r.progress) ? 30_000 : false),
  })
  const act = useMutation({
    mutationFn: ({ fn }) => fn(),
    onSuccess: (_, { message }) => {
      if (message) toast(message, 'success')
      qc.invalidateQueries({ queryKey: ['requests'] })
      qc.invalidateQueries({ queryKey: ['media'] })
    },
    onError: (e) => toast(e.message, 'error'),
  })

  if (isLoading) return null
  const list = data?.results || []
  // Groupes repliables, du plus urgent au moins urgent (services/requests.js : requestGroup)
  const by = (key) => list.filter((r) => requestGroup(r) === key)
  const upcoming = by('upcoming').sort((a, b) => (a.progress?.date || '9999').localeCompare(b.progress?.date || '9999'))
  const groups = [
    { key: 'review', title: manage ? t('À valider') : t('En attente de validation'), items: by('review') },
    { key: 'active', title: t('En téléchargement'), items: by('active') },
    { key: 'stuck', title: manage ? t('À regarder') : t('Bloquées'), items: by('stuck'),
      hint: manage ? t('Téléchargement à l’arrêt ou import refusé : le détail est sous chaque titre.') : t('Un souci au téléchargement : l’administrateur est prévenu.') },
    { key: 'no_match', title: t('Pas de version qui convient'), items: by('no_match'),
      hint: t('Sortis, mais aucune version ne correspond encore aux réglages (langue, qualité, taille). Nouvelle recherche chaque nuit.') },
    { key: 'upcoming', title: t('Pas encore sortis'), items: upcoming },
  ]
  const done = by('done')
  const anyOpen = groups.some((g) => g.items.length)

  const footer = !manage && (
    <div className="mt-3 flex flex-wrap items-center justify-between gap-2 text-xs text-text3">
      <span>
        {data?.direct ? t('Tes demandes sont acceptées tout de suite, sans validation.') : t("Tes demandes sont transmises à l'administrateur.")}
      </span>
      {isAdmin && (
        <Link to="/profile?tab=admin&section=requests" className="inline-flex items-center gap-1 text-accent2 hover:underline">
          {t('Voir toutes les demandes')} <ArrowRight className="h-3.5 w-3.5" />
        </Link>
      )}
    </div>
  )

  if (!list.length) {
    return (
      <>
        <div className="flex items-center gap-3 rounded-2xl border border-dashed border-line p-4 text-sm text-text2">
          <Inbox className="h-5 w-5 shrink-0 text-text3" />
          {manage ? t('Aucune demande pour le moment.') : t("Aucune demande. Le bouton « Demander l'ajout » apparaît sur la fiche des titres absents de ta bibliothèque.")}
        </div>
        {footer}
      </>
    )
  }

  const renderRow = (r) => {
    const st = requestStatus(r)
    const dest = data?.send_to?.[r.media_type]
    const pending = r.status === 'pending'
    return (
      <div key={r.id} className="flex flex-wrap items-center gap-2.5 rounded-xl border border-line bg-bg2 px-2.5 py-2">
        <Link to={`/${r.media_type}/${r.tmdb_id}`} className="h-12 w-8 shrink-0 overflow-hidden rounded-md">
          <Poster src={r.poster} title={r.title} mediaType={r.media_type} rounded="rounded-md" />
        </Link>
        <div className="min-w-0 flex-1 basis-48">
          <Link to={`/${r.media_type}/${r.tmdb_id}`} className="block truncate text-sm font-medium hover:text-accent2">
            {r.title} {r.year && <span className="text-text3">({r.year})</span>}
          </Link>
          <p className="mt-0.5 flex flex-wrap items-center gap-x-2 gap-y-1 text-[11px] text-text3">
            <span className={`rounded-md px-1.5 py-0.5 font-medium ${st.cls}`}>
              {t(st.label, st.params)}
              {progressDetail(r.progress, t) && ` · ${progressDetail(r.progress, t)}`}
              {manage && r.sent_category && ` · ${r.sent_category}`}
            </span>
            {manage && r.user_name && <span className="text-text2">{r.user_name}</span>}
            {relativeTime(r.created_at)}
          </p>
          {waitingDetail(r, t) && <p className="mt-0.5 text-[11px] text-text3">{waitingDetail(r, t)}</p>}
          {manage && r.progress?.why && <p className="mt-0.5 text-[11px] text-amber-500/90">{whyDetail(r.progress.why, t)}</p>}
          {manage && r.progress?.message && <p className="mt-0.5 break-words text-[11px] text-red-400">{r.progress.message}</p>}
        </div>
        <div className="ml-auto flex shrink-0 flex-wrap justify-end gap-1">
          {manage && pending && dest && (
            <Button size="sm" icon={Download} title={t('Accepter : envoi à {name}', { name: DEST_LABELS[dest] })} onClick={() => (dest === 'seerr' ? act.mutate({ fn: () => requests.accept(r.id), message: t('Demande acceptée : envoyée à {name}', { name: DEST_LABELS[dest] }) }) : setAccepting(r))}>
              {t('Accepter')}
            </Button>
          )}
          {manage && pending && (
            <>
              <Button size="sm" variant="ghost" title={t('Marquer comme ajoutée')} onClick={() => act.mutate({ fn: () => requests.setStatus(r.id, 'available'), message: t('Marquée disponible') })}>
                <Check className="h-4 w-4" />
              </Button>
              <Button size="sm" variant="ghost" title={t('Refuser')} onClick={() => act.mutate({ fn: () => requests.setStatus(r.id, 'declined'), message: t('Demande refusée') })}>
                <X className="h-4 w-4" />
              </Button>
            </>
          )}
          {editable(r) && (
            <>
              <Button size="sm" variant="ghost" title={t('Qualité et dossier')} aria-label={t('Qualité et dossier')} onClick={() => setEditing({ r, what: 'quality' })}>
                <SlidersHorizontal className="h-4 w-4" />
              </Button>
              <Button size="sm" variant="ghost" title={t('Choix de la source')} aria-label={t('Choix de la source')} onClick={() => setEditing({ r, what: 'sources' })}>
                <Search className="h-4 w-4" />
              </Button>
            </>
          )}
          {(manage || pending) && (
            <Button size="sm" variant="ghost" title={manage ? t('Supprimer') : t('Retirer ma demande')} onClick={() => act.mutate({ fn: () => requests.remove(r.id) })}>
              <Trash2 className="h-4 w-4" />
            </Button>
          )}
        </div>
      </div>
    )
  }

  return (
    <div className="space-y-3">
      {groups.map((g) => (
        <RequestGroup key={g.key} title={g.title} hint={g.hint} items={g.items} defaultOpen>
          {(r) => renderRow(r)}
        </RequestGroup>
      ))}
      <RequestGroup title={t('Terminées')} items={done} defaultOpen={!anyOpen}>
        {(r) => renderRow(r)}
      </RequestGroup>
      {footer}
      {accepting && <AcceptRequest request={accepting} onClose={() => setAccepting(null)} />}
      {editing?.what === 'quality' && <ChangeQuality d={{ id: editing.r.tmdb_id, title: editing.r.title }} mediaType={editing.r.media_type} onClose={() => setEditing(null)} />}
      {editing?.what === 'sources' && <Releases d={{ id: editing.r.tmdb_id, title: editing.r.title }} mediaType={editing.r.media_type} onClose={() => setEditing(null)} />}
    </div>
  )
}

/** Groupe repliable de demandes : titre, nombre, explication éventuelle, liste (rien s'il est vide). */
function RequestGroup({ title, hint, items, defaultOpen = false, children }) {
  const [open, setOpen] = useState(defaultOpen)
  if (!items.length) return null
  return (
    <section>
      <button
        type="button"
        onClick={() => setOpen(!open)}
        aria-expanded={open}
        className="flex w-full items-center gap-2 rounded-lg px-1 py-1.5 text-sm font-medium text-text2 transition hover:text-text"
      >
        <ChevronDown className={`h-4 w-4 transition-transform ${open ? '' : '-rotate-90'}`} />
        {title}
        <span className="rounded-full bg-bg3 px-2 text-[11px] font-semibold text-text2">{items.length}</span>
      </button>
      {open && hint && <p className="px-1 text-[11px] text-text3">{hint}</p>}
      {open && <div className="mt-1.5 space-y-1.5">{items.map((r) => children(r))}</div>}
    </section>
  )
}
