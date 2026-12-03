import { useEffect, useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { AlertTriangle, Loader2, RefreshCw } from 'lucide-react'
import Modal from '../../ui/Modal'
import Button from '../../ui/Button'
import { arr } from '../../../services/arr'
import { toast } from '../../../store/uiStore'
import { useT } from '../../../i18n'

const input = 'h-10 w-full rounded-xl border border-line bg-bg px-3 text-base text-text outline-none focus:border-accent sm:text-sm'
const LABELS = { radarr: 'Radarr', sonarr: 'Sonarr' }

/**
 * Administrateur : changer la qualité d'un titre déjà dans Radarr / Sonarr et relancer sa recherche. Avec
 * « remplacer », les fichiers actuels (des saisons choisies) sont supprimés pour qu'un fichier de la nouvelle
 * qualité les remplace.
 */
export default function ChangeQuality({ d, mediaType, onClose }) {
  const t = useT()
  const qc = useQueryClient()
  const { data, isLoading, error } = useQuery({ queryKey: ['arr-title', mediaType, String(d.id)], queryFn: () => arr.title(mediaType, d.id), retry: false, staleTime: 0 })
  const [quality, setQuality] = useState(0)
  const [replace, setReplace] = useState(true)
  const [seasons, setSeasons] = useState(null) // null = toutes
  useEffect(() => {
    if (data?.quality_profile) setQuality(data.quality_profile)
  }, [data])

  const profiles = [...(data?.quality_profiles || [])]
  if (data?.current && !profiles.some((p) => p.id === data.current.id)) profiles.unshift(data.current)
  const withFiles = (data?.seasons || []).filter((s) => s.files > 0)
  const toggleSeason = (n) => {
    const all = (data?.seasons || []).map((s) => s.number)
    const current = seasons ?? all
    const next = current.includes(n) ? current.filter((x) => x !== n) : [...current, n].sort((a, b) => a - b)
    setSeasons(next.length === all.length ? null : next)
  }
  const fileCount = mediaType === 'movie' ? (data?.files || []).length : withFiles.filter((s) => seasons === null || seasons.includes(s.number)).reduce((n, s) => n + s.files, 0)

  const save = useMutation({
    mutationFn: () => arr.changeQuality(mediaType, d.id, { quality_profile: quality, replace, seasons }),
    onSuccess: (r) => {
      toast(
        r.deleted > 1
          ? t('Qualité changée : {n} fichiers supprimés, {name} cherche la nouvelle version', { n: r.deleted, name: LABELS[data.service] })
          : r.deleted
            ? t('Qualité changée : 1 fichier supprimé, {name} cherche la nouvelle version', { name: LABELS[data.service] })
            : t('Qualité changée : {name} cherche la nouvelle version', { name: LABELS[data.service] }),
        'success',
      )
      qc.invalidateQueries({ queryKey: ['arr-title'] })
      qc.invalidateQueries({ queryKey: ['file-quality'] })
      onClose()
    },
    onError: (e) => toast(t(e.message), 'error'),
  })

  return (
    <Modal open onClose={onClose} title={t('Qualité de « {title} »', { title: d.title })}>
      {isLoading && <Loader2 className="mx-auto h-5 w-5 animate-spin text-text3" />}
      {error && <p className="text-sm text-red-400">{t(error.message)}</p>}
      {data && !data.present && (
        <p className="text-sm text-text2">
          {mediaType === 'movie' ? t('Ce film n’est pas dans Radarr : demande d’abord son ajout.') : t('Cette série n’est pas dans Sonarr : demande d’abord son ajout.')}
        </p>
      )}
      {data?.present && (
        <div className="space-y-4">
          <p className="text-sm text-text2">
            {t('Qualité actuelle : {name}', { name: data.current?.name || '—' })}
            {mediaType === 'movie' && data.files?.[0] && ` · ${t('fichier {quality}', { quality: data.files[0].quality })}${data.files[0].size_gb ? ` (${t('{n} Go', { n: data.files[0].size_gb })})` : ''}`}
          </p>
          <label className="block">
            <span className="mb-1.5 block text-xs font-medium text-text2">{t('Nouvelle qualité')}</span>
            <select value={quality} onChange={(e) => setQuality(Number(e.target.value))} className={input}>
              {profiles.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.name}
                </option>
              ))}
            </select>
          </label>
          {mediaType === 'tv' && data.seasons?.length > 1 && (
            <div>
              <span className="mb-1.5 block text-xs font-medium text-text2">{t('Saisons')}</span>
              <div className="flex flex-wrap gap-x-4 gap-y-1.5">
                {data.seasons.map((s) => (
                  <label key={s.number} className="flex items-center gap-1.5 text-sm">
                    <input type="checkbox" checked={seasons === null || seasons.includes(s.number)} onChange={() => toggleSeason(s.number)} className="h-4 w-4" />
                    {t('Saison {n}', { n: s.number })} <span className="text-xs text-text3">({s.files}/{s.episodes})</span>
                  </label>
                ))}
              </div>
            </div>
          )}
          <label className="flex items-start gap-2 text-sm">
            <input type="checkbox" checked={replace} onChange={(e) => setReplace(e.target.checked)} className="mt-0.5 h-4 w-4" />
            <span>
              {t('Remplacer les fichiers actuels')}
              <span className="block text-xs text-text3">
                {t('Ils sont supprimés, puis {name} télécharge la nouvelle qualité. Sans cette option, {name} ne remplace un fichier que par une meilleure qualité.', { name: LABELS[data.service] })}
              </span>
            </span>
          </label>
          {replace && fileCount > 0 && (
            <p className="flex items-start gap-2 rounded-xl bg-red-500/10 px-3 py-2 text-xs text-red-400">
              <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0" />
              {fileCount > 1
                ? t('{n} fichiers seront supprimés : le titre ne sera plus disponible tant que le nouveau téléchargement n’est pas terminé.', { n: fileCount })
                : t('Le fichier actuel sera supprimé : le titre ne sera plus disponible tant que le nouveau téléchargement n’est pas terminé.')}
            </p>
          )}
          <div className="flex justify-end gap-2">
            <Button variant="ghost" onClick={onClose}>
              {t('Annuler')}
            </Button>
            <Button variant="primary" icon={RefreshCw} loading={save.isPending} disabled={!quality || (seasons !== null && !seasons.length)} onClick={() => save.mutate()}>
              {replace && fileCount > 0 ? t('Supprimer et retélécharger') : t('Changer la qualité')}
            </Button>
          </div>
        </div>
      )}
    </Modal>
  )
}
