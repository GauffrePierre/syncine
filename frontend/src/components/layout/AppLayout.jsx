import { Suspense, useEffect, useLayoutEffect } from 'react'
import { Outlet, useLocation, useNavigationType } from 'react-router'
import { restoreScroll, saveScroll, savedScroll } from '../../lib/scrollMemory'
import Sidebar from './Sidebar'
import BottomBar from './BottomBar'
import TopBar from './TopBar'
import SearchOverlay from '../search/SearchOverlay'
import Toaster from '../ui/Toaster'
import AppChooser from '../ui/AppChooser'
import Skeleton from '../ui/Skeleton'
import { useUiStore } from '../../store/uiStore'

export default function AppLayout() {
  const location = useLocation()
  const navType = useNavigationType()
  const setSearchOpen = useUiStore((s) => s.setSearchOpen)

  // Nouvelle page : en haut. Retour arrière (ou avant) : là où on l'avait laissée (fiche d'un film puis retour à
  // la liste). La position est notée pendant le défilement, et plus du tout dès qu'on quitte la page (la page
  // suivante, plus courte, ramènerait sinon la position vers le haut avant qu'on la note).
  // Première page après un rechargement : son identifiant est toujours « default », d'où l'adresse en plus
  const scrollKey = location.key === 'default' ? `default:${location.pathname}${location.search}` : location.key
  useLayoutEffect(() => {
    const key = scrollKey
    const y = navType === 'POP' ? savedScroll(key) : undefined
    if (y) restoreScroll(y)
    else window.scrollTo(0, 0)
    let frame = 0
    const onScroll = () => {
      cancelAnimationFrame(frame)
      frame = requestAnimationFrame(() => saveScroll(key, window.scrollY))
    }
    window.addEventListener('scroll', onScroll, { passive: true })
    return () => {
      cancelAnimationFrame(frame)
      window.removeEventListener('scroll', onScroll)
    }
  }, [scrollKey, navType])

  // Raccourcis : « / » ou Ctrl/Cmd+K ouvrent la recherche
  useEffect(() => {
    const onKey = (e) => {
      const typing = ['INPUT', 'TEXTAREA', 'SELECT'].includes(document.activeElement?.tagName)
      if ((e.key === 'k' && (e.metaKey || e.ctrlKey)) || (e.key === '/' && !typing)) {
        e.preventDefault()
        setSearchOpen(true)
      }
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [setSearchOpen])

  return (
    <div className="min-h-dvh bg-bg text-text">
      <Sidebar />
      <div className="lg:pl-[200px]">
        <TopBar />
        <main className="px-4 pb-28 pt-4 md:px-8 md:pt-6 lg:pb-12">
          {/* Page en cours de chargement : le menu reste en place */}
          <Suspense fallback={<Skeleton className="h-64 rounded-2xl" />}>
            <Outlet />
          </Suspense>
        </main>
      </div>
      <BottomBar />
      <SearchOverlay />
      <Toaster />
      <AppChooser />
    </div>
  )
}
