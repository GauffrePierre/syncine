import { useState } from 'react'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import AcceptRequest from '../components/profile/AcceptRequest'
import { requests } from '../services/requests'
import { useIsAdmin } from './useAuth'
import { toast } from '../store/uiStore'
import { useT } from '../i18n'

/**
 * « Demander l'ajout » d'un titre (fiche ou affiche). Administrateur avec Radarr / Sonarr : fenêtre de choix
 * (catégorie et qualité, préremplies) avant l'envoi. Sinon : demande envoyée tout de suite.
 * Renvoie ask() à appeler au clic, busy, et dialog à afficher (null si fermée).
 */
export function useRequestTitle(item) {
  const t = useT()
  const qc = useQueryClient()
  const isAdmin = useIsAdmin()
  const [choosing, setChoosing] = useState(false)
  const [checking, setChecking] = useState(false)
  const create = useMutation({
    mutationFn: () => requests.create(item),
    onSuccess: (r) => {
      toast(t(r.message || 'Demande déjà en cours'), 'success')
      qc.invalidateQueries({ queryKey: ['media'] })
      qc.invalidateQueries({ queryKey: ['requests'] })
    },
    onError: (e) => toast(t(e.message), 'error'),
  })
  const ask = async () => {
    if (!isAdmin) return create.mutate()
    setChecking(true)
    try {
      const c = await qc.fetchQuery({ queryKey: ['request-choices', item.media_type, item.id], queryFn: () => requests.choices(item.media_type, item.id) })
      if (c.destination === 'radarr' || c.destination === 'sonarr') setChoosing(true)
      else create.mutate()
    } catch {
      create.mutate() // choix indisponibles : envoi avec la catégorie proposée
    } finally {
      setChecking(false)
    }
  }
  const dialog = choosing ? <AcceptRequest item={item} onClose={() => setChoosing(false)} /> : null
  return { ask, busy: checking || create.isPending, dialog }
}
