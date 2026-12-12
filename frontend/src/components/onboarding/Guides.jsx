import { useQuery } from '@tanstack/react-query'
import { Bookmark, Check, Compass, Inbox, Layers, PlayCircle, Search, Settings2 } from 'lucide-react'
import { admin } from '../../services/admin'
import { SERVER_LABELS } from '../ui/PlatformBadge'
import { useT } from '../../i18n'

// Écrans de fin de l'assistant : prise en main (tous les comptes) et état du serveur (administrateur)

function Tip({ icon: Icon, title, children }) {
  return (
    <li className="flex items-start gap-3 rounded-2xl border border-line bg-bg2 p-4">
      <Icon className="mt-0.5 h-5 w-5 shrink-0 text-accent2" />
      <div className="min-w-0">
        <p className="text-sm font-medium">{title}</p>
        <p className="mt-0.5 text-xs text-text2">{children}</p>
      </div>
    </li>
  )
}

// Prise en main : où trouver quoi, en quelques cartes
export function Tour({ status, compact = false }) {
  const t = useT()
  const server = SERVER_LABELS[status?.media?.server] || 'Plex'
  const canRequest = status?.media?.configured && (status?.seerr?.configured || status?.radarr?.configured || status?.sonarr?.configured)
  return (
    <ul className="grid gap-3 sm:grid-cols-2">
      <Tip icon={Compass} title={t('Découvrir')}>
        {t('Suggestions faites pour toi, tendances et nouveautés de tes plateformes. « Pour ce soir » choisit à ta place.')}
      </Tip>
      <Tip icon={PlayCircle} title={t('Extraits et fiches')}>
        {t('Laisse la souris sur une affiche pour voir l’extrait (▶ sur téléphone). La fiche dit où regarder chaque titre.')}
      </Tip>
      {!compact && (
        <Tip icon={Search} title={t('Recherche')}>
          {t('La loupe, en haut, trouve un film, une série ou une personne.')}
        </Tip>
      )}
      <Tip icon={Bookmark} title={t('Watchlist et notes')}>
        {t('Ajoute ce que tu veux voir, note ce que tu as vu : tout est synchronisé avec tes comptes reliés.')}
      </Tip>
      {canRequest && (
        <Tip icon={Inbox} title={t('Demander un titre')}>
          {t('Un titre absent de {server} ? « Demander l’ajout » sur sa fiche, puis suis son avancement dans Profil → Mes demandes.', { server })}
        </Tip>
      )}
      <Tip icon={Layers} title={t('Mode swipe')}>
        {t('Un titre à la fois : passe, ajoute ou aime. Tes suggestions s’affinent très vite.')}
      </Tip>
    </ul>
  )
}

// Administrateur : ce qui est réglé sur le serveur, et ce qui peut attendre
export function ServerChecklist({ status, settings }) {
  const t = useT()
  const { data: users } = useQuery({ queryKey: ['admin', 'users'], queryFn: admin.users })
  const library = status?.plex?.configured || status?.jellyfin?.configured
  const count = users?.results?.length || 0
  const rows = [
    { key: 'tmdb', label: 'TMDB', on: status?.tmdb?.configured, desc: t('Fiches, affiches, tendances et sorties : indispensable.') },
    { key: 'library', label: t('Bibliothèque'), on: library, desc: t('Plex, Jellyfin ou Emby : ce que tu possèdes déjà, et la connexion des membres avec leur compte.') },
    { key: 'trakt', label: 'Trakt', on: !!settings?.trakt_client_id, desc: t('Une application Trakt pour tout le serveur : chacun y relie ensuite son compte.') },
    { key: 'family', label: t('Comptes de la famille'), on: count > 1, desc: count > 1 ? t('{n} comptes', { n: count }) : t('Profil → Admin → Comptes') },
    {
      key: 'requests',
      label: t('Demandes et téléchargements'),
      on: status?.seerr?.configured || status?.radarr?.configured || status?.sonarr?.configured,
      desc: t('Seerr, ou Radarr et Sonarr : les membres demandent un titre, tu acceptes, il se télécharge.'),
    },
    { key: 'justwatch', label: 'JustWatch', on: settings?.justwatch_enabled, desc: t('Liens directs vers chaque plateforme. Source non officielle, facultative.') },
  ]
  return (
    <div className="rounded-2xl border border-line bg-bg2 p-4">
      <p className="flex items-center gap-2 font-medium">
        <Settings2 className="h-4 w-4 text-accent2" /> {t('Ton serveur')}
      </p>
      <ul className="mt-3 divide-y divide-line">
        {rows.map((r) => (
          <li key={r.key} className="flex items-start gap-3 py-2.5 last:pb-0">
            <span className={`mt-0.5 flex h-6 w-6 shrink-0 items-center justify-center rounded-full ${r.on ? 'bg-emerald-500/15 text-emerald-500' : 'bg-bg3 text-text3'}`}>
              {r.on ? <Check className="h-3.5 w-3.5" /> : <span className="h-1.5 w-1.5 rounded-full bg-current" />}
            </span>
            <div className="min-w-0 flex-1">
              <p className="text-sm font-medium">{r.label}</p>
              <p className="text-xs text-text2">{r.desc}</p>
            </div>
            <span className={`shrink-0 rounded-full px-2 py-0.5 text-[11px] font-medium ${r.on ? 'bg-emerald-500/15 text-emerald-500' : 'bg-bg3 text-text3'}`}>
              {r.on ? t('Actif') : t('Plus tard')}
            </span>
          </li>
        ))}
      </ul>
      <p className="mt-3 text-xs text-text3">{t('Tout se règle ensuite dans Profil → Connexions (services) et Profil → Admin (comptes, demandes, sauvegardes).')}</p>
    </div>
  )
}
