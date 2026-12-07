import {
  Activity,
  Building2,
  ChevronsUpDown,
  FileText,
  FlaskConical,
  Inbox,
  LayoutDashboard,
  LogOut,
  Menu,
  Microscope,
  Moon,
  Search,
  Settings,
  ShieldCheck,
  Sun,
  Tractor,
} from 'lucide-react'
import { CommandPalette as BoardPalette, CommandPaletteItem, CommandPaletteSection } from '@/components/base/command-palette/command-palette'
import { Toaster } from '@/components/base/toast/toast'
import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState, type ComponentType } from 'react'
import { NavLink, Outlet, useLocation, useNavigate } from 'react-router'
import { Dialog } from '@base-ui/react/dialog'
import { useAlerts, useConsoleMeta, useFarmerCodes, useOnline, useSocietyName } from '../api/queries'
import { useSession, useSessionApi } from '../api/session'
import { DEMO_KEYS } from '../demo/backend'
import { canUse, caseTitle, ROLE_LABEL, shortId, type Feature } from '@/lib/domain'
import { useHotkeys } from '@/lib/hotkeys'
import { useI18n } from '../i18n'
import { usePrefs } from '@/lib/prefs'
import { cn } from '@/lib/utils'
import { BUILTIN_VIEWS, filterAlerts, parseView } from '@/lib/view'
import { Dots } from './dots'
import { Kbd, Mod } from './kit'
import { ShortcutSheet, SHORTCUT_GROUPS } from './shortcut-sheet'
import type { Role } from '../api/types'
import type { Messages } from '../i18n/en'

interface NavItem {
  feature: Feature
  to: string
  label: keyof Messages
  icon: ComponentType<{ className?: string }>
  seq: string
}
const NAV: NavItem[] = [
  { feature: 'overview', to: '/', label: 'nav.overview', icon: LayoutDashboard, seq: 'g o' },
  { feature: 'inbox', to: '/cases', label: 'nav.inbox', icon: Inbox, seq: 'g c' },
  { feature: 'societies', to: '/societies', label: 'nav.societies', icon: Building2, seq: 'g s' },
  { feature: 'lab', to: '/lab', label: 'nav.lab', icon: FlaskConical, seq: 'g l' },
  { feature: 'reports', to: '/reports', label: 'nav.reports', icon: FileText, seq: 'g r' },
  { feature: 'experiments', to: '/experiments', label: 'nav.experiments', icon: Microscope, seq: 'g e' },
  { feature: 'devices', to: '/devices', label: 'nav.devices', icon: ShieldCheck, seq: 'g d' },
]

// ---- Extra commands that a page adds to the palette while it is open.
export interface PaletteCommand {
  id: string
  label: string
  group: string
  hint?: string
  run: () => void
}
interface PaletteApi {
  open: () => void
  register: (cmds: PaletteCommand[]) => () => void
  openHelp: () => void
}
const PaletteCtx = createContext<PaletteApi>({ open: () => {}, register: () => () => {}, openHelp: () => {} })
export const usePalette = () => useContext(PaletteCtx)

export function usePaletteCommands(cmds: PaletteCommand[]) {
  const { register } = usePalette()
  const ref = useRef(cmds)
  useEffect(() => {
    ref.current = cmds
  })
  const sig = cmds.map((c) => c.id).join('|')
  useEffect(() => register(ref.current.map((c, i) => ({ ...c, run: () => ref.current[i]?.run() }))), [register, sig])
}

export function Shell() {
  const { me, mode } = useSession()
  const nav = useNavigate()
  const loc = useLocation()
  const { sidebarOpen, setSidebarOpen } = usePrefs()
  const online = useOnline()
  const [paletteOpen, setPaletteOpen] = useState(false)
  const [helpOpen, setHelpOpen] = useState(false)
  const [extra, setExtra] = useState<PaletteCommand[]>([])
  const register = useCallback((cmds: PaletteCommand[]) => {
    setExtra((prev) => [...prev, ...cmds])
    return () => setExtra((prev) => prev.filter((p) => !cmds.some((c) => c.id === p.id)))
  }, [])
  const api = useMemo<PaletteApi>(() => ({ open: () => setPaletteOpen(true), register, openHelp: () => setHelpOpen(true) }), [register])

  useEffect(() => setSidebarOpen(false), [loc.pathname, setSidebarOpen])

  const items = NAV.filter((n) => canUse(me.role, n.feature))
  useHotkeys([
    { keys: 'mod+k', handler: () => setPaletteOpen((o) => !o) },
    { keys: '?', handler: () => setHelpOpen(true) },
    ...items.map((n) => ({ keys: n.seq, handler: () => nav(n.to) })),
    { keys: 'g ,', handler: () => nav('/settings') },
  ])

  return (
    <PaletteCtx.Provider value={api}>
      <div className="flex h-full bg-background">
        <a href="#main" className="sr-only z-[60] rounded bg-popover px-3 py-2 focus:not-sr-only focus:absolute focus:top-2 focus:left-2">
          Skip to content
        </a>
        <aside className="t-base hidden w-[56px] shrink-0 border-r border-sidebar-border bg-sidebar md:flex md:flex-col lg:w-[232px]" aria-label="Sidebar">
          <SidebarContent rail />
        </aside>
        <Dialog.Root open={sidebarOpen} onOpenChange={setSidebarOpen}>
          <Dialog.Portal>
            <Dialog.Backdrop className="fixed inset-0 z-40 bg-black/50 transition-opacity data-[ending-style]:opacity-0 data-[starting-style]:opacity-0 md:hidden" />
            <Dialog.Popup aria-label="Navigation" className="fixed inset-y-0 left-0 z-50 flex w-[260px] flex-col border-r border-sidebar-border bg-sidebar outline-none transition-transform duration-150 data-[ending-style]:-translate-x-full data-[starting-style]:-translate-x-full md:hidden">
              <Dialog.Title className="sr-only">Navigation</Dialog.Title>
              <SidebarContent />
            </Dialog.Popup>
          </Dialog.Portal>
        </Dialog.Root>
        <div className="flex min-w-0 flex-1 flex-col">
          <div className="flex h-12 shrink-0 items-center gap-2 border-b border-border px-3 md:hidden">
            <button className="t-fast grid size-11 place-items-center rounded-[6px] hover:bg-hover" aria-label="Open navigation" onClick={() => setSidebarOpen(true)}>
              <Menu className="size-4" aria-hidden />
            </button>
            <BrandMark />
            <button className="t-fast ml-auto grid size-11 place-items-center rounded-[6px] hover:bg-hover" aria-label="Open command palette" onClick={() => setPaletteOpen(true)}>
              <Search className="size-4" aria-hidden />
            </button>
          </div>
          {mode === 'demo' && (
            <div className="flex min-h-7 shrink-0 items-center justify-center gap-2 border-b border-border bg-brand-soft px-3 py-1 text-[12px]" data-testid="demo-banner">
              <span className="font-medium text-brand">Sample data</span>
              <span className="truncate text-muted-foreground max-sm:hidden">Synthetic cases. No real farmer, society or union. Nothing leaves this browser.</span>
            </div>
          )}
          {!online && (
            <div role="status" className="flex h-7 shrink-0 items-center justify-center border-b border-border bg-warn/10 text-[12px] text-warn">
              You are offline. The data shown may be old.
            </div>
          )}
          <main id="main" tabIndex={-1} className="min-h-0 flex-1 outline-none">
            <div key={loc.pathname} className="enter h-full"><Outlet /></div>
            <Toaster />
          </main>
        </div>
      </div>
      <PaletteHost open={paletteOpen} onOpenChange={setPaletteOpen} extra={extra} />
      <ShortcutSheet open={helpOpen} onOpenChange={setHelpOpen} groups={SHORTCUT_GROUPS} />
    </PaletteCtx.Provider>
  )
}

function BrandMark() {
  const { me } = useSession()
  return (
    <div className="flex items-center gap-2 text-[13px] font-medium">
      <Dots pattern="orbit" size={18} lattice="circle" paused={false} />
      <span>Milk quality</span>
      <span className="sr-only">{ROLE_LABEL[me.role]}</span>
    </div>
  )
}

function SidebarContent({ rail = false }: { rail?: boolean }) {
  // In rail mode the labels hide below the lg width. Only the icons stay.
  const hideText = rail ? 'max-lg:sr-only' : ''
  const railCenter = rail ? 'max-lg:justify-center max-lg:px-0' : ''
  const { me, mode } = useSession()
  const { signOut } = useSessionApi()
  const { t } = useI18n()
  const alerts = useAlerts()
  const farmers = useFarmerCodes()
  const meta = useConsoleMeta()
  const societyName = useSocietyName()
  const { views, removeView } = usePrefs()
  const nav = useNavigate()
  const loc = useLocation()
  const online = useOnline()
  const items = NAV.filter((n) => canUse(me.role, n.feature))
  const canSeeViews = canUse(me.role, 'inbox')
  const look = useMemo(
    () => ({
      farmerCode: (a: { farmer_id: string }) => farmers.byId.get(a.farmer_id),
      societyName,
      routeOf: (id: string) => meta.data?.societies.find((s) => s.id === id)?.route_id ?? null,
    }),
    [farmers.byId, societyName, meta.data],
  )
  const count = (query: string) => (alerts.data ? filterAlerts(alerts.data, parseView(new URLSearchParams(query)), look).length : null)

  return (
    <>
      <WorkspaceSwitcher rail={rail} />
      <nav className="flex-1 overflow-auto px-2 pb-2" aria-label="Main">
        <ul className="flex flex-col gap-px">
          {items.map((n) => (
            <li key={n.to}>
              <NavLink
                to={n.to}
                end={n.to === '/'}
                className={({ isActive }) =>
                  cn('t-fast group flex h-8 items-center gap-2 rounded-[6px] px-2 text-[13px] text-muted-foreground hover:bg-sidebar-accent hover:text-foreground max-md:h-11', railCenter, isActive && 'bg-sidebar-accent text-foreground')
                }
              >
                <n.icon className="size-[15px] shrink-0" aria-hidden />
                <span className={cn('truncate', hideText)}>{t(n.label)}</span>
                <span className="ml-auto hidden gap-0.5 opacity-0 transition-opacity group-hover:opacity-100 xl:flex" aria-hidden>
                  {n.seq.split(' ').map((k) => (
                    <Kbd key={k} className="h-4 min-w-4 text-[10px]">{k}</Kbd>
                  ))}
                </span>
              </NavLink>
            </li>
          ))}
        </ul>
        {canSeeViews && (
          <div className={rail ? 'max-lg:hidden' : undefined}>
            <div className="mt-4 mb-1 px-2 text-[11.5px] font-medium text-muted-foreground">Views</div>
            <ul className="flex flex-col gap-px" aria-label="Saved views">
              {BUILTIN_VIEWS.map((v) => {
                const n = count(v.query)
                const active = loc.pathname === '/cases' && loc.search.replace(/^\?/, '').replace(/&?peek=[^&]*/, '') === v.query
                return (
                  <li key={v.id}>
                    <button
                      onClick={() => nav(`/cases?${v.query}`)}
                      aria-current={active ? 'page' : undefined}
                      className={cn('t-fast flex h-7 w-full items-center gap-2 rounded-[6px] px-2 text-left text-[12.5px] text-muted-foreground hover:bg-sidebar-accent hover:text-foreground', active && 'bg-sidebar-accent text-foreground')}
                    >
                      <span className="truncate">{v.name}</span>
                      {n !== null && <span className="num ml-auto text-[11.5px] text-muted-foreground">{n}</span>}
                    </button>
                  </li>
                )
              })}
              {views.map((v) => (
                <li key={v.id} className="group/view relative">
                  <button onClick={() => nav(`/cases?${v.query}`)} className="t-fast flex h-7 w-full items-center gap-2 rounded-[6px] px-2 text-left text-[12.5px] text-muted-foreground hover:bg-sidebar-accent hover:text-foreground">
                    <span className="truncate">{v.name}</span>
                    {count(v.query) !== null && <span className="num ml-auto text-[11.5px]">{count(v.query)}</span>}
                  </button>
                  <button aria-label={`Remove view ${v.name}`} onClick={() => removeView(v.id)} className="absolute top-1 right-1 hidden size-5 place-items-center rounded bg-sidebar text-[11px] text-muted-foreground group-focus-within/view:grid group-hover/view:grid hover:text-foreground">
                    ×
                  </button>
                </li>
              ))}
            </ul>
          </div>
        )}
      </nav>
      <div className="flex flex-col gap-1 border-t border-sidebar-border p-2">
        <NavLink to="/settings" className={({ isActive }) => cn('t-fast flex h-8 items-center gap-2 rounded-[6px] px-2 text-[13px] text-muted-foreground hover:bg-sidebar-accent hover:text-foreground max-md:h-11', railCenter, isActive && 'bg-sidebar-accent text-foreground')}>
          <Settings className="size-[15px]" aria-hidden /> <span className={hideText}>{t('nav.settings')}</span>
        </NavLink>
        <div className={cn('flex items-center gap-2 px-2 py-1 text-[12px] text-muted-foreground', rail && 'max-lg:flex-col')} role="status">
          <Dots pattern="heartbeat" size={16} lattice="circle" paused={!online || alerts.isFetching === false} color={online ? 'var(--brand)' : 'var(--p4)'} />
          <span className={hideText}>{!online ? 'Offline' : alerts.isFetching ? 'Syncing' : mode === 'demo' ? 'Sample data' : 'Up to date'}</span>
          <button onClick={signOut} className="t-fast ml-auto grid size-6 place-items-center rounded hover:bg-sidebar-accent hover:text-foreground max-md:size-11 max-lg:ml-0" aria-label="Sign out">
            <LogOut className="size-3.5" aria-hidden />
          </button>
        </div>
      </div>
    </>
  )
}

function WorkspaceSwitcher({ rail = false }: { rail?: boolean }) {
  const { me, mode } = useSession()
  const { signIn, signOut } = useSessionApi()
  const meta = useConsoleMeta()
  const [open, setOpen] = useState(false)
  const ref = useRef<HTMLDivElement>(null)
  useEffect(() => {
    if (!open) return
    const close = (e: MouseEvent) => !ref.current?.contains(e.target as Node) && setOpen(false)
    const esc = (e: KeyboardEvent) => e.key === 'Escape' && setOpen(false)
    document.addEventListener('mousedown', close)
    document.addEventListener('keydown', esc)
    return () => {
      document.removeEventListener('mousedown', close)
      document.removeEventListener('keydown', esc)
    }
  }, [open])
  const union = mode === 'demo' ? 'Sample Milk Union' : `Union ${me.union_id.slice(0, 6)}`
  const scope = me.society_name ?? (me.society_id ? 'One society' : `${meta.data?.societies.length ?? 0} societies`)
  return (
    <div ref={ref} className="relative p-2">
      <button
        onClick={() => setOpen((o) => !o)}
        aria-haspopup="menu"
        aria-expanded={open}
        className={cn('t-fast flex h-10 w-full items-center gap-2 rounded-[6px] px-2 text-left hover:bg-sidebar-accent', rail && 'max-lg:justify-center max-lg:px-0')}
      >
        <span className="grid size-6 shrink-0 place-items-center rounded-[6px] bg-brand-soft"><Dots pattern="orbit" size={16} lattice="circle" /></span>
        <span className={cn('min-w-0 flex-1 leading-tight', rail && 'max-lg:hidden')}>
          <span className="block truncate text-[13px] font-medium">{union}</span>
          <span className="block truncate text-[11.5px] text-muted-foreground">{ROLE_LABEL[me.role]} · {scope}</span>
        </span>
        <ChevronsUpDown className={cn('size-3.5 text-muted-foreground', rail && 'max-lg:hidden')} aria-hidden />
      </button>
      {open && (
        <div role="menu" className="absolute top-12 right-2 left-2 z-30 min-w-[220px] rounded-[8px] border border-border bg-popover p-1 shadow-xl">
          <div className="px-2 py-1 text-[11.5px] text-muted-foreground">Workspace</div>
          <div role="menuitem" aria-current="true" className="flex h-8 items-center gap-2 rounded-[5px] bg-hover px-2 text-[13px]">
            <Tractor className="size-3.5" aria-hidden /> {union}
          </div>
          {mode === 'demo' && (
            <>
              <div className="px-2 pt-2 pb-1 text-[11.5px] text-muted-foreground">View sample data as</div>
              {(Object.keys(DEMO_KEYS) as Role[]).filter((r) => r !== 'device').map((r) => (
                <button key={r} role="menuitemradio" aria-checked={r === me.role} onClick={() => { setOpen(false); void signIn({ mode: 'demo', role: r }) }} className="t-fast flex h-8 w-full items-center rounded-[5px] px-2 text-[13px] hover:bg-hover">
                  {ROLE_LABEL[r]}
                  {r === me.role && <span className="ml-auto text-[11.5px] text-muted-foreground">current</span>}
                </button>
              ))}
            </>
          )}
          <div className="my-1 h-px bg-border" />
          <button role="menuitem" onClick={signOut} className="t-fast flex h-8 w-full items-center gap-2 rounded-[5px] px-2 text-[13px] hover:bg-hover">
            <LogOut className="size-3.5" aria-hidden /> Sign in with another key
          </button>
        </div>
      )}
    </div>
  )
}

function PaletteHost({ open, onOpenChange, extra }: { open: boolean; onOpenChange: (o: boolean) => void; extra: PaletteCommand[] }) {
  const { me } = useSession()
  const { signOut } = useSessionApi()
  const nav = useNavigate()
  const { t } = useI18n()
  const { theme, setTheme, resolvedTheme, views } = usePrefs()
  const alerts = useAlerts()
  const farmers = useFarmerCodes()
  const societyName = useSocietyName()
  const [query, setQuery] = useState('')
  useEffect(() => {
    // oxlint-disable-next-line react/set-state-in-effect -- Clear the search text each time the palette closes.
    if (!open) setQuery('')
  }, [open])
  const go = (to: string) => () => {
    onOpenChange(false)
    nav(to)
  }
  const cases = useMemo(() => {
    const q = query.trim().toLowerCase()
    if (q.length < 2 || !alerts.data || !canUse(me.role, 'inbox')) return []
    return alerts.data
      .filter((a) => `${shortId(a.id)} ${caseTitle(a)} ${farmers.byId.get(a.farmer_id) ?? ''} ${societyName(a.society_id)}`.toLowerCase().includes(q))
      .slice(0, 6)
  }, [query, alerts.data, farmers.byId, societyName, me.role])
  const groups = [...new Set(extra.map((e) => e.group))]
  // Each item has an id. The palette calls onAction with that id, and this map runs the command.
  const actions = new Map<string, () => void>()
  const add = (id: string, run: () => void) => { actions.set(id, run); return id }
  const navItems = NAV.filter((n) => canUse(me.role, n.feature))
  return (
    <BoardPalette isOpen={open} onOpenChange={onOpenChange} shortcut={false} inputValue={query} onInputChange={setQuery} placeholder="Type a command or search cases" onAction={(key) => actions.get(String(key))?.()}
      footer={<span>Press <Kbd>?</Kbd> for shortcuts. <Kbd><Mod /></Kbd> <Kbd>K</Kbd> opens this.</span>}
      emptyState={<span>No command matches “{query}”.</span>}>
      {cases.length > 0 && (
        <CommandPaletteSection title="Cases">
          {cases.map((a) => (
            <CommandPaletteItem key={a.id} id={add(`case:${a.id}`, go(`/cases/${a.id}`))} icon={Inbox} description={societyName(a.society_id)} textValue={`${shortId(a.id)} ${caseTitle(a)} ${farmers.byId.get(a.farmer_id) ?? ''} ${societyName(a.society_id)}`}>
              {shortId(a.id)} {caseTitle(a)}
            </CommandPaletteItem>
          ))}
        </CommandPaletteSection>
      )}
      {groups.map((g) => (
        <CommandPaletteSection key={g} title={g}>
          {extra.filter((e) => e.group === g).map((e) => (
            <CommandPaletteItem key={e.id} id={add(`x:${e.id}`, () => e.run())} textValue={`${g} ${e.label}`} description={e.hint}>
              {e.label}
            </CommandPaletteItem>
          ))}
        </CommandPaletteSection>
      ))}
      <CommandPaletteSection title="Go to">
        {navItems.map((n) => (
          <CommandPaletteItem key={n.to} id={add(`go:${n.to}`, go(n.to))} icon={n.icon} shortcut={n.seq} textValue={`go ${t(n.label)}`}>
            {t(n.label)}
          </CommandPaletteItem>
        ))}
        <CommandPaletteItem id={add('go:/settings', go('/settings'))} icon={Settings} textValue="go settings">{t('nav.settings')}</CommandPaletteItem>
      </CommandPaletteSection>
      {canUse(me.role, 'inbox') && (
        <CommandPaletteSection title="Views">
          {[...BUILTIN_VIEWS, ...views].map((v) => (
            <CommandPaletteItem key={v.id} id={add(`view:${v.id}`, go(`/cases?${v.query}`))} icon={Activity} textValue={`view ${v.name}`}>{v.name}</CommandPaletteItem>
          ))}
          <CommandPaletteItem id={add('view:all', go('/cases'))} icon={Inbox} textValue="view all cases">All cases</CommandPaletteItem>
        </CommandPaletteSection>
      )}
      <CommandPaletteSection title="Preferences">
        <CommandPaletteItem id={add('theme', () => setTheme(resolvedTheme === 'dark' ? 'light' : 'dark'))} icon={resolvedTheme === 'dark' ? Sun : Moon} description={`now ${theme}`} textValue="toggle theme dark light">
          Switch to {resolvedTheme === 'dark' ? 'light' : 'dark'} theme
        </CommandPaletteItem>
        <CommandPaletteItem id={add('signout', () => signOut())} icon={LogOut} textValue="sign out">Sign out</CommandPaletteItem>
      </CommandPaletteSection>
    </BoardPalette>
  )
}
