// Charts. Every figure comes from an API field (overview, societies, drift, screening runs). Colours are the BoardUI
// chart tokens. Each chart has a loading, an empty and an error state, and a text summary for screen readers.
import type { ReactNode } from 'react'
import { Bar, BarChart, CartesianGrid, Legend, Line, LineChart, ReferenceArea, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { Figure, type FigureName } from '@/components/figure'
import { Skeleton } from '@/components/kit'
import type { DayCases, DriftUnit, RouteRow, SocietyRow } from '@/api/types'
import { fmtDay } from '@/lib/domain'
import { cx } from '@/utils/cx'

const axis = { fontSize: 11, fill: 'var(--color-text-secondary)' }
const tooltipStyle = { background: 'var(--color-background-primary-default)', border: '1px solid var(--color-separator-border)', borderRadius: 8, fontSize: 12, color: 'var(--color-text-primary)' }
const GRID = 'var(--color-separator-border)'
export const SERIES = { c1: 'var(--color-chart-1)', c2: 'var(--color-chart-2)', c3: 'var(--color-chart-3)', c4: 'var(--color-chart-4)', c5: 'var(--color-chart-5)' }

export type ChartState = { loading?: boolean; error?: unknown; onRetry?: () => void }

/** One frame for the three states. `empty` shows a Hairline figure and a line of text. */
export function ChartFrame({ loading, error, onRetry, empty, emptyFigure = 'sieve', emptyTitle, emptyText, height = 260, label, summary, children }: ChartState & { empty: boolean; emptyFigure?: FigureName; emptyTitle: string; emptyText?: string; height?: number; label: string; summary: string; children: ReactNode }) {
  if (loading) return <div role="status" aria-label={`Loading ${label}`} className="p-3" style={{ height }}><Skeleton className="h-full w-full" /></div>
  if (error) {
    return (
      <div role="alert" className="flex flex-col items-center justify-center gap-2 px-4 text-center" style={{ height }}>
        <div className="text-body-2-medium">This chart did not load</div>
        <div className="max-w-sm text-caption-1-regular text-text-secondary">{error instanceof Error ? error.message : 'Unknown error'}</div>
        {onRetry && <button onClick={onRetry} className="t-fast min-h-6 rounded-md px-2 text-caption-1-medium text-text-primary hover:bg-background-secondary-hover">Try again</button>}
      </div>
    )
  }
  if (empty) {
    return (
      <div className="flex flex-col items-center justify-center gap-2 px-4 text-center" style={{ height }}>
        <Figure name={emptyFigure} width={110} />
        <div className="text-body-2-medium">{emptyTitle}</div>
        {emptyText && <div className="max-w-sm text-caption-1-regular text-text-secondary">{emptyText}</div>}
      </div>
    )
  }
  return (
    <div role="img" aria-label={`${label}. ${summary}`} style={{ height }} className="px-2 pt-3">
      {children}
    </div>
  )
}

// ---------------------------------------------------------------- cases per day (overview)
export const PRIORITY_SERIES = [
  { key: 'urgent', name: 'Urgent', color: SERIES.c3 },
  { key: 'high', name: 'High', color: SERIES.c5 },
  { key: 'medium', name: 'Medium', color: SERIES.c4 },
  { key: 'low', name: 'Low', color: SERIES.c1 },
] as const

export function CasesPerDayChart({ days, ...state }: ChartState & { days: DayCases[] | undefined }) {
  const total = (days ?? []).reduce((n, d) => n + d.urgent + d.high + d.medium + d.low, 0)
  const data = (days ?? []).map((d) => ({ ...d, label: fmtDay(d.day) }))
  return (
    <ChartFrame {...state} empty={total === 0} emptyTitle="No case in this period" emptyText="Cases show here by day after the engine flags a reading." label="Cases per day by priority" summary={`${total} cases in ${data.length} days.`} height={290}>
      <ResponsiveContainer width="100%" height="100%">
        <BarChart data={data} margin={{ top: 4, right: 8, left: -22, bottom: 0 }}>
          <CartesianGrid stroke={GRID} vertical={false} />
          <XAxis dataKey="label" tick={axis} tickLine={false} axisLine={false} interval={data.length > 14 ? Math.ceil(data.length / 8) : 0} />
          <YAxis tick={axis} tickLine={false} axisLine={false} allowDecimals={false} />
          <Tooltip cursor={{ fill: 'var(--color-background-secondary-hover)' }} contentStyle={tooltipStyle} />
          <Legend iconType="square" iconSize={8} wrapperStyle={{ fontSize: 11, color: 'var(--color-text-secondary)' }} />
          {PRIORITY_SERIES.map((s) => <Bar key={s.key} dataKey={s.key} name={s.name} stackId="p" fill={s.color} isAnimationActive={false} />)}
        </BarChart>
      </ResponsiveContainer>
    </ChartFrame>
  )
}

// ---------------------------------------------------------------- alert rate against baseline (societies)
export function SocietyRateChart({ societies, ...state }: ChartState & { societies: SocietyRow[] | undefined }) {
  const rows = (societies ?? []).filter((s) => s.alert_rate_per_1000 !== null || s.baseline_rate_per_1000 !== null)
  const data = rows.map((s) => ({ name: s.code, rate: s.alert_rate_per_1000 ?? 0, baseline: s.baseline_rate_per_1000 ?? 0, insufficient: s.baseline_status === 'insufficient' }))
  return (
    <ChartFrame {...state} empty={data.length === 0} emptyTitle="No rate to show yet" emptyText="A society needs readings in the window before it has a rate." label="Cases per 1,000 readings against the society baseline" summary={`${data.length} societies.`} height={280}>
      <ResponsiveContainer width="100%" height="100%">
        <BarChart data={data} margin={{ top: 4, right: 8, left: -18, bottom: 0 }}>
          <CartesianGrid stroke={GRID} vertical={false} />
          <XAxis dataKey="name" tick={axis} tickLine={false} axisLine={false} interval={0} />
          <YAxis tick={axis} tickLine={false} axisLine={false} />
          <Tooltip cursor={{ fill: 'var(--color-background-secondary-hover)' }} contentStyle={tooltipStyle} formatter={(v) => [Number(v).toFixed(1), undefined]} />
          <Legend iconType="square" iconSize={8} wrapperStyle={{ fontSize: 11, color: 'var(--color-text-secondary)' }} />
          <Bar dataKey="baseline" name="Own baseline (60 days before)" fill={SERIES.c4} radius={[3, 3, 0, 0]} isAnimationActive={false} />
          <Bar dataKey="rate" name="This window" fill={SERIES.c1} radius={[3, 3, 0, 0]} isAnimationActive={false} />
        </BarChart>
      </ResponsiveContainer>
    </ChartFrame>
  )
}

// ---------------------------------------------------------------- analyser drift
export function DriftChart({ unit, ...state }: ChartState & { unit: DriftUnit | undefined }) {
  const data = (unit?.series ?? []).map((p) => ({ date: p.date, label: fmtDay(p.date), bias: p.bias }))
  const t = unit?.threshold ?? 0
  const bound = Math.max(t * 1.6, ...data.map((d) => Math.abs(d.bias)), 0.1)
  return (
    <ChartFrame {...state} empty={data.length === 0} emptyTitle="No reference readings yet" emptyText="A lab adds a reference value for the same milk. The daily bias shows here." label={unit ? `Daily bias of ${unit.unit}, ${unit.metric}` : 'Analyser drift'} summary={unit ? `${data.length} days. ${unit.flagged ? `Flagged on ${unit.detection_date}.` : 'Not flagged.'}` : ''} height={250}>
      <ResponsiveContainer width="100%" height="100%">
        <LineChart data={data} margin={{ top: 8, right: 12, left: -14, bottom: 0 }}>
          <CartesianGrid stroke={GRID} vertical={false} />
          <XAxis dataKey="label" tick={axis} tickLine={false} axisLine={false} minTickGap={28} />
          <YAxis tick={axis} tickLine={false} axisLine={false} domain={[-bound, bound]} tickFormatter={(v: number) => v.toFixed(1)} />
          <ReferenceArea y1={-t} y2={t} fill={SERIES.c2} fillOpacity={0.18} ifOverflow="extendDomain" />
          <ReferenceLine y={0} stroke="var(--color-text-tertiary)" strokeDasharray="3 3" />
          {unit?.detection_date && <ReferenceLine x={fmtDay(unit.detection_date)} stroke={SERIES.c3} strokeWidth={2} label={{ value: 'Detected', position: 'insideTopRight', fill: 'var(--color-text-secondary)', fontSize: 11 }} />}
          <Tooltip contentStyle={tooltipStyle} formatter={(v) => [`${Number(v) > 0 ? '+' : ''}${Number(v).toFixed(2)} pp`, 'Bias']} />
          <Line type="monotone" dataKey="bias" name="Bias" stroke={SERIES.c1} strokeWidth={2} dot={{ r: 2 }} isAnimationActive={false} />
        </LineChart>
      </ResponsiveContainer>
    </ChartFrame>
  )
}

// ---------------------------------------------------------------- route-cluster grid
export function RouteGrid({ routes, ...state }: ChartState & { routes: RouteRow[] | undefined }) {
  if (state.loading || state.error || !routes || routes.length === 0) {
    return <ChartFrame {...state} empty emptyFigure="hub" emptyTitle="No route data" emptyText="Upload a monthly workbook in Screening runs. The vehicle of each society shows here." label="Route clusters" summary="" height={180}><></></ChartFrame>
  }
  return (
    <div role="group" aria-label="Route cluster grid. One row for each vehicle. A marked cell is a society in a cluster." className="flex flex-col gap-1.5 p-3">
      {routes.map((r) => (
        <div key={r.vehicle} className="flex items-center gap-2">
          <span className="num w-20 shrink-0 truncate text-caption-1-medium" title={r.vehicle}>{r.vehicle}</span>
          <div className="flex flex-1 flex-wrap gap-1.5">
            {r.societies.map((s) => (
              <span key={s.dcs} title={`${s.society_name} (${s.dcs})${s.clustered ? ': in a cluster' : ''}`} className={cx('num inline-flex min-h-6 min-w-12 items-center justify-center rounded-md border px-1.5 text-caption-2-medium', s.clustered ? 'border-transparent text-text-white' : 'border-separator-border text-text-secondary')} style={s.clustered ? { background: SERIES.c3 } : undefined}>
                {s.dcs}{s.clustered && <span className="sr-only"> in a cluster</span>}
              </span>
            ))}
          </div>
          <span className="num w-14 shrink-0 text-right text-caption-1-regular text-text-secondary">{r.pct_flagged === null ? '' : `${r.pct_flagged}%`}</span>
        </div>
      ))}
    </div>
  )
}

/** A small marker for the confidence of the decision layer (0 to 1). Below 0.6 the layer sends the case to a person. */
export function ConfidenceMark({ value }: { value: number | null | undefined }) {
  if (value === null || value === undefined) return <span className="w-8 shrink-0" aria-hidden />
  const pct = Math.round(value * 100)
  return (
    <span role="meter" aria-label="Decision-layer confidence" aria-valuemin={0} aria-valuemax={100} aria-valuenow={pct} title={`Confidence ${pct}%`} className="inline-flex w-8 shrink-0 items-center" data-testid="confidence-mark">
      <span className="h-1 w-full overflow-hidden rounded-full bg-background-secondary-default"><span className={cx('block h-full rounded-full', value >= 0.6 ? 'bg-chart-1' : 'bg-chart-3')} style={{ width: `${pct}%` }} /></span>
    </span>
  )
}
