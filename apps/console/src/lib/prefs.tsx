import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from 'react'

export type ThemePref = 'dark' | 'light' | 'system'
const THEME_KEY = 'console.theme'
const VIEWS_KEY = 'console.views'

export interface SavedView {
  id: string
  name: string
  /** URL search string of the case list, for example "status=open&priority=5". */
  query: string
}

interface Prefs {
  theme: ThemePref
  setTheme: (t: ThemePref) => void
  resolvedTheme: 'dark' | 'light'
  views: SavedView[]
  saveView: (name: string, query: string) => void
  removeView: (id: string) => void
  /** Forget the saved views of the person who signs out. */
  resetUserPrefs: () => void
  sidebarOpen: boolean
  setSidebarOpen: (v: boolean) => void
}

const Ctx = createContext<Prefs | null>(null)

function systemDark() {
  return window.matchMedia('(prefers-color-scheme: dark)').matches
}

function readViews(): SavedView[] {
  try {
    const raw: unknown = JSON.parse(localStorage.getItem(VIEWS_KEY) ?? '[]')
    if (!Array.isArray(raw)) return []
    return raw.filter((v): v is SavedView => !!v && typeof v.id === 'string' && typeof v.name === 'string' && typeof v.query === 'string')
  } catch {
    return []
  }
}

export function PrefsProvider({ children }: { children: ReactNode }) {
  const [theme, setThemeState] = useState<ThemePref>(() => {
    const t = localStorage.getItem(THEME_KEY)
    return t === 'light' || t === 'system' ? t : 'dark'
  })
  const [dark, setDark] = useState(() => (theme === 'system' ? systemDark() : theme === 'dark'))
  const [views, setViews] = useState<SavedView[]>(readViews)
  const [sidebarOpen, setSidebarOpen] = useState(false)

  useEffect(() => {
    const mq = window.matchMedia('(prefers-color-scheme: dark)')
    const apply = () => setDark(theme === 'system' ? mq.matches : theme === 'dark')
    apply()
    mq.addEventListener?.('change', apply)
    return () => mq.removeEventListener?.('change', apply)
  }, [theme])
  useEffect(() => {
    document.documentElement.classList.toggle('dark', dark)
  }, [dark])

  const setTheme = useCallback((t: ThemePref) => {
    localStorage.setItem(THEME_KEY, t)
    setThemeState(t)
  }, [])
  const persist = (next: SavedView[]) => {
    localStorage.setItem(VIEWS_KEY, JSON.stringify(next))
    setViews(next)
  }
  const value = useMemo<Prefs>(
    () => ({
      theme,
      setTheme,
      resolvedTheme: dark ? 'dark' : 'light',
      views,
      saveView: (name, query) => persist([...views, { id: crypto.randomUUID(), name, query }]),
      removeView: (id) => persist(views.filter((v) => v.id !== id)),
      resetUserPrefs: () => {
        localStorage.removeItem(VIEWS_KEY)
        setViews([])
      },
      sidebarOpen,
      setSidebarOpen,
    }),
    // oxlint-disable-next-line react-hooks/exhaustive-deps
    [theme, dark, views, sidebarOpen, setTheme],
  )
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>
}

export function usePrefs() {
  const v = useContext(Ctx)
  if (!v) throw new Error('PrefsProvider is missing')
  return v
}

export function usePrefersReducedMotion(): boolean {
  const [reduced, setReduced] = useState(() => window.matchMedia('(prefers-reduced-motion: reduce)').matches)
  useEffect(() => {
    const mq = window.matchMedia('(prefers-reduced-motion: reduce)')
    const on = () => setReduced(mq.matches)
    mq.addEventListener?.('change', on)
    return () => mq.removeEventListener?.('change', on)
  }, [])
  return reduced
}
