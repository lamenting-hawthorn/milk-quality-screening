import { RiArrowDownSLine, RiArrowRightSLine, RiArrowUpDownLine, RiBookmarkLine, RiCloseLine, RiFilterLine, RiSearchLine, RiStackLine } from '@remixicon/react'
import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router'
import { useAlert, useAlerts, useFarmerCodes, useRouteOf, useSocietyName } from '../api/queries'
import { useSession } from '../api/session'
import type { Alert, AlertAction, AlertStatus } from '../api/types'
import { useCaseActions } from '@/components/action-dialog'
import { CaseActions, CaseBody, CaseHeaderMeta, OpenCaseLink, PriorityPopover, StatusPicker } from '@/components/case-parts'
import { EscalatedMark, PriorityIcon, StatusIcon } from '@/components/icons'
import { Chip, EmptyState, ErrorState, Kbd, LoadingBlock, PageHeader, ScrollRegion } from '@/components/kit'
import { Checkbox, Input } from '@/components/form'
import { Modal } from '@/components/modal'
import { Picker, type PickerItem } from '@/components/picker'
import { usePaletteCommands } from '@/components/shell'
import { Button } from '@/components/base/buttons/button'
import { actionBlocker, ACTION_LABEL, ago, caseTitle, fmtDay, isEscalated, PRIORITY_LABEL, priorityOf, shortId, STATUS_LABEL, STATUSES } from '@/lib/domain'
import { useHotkeys } from '@/lib/hotkeys'
import { usePrefs } from '@/lib/prefs'
import { cx } from '@/utils/cx'
import { filterAlerts, groupAlerts, parseView, sortAlerts, viewToParams, type GroupBy, type SortBy, type ViewState } from '@/lib/view'

const GROUP_LABEL: Record<GroupBy, string> = { none: 'No grouping', status: 'Status', priority: 'Priority', society: 'Society', route: 'Route' }
const SORT_LABEL: Record<SortBy, string> = { priority: 'Priority', updated: 'Last updated', score: 'Engine score', day: 'Case day' }
const modalOpen = () => !!document.querySelector('[role="dialog"]')

export default function Cases() {
  const { me } = useSession()
  const nav = useNavigate()
  const [params, setParams] = useSearchParams()
  const view = useMemo(() => parseView(params), [params])
  const peekId = params.get('peek')
  const alerts = useAlerts()
  const farmers = useFarmerCodes()
  const routeOf = useRouteOf()
  const societyName = useSocietyName()
  const { request } = useCaseActions()
  const { saveView } = usePrefs()
  const searchRef = useRef<HTMLInputElement>(null)
  const [saveOpen, setSaveOpen] = useState(false)
  const [viewName, setViewName] = useState('')
  const societyIds = useMemo(() => [...new Set((alerts.data ?? []).map((a) => a.society_id))], [alerts.data])
  const [listEl, setListEl] = useState<HTMLDivElement | null>(null)
  const [cursor, setCursor] = useState<string | null>(null)
  const [selected, setSelected] = useState<Set<string>>(new Set())
  const [collapsed, setCollapsed] = useState<Set<string>>(new Set())
  const [statusFor, setStatusFor] = useState<string | null>(null)
  const [priorityFor, setPriorityFor] = useState<string | null>(null)
  const [bulkStatus, setBulkStatus] = useState(false)

  const look = useMemo(
    () => ({
      farmerCode: (a: Alert) => farmers.byId.get(a.farmer_id),
      societyName,
      routeOf,
    }),
    [farmers.byId, societyName, routeOf],
  )
  const filtered = useMemo(() => sortAlerts(filterAlerts(alerts.data ?? [], view, look), view.sort), [alerts.data, view, look])
  const groups = useMemo(() => groupAlerts(filtered, view.group, look), [filtered, view.group, look])
  const flat = useMemo(() => groups.filter((g) => !collapsed.has(g.key)).flatMap((g) => g.alerts), [groups, collapsed])
  const byId = useMemo(() => new Map((alerts.data ?? []).map((a) => [a.id, a])), [alerts.data])

  const setView = useCallback((patch: Partial<ViewState>) => setParams(viewToParams({ ...view, ...patch }, params), { replace: true }), [view, params, setParams])
  const setPeek = useCallback(
    (id: string | null) => {
      const next = new URLSearchParams(params)
      if (id) next.set('peek', id)
      else next.delete('peek')
      setParams(next, { replace: true })
    },
    [params, setParams],
  )

  // Keep the cursor on a visible case.
  useEffect(() => {
    // oxlint-disable-next-line react/set-state-in-effect -- The cursor must follow the filtered list. The effect repairs it after the list changes.
    if (flat.length === 0) return setCursor(null)
    if (!cursor || !flat.some((a) => a.id === cursor)) setCursor(peekId && flat.some((a) => a.id === peekId) ? peekId : flat[0]!.id)
  }, [flat, cursor, peekId])
  useEffect(() => {
    if (cursor) listEl?.querySelector<HTMLElement>(`[data-case="${cursor}"]`)?.scrollIntoView({ block: 'nearest' })
  }, [cursor, listEl])

  const move = (delta: number) => {
    if (!flat.length) return
    const i = Math.max(0, flat.findIndex((a) => a.id === cursor))
    const next = flat[Math.min(flat.length - 1, Math.max(0, i + delta))]!
    setCursor(next.id)
    if (peekId) setPeek(next.id)
  }
  const current = cursor ? byId.get(cursor) : undefined
  const target = (): Alert[] => (selected.size ? [...selected].map((id) => byId.get(id)).filter((a): a is Alert => !!a) : current ? [current] : [])
  const toggle = (id: string) => setSelected((s) => { const n = new Set(s); if (n.has(id)) n.delete(id); else n.add(id); return n })
  const act = (action: AlertAction) => { const t = target(); if (t.length) request(t, action) }

  const idle = !statusFor && !priorityFor && !bulkStatus
  useHotkeys([
    { keys: 'j', handler: () => !modalOpen() && move(1), enabled: idle },
    { keys: 'k', handler: () => !modalOpen() && move(-1), enabled: idle },
    { keys: 'ArrowDown', handler: () => !modalOpen() && move(1), enabled: idle },
    { keys: 'ArrowUp', handler: () => !modalOpen() && move(-1), enabled: idle },
    { keys: 'Enter', handler: () => { if (!modalOpen() && cursor && !(document.activeElement instanceof HTMLButtonElement || document.activeElement instanceof HTMLAnchorElement)) setPeek(cursor) }, enabled: idle },
    { keys: 'o', handler: () => !modalOpen() && cursor && nav(`/cases/${cursor}`), enabled: idle },
    { keys: 'x', handler: () => !modalOpen() && cursor && toggle(cursor), enabled: idle },
    { keys: 'shift+a', handler: () => !modalOpen() && setSelected(new Set(flat.map((a) => a.id))), enabled: idle },
    { keys: 's', handler: () => { if (modalOpen() || !current) return; if (selected.size > 1) setBulkStatus(true); else setStatusFor(current.id) }, enabled: idle },
    { keys: 'p', handler: () => !modalOpen() && current && setPriorityFor(current.id), enabled: idle },
    { keys: 'a', handler: () => !modalOpen() && act('acknowledge'), enabled: idle },
    { keys: '/', handler: () => searchRef.current?.focus() },
    { keys: 'Escape', handler: () => { if (document.activeElement === searchRef.current) searchRef.current?.blur(); else if (modalOpen()) return; else if (peekId) setPeek(null); else if (selected.size) setSelected(new Set()) } },
  ])
  usePaletteCommands([
    ...(current ? ([['acknowledge', 'a'], ['request_retest', ''], ['lab_sample_taken', ''], ['resolve', '']] as [AlertAction, string][]).map(([a, k]) => ({ id: `case-${a}`, group: `Case ${shortId(current.id)}`, label: ACTION_LABEL[a], hint: k ? k : actionBlocker(me.role, current.status, a) ?? undefined, run: () => request([current], a) })) : []),
    { id: 'group-priority', group: 'View', label: 'Group by priority', run: () => setView({ group: 'priority' }) },
    { id: 'group-status', group: 'View', label: 'Group by status', run: () => setView({ group: 'status' }) },
    { id: 'group-society', group: 'View', label: 'Group by society', run: () => setView({ group: 'society' }) },
    { id: 'group-route', group: 'View', label: 'Group by route', run: () => setView({ group: 'route' }) },
    { id: 'group-none', group: 'View', label: 'Remove grouping', run: () => setView({ group: 'none' }) },
    { id: 'save-view', group: 'View', label: 'Save this view', run: () => setSaveOpen(true) },
  ])

  const filterCount = view.status.length + view.priority.length + view.society.length + Number(view.escalated) + Number(view.attention)
  const peekAlert = peekId ? byId.get(peekId) : undefined

  return (
    <div className="flex h-full min-w-0">
      <div className="flex min-w-0 flex-1 flex-col">
        <PageHeader title="Cases" sub={alerts.data ? <span className="num">{filtered.length} of {alerts.data.length}</span> : null}>
          {filterCount > 0 && <Button variant="ghost" size="xs" onClick={() => setParams(new URLSearchParams(), { replace: true })}><RiCloseLine aria-hidden /> Clear filters</Button>}
          <ViewPicker icon={<RiStackLine className="size-3.5" aria-hidden />} label="Group by" value={view.group} options={GROUP_LABEL} onChange={(v) => setView({ group: v as GroupBy })} />
          <ViewPicker icon={<RiArrowUpDownLine className="size-3.5" aria-hidden />} label="Sort by" value={view.sort} options={SORT_LABEL} onChange={(v) => setView({ sort: v as SortBy })} />
          <Button variant="ghost" size="xs" onClick={() => setSaveOpen(true)} aria-label="Save this view"><RiBookmarkLine aria-hidden /> <span className="hidden sm:inline">Save view</span></Button>
        </PageHeader>
        <div className="flex flex-wrap items-center gap-1.5 border-b border-separator-border px-3 py-1.5">
          <div className="relative min-w-[160px] flex-1 sm:max-w-[260px]">
            <Input ref={searchRef} size="small" aria-label="Search cases" placeholder="Search cases" value={view.q} onChange={(v) => setView({ q: v })} leadingIcon={RiSearchLine} data-testid="case-search" />
            {!view.q && <Kbd className="pointer-events-none absolute top-1.5 right-1.5">/</Kbd>}
          </div>
          <FilterButton label="Status" count={view.status.length} items={STATUSES.map((s) => ({ value: s, label: STATUS_LABEL[s], icon: <StatusIcon status={s} />, selected: view.status.includes(s) }))} onToggle={(v) => setView({ status: toggled(view.status, v as AlertStatus) })} />
          <FilterButton label="Priority" count={view.priority.length} items={[5, 4, 3, 2, 1].map((p) => ({ value: String(p), label: PRIORITY_LABEL[p]!, icon: <PriorityIcon priority={p} />, selected: view.priority.includes(p) }))} onToggle={(v) => setView({ priority: toggled(view.priority, Number(v)) })} />
          <FilterButton label="Society" count={view.society.length} items={societyIds.map((id) => ({ value: id, label: societyName(id), selected: view.society.includes(id) }))} onToggle={(v) => setView({ society: toggled(view.society, v) })} />
          <Button variant={view.escalated ? 'secondary' : 'ghost'} size="xs" aria-pressed={view.escalated} onClick={() => setView({ escalated: !view.escalated })}><EscalatedMark className="size-3" /> Escalated</Button>
        </div>
        {selected.size > 0 && (
          <div className="flex flex-wrap items-center gap-1.5 border-b border-separator-border bg-status-blue-background px-3 py-1.5" role="toolbar" aria-label="Bulk actions">
            <span className="num text-caption-1-medium">{selected.size} selected</span>
            {(['acknowledge', 'request_retest', 'lab_sample_taken', 'resolve'] as AlertAction[]).map((a) => (
              <Button key={a} size="xs" variant="secondary" onClick={() => act(a)}>{ACTION_LABEL[a]}</Button>
            ))}
            <Button size="xs" variant="ghost" onClick={() => setSelected(new Set())}>Clear <Kbd>Esc</Kbd></Button>
          </div>
        )}
        <ScrollRegion regionRef={setListEl} label="Cases">
          {alerts.isLoading ? <LoadingBlock label="Loading cases" rows={10} />
            : alerts.error ? <ErrorState error={alerts.error} onRetry={() => alerts.refetch()} />
            : filtered.length === 0 ? (
              <EmptyState figure={filterCount || view.q ? 'loupe' : 'drawer'} title={filterCount || view.q ? 'No case matches these filters' : 'No cases yet'} action={filterCount || view.q ? <Button size="small" variant="secondary" onClick={() => setParams(new URLSearchParams(), { replace: true })}>Clear filters</Button> : undefined}>
                {filterCount || view.q ? 'Try fewer filters or a different search.' : 'When the screening engine flags a reading, the case shows here.'}
              </EmptyState>
            ) : (
              <div role="list" aria-label="Case list">
                {groups.map((g) => (
                  <section key={g.key} aria-label={g.label}>
                    {view.group !== 'none' && (
                      <button className="t-fast sticky top-0 z-[5] flex h-8 w-full items-center gap-2 border-b border-separator-border bg-background-full px-3 text-left text-caption-1-regular backdrop-blur hover:bg-background-secondary-hover" aria-expanded={!collapsed.has(g.key)} onClick={() => setCollapsed((c) => { const n = new Set(c); if (n.has(g.key)) n.delete(g.key); else n.add(g.key); return n })}>
                        {collapsed.has(g.key) ? <RiArrowRightSLine className="size-3.5 text-text-secondary" aria-hidden /> : <RiArrowDownSLine className="size-3.5 text-text-secondary" aria-hidden />}
                        {view.group === 'status' && <StatusIcon status={g.key as AlertStatus} />}
                        {view.group === 'priority' && <PriorityIcon priority={Number(g.key)} />}
                        <span className="text-body-2-medium">{g.label}</span>
                        <span className="num text-text-secondary">{g.alerts.length}</span>
                      </button>
                    )}
                    {!collapsed.has(g.key) && g.alerts.map((a) => (
                      <CaseRow
                        key={a.id}
                        alert={a}
                        code={farmers.byId.get(a.farmer_id)}
                        society={societyName(a.society_id)}
                        isCursor={cursor === a.id}
                        isPeeked={peekId === a.id}
                        isSelected={selected.has(a.id)}
                        anySelected={selected.size > 0}
                        onCursor={() => setCursor(a.id)}
                        onToggle={() => toggle(a.id)}
                        onPeek={() => { setCursor(a.id); setPeek(a.id) }}
                        statusOpen={statusFor === a.id}
                        onStatusOpen={(o) => setStatusFor(o ? a.id : null)}
                        priorityOpen={priorityFor === a.id}
                        onPriorityOpen={(o) => setPriorityFor(o ? a.id : null)}
                        onPriorityFilter={(p) => setView({ priority: [p] })}
                      />
                    ))}
                  </section>
                ))}
              </div>
            )}
        </ScrollRegion>
        <footer className="hidden h-8 shrink-0 items-center gap-3 border-t border-separator-border px-3 text-caption-2-regular text-text-secondary md:flex">
          <span><Kbd>j</Kbd> <Kbd>k</Kbd> move</span><span><Kbd>↵</Kbd> peek</span><span><Kbd>o</Kbd> open</span><span><Kbd>s</Kbd> status</span><span><Kbd>x</Kbd> select</span><span><Kbd>?</Kbd> all shortcuts</span>
        </footer>
      </div>
      {peekId && <PeekPanel id={peekId} fallback={peekAlert} onClose={() => setPeek(null)} />}
      {bulkStatus && (
        <Picker open onOpenChange={setBulkStatus} anchor={listEl} items={STATUSES.map((s) => ({ value: s, label: STATUS_LABEL[s], icon: <StatusIcon status={s} /> }))} placeholder={`Change ${selected.size} cases to`} onSelect={(s) => request(target(), s === 'open' ? 'reopen' : s === 'acknowledged' ? 'acknowledge' : s === 'retest_pending' ? 'request_retest' : s === 'lab_pending' ? 'lab_sample_taken' : 'resolve')} />
      )}
      <Modal open={saveOpen} onOpenChange={setSaveOpen} title="Save this view" description="The view keeps the filters, the grouping and the sort order. It stays in this browser."
        footer={<><Button variant="ghost" size="small" onClick={() => setSaveOpen(false)}>Cancel</Button><Button size="small" disabled={viewName.trim() === ''} data-testid="save-view-confirm" onClick={() => { saveView(viewName.trim(), viewToParams(view).toString()); setViewName(''); setSaveOpen(false) }}>Save view</Button></>}>
        <form onSubmit={(e) => { e.preventDefault(); if (viewName.trim()) { saveView(viewName.trim(), viewToParams(view).toString()); setViewName(''); setSaveOpen(false) } }}>
          <Input label="Name" value={viewName} onChange={setViewName} maxLength={40} isRequired autoFocus data-testid="save-view-name" />
        </form>
      </Modal>
    </div>
  )
}

function toggled<T>(list: T[], v: T): T[] {
  return list.includes(v) ? list.filter((x) => x !== v) : [...list, v]
}

function FilterButton({ label, count, items, onToggle }: { label: string; count: number; items: PickerItem[]; onToggle: (v: string) => void }) {
  const [open, setOpen] = useState(false)
  return (
    <Picker open={open} onOpenChange={setOpen} items={items} onSelect={onToggle} keepOpen placeholder={`Filter by ${label.toLowerCase()}`}
      trigger={<><RiFilterLine className="size-3" aria-hidden /> {label}{count > 0 && <span className="num rounded bg-status-blue-background px-1 text-status-blue-text">{count}</span>}</>}
      triggerLabel={`Filter by ${label.toLowerCase()}${count ? `, ${count} chosen` : ''}`}
      triggerClassName={cx('t-fast inline-flex h-6 items-center gap-1 rounded-md border border-dashed border-border-button-default px-1.5 text-caption-1-regular text-text-secondary hover:bg-background-secondary-hover hover:text-text-primary aria-expanded:bg-background-secondary-hover', count > 0 && 'border-solid text-text-primary')} />
  )
}

function ViewPicker({ icon, label, value, options, onChange }: { icon: React.ReactNode; label: string; value: string; options: Record<string, string>; onChange: (v: string) => void }) {
  const [open, setOpen] = useState(false)
  return (
    <Picker open={open} onOpenChange={setOpen} placeholder={label} onSelect={onChange} items={Object.entries(options).map(([k, v]) => ({ value: k, label: v, selected: k === value }))} align="end"
      trigger={<>{icon}<span className="hidden text-text-secondary sm:inline">{label.replace(' by', '')}:</span><span className="text-text-primary">{options[value]}</span></>}
      triggerLabel={`${label}: ${options[value]}`}
      triggerClassName="t-fast inline-flex h-6 min-w-6 items-center gap-1 rounded-md px-1.5 text-caption-1-regular text-text-secondary hover:bg-background-secondary-hover max-sm:h-11" />
  )
}

interface RowProps {
  alert: Alert; code?: string; society: string; isCursor: boolean; isPeeked: boolean; isSelected: boolean; anySelected: boolean
  onCursor: () => void; onToggle: () => void; onPeek: () => void
  statusOpen: boolean; onStatusOpen: (o: boolean) => void; priorityOpen: boolean; onPriorityOpen: (o: boolean) => void; onPriorityFilter: (p: number) => void
}

function CaseRow({ alert: a, code, society, isCursor, isPeeked, isSelected, anySelected, onCursor, onToggle, onPeek, statusOpen, onStatusOpen, priorityOpen, onPriorityOpen, onPriorityFilter }: RowProps) {
  const [rowEl, setRowEl] = useState<HTMLDivElement | null>(null)
  const p = priorityOf(a)
  return (
    <div
      ref={setRowEl}
      role="listitem"
      data-case={a.id}
      data-testid="case-row"
      aria-current={isCursor ? 'true' : undefined}
      onMouseDown={onCursor}
      onDoubleClick={onPeek}
      className={cx('t-fast group relative flex min-h-9 items-center gap-2 border-b border-separator-border px-3 py-1 text-body-2-regular hover:bg-background-secondary-hover', isCursor && 'bg-background-secondary-hover', isPeeked && 'bg-status-blue-background hover:bg-status-blue-background', isSelected && 'bg-status-blue-background')}
    >
      {isCursor && <span className="absolute inset-y-0 left-0 w-[2px] bg-accent-600" aria-hidden />}
      <span className="relative grid size-6 shrink-0 place-items-center">
        <Checkbox isSelected={isSelected} onChange={onToggle} aria-label={`Select case ${shortId(a.id)}`} className={cx('absolute inset-0 items-center justify-center opacity-0 focus-within:opacity-100 group-hover:opacity-100', (anySelected || isSelected) && 'opacity-100')} />
        <button className={cx('t-fast grid size-6 place-items-center rounded-sm hover:bg-background-secondary-default', (anySelected || isSelected) && 'invisible group-hover:invisible')} aria-label={`Priority ${PRIORITY_LABEL[p]}. Show priority details`} onClick={(e) => { e.stopPropagation(); onPriorityOpen(true) }} tabIndex={-1}>
          <PriorityIcon priority={p} />
        </button>
      </span>
      <PriorityPopover alert={a} open={priorityOpen} onOpenChange={onPriorityOpen} anchor={rowEl} onFilter={onPriorityFilter} />
      <span className="num hidden w-[58px] shrink-0 whitespace-nowrap text-caption-1-regular text-text-secondary md:block">{shortId(a.id)}</span>
      <StatusPicker alert={a} open={statusOpen} onOpenChange={onStatusOpen} anchor={rowEl} />
      <Link to={`/cases/${a.id}`} onClick={(e) => { if (!e.metaKey && !e.ctrlKey) { e.preventDefault(); onPeek() } }} className="min-w-0 flex-1 truncate outline-offset-2" aria-label={`${caseTitle(a)}, ${society}`}>
        <span className="text-body-2-medium">{caseTitle(a)}</span>
        {code && <span className="num ml-2 text-text-secondary">{code}</span>}
      </Link>
      {isEscalated(a) && <span title="Escalated to a person"><EscalatedMark /></span>}
      {a.decision?.degraded && <Chip tone="warn" className="hidden xl:inline-flex">Rule fallback</Chip>}
      <span className="hidden w-[132px] shrink-0 truncate text-caption-1-regular text-text-secondary lg:block">{society}</span>
      <span className="num hidden w-[48px] shrink-0 text-right text-caption-1-regular text-text-secondary sm:block">{fmtDay(a.day)}</span>
      <span className="num w-7 shrink-0 text-right text-caption-1-regular text-text-secondary">{ago(a.updated_at)}</span>
    </div>
  )
}

function PeekPanel({ id, fallback, onClose }: { id: string; fallback?: Alert; onClose: () => void }) {
  const q = useAlert(id)
  const alert = q.data ?? fallback
  const closeRef = useRef<HTMLButtonElement>(null)
  return (
    <>
      <div className="fixed inset-0 z-30 bg-black/40 lg:hidden" onClick={onClose} aria-hidden />
      <aside aria-label="Case details" className="peek-in fixed inset-y-0 right-0 z-40 flex w-full max-w-[500px] flex-col border-l border-separator-border bg-background-full shadow-2xl lg:static lg:z-auto lg:w-[460px] lg:max-w-none lg:shrink-0 lg:shadow-none xl:w-[500px]">
        <div className="flex min-h-11 items-center gap-2 border-b border-separator-border px-3">
          {alert && <><StatusIcon status={alert.status} /><span className="num text-caption-1-regular text-text-secondary">{shortId(alert.id)}</span></>}
          <span className="min-w-0 flex-1 truncate text-body-2-medium">{alert ? caseTitle(alert) : 'Case'}</span>
          {alert && <OpenCaseLink id={alert.id} />}
          <button ref={closeRef} onClick={onClose} aria-label="Close the peek panel" className="t-fast grid size-7 place-items-center rounded-md text-text-secondary hover:bg-background-secondary-hover hover:text-text-primary"><RiCloseLine className="size-4" aria-hidden /></button>
        </div>
        <ScrollRegion className="p-3">
          {!alert ? (q.error ? <ErrorState error={q.error} onRetry={() => q.refetch()} /> : <LoadingBlock rows={5} />) : (
            <div className="flex flex-col gap-3">
              <CaseHeaderMeta alert={alert} showId={false} />
              <CaseActions alert={alert} />
              <CaseBody alert={alert} />
            </div>
          )}
        </ScrollRegion>
      </aside>
    </>
  )
}
