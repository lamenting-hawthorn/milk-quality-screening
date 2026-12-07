import { RiArrowRightUpLine, RiCheckLine, RiCloseLine, RiFlaskLine, RiRestartLine, RiStethoscopeLine } from '@remixicon/react'
import { useMemo, useState, type ReactNode } from 'react'
import { Link } from 'react-router'
import type { Alert, AlertAction, AlertStatus, AuditEntry, CollectionRecord, LabResult, RapidTest } from '../api/types'
import { useAudit, useFarmerCodes, useFarmerHistory, useLabResults, useRapidTestPhoto, useRapidTests, useSocietyName } from '../api/queries'
import { useSession } from '../api/session'
import { useCaseActions } from './action-dialog'
import { EscalatedMark, PriorityIcon, StatusIcon } from './icons'
import { Callout, Chip, ErrorState, Panel, Skeleton } from './kit'
import { Picker, type PickerItem } from './picker'
import { Button } from '@/components/base/buttons/button'
import {
  ACTION_FOR_TARGET, ACTION_LABEL, actionBlocker, agoLong, fmtDateTime, fmtDay, median, NEXT_ACTION_LABEL, PRIORITY_LABEL, pct,
  reasonCodes, REASON_TEXT, RESOLUTION_LABEL, ROLE_LABEL, shortId, signedPct, STATUSES, STATUS_LABEL, priorityOf,
} from '@/lib/domain'
import { cx } from '@/utils/cx'

// ---------------------------------------------------------------- pickers
/** Change the status. Each choice opens the confirm dialog. Choices that the rules block show the reason. */
export function StatusPicker({ alert, open, onOpenChange, anchor, compact = true }: { alert: Alert; open?: boolean; onOpenChange?: (o: boolean) => void; anchor?: Element | null; compact?: boolean }) {
  const { me } = useSession()
  const { request } = useCaseActions()
  const [inner, setInner] = useState(false)
  const isOpen = open ?? inner
  const set = onOpenChange ?? setInner
  const items: PickerItem[] = STATUSES.map((s) => ({
    value: s,
    label: STATUS_LABEL[s],
    icon: <StatusIcon status={s} />,
    selected: s === alert.status,
    disabledReason: s === alert.status ? null : actionBlocker(me.role, alert.status, ACTION_FOR_TARGET[s]),
  })).map((i) => (i.selected ? { ...i, disabledReason: 'Current status' } : i))
  return (
    <Picker
      open={isOpen}
      onOpenChange={set}
      items={items}
      anchor={anchor}
      placeholder="Change status to"
      onSelect={(v) => request([alert], ACTION_FOR_TARGET[v as AlertStatus])}
      trigger={
        compact ? (
          <StatusIcon status={alert.status} label />
        ) : (
          <span className="flex items-center gap-1.5">
            <StatusIcon status={alert.status} /> {STATUS_LABEL[alert.status]}
          </span>
        )
      }
      triggerLabel={`Status: ${STATUS_LABEL[alert.status]}. Change status`}
      triggerClassName={cx('t-fast grid place-items-center rounded-md hover:bg-background-secondary-hover aria-expanded:bg-background-secondary-hover', compact ? 'size-6' : 'h-7 px-2 text-caption-1-regular')}
      footer="A person confirms each change."
    />
  )
}

/** Priority comes from the engine and the decision layer. The API has no priority change. This shows the facts. */
export function PriorityPopover({ alert, open, onOpenChange, anchor, onFilter }: { alert: Alert; open: boolean; onOpenChange: (o: boolean) => void; anchor?: Element | null; onFilter?: (p: number) => void }) {
  const d = alert.decision
  const items: PickerItem[] = [5, 4, 3, 2, 1].map((p) => ({
    value: String(p),
    label: PRIORITY_LABEL[p]!,
    icon: <PriorityIcon priority={p} />,
    selected: p === priorityOf(alert),
    hint: p === priorityOf(alert) ? 'Set for this case' : d && p === d.engine_priority && d.lowered ? 'Engine value before the decision layer' : undefined,
  }))
  return (
    <Picker
      open={open}
      onOpenChange={onOpenChange}
      items={items}
      anchor={anchor}
      placeholder="Priority (filters the list)"
      onSelect={(v) => onFilter?.(Number(v))}
      footer="The engine and the decision layer set priority. A person cannot override it here. Choose a level to show only that level."
    />
  )
}

export function PriorityBadge({ alert }: { alert: Alert }) {
  const p = priorityOf(alert)
  return (
    <span className="inline-flex items-center gap-1.5">
      <PriorityIcon priority={p} label />
      <span>{PRIORITY_LABEL[p]}</span>
    </span>
  )
}

// ---------------------------------------------------------------- decision layer
export function DecisionCard({ alert }: { alert: Alert }) {
  const d = alert.decision
  if (!d) {
    return (
      <Panel title="Decision layer">
        <p className="px-3 py-3 text-caption-1-regular text-text-secondary">No decision-layer note on this case. The priority comes from the screening engine alone ({alert.severity}).</p>
      </Panel>
    )
  }
  const engineAction = (d.engine_next_action && (NEXT_ACTION_LABEL as Record<string, string>)[d.engine_next_action]) || d.engine_next_action || 'no suggestion'
  return (
    <Panel title="Decision-layer suggestion" action={<span className="text-caption-2-regular text-text-secondary">{d.backend} · {d.model_version}</span>}>
      <div className="flex flex-col gap-3 px-3 py-3">
        {d.escalate_to_human && (
          <div className="flex gap-2 rounded-md border border-status-blue-text/30 bg-status-blue-background px-3 py-2 text-caption-1-regular" data-testid="escalated-banner">
            <EscalatedMark className="mt-0.5" />
            <div>
              <div className="text-status-blue-text text-body-2-medium">Escalated to a person</div>
              <div className="text-text-secondary">The layer is not sure enough to suggest less. The engine values stand. A person must look at this case.</div>
            </div>
          </div>
        )}
        <dl className="grid grid-cols-2 gap-x-4 gap-y-2 text-caption-1-regular">
          <div>
            <dt className="text-text-secondary">Suggested priority</dt>
            <dd className="mt-0.5 flex items-center gap-1.5 text-body-2-medium"><PriorityIcon priority={d.priority} /> {PRIORITY_LABEL[d.priority]}</dd>
          </div>
          <div>
            <dt className="text-text-secondary">Next action</dt>
            <dd className="mt-0.5 flex items-center gap-1.5 text-body-2-medium"><RiStethoscopeLine className="size-3.5 text-text-secondary" aria-hidden /> {NEXT_ACTION_LABEL[d.next_action]}</dd>
          </div>
          <div className="col-span-2">
            <dt className="flex justify-between text-text-secondary"><span>Confidence</span><span className="num text-text-primary">{pct(d.confidence)}</span></dt>
            <dd className="mt-1">
              <div className="h-1.5 overflow-hidden rounded-full bg-background-secondary-default" role="meter" aria-label="Confidence" aria-valuemin={0} aria-valuemax={100} aria-valuenow={Math.round(d.confidence * 100)}>
                <div className={cx('h-full rounded-full', d.confidence >= 0.6 ? 'bg-accent-600' : 'bg-status-orange-background')} style={{ width: `${d.confidence * 100}%` }} />
              </div>
              <div className="mt-1 text-caption-2-regular text-text-secondary">Below 60% the layer sends the case to a person.</div>
            </dd>
          </div>
        </dl>
        {(d.lowered || d.engine_priority !== d.priority || d.engine_next_action !== d.next_action) && (
          <p className="text-caption-1-regular text-text-secondary">
            The engine said {PRIORITY_LABEL[d.engine_priority ?? d.priority]} and “{engineAction}”. The layer may lower these within limits. It never raises them.
          </p>
        )}
        <div className="flex flex-wrap gap-1.5">
          {d.degraded && <Chip tone="warn" title="The model failed. The rule mapping answered.">Rule fallback</Chip>}
          {d.rescore_pending === true && <Chip tone="warn" title="The model had no time. A later job re-runs it.">Re-score pending</Chip>}
          {d.rescored === true && <Chip>Re-scored</Chip>}
          {(d.notes ?? []).map((n) => <Chip key={n}>{n.replaceAll('_', ' ')}</Chip>)}
          <Chip>{d.policy_version}</Chip>
        </div>
      </div>
    </Panel>
  )
}

export function Caveat({ className }: { className?: string }) {
  return (
    <Callout className={className} title="A screening signal, not proof">
      It prompts a re-test or a lab sample. Nothing here rejects milk or changes a payment. A person decides.
    </Callout>
  )
}

export function Reasons({ alert }: { alert: Alert }) {
  const codes = reasonCodes(alert)
  return (
    <Panel title="Why it was flagged">
      <ul className="flex flex-col gap-1.5 px-3 py-3 text-body-2-regular">
        {codes.length === 0 && <li className="text-text-secondary">The engine gave no reason code.</li>}
        {codes.map((c) => (
          <li key={c} className="flex gap-2"><span className="mt-[7px] size-1 shrink-0 rounded-full bg-muted-foreground" aria-hidden />{REASON_TEXT[c]}</li>
        ))}
      </ul>
    </Panel>
  )
}

// ---------------------------------------------------------------- measurements
const METRICS = [
  { key: 'fat_pct', label: 'Fat', unit: '%', digits: 2, vs: 'fat_vs_usual' },
  { key: 'snf_pct', label: 'SNF', unit: '%', digits: 2, vs: 'snf_vs_usual' },
  { key: 'clr', label: 'CLR', unit: '', digits: 1, vs: 'clr_vs_usual' },
  { key: 'quantity_l', label: 'Volume', unit: ' L', digits: 1, vs: 'volume_vs_usual' },
] as const

function Sparkline({ values, today, band }: { values: number[]; today: number; band: [number, number] }) {
  const w = 160
  const h = 44
  const all = [...values, today, band[0], band[1]]
  const lo = Math.min(...all)
  const hi = Math.max(...all)
  const span = hi - lo || 1
  const x = (i: number) => (i / Math.max(1, values.length)) * (w - 8) + 4
  const y = (v: number) => h - 4 - ((v - lo) / span) * (h - 8)
  const path = values.map((v, i) => `${i === 0 ? 'M' : 'L'}${x(i).toFixed(1)} ${y(v).toFixed(1)}`).join(' ')
  return (
    <svg viewBox={`0 0 ${w} ${h}`} className="h-11 w-full" preserveAspectRatio="none" aria-hidden>
      <rect x="0" y={y(band[1])} width={w} height={Math.max(1, y(band[0]) - y(band[1]))} fill="var(--color-accent-500)" opacity="0.12" />
      <path d={path} fill="none" stroke="var(--color-text-secondary)" strokeWidth="1.2" vectorEffect="non-scaling-stroke" />
      <circle cx={x(values.length)} cy={y(today)} r="3.2" fill="var(--color-status-rose-text)" />
    </svg>
  )
}

/** Today's reading against the farmer's own recent readings of the same shift. */
export function Measurements({ alert }: { alert: Alert }) {
  const farmers = useFarmerCodes()
  const code = farmers.byId.get(alert.farmer_id)
  const hist = useFarmerHistory(code, alert.society_id)
  const series = useMemo(() => {
    const rows = (hist.data ?? []).filter((r) => r.shift === alert.shift)
    const idx = rows.findIndex((r) => r.id === alert.record_id)
    if (idx < 0) return null
    return { today: rows[idx]!, before: rows.slice(Math.max(0, idx - 21), idx) }
  }, [hist.data, alert.shift, alert.record_id])

  return (
    <Panel title="Measurements against the usual" action={code ? <span className="num text-caption-2-regular text-text-secondary">Farmer {code}, {alert.shift} shift</span> : undefined}>
      {hist.isLoading && farmers.isLoading ? (
        <div className="grid grid-cols-2 gap-3 p-3">{METRICS.map((m) => <Skeleton key={m.key} className="h-20" />)}</div>
      ) : (
        <div className="grid grid-cols-2 gap-px bg-border sm:grid-cols-4">
          {METRICS.map((m) => {
            const vs = alert.details[m.vs] as number | undefined
            if (series && series.before.length >= 5) {
              const prior = series.before.map((r) => r[m.key as keyof CollectionRecord] as number)
              const med = median(prior)
              const mad = median(prior.map((v) => Math.abs(v - med))) || med * 0.01
              const today = series.today[m.key as keyof CollectionRecord] as number
              const delta = (today - med) / med
              return (
                <div key={m.key} className="bg-background-primary-default p-2.5" aria-label={`${m.label} ${today.toFixed(m.digits)}${m.unit}, usual ${med.toFixed(m.digits)}, ${signedPct(delta)}`}>
                  <div className="flex items-baseline justify-between text-caption-1-regular text-text-secondary"><span>{m.label}</span><span className={cx('num', Math.abs(delta) > 0.03 ? 'text-status-rose-text text-body-2-medium' : '')}>{signedPct(delta)}</span></div>
                  <div className="num text-headline-medium">{today.toFixed(m.digits)}<span className="text-caption-1-regular text-text-secondary">{m.unit}</span></div>
                  <Sparkline values={prior} today={today} band={[med - 1.5 * mad, med + 1.5 * mad]} />
                  <div className="num text-caption-2-regular text-text-secondary">Usual {med.toFixed(m.digits)}{m.unit}</div>
                </div>
              )
            }
            return (
              <div key={m.key} className="bg-background-primary-default p-2.5">
                <div className="flex items-baseline justify-between text-caption-1-regular text-text-secondary"><span>{m.label}</span></div>
                <div className={cx('num text-headline-medium', typeof vs === 'number' && Math.abs(vs) > 0.03 && 'text-status-rose-text')}>{typeof vs === 'number' ? signedPct(vs) : '—'}</div>
                <div className="text-caption-2-regular text-text-secondary">vs usual (from the engine)</div>
              </div>
            )
          })}
        </div>
      )}
      <p className="border-t border-separator-border px-3 py-2 text-caption-2-regular text-text-secondary">Grey line: this farmer’s last readings of the same shift. Shaded band: the usual range. Red dot: this reading. SNF and CLR often move together because the analyser works one out from the other.</p>
    </Panel>
  )
}

// ---------------------------------------------------------------- linked evidence
function agreeText(a: boolean | null) {
  return a === null ? 'No comparison' : a ? 'Agrees with the entered result' : 'Differs from the entered result'
}

export function LinkedTests({ alert }: { alert: Alert }) {
  const q = useRapidTests(alert.id)
  return (
    <Panel title="Rapid tests">
      {q.isLoading ? <Skeleton className="m-3 h-12" /> : q.error ? <ErrorState error={q.error} onRetry={() => q.refetch()} /> : !q.data?.length ? (
        <p className="px-3 py-3 text-caption-1-regular text-text-secondary">No rapid test is linked to this case.</p>
      ) : (
        <ul className="divide-y divide-separator-border">
          {q.data.map((t) => <RapidTestRow key={t.id} t={t} />)}
        </ul>
      )}
    </Panel>
  )
}

function RapidTestPhoto({ t }: { t: RapidTest }) {
  const { url, error } = useRapidTestPhoto(t.id, true)
  if (error) return <p role="alert" className="text-status-rose-text">The photo did not load: {error.message}</p>
  if (!url) return <Skeleton className="h-40 w-full max-w-xs" />
  return <img src={url} alt={`Strip photo of the ${t.analyte} rapid test`} data-testid="rapid-photo" className="max-h-64 w-auto max-w-full rounded-md border border-separator-border object-contain" />
}

function RapidTestRow({ t }: { t: RapidTest }) {
  const [showPhoto, setShowPhoto] = useState(false)
  const p = t.proposed_reading
  return (
    <li className="flex flex-col gap-1.5 px-3 py-2.5 text-caption-1-regular">
      <div className="flex items-center gap-2">
        <span className="capitalize text-body-2-medium">{t.analyte}</span>
        <Chip tone={t.result === 'positive' ? 'bad' : t.result === 'negative' ? 'ok' : 'warn'}>Entered by a person: {t.result}</Chip>
        <span className="ml-auto text-text-secondary">{fmtDateTime(t.tested_at)}</span>
      </div>
      {p ? (
        <div className="flex flex-wrap items-center gap-2 rounded-md bg-background-secondary-default px-2 py-1.5 text-text-secondary">
          <span>Strip photo, machine proposal: <span className="text-text-primary">{String(p.result ?? 'none')}</span>{typeof p.confidence === 'number' && ` (${pct(p.confidence)} confidence)`}</span>
          <Chip tone={p.agrees_with_entered_result === false ? 'warn' : 'neutral'}>{agreeText(p.agrees_with_entered_result ?? null)}</Chip>
          {p.calibrated === false && <Chip title="No calibration run for this kit yet">Not calibrated</Chip>}
          <span className="basis-full text-caption-2-regular">The proposal never replaces the result that a person entered.</span>
        </div>
      ) : (
        <span className="text-text-secondary">{t.has_photo ? 'A photo is stored. No strip proposal.' : 'No strip photo.'} Kit lot {t.kit_lot ?? 'not recorded'}.</span>
      )}
      {t.has_photo && (
        <div className="flex flex-col items-start gap-1.5">
          <Button size="xs" variant="secondary" aria-expanded={showPhoto} data-testid="rapid-photo-toggle" onClick={() => setShowPhoto((v) => !v)}>{showPhoto ? 'Hide the photo' : 'Show the photo'}</Button>
          {showPhoto && <RapidTestPhoto t={t} />}
        </div>
      )}
    </li>
  )
}

export function LinkedLab({ alert }: { alert: Alert }) {
  const q = useLabResults()
  const rows = (q.data ?? []).filter((r) => alert.sample_id && r.sample_id === alert.sample_id)
  return (
    <Panel title="Lab sample and results">
      {!alert.sample_id ? (
        <p className="px-3 py-3 text-caption-1-regular text-text-secondary">No lab sample was recorded for this case.</p>
      ) : (
        <div className="flex flex-col gap-2 px-3 py-3 text-caption-1-regular">
          <div className="flex items-center gap-2"><RiFlaskLine className="size-3.5 text-status-purple-text" aria-hidden /> Sample <span className="num text-body-2-medium">{alert.sample_id}</span></div>
          {q.isLoading ? <Skeleton className="h-10" /> : rows.length === 0 ? (
            <p className="text-text-secondary">Waiting for the lab to report.</p>
          ) : (
            <ul className="flex flex-col gap-1.5">{rows.map((r) => <LabRow key={r.id} r={r} />)}</ul>
          )}
        </div>
      )}
    </Panel>
  )
}
export const OUTCOME_LABEL: Record<LabResult['outcome'], string> = { within_limits: 'Within limits', outside_limits: 'Outside limits', inconclusive: 'Inconclusive' }
function LabRow({ r }: { r: LabResult }) {
  return (
    <li className="flex flex-wrap items-center gap-2 rounded-md bg-background-secondary-default px-2 py-1.5">
      <span className="text-body-2-medium">{r.test}</span>
      <Chip tone={r.outcome === 'outside_limits' ? 'bad' : r.outcome === 'within_limits' ? 'ok' : 'warn'}>{OUTCOME_LABEL[r.outcome]}</Chip>
      {r.value !== null && <span className="num text-text-secondary">{r.value} {r.unit}</span>}
      <span className="ml-auto text-text-secondary">{r.method ?? ''} {r.lab_ref ? `· ${r.lab_ref}` : ''} · {fmtDateTime(r.reported_at)}</span>
    </li>
  )
}

// ---------------------------------------------------------------- timeline
interface TimelineItem { key: string; at: string; title: ReactNode; sub?: string }
export function Timeline({ alert }: { alert: Alert }) {
  const audit = useAudit('alert', alert.id)
  const items = useMemo<TimelineItem[]>(() => {
    const out: TimelineItem[] = [{ key: 'created', at: alert.created_at, title: 'Flagged by the screening engine', sub: `${alert.scorer} ${alert.scorer_version}` }]
    const eventIds = new Set<string>()
    for (const e of alert.events ?? []) {
      eventIds.add(e.at)
      out.push({ key: e.id, at: e.at, title: <>{ACTION_LABEL[e.action]}: <span className="text-text-secondary">{STATUS_LABEL[e.from]} → {STATUS_LABEL[e.to]}</span></>, sub: `${ROLE_LABEL[e.actor_role]}${e.note ? `. ${e.note}` : ''}` })
    }
    if (alert.resolution) out.push({ key: 'resolution', at: alert.updated_at, title: <>Resolution: {(RESOLUTION_LABEL[alert.resolution] ?? alert.resolution)}</> })
    for (const a of (audit.data ?? []) as AuditEntry[]) {
      if (a.action.startsWith('alert.')) continue // The case events already show these.
      out.push({ key: `audit-${a.id}`, at: a.at, title: a.action.replaceAll('_', ' ').replaceAll('.', ': '), sub: `${ROLE_LABEL[a.actor_role]} · audit log` })
    }
    return out.sort((x, y) => (x.at < y.at ? -1 : 1))
  }, [alert, audit.data])
  return (
    <Panel title="Timeline" action={<span className="text-caption-2-regular text-text-secondary">From the audit log</span>}>
      <ol className="px-3 py-2">
        {items.map((it, i) => (
          <li key={it.key} className="relative flex gap-3 pb-3 last:pb-1">
            {i < items.length - 1 && <span className="absolute top-3.5 bottom-[-2px] left-[3.5px] w-px bg-border" aria-hidden />}
            <span className="relative mt-[5px] size-[8px] shrink-0 rounded-full border border-muted-foreground bg-background-primary-default" aria-hidden />
            <div className="min-w-0 text-caption-1-regular">
              <div>{it.title}</div>
              <div className="text-caption-2-regular text-text-secondary">{fmtDateTime(it.at)} {it.sub && `· ${it.sub}`}</div>
            </div>
          </li>
        ))}
      </ol>
    </Panel>
  )
}

// ---------------------------------------------------------------- actions
const ACTION_ICON: Record<AlertAction, ReactNode> = {
  acknowledge: <RiCheckLine aria-hidden />,
  request_retest: <RiRestartLine aria-hidden />,
  lab_sample_taken: <RiFlaskLine aria-hidden />,
  resolve: <RiCheckLine aria-hidden />,
  reopen: <RiCloseLine aria-hidden />,
}
export function CaseActions({ alert }: { alert: Alert }) {
  const { me } = useSession()
  const { request } = useCaseActions()
  const actions: AlertAction[] = ['acknowledge', 'request_retest', 'lab_sample_taken', 'resolve', 'reopen']
  return (
    <div className="flex flex-wrap gap-1.5" role="group" aria-label="Case actions">
      {actions.map((a) => {
        const blocker = actionBlocker(me.role, alert.status, a)
        if (a === 'reopen' && alert.status !== 'resolved') return null
        return (
          <Button key={a} size="small" variant={a === 'resolve' ? 'primary' : 'secondary'} disabled={!!blocker} title={blocker ?? `${ACTION_LABEL[a]}. You confirm in the next step.`} onClick={() => request([alert], a)} data-testid={`case-action-${a.replaceAll('_', '-')}`}>
            {ACTION_ICON[a]} {ACTION_LABEL[a]}
          </Button>
        )
      })}
    </div>
  )
}

/** The facts of the case. Used in the side panel and on the case page. */
export function CaseBody({ alert, wide = false }: { alert: Alert; wide?: boolean }) {
  return (
    <div className={cx('flex flex-col gap-3', wide && 'lg:grid lg:grid-cols-2 lg:items-start')}>
      <div className="flex flex-col gap-3">
        <Caveat />
        <Reasons alert={alert} />
        <DecisionCard alert={alert} />
      </div>
      <div className="flex flex-col gap-3">
        <Measurements alert={alert} />
        <LinkedTests alert={alert} />
        <LinkedLab alert={alert} />
        <Timeline alert={alert} />
      </div>
    </div>
  )
}

export function CaseHeaderMeta({ alert, showId = true }: { alert: Alert; showId?: boolean }) {
  const farmers = useFarmerCodes()
  const society = useSocietyName()
  return (
    <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-caption-1-regular text-text-secondary">
      {showId && <span className="num">{shortId(alert.id)}</span>}
      <span>{society(alert.society_id)}</span>
      {farmers.byId.get(alert.farmer_id) && <span className="num">Farmer {farmers.byId.get(alert.farmer_id)}</span>}
      <span>{fmtDay(alert.day)}, {alert.shift} shift</span>
      <span>Updated {agoLong(alert.updated_at)}</span>
    </div>
  )
}

export function OpenCaseLink({ id }: { id: string }) {
  return (
    <Link to={`/cases/${id}`} className="t-fast inline-flex h-7 items-center gap-1 rounded-md px-2 text-caption-1-regular text-text-secondary hover:bg-background-secondary-hover hover:text-text-primary">
      Open full case <RiArrowRightUpLine className="size-3.5" aria-hidden />
    </Link>
  )
}
