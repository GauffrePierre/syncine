import { Link } from 'react-router'
import { Search } from 'lucide-react'
import Logo from './Logo'
import NotificationBell from '../notifications/NotificationBell'
import { useUiStore } from '../../store/uiStore'
import { useT } from '../../i18n'

// Barre haute : logo (mobile), champ de recherche toujours visible (à gauche sur ordinateur, entre le logo et la cloche
// sur téléphone), cloche. Fond opaque : un flou translucide sous la barre d’état iOS donnait une bande floue en haut
// de l’écran au défilement
export default function TopBar() {
  const t = useT()
  const setSearchOpen = useUiStore((s) => s.setSearchOpen)
  const open = () => setSearchOpen(true)
  return (
    <header className="pt-safe sticky top-0 z-30 border-b border-line bg-bg lg:border-none lg:bg-transparent">
      <div className="flex h-14 items-center gap-3 px-4 md:px-8 lg:h-16">
        <Link to="/" className="shrink-0 lg:hidden">
          <Logo />
        </Link>
        <button
          onClick={open}
          className="hidden h-11 w-full max-w-xl items-center gap-2.5 rounded-xl border border-line bg-bg2/80 px-4 text-sm text-text3 backdrop-blur-xl transition hover:border-accent/50 hover:text-text2 lg:flex"
        >
          <Search className="h-4 w-4" />
          {t('Rechercher un film, une série, une personne…')}
          <kbd className="ml-auto rounded-md border border-line px-1.5 text-[10px]">/</kbd>
        </button>
        <button
          onClick={open}
          className="flex h-10 min-w-0 flex-1 items-center gap-2 rounded-full border border-line bg-bg2 px-3.5 text-sm text-text3 transition active:border-accent/50 lg:hidden"
        >
          <Search className="h-4 w-4 shrink-0" />
          <span className="truncate">{t('Rechercher…')}</span>
        </button>
        <div className="ml-auto shrink-0">
          <NotificationBell />
        </div>
      </div>
    </header>
  )
}
