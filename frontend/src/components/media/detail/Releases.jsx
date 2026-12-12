import { useEffect, useMemo, useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { ArrowDownUp, Check, ChevronDown, Download, HardDrive, Layers, Loader2, RefreshCw, SlidersHorizontal, Sparkles, X } from 'lucide-react'
import Modal from '../../ui/Modal'
import Button from '../../ui/Button'
import { QualityForm } from './ChangeQuality'
import { arr } from '../../../services/arr'
import { toast } from '../../../store/uiStore'
import { useT } from '../../../i18n'

const input = 'h-9 rounded-xl border border-line bg-bg px-2.5 text-base text-text outline-none focus:border-accent sm:text-sm'
const chip = 'rounded-md border border-line bg-bg2 px-1.5 py-0.5 text-[11px] text-text2'
const LABELS = { radarr: 'Radarr', sonarr: 'Sonarr' }

// Tris : ordre de Radarr / Sonarr (leur préférence), qualité (meilleure d'abord), taille (plus légère d'abord), âge
// (plus récente d'abord), seeders (les plus partagées d'abord)
const SORTS = {
  rank: { label: 'Recommandation', cmp: (a, b) => a.rank - b.rank },
  quality: { label: 'Qualité', cmp: (a, b) => b.resolution - a.resolution || a.rank - b.rank },
  size: { label: 'Taille', cmp: (a, b) => a.size - b.size || a.rank - b.rank }, // la plus légère d'abord
  age: { label: 'Âge', cmp: (a, b) => a.age_hours - b.age_hours },
  seeders: { label: 'Seeders', cmp: (a, b) => (b.seeders ?? -1) - (a.seeders ?? -1) },
}

function size(t, bytes) {
  return bytes >= 1e9 ? t('{n} Go', { n: Number((bytes / 1e9).toFixed(1)) }) : t('{n} Mo', { n: Math.round(bytes / 1e6) })
}

function age(t, hours) {
  if (hours < 48) return t('{n} h', { n: Math.round(hours) })
  const days = Math.round(hours / 24)
  return days < 60 ? t('{n} j', { n: days }) : t('{n} mois', { n: Math.round(days / 30) })
}

// Qualité, langues, score et formats personnalisés : communs aux sources et aux fichiers déjà là
function Score({ r }) {
  if (r.score === 0 && !r.formats.length) return null
  return (
    <span className={`${chip} ${r.score > 0 ? 'text-emerald-400' : r.score < 0 ? 'text-red-400' : ''}`}>
      {[r.score > 0 ? `+${r.score}` : r.score || null, r.formats.join(', ')].filter(Boolean).join(' · ')}
    </span>
  )
}

// Fichier déjà téléchargé : nom, qualité, taille, vidéo, audio, langues, score (pour comparer aux sources)
function Owned({ f }) {
  const t = useT()
  const eps = f.episodes.length ? f.episodes.map((n) => `E${String(n).padStart(2, '0')}`).join('-') : ''
  return (
    <div className="rounded-xl border border-line bg-bg3/40 p-3">
      <p className="text-xs font-medium break-all text-text">
        {eps && <span className="mr-1.5 text-text3">{eps}</span>}
        {f.name}
      </p>
      <div className="mt-1.5 flex flex-wrap items-center gap-1.5">
        {f.quality && <span className={`${chip} border-accent/50 font-medium text-text`}>{f.quality}</span>}
        {f.size > 0 && <span className={chip}>{size(t, f.size)}</span>}
        {f.video && <span className={chip}>{f.video}</span>}
        {f.audio && <span className={chip}>{f.audio}</span>}
        {f.languages.length > 0 && <span className={chip}>{f.languages.join(', ')}</span>}
        <Score r={f} />
      </div>
    </div>
  )
}

// Une source : nom, qualité, taille, âge, seeders, indexeur, langues, score ; motifs de refus ; bouton Télécharger
function Release({ r, recommended, sent, busy, confirming, onAsk, onGrab, replacing }) {
  const t = useT()
  const rejected = !r.approved
  return (
    <div className={`rounded-xl border p-3 ${recommended ? 'border-accent/60 bg-accent/5' : 'border-line bg-bg'} ${rejected ? 'opacity-60 hover:opacity-100' : ''}`}>
      <div className="flex items-start gap-3">
        <div className="min-w-0 flex-1">
          <p className="text-xs font-medium break-all text-text">{r.title}</p>
          <div className="mt-1.5 flex flex-wrap items-center gap-1.5">
            {r.quality && <span className={`${chip} border-accent/50 font-medium text-text`}>{r.quality}</span>}
            <span className={chip}>{size(t, r.size)}</span>
            <span className={chip}>{age(t, r.age_hours)}</span>
            {r.protocol === 'torrent' ? (
              <span className={`${chip} ${r.seeders > 0 ? '' : 'text-red-400'}`}>{t('{s} seeders · {l} leechers', { s: r.seeders ?? 0, l: r.leechers ?? 0 })}</span>
            ) : (
              r.protocol && <span className={chip}>Usenet</span>
            )}
            {r.indexer && <span className={chip}>{r.indexer}</span>}
            {r.languages.length > 0 && <span className={chip}>{r.languages.join(', ')}</span>}
            <Score r={r} />
            {r.full_season && <span className={chip}>{t('Saison complète')}</span>}
          </div>
          {rejected && r.rejections.length > 0 && (
            <ul className="mt-1.5 space-y-0.5 text-[11px] text-red-400">
              {r.rejections.map((x, i) => (
                <li key={i}>{t(x.text, x.params)}</li>
              ))}
            </ul>
          )}
        </div>
        {sent ? (
          <span className="inline-flex h-8 items-center gap-1 px-2 text-xs text-emerald-400">
            <Check className="h-4 w-4" /> {t('Envoyé')}
          </span>
        ) : confirming ? (
          <Button size="sm" variant={rejected ? 'danger' : 'primary'} icon={Download} loading={busy} onClick={onGrab}>
            {rejected ? t('Forcer') : t('Confirmer')}
          </Button>
        ) : (
          <Button
            size="sm"
            variant={replacing ? 'danger' : recommended ? 'primary' : 'secondary'}
            icon={Download}
            onClick={onAsk}
            title={replacing ? t('Supprimer et retélécharger') : t('Télécharger')}
            aria-label={replacing ? t('Supprimer et retélécharger') : t('Télécharger')}
          >
            <span className="hidden sm:inline">{replacing ? t('Supprimer et retélécharger') : t('Télécharger')}</span>
          </Button>
        )}
      </div>
    </div>
  )
}

// Titre absent de Radarr / Sonarr : l'ajouter (catégorie et qualité), sans recherche automatique
function AddFirst({ d, mediaType, info, onAdded }) {
  const t = useT()
  const qc = useQueryClient()
  const [category, setCategory] = useState(info.category || info.categories[0]?.id || '')
  const cat = info.categories.find((c) => c.id === category)
  const [quality, setQuality] = useState(cat?.quality_profile || 0)
  const profiles = [...info.quality_profiles]
  if (cat && !profiles.some((p) => p.id === cat.quality_profile)) profiles.unshift({ id: cat.quality_profile, name: cat.quality_name || '—' })
  const add = useMutation({
    // Titre, année, affiche : pour la demande enregistrée en même temps
    mutationFn: () =>
      arr.add(mediaType, d.id, { category, quality_profile: quality || null, title: d.title || '', year: Number(d.year) || null, poster: d.poster_small || d.poster || null }),
    onSuccess: (r) => {
      qc.invalidateQueries({ queryKey: ['arr-title', mediaType, String(d.id)] })
      qc.invalidateQueries({ queryKey: ['requests'] })
      qc.invalidateQueries({ queryKey: ['media'] })
      onAdded(r)
    },
    onError: (e) => toast(t(e.message), 'error'),
  })
  if (!info.categories.length) return <p className="text-sm text-text2">{t('Aucune catégorie complète : règle-les dans Profil → Connexions')}</p>
  return (
    <div className="space-y-3">
      <p className="text-sm text-text2">
        {t('{title} n’est pas encore dans {name} : ajoute-le pour voir ses sources. Rien n’est téléchargé tant que tu n’as pas choisi.', { title: d.title, name: LABELS[info.service] })}
      </p>
      <div className="flex flex-wrap gap-2">
        <select
          value={category}
          onChange={(e) => {
            setCategory(e.target.value)
            setQuality(info.categories.find((c) => c.id === e.target.value)?.quality_profile || 0)
          }}
          className={input}
          aria-label={t('Catégorie')}
        >
          {info.categories.map((c) => (
            <option key={c.id} value={c.id}>
              {c.name}
            </option>
          ))}
        </select>
        <select value={quality} onChange={(e) => setQuality(Number(e.target.value))} className={input} aria-label={t('Qualité')}>
          {profiles.map((p) => (
            <option key={p.id} value={p.id}>
              {p.name}
            </option>
          ))}
        </select>
        <Button variant="primary" size="sm" className="h-9" loading={add.isPending} onClick={() => add.mutate()}>
          {t('Ajouter et chercher les sources')}
        </Button>
      </div>
    </div>
  )
}

/**
 * Administrateur : choix de la source d'un titre via Radarr / Sonarr (recherche interactive : film, saison ou épisode).
 * Les fichiers déjà là sont rappelés en haut pour comparer. La source recommandée (celle que le service prendrait
 * lui-même) est en tête ; les autres se trient par qualité, taille, âge ou seeders, et se filtrent en 1080p / 2160p.
 * Les refusées restent visibles en grisé avec leur motif traduit, et peuvent être forcées.
 * added : le titre vient d'être ajouté pour choisir sa source ({ state, request_id } de l'ajout). Tant qu'aucune
 * source n'est téléchargée, la fenêtre ne se ferme que par « Annuler la demande » (ajout défait) ou « Laisser en
 * recherche automatique ».
 */
export default function Releases({ d, mediaType, onClose, added: addedAtOpen = null }) {
  const t = useT()
  const qc = useQueryClient()
  const id = String(d.id)
  const { data: info, isLoading: loadingInfo, error: infoError } = useQuery({ queryKey: ['arr-title', mediaType, id], queryFn: () => arr.title(mediaType, d.id), retry: false, staleTime: 0 })
  const seasons = info?.seasons || []
  const [season, setSeason] = useState(null)
  const [episode, setEpisode] = useState(0)
  useEffect(() => {
    // Saison proposée : la première incomplète, sinon la dernière
    if (season == null && seasons.length) setSeason((seasons.find((s) => s.files < s.episodes) || seasons[seasons.length - 1]).number)
  }, [seasons, season])
  const isTv = mediaType === 'tv'
  const ready = !!info?.present && (!isTv || season != null)
  const { data: episodes } = useQuery({ queryKey: ['arr-episodes', id, season], queryFn: () => arr.episodes(d.id, season), enabled: isTv && ready, staleTime: 5 * 60_000 })
  const filesKey = isTv ? [season, episode] : []
  const { data: owned } = useQuery({
    queryKey: ['arr-files', mediaType, id, ...filesKey],
    queryFn: () => arr.files(mediaType, d.id, isTv ? { season, episode } : {}),
    enabled: ready,
    retry: false,
  })
  const releases = useQuery({
    queryKey: ['arr-releases', mediaType, id, isTv ? season : null, isTv ? episode : null],
    queryFn: () => arr.releases(mediaType, d.id, isTv ? { season, episode } : {}),
    enabled: ready,
    retry: false,
    staleTime: 10 * 60_000, // Radarr / Sonarr gardent les sources 30 min pour le téléchargement
    refetchOnWindowFocus: false, // une recherche interroge tous les indexeurs : seulement à la demande
  })

  const [sort, setSort] = useState('rank')
  const [reverse, setReverse] = useState(false)
  const [resolution, setResolution] = useState(0) // 0 : toutes ; 2160 ou 1080
  const [hideRejected, setHideRejected] = useState(false)
  const [confirming, setConfirming] = useState(null)
  const [sent, setSent] = useState([])
  const [grabbedSeason, setGrabbedSeason] = useState(null) // saison dont une source vient d'être choisie : la suite est demandée
  const [editing, setEditing] = useState(false) // volet « Qualité et dossier » ouvert
  // « Remplacer » coché dans le volet : changement à appliquer avec la source choisie (fichiers actuels supprimés)
  const [replaceWith, setReplaceWith] = useState(null)
  const [added, setAdded] = useState(addedAtOpen) // ajout fait pour choisir la source (dans cette fenêtre ou avant)
  const waiting = !!added && !sent.length // aucune source encore choisie : un choix est attendu
  const refresh = () => {
    qc.invalidateQueries({ queryKey: ['requests'] })
    qc.invalidateQueries({ queryKey: ['media'] })
    qc.invalidateQueries({ queryKey: ['arr-title'] })
  }
  const undo = useMutation({
    mutationFn: () => arr.undo(mediaType, d.id, { request_id: added.request_id, remove: added.state === 'added' }),
    onSuccess: (r) => {
      toast(r.arr === 'removed' ? t('Demande annulée : retirée de {name}', { name: LABELS[info?.service] }) : t('Demande annulée'), 'success')
      refresh()
      onClose()
    },
    onError: (e) => toast(t(e.message), 'error'),
  })
  const auto = useMutation({
    mutationFn: () => arr.search(mediaType, d.id),
    onSuccess: () => {
      toast(t('{name} cherche et télécharge automatiquement', { name: LABELS[info?.service] }), 'success')
      refresh()
      onClose()
    },
    onError: (e) => toast(t(e.message), 'error'),
  })

  const all = releases.data?.results || []
  const best = all.find((r) => r.guid === releases.data?.recommended)
  const rejectedCount = all.filter((r) => !r.approved).length
  const list = useMemo(() => {
    const rows = all.filter((r) => r !== best && (!resolution || r.resolution === resolution) && (!hideRejected || r.approved))
    rows.sort(SORTS[sort].cmp)
    return reverse ? rows.reverse() : rows
  }, [all, best, resolution, hideRejected, sort, reverse])

  const grab = useMutation({
    // Source envoyée d'abord : si elle a expiré, rien n'est supprimé ; ensuite qualité changée et anciens fichiers
    // supprimés (sans recherche automatique), la source choisie les remplace
    mutationFn: async (r) => {
      await arr.grab(mediaType, d.id, r, isTv ? episode : null)
      if (!replaceWith) return null
      try {
        return await arr.changeQuality(mediaType, d.id, { ...replaceWith, search: false })
      } catch (e) {
        return { failed: e.message } // source déjà partie : marquée envoyée, pour ne pas la télécharger deux fois
      }
    },
    onSuccess: (changed, r) => {
      setSent((s) => [...s, r.guid])
      if (isTv) setGrabbedSeason(season)
      setConfirming(null)
      if (changed) {
        setEditing(false)
        qc.invalidateQueries({ queryKey: ['file-quality'] })
        qc.invalidateQueries({ queryKey: ['requests'] })
      }
      qc.invalidateQueries({ queryKey: ['arr-title'] })
      qc.invalidateQueries({ queryKey: ['arr-files'] })
      if (changed?.failed) toast(t('Source envoyée, mais la qualité n’a pas pu être changée : {error}', { error: t(changed.failed) }), 'error')
      else
        toast(
          changed
            ? t('Anciens fichiers supprimés : {name} télécharge la source choisie', { name: LABELS[info.service] })
            : t('Téléchargement lancé par {name}', { name: LABELS[info.service] }),
          'success',
        )
    },
    onError: (e) => {
      setConfirming(null)
      toast(t(e.message), 'error')
    },
  })
  const row = (r, recommended = false) => (
    <Release
      key={r.guid}
      r={r}
      recommended={recommended}
      sent={sent.includes(r.guid)}
      busy={grab.isPending && grab.variables?.guid === r.guid}
      confirming={confirming === r.guid}
      replacing={!!replaceWith}
      onAsk={() => setConfirming(r.guid)}
      onGrab={() => grab.mutate(r)}
    />
  )

  return (
    <Modal open onClose={onClose} closable={!waiting} title={t('Choix de la source : « {title} »', { title: d.title })} className="max-h-[92dvh] overflow-y-auto sm:max-w-3xl">
      {loadingInfo && <Loader2 className="mx-auto h-5 w-5 animate-spin text-text3" />}
      {infoError && <p className="text-sm text-red-400">{t(infoError.message)}</p>}
      {info && !info.present && <AddFirst d={d} mediaType={mediaType} info={info} onAdded={setAdded} />}
      {info?.present && (
        <div className="space-y-3">
          <div className="flex flex-wrap items-center gap-2">
            {isTv && seasons.length > 0 && (
              <>
                <select
                  value={season ?? ''}
                  onChange={(e) => {
                    setSeason(Number(e.target.value))
                    setEpisode(0)
                  }}
                  className={input}
                  aria-label={t('Saison')}
                >
                  {seasons.map((s) => (
                    <option key={s.number} value={s.number}>
                      {t('Saison {n}', { n: s.number })} ({s.files}/{s.episodes})
                    </option>
                  ))}
                </select>
                <select value={episode} onChange={(e) => setEpisode(Number(e.target.value))} className={input} aria-label={t('Épisode')}>
                  <option value={0}>{t('Saison complète')}</option>
                  {(episodes || []).map((e) => (
                    <option key={e.id} value={e.id}>
                      {`E${String(e.number).padStart(2, '0')}${e.title ? ` · ${e.title}` : ''}${e.has_file ? ' ✓' : ''}`}
                    </option>
                  ))}
                </select>
              </>
            )}
            <Button size="sm" variant="ghost" icon={RefreshCw} className="h-9" disabled={releases.isFetching} onClick={() => releases.refetch()}>
              {t('Relancer la recherche')}
            </Button>
          </div>

          <div className="rounded-xl border border-line">
            <button onClick={() => setEditing((x) => !x)} className="flex w-full items-center gap-2 px-3 py-2 text-left text-sm" aria-expanded={editing}>
              <SlidersHorizontal className="h-4 w-4 shrink-0 text-accent" />
              <span className="font-medium">{t('Qualité et dossier')}</span>
              <span className="min-w-0 flex-1 truncate text-xs text-text3">
                {[info.categories.find((c) => c.id === info.category)?.name, info.current?.name].filter(Boolean).join(' · ')}
              </span>
              <ChevronDown className={`h-4 w-4 shrink-0 text-text3 transition ${editing ? 'rotate-180' : ''}`} />
            </button>
            {editing && (
              <div className="border-t border-line p-3">
                <QualityForm d={d} mediaType={mediaType} data={info} chooseSource onPending={setReplaceWith} onDone={() => setEditing(false)} onCancel={() => setEditing(false)} />
              </div>
            )}
          </div>

          {isTv && !seasons.length && <p className="text-sm text-text2">{t('Aucune saison de cette série dans Sonarr pour le moment.')}</p>}
          {isTv && season != null && <RestOfSeries d={d} seasons={seasons} season={grabbedSeason ?? season} highlight={grabbedSeason != null} />}

          {owned?.length > 0 && (
            <div>
              <p className="mb-1.5 flex items-center gap-1.5 text-xs font-medium text-text2">
                <HardDrive className="h-3.5 w-3.5" /> {owned.length > 1 ? t('Déjà téléchargés ({n})', { n: owned.length }) : t('Déjà téléchargé')}
                {owned.length > 1 && <span className="font-normal text-text3">· {t('{size} au total', { size: size(t, owned.reduce((n, f) => n + f.size, 0)) })}</span>}
              </p>
              <div className="max-h-40 space-y-2 overflow-y-auto pr-1">
                {owned.map((f, i) => (
                  <Owned key={i} f={f} />
                ))}
              </div>
            </div>
          )}

          {releases.isFetching && (
            <p className="flex items-center gap-2 rounded-xl bg-bg3 px-3 py-3 text-sm text-text2">
              <Loader2 className="h-4 w-4 shrink-0 animate-spin" />
              {t('{name} interroge les indexeurs : cela peut prendre une minute ou deux.', { name: LABELS[info.service] })}
            </p>
          )}
          {releases.error && !releases.isFetching && <p className="text-sm text-red-400">{t(releases.error.message)}</p>}
          {releases.data && !releases.isFetching && !all.length && <p className="text-sm text-text2">{t('Aucune source trouvée par les indexeurs.')}</p>}

          {all.length > 0 && !releases.isFetching && (
            <>
              {best && (
                <div>
                  <p className="mb-1.5 flex items-center gap-1.5 text-xs font-medium text-accent2">
                    <Sparkles className="h-3.5 w-3.5" /> {t('Recommandée par {name}', { name: LABELS[info.service] })}
                  </p>
                  {row(best, true)}
                </div>
              )}
              {!best && <p className="text-xs text-text3">{t('Aucune source ne respecte les règles de {name} : tu peux en forcer une.', { name: LABELS[info.service] })}</p>}
              <div className="flex flex-wrap items-center gap-2 border-t border-line pt-3">
                <select
                  value={sort}
                  onChange={(e) => {
                    // Chaque critère repart dans son ordre naturel (voir SORTS), même après une inversion
                    setSort(e.target.value)
                    setReverse(false)
                  }}
                  className={input}
                  aria-label={t('Trier par')}
                >
                  {Object.entries(SORTS).map(([k, s]) => (
                    <option key={k} value={k}>
                      {t('Trier : {what}', { what: t(s.label) })}
                    </option>
                  ))}
                </select>
                <Button size="icon" variant="ghost" className="h-9 w-9" onClick={() => setReverse((x) => !x)} title={t('Inverser l’ordre')} aria-label={t('Inverser l’ordre')}>
                  <ArrowDownUp className={`h-4 w-4 ${reverse ? 'text-accent2' : ''}`} />
                </Button>
                <select value={resolution} onChange={(e) => setResolution(Number(e.target.value))} className={input} aria-label={t('Qualité')}>
                  <option value={0}>{t('Toutes les qualités')}</option>
                  <option value={2160}>2160p</option>
                  <option value={1080}>1080p</option>
                </select>
                {rejectedCount > 0 && (
                  <label className="flex items-center gap-1.5 text-xs text-text2">
                    <input type="checkbox" checked={hideRejected} onChange={(e) => setHideRejected(e.target.checked)} className="h-4 w-4" />
                    {t('Masquer les refusées ({n})', { n: rejectedCount })}
                  </label>
                )}
                <span className="ml-auto text-xs text-text3">{all.length > 1 ? t('{n} sources', { n: all.length }) : t('1 source')}</span>
              </div>
              <div className="max-h-[50vh] space-y-2 overflow-y-auto pr-1">{list.map((r) => row(r))}</div>
            </>
          )}
        </div>
      )}
      {added && info?.present && (
        <div className="sticky -bottom-6 -mx-6 -mb-6 mt-4 flex flex-wrap justify-end gap-2 border-t border-line bg-bg2 px-6 py-3">
          {waiting ? (
            <>
              <Button variant="ghost" icon={X} loading={undo.isPending} disabled={auto.isPending} onClick={() => undo.mutate()}>
                {t('Annuler la demande')}
              </Button>
              <Button variant="primary" icon={RefreshCw} loading={auto.isPending} disabled={undo.isPending} onClick={() => auto.mutate()}>
                {t('Laisser en recherche automatique')}
              </Button>
            </>
          ) : (
            <Button variant="primary" icon={Check} onClick={onClose}>
              {t('Terminé')}
            </Button>
          )}
        </div>
      )}
    </Modal>
  )
}

/**
 * Série : les autres saisons pas encore complètes. Après une source choisie pour une saison, la suite est demandée
 * (mise en avant) : tout télécharger automatiquement, ou s'arrêter à cette saison pour le moment (les autres ne sont
 * plus surveillées : ni la recherche nocturne, ni les nouveaux épisodes n'y touchent). Rien s'il ne manque rien.
 */
function RestOfSeries({ d, seasons, season, highlight }) {
  const t = useT()
  const qc = useQueryClient()
  const others = seasons.filter((s) => s.number !== season && s.files < s.episodes)
  const choose = useMutation({
    mutationFn: (download) => arr.rest(d.id, season, download),
    onSuccess: (_, download) => {
      qc.invalidateQueries({ queryKey: ['arr-title'] })
      qc.invalidateQueries({ queryKey: ['requests'] })
      toast(download ? t('Sonarr télécharge les autres saisons') : t('Arrêt à la saison {n} pour le moment', { n: season }), 'success')
    },
    onError: (e) => toast(t(e.message), 'error'),
  })
  if (!others.length) return null
  const list = others.map((s) => s.number).join(', ')
  const followed = others.filter((s) => s.monitored).length
  const status = followed === others.length
    ? t('Suivies : Sonarr les téléchargera (recherche de nuit, nouveaux épisodes).')
    : followed
      ? t('Suivies en partie.')
      : t('Pas suivies pour le moment.')
  return (
    <div className={`rounded-xl border p-3 text-sm ${highlight ? 'border-accent/50 bg-accent/10' : 'border-line bg-bg3/40'}`}>
      <p className="flex items-center gap-1.5 font-medium">
        <Layers className="h-4 w-4 text-accent2" /> {t('Et les autres saisons ?')}
      </p>
      <p className="mt-1 text-xs text-text2">
        {others.length > 1 ? t('Saisons {list}', { list }) : t('Saison {list}', { list })} · {status}
      </p>
      <div className="mt-2.5 flex flex-wrap gap-2">
        <Button size="sm" variant={highlight ? 'primary' : 'secondary'} icon={Download} loading={choose.isPending && choose.variables} disabled={choose.isPending} onClick={() => choose.mutate(true)}>
          {t('Télécharger le reste automatiquement')}
        </Button>
        <Button size="sm" variant="ghost" icon={X} loading={choose.isPending && !choose.variables} disabled={choose.isPending} onClick={() => choose.mutate(false)}>
          {t("S'arrêter à la saison {n} pour le moment", { n: season })}
        </Button>
      </div>
    </div>
  )
}
