import { RiBuilding2Line, RiBillLine, RiDashboardLine, RiFileUploadLine, RiGroupLine, RiExpandUpDownLine, RiFileTextLine, RiFlaskLine, RiInboxLine, RiLogoutBoxRLine, RiMenuLine, RiMicroscopeLine, RiMoonLine, RiPulseLine, RiSearchLine, RiSettings3Line, RiShieldCheckLine, RiSunLine, RiTruckLine } from '@remixicon/react'
import { CommandPalette as BoardPalette, CommandPaletteItem, CommandPaletteSection } from '@/components/base/command-palette/command-palette'
import { Toaster } from '@/components/base/toast/toast'
import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState, type ComponentType } from 'react'
import { NavLink, Outlet, useLocation, useNavigate } from 'react-router'
import { Dialog } from '@base-ui/react/dialog'
import { useAlerts, useFarmerCodes, useHealth, useOnline, useRouteOf, useSocieties, useSocietyName } from '../api/queries'
import { useSession, useSessionApi } from '../api/session'
import { DEMO_KEYS } from '../demo/keys'
import { canUse, caseTitle, ROLE_LABEL, shortId, type Feature } from '@/lib/domain'
import { useHotkeys } from '@/lib/hotkeys'
import { useI18n } from '../i18n'
import { usePrefs } from '@/lib/prefs'
import { cx } from '@/utils/cx'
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
  testId: string
}
const NAV: NavItem[] = [
  { feature: 'overview', to: '/', label: 'nav.overview', icon: RiDashboardLine, seq: 'g o', testId: 'nav-overview' },
  { feature: 'inbox', to: '/cases', label: 'nav.inbox', icon: RiInboxLine, seq: 'g c', testId: 'nav-cases' },
  { feature: 'societies', to: '/societies', label: 'nav.societies', icon: RiBuilding2Line, seq: 'g s', testId: 'nav-societies' },
  { feature: 'runs', to: '/runs', label: 'nav.runs', icon: RiFileUploadLine, seq: 'g u', testId: 'nav-runs' },
  { feature: 'farmers', to: '/farmers', label: 'nav.farmers', icon: RiGroupLine, seq: 'g f', testId: 'nav-farmers' },
  { feature: 'receipts', to: '/receipts', label: 'nav.receipts', icon: RiBillLine, seq: 'g b', testId: 'nav-receipts' },
  { feature: 'lab', to: '/lab', label: 'nav.lab', icon: RiFlaskLine, seq: 'g l', testId: 'nav-lab' },
  { feature: 'reports', to: '/reports', label: 'nav.reports', icon: RiFileTextLine, seq: 'g r', testId: 'nav-reports' },
  { feature: 'experiments', to: '/experiments', label: 'nav.experiments', icon: RiMicroscopeLine, seq: 'g e', testId: 'nav-experiments' },
  { feature: 'devices', to: '/devices', label: 'nav.devices', icon: RiShieldCheckLine, seq: 'g d', testId: 'nav-devices' },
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
      <div className="flex h-full bg-background-full">
        <a href="#main" className="sr-only z-[60] rounded bg-background-primary-default px-3 py-2 focus:not-sr-only focus:absolute focus:top-2 focus:left-2">
          Skip to content
        </a>
        <aside className="t-base hidden w-[56px] shrink-0 border-r border-separator-border bg-background-secondary-default md:flex md:flex-col lg:w-[232px]" aria-label="Sidebar">
          <SidebarContent rail />
        </aside>
        <Dialog.Root open={sidebarOpen} onOpenChange={setSidebarOpen}>
          <Dialog.Portal>
            <Dialog.Backdrop className="fixed inset-0 z-40 bg-black/50 transition-opacity data-[ending-style]:opacity-0 data-[starting-style]:opacity-0 md:hidden" />
            <Dialog.Popup aria-label="Navigation" className="fixed inset-y-0 left-0 z-50 flex w-[260px] flex-col border-r border-separator-border bg-background-secondary-default outline-none transition-transform duration-150 data-[ending-style]:-translate-x-full data-[starting-style]:-translate-x-full md:hidden">
              <Dialog.Title className="sr-only">Navigation</Dialog.Title>
              <SidebarContent />
            </Dialog.Popup>
          </Dialog.Portal>
        </Dialog.Root>
        <div className="flex min-w-0 flex-1 flex-col">
          <div className="flex h-12 shrink-0 items-center gap-2 border-b border-separator-border px-3 md:hidden">
            <button className="t-fast grid size-11 place-items-center rounded-md hover:bg-background-secondary-hover" aria-label="Open navigation" onClick={() => setSidebarOpen(true)}>
              <RiMenuLine className="size-4" aria-hidden />
            </button>
            <BrandMark />
            <button className="t-fast ml-auto grid size-11 place-items-center rounded-md hover:bg-background-secondary-hover" aria-label="Open command palette" onClick={() => setPaletteOpen(true)}>
              <RiSearchLine className="size-4" aria-hidden />
            </button>
          </div>
          {mode === 'demo' && (
            <div className="flex min-h-7 shrink-0 items-center justify-center gap-2 border-b border-separator-border bg-status-blue-background px-3 py-1 text-caption-1-regular" data-testid="demo-banner">
              <span className="text-status-blue-text text-body-2-medium">Sample data</span>
              <span className="truncate text-text-secondary max-sm:hidden">Synthetic cases. No real farmer, society or union. Nothing leaves this browser.</span>
            </div>
          )}
          {!online && (
            <div role="status" className="flex h-7 shrink-0 items-center justify-center border-b border-separator-border bg-status-orange-background text-caption-1-regular text-status-orange-text">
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
    <div className="flex items-center gap-2 text-body-2-medium">
      <Dots pattern="orbit" size={18} lattice="circle" paused={false} />
      <span>Milk quality</span>
      <span className="sr-only">{ROLE_LABEL[me.role]}</span>
    </div>
  )
}

type ServerState = 'offline' | 'down' | 'ok' | 'checking'
const SERVER_LABEL: Record<ServerState, string> = { offline: 'Offline', down: 'Server not answering', ok: 'Server ok', checking: 'Checking server' }

function SidebarContent({ rail = false }: { rail?: boolean }) {
  // In rail mode the labels hide below the lg width. Only the icons stay.
  const hideText = rail ? 'max-lg:sr-only' : ''
  const railCenter = rail ? 'max-lg:justify-center max-lg:px-0' : ''
  const { me } = useSession()
  const { signOut } = useSessionApi()
  const { t } = useI18n()
  const alerts = useAlerts()
  const farmers = useFarmerCodes()
  const routeOf = useRouteOf()
  const societyName = useSocietyName()
  const health = useHealth()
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
      routeOf,
    }),
    [farmers.byId, societyName, routeOf],
  )
  const serverState: ServerState = !online ? 'offline' : health.isError || health.data?.ok === false ? 'down' : health.data ? 'ok' : 'checking'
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
                data-testid={n.testId}
                className={({ isActive }) =>
                  cx('t-fast group flex h-8 items-center gap-2 rounded-md px-2 text-body-2-regular text-text-secondary hover:bg-background-secondary-hover hover:text-text-primary max-md:h-11', railCenter, isActive && 'bg-background-secondary-hover text-text-primary')
                }
              >
                <n.icon className="size-[15px] shrink-0" aria-hidden />
                <span className={cx('truncate', hideText)}>{t(n.label)}</span>
                <span className="ml-auto hidden gap-0.5 opacity-0 transition-opacity group-hover:opacity-100 xl:flex" aria-hidden>
                  {n.seq.split(' ').map((k) => (
                    <Kbd key={k} className="h-4 min-w-4 text-caption-2-regular">{k}</Kbd>
                  ))}
                </span>
              </NavLink>
            </li>
          ))}
        </ul>
        {canSeeViews && (
          <div className={rail ? 'max-lg:hidden' : undefined}>
            <div className="mt-4 mb-1 px-2 text-caption-2-medium text-text-secondary">Views</div>
            <ul className="flex flex-col gap-px" aria-label="Saved views">
              {BUILTIN_VIEWS.map((v) => {
                const n = count(v.query)
                const active = loc.pathname === '/cases' && loc.search.replace(/^\?/, '').replace(/&?peek=[^&]*/, '') === v.query
                return (
                  <li key={v.id}>
                    <button
                      onClick={() => nav(`/cases?${v.query}`)}
                      aria-current={active ? 'page' : undefined}
                      className={cx('t-fast flex h-7 w-full items-center gap-2 rounded-md px-2 text-left text-caption-1-regular text-text-secondary hover:bg-background-secondary-hover hover:text-text-primary', active && 'bg-background-secondary-hover text-text-primary')}
                    >
                      <span className="truncate">{v.name}</span>
                      {n !== null && <span className="num ml-auto text-caption-2-regular text-text-secondary">{n}</span>}
                    </button>
                  </li>
                )
              })}
              {views.map((v) => (
                <li key={v.id} className="group/view relative">
                  <button onClick={() => nav(`/cases?${v.query}`)} className="t-fast flex h-7 w-full items-center gap-2 rounded-md px-2 text-left text-caption-1-regular text-text-secondary hover:bg-background-secondary-hover hover:text-text-primary">
                    <span className="truncate">{v.name}</span>
                    {count(v.query) !== null && <span className="num ml-auto text-caption-2-regular">{count(v.query)}</span>}
                  </button>
                  <button aria-label={`Remove view ${v.name}`} onClick={() => removeView(v.id)} className="absolute top-1 right-1 hidden size-5 place-items-center rounded bg-background-secondary-default text-caption-2-regular text-text-secondary group-focus-within/view:grid group-hover/view:grid hover:text-text-primary">
                    ×
                  </button>
                </li>
              ))}
            </ul>
          </div>
        )}
      </nav>
      <div className="flex flex-col gap-1 border-t border-separator-border p-2">
        <NavLink to="/settings" className={({ isActive }) => cx('t-fast flex h-8 items-center gap-2 rounded-md px-2 text-body-2-regular text-text-secondary hover:bg-background-secondary-hover hover:text-text-primary max-md:h-11', railCenter, isActive && 'bg-background-secondary-hover text-text-primary')}>
          <RiSettings3Line className="size-[15px]" aria-hidden /> <span className={hideText}>{t('nav.settings')}</span>
        </NavLink>
        <div className={cx('flex items-center gap-2 px-2 py-1 text-caption-1-regular text-text-secondary', rail && 'max-lg:flex-col')} role="status" data-testid="server-status" data-state={serverState}>
          <Dots pattern="heartbeat" size={16} lattice="circle" paused={serverState !== 'ok'} color={serverState === 'ok' ? 'var(--color-accent-500)' : 'var(--color-status-orange-text)'} />
          <span className={hideText} title={health.data ? `Server ${health.data.version}. Scorer ${health.data.scorer}. Decision layer ${health.data.decision_backend}.` : undefined}>{SERVER_LABEL[serverState]}</span>
          <button data-testid="sign-out" onClick={signOut} className="t-fast ml-auto grid size-6 place-items-center rounded hover:bg-background-secondary-hover hover:text-text-primary max-md:size-11 max-lg:ml-0" aria-label="Sign out">
            <RiLogoutBoxRLine className="size-3.5" aria-hidden />
          </button>
        </div>
      </div>
    </>
  )
}

function WorkspaceSwitcher({ rail = false }: { rail?: boolean }) {
  const { me, mode } = useSession()
  const { signIn, signOut } = useSessionApi()
  const societies = useSocieties(30, me.role === 'union_qa')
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
  const scope = me.society_name ?? (me.society_id ? 'One society' : (societies.data ? `${societies.data.societies.length} societies` : 'All societies'))
  return (
    <div ref={ref} className="relative p-2">
      <button
        onClick={() => setOpen((o) => !o)}
        aria-haspopup="menu"
        aria-expanded={open}
        className={cx('t-fast flex h-10 w-full items-center gap-2 rounded-md px-2 text-left hover:bg-background-secondary-hover', rail && 'max-lg:justify-center max-lg:px-0')}
      >
        <span className="grid size-6 shrink-0 place-items-center rounded-md bg-status-blue-background"><Dots pattern="orbit" size={16} lattice="circle" /></span>
        <span className={cx('min-w-0 flex-1 leading-tight', rail && 'max-lg:hidden')}>
          <span className="block truncate text-body-2-medium">{union}</span>
          <span className="block truncate text-caption-2-regular text-text-secondary">{ROLE_LABEL[me.role]} · {scope}</span>
        </span>
        <RiExpandUpDownLine className={cx('size-3.5 text-text-secondary', rail && 'max-lg:hidden')} aria-hidden />
      </button>
      {open && (
        <div role="menu" className="absolute top-12 right-2 left-2 z-30 min-w-[220px] rounded-xl border border-separator-border bg-background-primary-default p-1 shadow-xl">
          <div className="px-2 py-1 text-caption-2-regular text-text-secondary">Workspace</div>
          <div role="menuitem" aria-current="true" className="flex h-8 items-center gap-2 rounded-md bg-background-secondary-hover px-2 text-body-2-regular">
            <RiTruckLine className="size-3.5" aria-hidden /> {union}
          </div>
          {mode === 'demo' && (
            <>
              <div className="px-2 pt-2 pb-1 text-caption-2-regular text-text-secondary">View sample data as</div>
              {(Object.keys(DEMO_KEYS) as Role[]).filter((r) => r !== 'device').map((r) => (
                <button key={r} role="menuitemradio" aria-checked={r === me.role} onClick={() => { setOpen(false); void signIn({ mode: 'demo', role: r }) }} className="t-fast flex h-8 w-full items-center rounded-md px-2 text-body-2-regular hover:bg-background-secondary-hover">
                  {ROLE_LABEL[r]}
                  {r === me.role && <span className="ml-auto text-caption-2-regular text-text-secondary">current</span>}
                </button>
              ))}
            </>
          )}
          <div className="my-1 h-px bg-border" />
          <button role="menuitem" onClick={signOut} className="t-fast flex h-8 w-full items-center gap-2 rounded-md px-2 text-body-2-regular hover:bg-background-secondary-hover">
            <RiLogoutBoxRLine className="size-3.5" aria-hidden /> Sign in with another key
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
            <CommandPaletteItem key={a.id} id={add(`case:${a.id}`, go(`/cases/${a.id}`))} icon={RiInboxLine} description={societyName(a.society_id)} textValue={`${shortId(a.id)} ${caseTitle(a)} ${farmers.byId.get(a.farmer_id) ?? ''} ${societyName(a.society_id)}`}>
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
        <CommandPaletteItem id={add('go:/settings', go('/settings'))} icon={RiSettings3Line} textValue="go settings">{t('nav.settings')}</CommandPaletteItem>
      </CommandPaletteSection>
      {canUse(me.role, 'inbox') && (
        <CommandPaletteSection title="Views">
          {[...BUILTIN_VIEWS, ...views].map((v) => (
            <CommandPaletteItem key={v.id} id={add(`view:${v.id}`, go(`/cases?${v.query}`))} icon={RiPulseLine} textValue={`view ${v.name}`}>{v.name}</CommandPaletteItem>
          ))}
          <CommandPaletteItem id={add('view:all', go('/cases'))} icon={RiInboxLine} textValue="view all cases">All cases</CommandPaletteItem>
        </CommandPaletteSection>
      )}
      <CommandPaletteSection title="Preferences">
        <CommandPaletteItem id={add('theme', () => setTheme(resolvedTheme === 'dark' ? 'light' : 'dark'))} icon={resolvedTheme === 'dark' ? RiSunLine : RiMoonLine} description={`now ${theme}`} textValue="toggle theme dark light">
          Switch to {resolvedTheme === 'dark' ? 'light' : 'dark'} theme
        </CommandPaletteItem>
        <CommandPaletteItem id={add('signout', () => signOut())} icon={RiLogoutBoxRLine} textValue="sign out">Sign out</CommandPaletteItem>
      </CommandPaletteSection>
    </BoardPalette>
  )
}
