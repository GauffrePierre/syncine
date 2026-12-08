import { useEffect, useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { AlertTriangle, FolderInput, Loader2, RefreshCw } from 'lucide-react'
import Modal from '../../ui/Modal'
import Button from '../../ui/Button'
import { arr } from '../../../services/arr'
import { toast } from '../../../store/uiStore'
import { useT } from '../../../i18n'

const input = 'h-10 w-full rounded-xl border border-line bg-bg px-3 text-base text-text outline-none focus:border-accent sm:text-sm'
const LABELS = { radarr: 'Radarr', sonarr: 'Sonarr' }

/**
 * Administrateur : changer la qualité et la catégorie (dossier) d'un titre déjà dans Radarr / Sonarr, même juste après
 * sa demande, et relancer sa recherche. Avec « remplacer », les fichiers actuels (des saisons choisies) sont supprimés
 * pour qu'un fichier de la nouvelle qualité les remplace ; sinon, une autre catégorie déplace les fichiers existants.
 */
export default function ChangeQuality({ d, mediaType, onClose }) {
  const t = useT()
  const { data, isLoading, error } = useQuery({ queryKey: ['arr-title', mediaType, String(d.id)], queryFn: () => arr.title(mediaType, d.id), retry: false, staleTime: 0 })
  return (
    <Modal open onClose={onClose} title={t('Qualité et dossier de « {title} »', { title: d.title })}>
      {isLoading && <Loader2 className="mx-auto h-5 w-5 animate-spin text-text3" />}
      {error && <p className="text-sm text-red-400">{t(error.message)}</p>}
      {data && !data.present && (
        <p className="text-sm text-text2">
          {mediaType === 'movie' ? t('Ce film n’est pas dans Radarr : demande d’abord son ajout.') : t('Cette série n’est pas dans Sonarr : demande d’abord son ajout.')}
        </p>
      )}
      {data?.present && <QualityForm d={d} mediaType={mediaType} data={data} onDone={onClose} onCancel={onClose} />}
    </Modal>
  )
}

/**
 * Formulaire « Qualité et dossier » d'un titre présent dans Radarr / Sonarr (data : GET /arr/title). Dans sa propre
 * fenêtre, ou dans « Choix de la source ». onDone : après l'enregistrement ; onCancel : bouton Annuler.
 * chooseSource (dans « Choix de la source ») : fichiers gardés par défaut, aucune recherche automatique ; la liste des
 * sources est relancée avec le nouveau profil et l'administrateur choisit la source (Radarr / Sonarr remplacent le
 * fichier actuel en important la nouvelle version). « Remplacer » coché : « Supprimer et retélécharger selon vos
 * critères » (recherche automatique), ou, via onPending, chaque source de la liste devient « Supprimer et
 * retélécharger » (changement appliqué avec le téléchargement de cette source).
 */
export function QualityForm({ d, mediaType, data, onDone, onCancel, chooseSource = false, onPending }) {
  const t = useT()
  const qc = useQueryClient()
  const [quality, setQuality] = useState(0)
  const [category, setCategory] = useState('')
  const [replaceChoice, setReplace] = useState(null) // null : selon la qualité (remplacer seulement si elle change)
  const [seasons, setSeasons] = useState(null) // null = toutes
  useEffect(() => {
    if (data?.quality_profile) setQuality(data.quality_profile)
    setCategory(data?.category || '')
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
  const replace = replaceChoice ?? (!chooseSource && !!data && quality !== data.quality_profile)
  const categories = data?.categories || []
  const target = categories.find((c) => c.id === category)
  const moving = !!target && category !== (data?.category || '')
  const hasFiles = mediaType === 'movie' ? (data?.files || []).length > 0 : withFiles.length > 0
  // Autre catégorie : sa qualité par défaut, si elle fait partie des qualités proposées
  const pickCategory = (id) => {
    setCategory(id)
    const cat = categories.find((c) => c.id === id)
    if (cat && profiles.some((p) => p.id === cat.quality_profile)) setQuality(cat.quality_profile)
  }

  // Choix de la source, « Remplacer » coché : suppression puis recherche automatique ici, ou source choisie dans la liste
  const replacing = chooseSource && replace && fileCount > 0
  const body = { quality_profile: quality, replace, seasons, category: moving ? category : null }
  const pendingKey = replacing ? JSON.stringify(body) : ''
  useEffect(() => {
    onPending?.(pendingKey ? JSON.parse(pendingKey) : null)
  }, [pendingKey, onPending])
  useEffect(() => () => onPending?.(null), [onPending]) // volet refermé : les sources redeviennent « Télécharger »

  const save = useMutation({
    mutationFn: () => arr.changeQuality(mediaType, d.id, { ...body, search: !chooseSource || replacing }),
    onSuccess: (r) => {
      const name = LABELS[data.service]
      toast(
        r.deleted > 1
          ? t('Qualité changée : {n} fichiers supprimés, {name} cherche la nouvelle version', { n: r.deleted, name })
          : r.deleted
            ? t('Qualité changée : 1 fichier supprimé, {name} cherche la nouvelle version', { name })
            : r.searching
              ? t('Qualité changée : {name} cherche la nouvelle version', { name })
              : chooseSource && quality !== data.quality_profile
                ? t('Qualité changée : sources recherchées de nouveau, choisis la nouvelle version')
                : r.moved
                  ? t('Déplacé dans « {category} »', { category: target?.name })
                  : t('Enregistré'),
        'success',
      )
      qc.invalidateQueries({ queryKey: ['arr-title'] })
      qc.invalidateQueries({ queryKey: ['file-quality'] })
      qc.invalidateQueries({ queryKey: ['requests'] })
      qc.invalidateQueries({ queryKey: ['arr-files'] })
      // Sources jugées avec l'ancien profil : nouvelle recherche
      if (chooseSource && !replacing) qc.invalidateQueries({ queryKey: ['arr-releases', mediaType, String(d.id)] })
      onDone()
    },
    onError: (e) => toast(t(e.message), 'error'),
  })

  return (
    <div className="space-y-4">
      <p className="text-sm text-text2">
        {t('Qualité actuelle : {name}', { name: data.current?.name || '—' })}
        {mediaType === 'movie' && data.files?.[0] && ` · ${t('fichier {quality}', { quality: data.files[0].quality })}${data.files[0].size_gb ? ` (${t('{n} Go', { n: data.files[0].size_gb })})` : ''}`}
      </p>
      {categories.length > 0 && (
        <label className="block">
          <span className="mb-1.5 block text-xs font-medium text-text2">{t('Catégorie')}</span>
          <select value={category} onChange={(e) => pickCategory(e.target.value)} className={input}>
            {!data.category && <option value="">{t('Autre dossier : {path}', { path: data.root_folder || '—' })}</option>}
            {categories.map((c) => (
              <option key={c.id} value={c.id}>
                {c.name}
              </option>
            ))}
          </select>
          <span className="mt-1 block truncate text-[11px] text-text3">{target?.root_folder || data.root_folder}</span>
        </label>
      )}
      <label className="block">
        <span className="mb-1.5 block text-xs font-medium text-text2">{t('Qualité')}</span>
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
      {hasFiles && (
        <label className="flex items-start gap-2 text-sm">
          <input type="checkbox" checked={replace} onChange={(e) => setReplace(e.target.checked)} className="mt-0.5 h-4 w-4" />
          <span>
            {t('Remplacer les fichiers actuels')}
            <span className="block text-xs text-text3">
              {chooseSource
                ? t('Le fichier actuel est supprimé, puis {name} télécharge selon tes critères, ou la source que tu choisis dans la liste. Sans cette option, rien n’est supprimé : {name} remplace le fichier en important la source choisie.', { name: LABELS[data.service] })
                : t('Ils sont supprimés, puis {name} télécharge la nouvelle qualité. Sans cette option, {name} ne remplace un fichier que par une meilleure qualité.', { name: LABELS[data.service] })}
            </span>
          </span>
        </label>
      )}
      {replacing && (
        <p className="flex items-start gap-2 rounded-xl bg-accent/10 px-3 py-2 text-xs text-text2">
          <RefreshCw className="mt-0.5 h-3.5 w-3.5 shrink-0 text-accent2" />
          {t('Pour choisir toi-même la source : utilise « Supprimer et retélécharger » sur l’une des sources ci-dessous.')}
        </p>
      )}
      {chooseSource && !replacing && quality !== data.quality_profile && (
        <p className="flex items-start gap-2 rounded-xl bg-accent/10 px-3 py-2 text-xs text-text2">
          <RefreshCw className="mt-0.5 h-3.5 w-3.5 shrink-0 text-accent2" />
          {t('Rien n’est téléchargé automatiquement : après l’enregistrement, la liste des sources est relancée avec la nouvelle qualité, et tu choisis.')}
        </p>
      )}
      {moving && hasFiles && !(replace && fileCount > 0) && (
        <p className="flex items-start gap-2 rounded-xl bg-accent/10 px-3 py-2 text-xs text-text2">
          <FolderInput className="mt-0.5 h-3.5 w-3.5 shrink-0 text-accent2" />
          {t('Les fichiers déjà téléchargés seront déplacés dans {path}.', { path: target.root_folder })}
        </p>
      )}
      {replace && fileCount > 0 && (
        <p className="flex items-start gap-2 rounded-xl bg-red-500/10 px-3 py-2 text-xs text-red-400">
          <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0" />
          {fileCount > 1
            ? t('{n} fichiers seront supprimés : le titre ne sera plus disponible tant que le nouveau téléchargement n’est pas terminé.', { n: fileCount })
            : t('Le fichier actuel sera supprimé : le titre ne sera plus disponible tant que le nouveau téléchargement n’est pas terminé.')}
        </p>
      )}
      <div className="flex justify-end gap-2">
        <Button variant="ghost" onClick={onCancel}>
          {t('Annuler')}
        </Button>
        <Button variant="primary" icon={moving && !(replace && fileCount > 0) && quality === data.quality_profile ? FolderInput : RefreshCw} loading={save.isPending} disabled={!quality || (seasons !== null && !seasons.length)} onClick={() => save.mutate()}>
          {replacing ? t('Supprimer et retélécharger selon vos critères') : replace && fileCount > 0 ? t('Supprimer et retélécharger') : t('Enregistrer')}
        </Button>
      </div>
    </div>
  )
}
