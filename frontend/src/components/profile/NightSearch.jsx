import { useEffect, useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { Eye, Loader2, Moon } from 'lucide-react'
import Button from '../ui/Button'
import { arr } from '../../services/arr'
import { useUpdateSettings } from '../../hooks/useMedia'
import { formatDate } from '../../lib/format'
import { toast } from '../../store/uiStore'
import { useT } from '../../i18n'

const input = 'h-9 w-full rounded-lg border border-line bg-bg px-2 text-base text-text outline-none focus:border-accent sm:text-sm'
const STOPS = {
  done: 'tout a été cherché',
  max: 'maximum atteint',
  end: 'heure de fin atteinte',
  indexer: 'arrêt : indexeur coupé (trop de requêtes)',
  error: 'interrompue',
  disabled: 'désactivée en cours de nuit',
  restart: 'interrompue par un redémarrage',
}

/**
 * Radarr / Sonarr : recherche nocturne des films (ou épisodes) manquants. Radarr / Sonarr ne cherchent un titre qu'à
 * son ajout, puis seulement dans leur flux RSS ; chaque nuit, dans la plage choisie, SynCiné relance une à une les
 * recherches de ce qui manque (voir services/arr_night.py). Désactivée par défaut. Aperçu : ce que la prochaine nuit
 * chercherait ; journal : les dernières nuits.
 */
// Sources au titre traduit ou original reprises par SynCiné (Sonarr les refusait comme « Unknown Series »)
const translated = (e) => (e.items || []).reduce((n, i) => n + (i.translated || 0), 0)
// Reportages acceptés en VOSTFR passé le délai réglé (services/arr_vost.py)
const vost = (e) => (e.items || []).reduce((n, i) => n + (i.vost || 0), 0)

export default function NightSearch({ kind, settings }) {
  const t = useT()
  const update = useUpdateSettings()
  const name = kind === 'radarr' ? 'Radarr' : 'Sonarr'
  const savedJson = JSON.stringify(settings?.[`${kind}_night`] || {})
  const [cfg, setCfg] = useState(JSON.parse(savedJson))
  useEffect(() => setCfg(JSON.parse(savedJson)), [savedJson])
  const [preview, setPreview] = useState(false)
  const { data: journal } = useQuery({ queryKey: ['arr-night', kind], queryFn: () => arr.night(kind), staleTime: 60_000 })
  const shown = useQuery({ queryKey: ['arr-night-preview', kind], queryFn: () => arr.nightPreview(kind), enabled: preview, retry: false, staleTime: 5 * 60_000 })
  if (!cfg.start) return null
  const dirty = JSON.stringify(cfg) !== savedJson
  const set = (patch) => setCfg((c) => ({ ...c, ...patch }))
  const save = async () => {
    await update.mutateAsync({ [`${kind}_night`]: cfg })
    toast(t('Recherche nocturne enregistrée'), 'success')
  }
  // Singulier ou pluriel selon le nombre à chercher
  const what = (n) => (kind === 'radarr' ? (n > 1 ? t('films') : t('film')) : n > 1 ? t('saisons') : t('saison'))
  return (
    <div className="space-y-2 rounded-xl border border-line bg-bg p-3">
      <label className="flex items-center gap-2 text-sm font-medium">
        <input type="checkbox" checked={!!cfg.enabled} onChange={(e) => set({ enabled: e.target.checked })} className="h-4 w-4" />
        <Moon className="h-4 w-4 text-accent" />
        {kind === 'radarr' ? t('Recherche nocturne des films manquants') : t('Recherche nocturne des épisodes manquants')}
      </label>
      <p className="text-[11px] text-text3">
        {t('{name} ne cherche un titre qu’à son ajout, puis seulement dans son flux RSS : une sortie parue avant la date prévue, ou un épisode manqué, n’est jamais revue. Chaque nuit, SynCiné relance une à une les recherches de ce qui manque ({name} garde ses règles), avec une pause d’une minute entre deux, et s’arrête si un indexeur est coupé.', { name })}
      </p>
      <div className="grid grid-cols-2 items-end gap-2 sm:grid-cols-4">
        <label className="block">
          <span className="mb-1 block text-[11px] text-text3">{t('De')}</span>
          <input type="time" value={cfg.start} onChange={(e) => set({ start: e.target.value })} className={input} />
        </label>
        <label className="block">
          <span className="mb-1 block text-[11px] text-text3">{t('À')}</span>
          <input type="time" value={cfg.end} onChange={(e) => set({ end: e.target.value })} className={input} />
        </label>
        <label className="block">
          <span className="mb-1 block text-[11px] text-text3">{t('Au plus, par nuit')}</span>
          <input type="number" min={1} max={500} value={cfg.max} onChange={(e) => set({ max: Math.max(1, Math.min(500, Number(e.target.value) || 1)) })} className={input} />
        </label>
        <label className="block">
          <span className="mb-1 block text-[11px] text-text3">{t('Rechercher de nouveau après (jours)')}</span>
          <input type="number" min={1} max={90} value={cfg.days} onChange={(e) => set({ days: Math.max(1, Math.min(90, Number(e.target.value) || 1)) })} className={input} />
        </label>
      </div>
      <label className="block">
        <span className="mb-1 block text-[11px] text-text3">{t('Reportages : VOSTFR acceptée après (heures, 0 = jamais)')}</span>
        <input type="number" min={0} max={2160} value={cfg.vost ?? 0} onChange={(e) => set({ vost: Math.max(0, Math.min(2160, Number(e.target.value) || 0)) })} className={`${input} sm:w-40`} />
        <span className="mt-1 block text-[11px] text-text3">
          {t('Un documentaire sans version française passé ce délai après sa sortie (ou son ajout) reçoit une source VOSTFR, choisie avec les autres règles de {name} (qualité, taille, formats).', { name })}
        </span>
      </label>
      <div className="flex flex-wrap gap-2">
        {dirty && (
          <Button size="sm" variant="primary" loading={update.isPending} disabled={!cfg.start || !cfg.end || cfg.start === cfg.end} onClick={save}>
            {t('Enregistrer')}
          </Button>
        )}
        <Button size="sm" variant="ghost" icon={Eye} onClick={() => (preview ? shown.refetch() : setPreview(true))}>
          {t('Aperçu de la prochaine nuit')}
        </Button>
      </div>
      {preview && (
        <div className="rounded-lg bg-bg3/50 p-2 text-xs">
          {shown.isFetching && <Loader2 className="h-4 w-4 animate-spin text-text3" />}
          {shown.error && <p className="text-red-400">{t(shown.error.message)}</p>}
          {shown.data && !shown.isFetching && (
            <>
              <p className="mb-1 text-text2">
                {shown.data.count
                  ? t('{n} {what} à chercher ; au plus {max} par nuit :', { n: shown.data.count, what: what(shown.data.count), max: shown.data.max })
                  : t('Rien à chercher pour le moment.')}
              </p>
              <ul className="max-h-40 space-y-0.5 overflow-y-auto text-text3">
                {shown.data.items.map((i, k) => (
                  <li key={k}>
                    {i.label}
                    {i.missing > 1 && ` · ${t('{n} épisodes', { n: i.missing })}`}
                    {i.vost && ` · ${t('VOSTFR acceptée')}`}
                    {' · '}
                    {i.last ? t('dernière recherche le {date}', { date: formatDate(i.last) }) : t('jamais cherché')}
                  </li>
                ))}
              </ul>
            </>
          )}
        </div>
      )}
      {(journal?.running || journal?.log?.length > 0) && (
        <div className="text-[11px] text-text3">
          <p className="font-medium text-text2">{t('Dernières nuits')}</p>
          {journal.running && <p>{t('En cours depuis {date}', { date: formatDate(journal.running) })}</p>}
          {journal.log.slice(0, 7).map((e) => (
            <p key={e.started}>
              {formatDate(e.night)} ·{' '}
              {e.searched > 1 ? t('{n} recherches', { n: e.searched }) : t('{n} recherche', { n: e.searched })} ·{' '}
              {e.grabbed > 1 ? t('{n} sorties envoyées', { n: e.grabbed }) : t('{n} sortie envoyée', { n: e.grabbed })}
              {translated(e) > 0 && ` (${t('dont {n} au titre traduit', { n: translated(e) })})`}
              {vost(e) > 0 && ` (${t('dont {n} reportages en VOSTFR', { n: vost(e) })})`} · {t(STOPS[e.stop] || e.stop)}
              {e.error && ` (${t(e.error)})`}
              {e.stop !== 'restart' && e.restarts?.length > 0 &&
                ` · ${e.restarts.length > 1 ? t('reprise après {n} redémarrages', { n: e.restarts.length }) : t('reprise après un redémarrage')}`}
            </p>
          ))}
        </div>
      )}
    </div>
  )
}
