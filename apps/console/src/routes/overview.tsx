import { useMemo, useState } from 'react'
import { Link } from 'react-router'
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { useAlerts, useConsoleMeta, useSocietyName } from '../api/queries'
import { useSession } from '../api/session'
import { EscalatedMark, PriorityIcon, StatusIcon } from '@/components/icons'
import { CountUp, Chip, EmptyState, ErrorState, LoadingBlock, PageHeader, Panel, Segmented } from '@/components/kit'
import { Dots } from '@/components/dots'
import { ago, caseTitle, isEscalated, needsAttention, PRIORITY_LABEL, priorityOf, shortId, STATUS_LABEL, STATUSES, pct } from '@/lib/domain'
import { computeStats } from '@/lib/stats'
import { usePrefs } from '@/lib/prefs'
import { sortAlerts } from '@/lib/view'

const PERIODS = [7, 14, 30] as const

function dayKey(offset: number) {
  const d = new Date()
  d.setUTCDate(d.getUTCDate() - offset)
  return d.toISOString().slice(0, 10)
}

function Kpi({ label, value, count, sub, to }: { label: string; value?: string; count?: number; sub?: string; to?: string }) {
  const body = (
    <div className="flex h-full flex-col gap-0.5 p-3">
      <div className="text-caption-1-regular text-text-secondary">{label}</div>
      <div className="num text-title-1-medium">{count !== undefined ? <CountUp value={count} /> : value}</div>
      {sub && <div className="text-caption-2-regular text-text-secondary">{sub}</div>}
    </div>
  )
  return to ? <Link to={to} className="t-fast block rounded-xl border border-separator-border bg-background-primary-default hover:bg-background-secondary-hover">{body}</Link> : <div className="rounded-xl border border-separator-border bg-background-primary-default">{body}</div>
}

const tooltipStyle = { background: 'var(--color-background-primary-default)', border: '1px solid var(--color-separator-border)', borderRadius: 6, fontSize: 12, color: 'var(--color-text-primary)' }

const HERO_LATTICE = { cols: 56, rows: 7, mask: 'rect' } as const

export default function Overview() {
  const { mode } = useSession()
  const q = useAlerts()
  const meta = useConsoleMeta()
  const societyName = useSocietyName()
  const { resolvedTheme } = usePrefs()
  const [period, setPeriod] = useState<(typeof PERIODS)[number]>(30)
  const since = dayKey(period - 1)
  const inPeriod = useMemo(() => (q.data ?? []).filter((a) => a.day >= since), [q.data, since])
  const stats = useMemo(() => computeStats(inPeriod), [inPeriod])
  const queue = useMemo(() => sortAlerts((q.data ?? []).filter(needsAttention), 'priority').slice(0, 7), [q.data])
  const series = useMemo(() => {
    const days = Array.from({ length: period }, (_, i) => dayKey(period - 1 - i))
    return days.map((d) => {
      const row = { day: d.slice(5), high: 0, medium: 0, low: 0 }
      for (const a of inPeriod) if (a.day === d) { const p = priorityOf(a); if (p >= 4) row.high++; else if (p === 3) row.medium++; else row.low++ }
      return row
    })
  }, [inPeriod, period])
  const common = useMemo(() => {
    const m = new Map<string, number>()
    for (const a of inPeriod) if (a.details.society_shift_day) m.set(a.society_id, (m.get(a.society_id) ?? 0) + 1)
    return [...m.entries()].sort((a, b) => b[1] - a[1])
  }, [inPeriod])

  if (q.isLoading) return <LoadingBlock rows={8} label="Loading overview" />
  if (q.error) return <ErrorState error={q.error} onRetry={() => q.refetch()} />
  const axis = { fontSize: 11, fill: 'var(--color-text-secondary)' }
  const grid = resolvedTheme === 'dark' ? 'var(--color-separator-border)' : 'var(--color-separator-border)'
  const flagged = stats.total
  const activity = Math.min(1, Math.max(0.15, flagged / (period * 3.5)))

  return (
    <div className="flex h-full flex-col">
      <PageHeader title="Overview" sub={<span>Last {period} days</span>}>
        <Segmented label="Period" value={period} onChange={setPeriod} options={PERIODS.map((p) => [p, `${p}d`] as const)} />
      </PageHeader>
      <div className="min-h-0 flex-1 overflow-auto">
        <div className="mx-auto flex max-w-[1240px] flex-col gap-4 p-4">
          <section className="relative flex flex-col gap-3 overflow-hidden rounded-2xl border border-separator-border bg-background-primary-default p-4 sm:flex-row sm:items-center sm:justify-between" aria-label="Screening activity">
            <div className="max-w-md">
              <h2 className="text-headline-medium">Screening activity</h2>
              <p className="mt-1 text-body-2-regular text-text-secondary">
                <span className="num text-text-primary">{stats.total}</span> cases in {period} days. <span className="num text-text-primary">{stats.attention}</span> need attention and <span className="num text-text-primary">{stats.escalated}</span> wait for a person. A signal is not proof.
              </p>
            </div>
            <Dots pattern="wave" lattice={HERO_LATTICE} size={63} color="var(--color-accent-500)" value={activity} className="max-w-full shrink-0 overflow-hidden" />
          </section>
          <div className="grid grid-cols-2 gap-3 lg:grid-cols-5">
            <Kpi label="Cases in period" count={stats.total} sub={`${stats.active} still open`} to="/cases" />
            <Kpi label="Needs attention" count={stats.attention} sub="High or urgent, or escalated" to="/cases?attn=1&group=priority" />
            <Kpi label="Escalated to a person" count={stats.escalated} sub="Layer was not sure" to="/cases?escalated=1" />
            <Kpi label="Lab confirmation rate" value={stats.confirmation.rate === null ? '—' : pct(stats.confirmation.rate)} sub={stats.confirmation.n ? `${stats.confirmation.n} resolved with a lab sample` : 'No resolved case has a lab sample yet'} />
            <Kpi label="Median time to resolve" value={stats.medianHoursToResolve === null ? '—' : stats.medianHoursToResolve < 48 ? `${Math.round(stats.medianHoursToResolve)} h` : `${(stats.medianHoursToResolve / 24).toFixed(1)} d`} sub="Flag to resolution" />
          </div>
          <div className="grid gap-4 lg:grid-cols-[minmax(0,1.6fr)_minmax(0,1fr)]">
            <Panel title="Cases per day, by priority">
              <div className="h-[300px] px-2 pt-3" role="img" aria-label={`Bar chart of cases per day for the last ${period} days. ${stats.total} cases in total.`}>
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={series} margin={{ top: 4, right: 8, left: -22, bottom: 0 }}>
                    <CartesianGrid stroke={grid} vertical={false} />
                    <XAxis dataKey="day" tick={axis} tickLine={false} axisLine={false} interval={period > 14 ? 3 : 0} />
                    <YAxis tick={axis} tickLine={false} axisLine={false} allowDecimals={false} />
                    <Tooltip cursor={{ fill: 'var(--color-background-secondary-hover)' }} contentStyle={tooltipStyle} />
                    <Bar dataKey="high" name="High or urgent" stackId="a" fill="var(--color-status-rose-text)" radius={[0, 0, 0, 0]} isAnimationActive={false} />
                    <Bar dataKey="medium" name="Medium" stackId="a" fill="var(--color-status-yellow-text)" isAnimationActive={false} />
                    <Bar dataKey="low" name="Low" stackId="a" fill="var(--color-text-secondary)" radius={[2, 2, 0, 0]} isAnimationActive={false} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
              <div className="flex gap-4 px-3 pb-2 text-caption-2-regular text-text-secondary">
                {[['var(--color-status-rose-text)', 'High or urgent'], ['var(--color-status-yellow-text)', 'Medium'], ['var(--color-text-secondary)', 'Low']].map(([c, l]) => <span key={l} className="inline-flex items-center gap-1.5"><span className="size-2 rounded-xs" style={{ background: c }} />{l}</span>)}
              </div>
            </Panel>
            <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-1">
              <Panel title="By priority">
                <ul className="flex flex-col gap-1.5 p-3">
                  {[5, 4, 3, 2, 1].map((p) => (
                    <li key={p}>
                      <Link to={`/cases?priority=${p}`} className="t-fast flex items-center gap-2 rounded px-1 py-0.5 text-caption-1-regular hover:bg-background-secondary-hover">
                        <PriorityIcon priority={p} /> <span className="w-16">{PRIORITY_LABEL[p]}</span>
                        <span className="h-1.5 flex-1 overflow-hidden rounded-full bg-background-secondary-default"><span className="block h-full rounded-full" style={{ width: `${(stats.byPriority[p]! / Math.max(1, stats.total)) * 100}%`, background: `var(--color-chart-${Math.max(1, Math.min(5, p + 1))})` }} /></span>
                        <span className="num w-6 text-right text-text-secondary">{stats.byPriority[p]}</span>
                      </Link>
                    </li>
                  ))}
                </ul>
              </Panel>
              <Panel title="By status">
                <ul className="flex flex-col gap-1 p-3">
                  {STATUSES.map((s) => (
                    <li key={s}>
                      <Link to={`/cases?status=${s}`} className="t-fast flex items-center gap-2 rounded px-1 py-0.5 text-caption-1-regular hover:bg-background-secondary-hover">
                        <StatusIcon status={s} /> <span className="flex-1">{STATUS_LABEL[s]}</span><span className="num text-text-secondary">{stats.byStatus[s]}</span>
                      </Link>
                    </li>
                  ))}
                </ul>
              </Panel>
            </div>
          </div>
          <div className="grid gap-4 lg:grid-cols-2">
            <Panel title="Needs attention" action={<Link to="/cases?attn=1&group=priority" className="text-caption-1-regular text-text-secondary hover:text-text-primary">View all</Link>}>
              {queue.length === 0 ? <EmptyState title="Nothing needs attention" figure="drawer">High and urgent cases show here until a person acts.</EmptyState> : (
                <ul className="divide-y divide-separator-border">
                  {queue.map((a) => (
                    <li key={a.id}>
                      <Link to={`/cases?peek=${a.id}&attn=1&group=priority`} className="t-fast flex min-h-9 items-center gap-2 px-3 py-1 text-body-2-regular hover:bg-background-secondary-hover">
                        <PriorityIcon priority={priorityOf(a)} /> <span className="num w-[56px] shrink-0 whitespace-nowrap text-caption-1-regular text-text-secondary">{shortId(a.id)}</span>
                        <StatusIcon status={a.status} />
                        <span className="min-w-0 flex-1 truncate">{caseTitle(a)}</span>
                        {isEscalated(a) && <EscalatedMark />}
                        <span className="hidden truncate text-caption-1-regular text-text-secondary sm:block sm:max-w-[110px]">{societyName(a.society_id)}</span>
                        <span className="num w-7 text-right text-caption-1-regular text-text-secondary">{ago(a.updated_at)}</span>
                      </Link>
                    </li>
                  ))}
                </ul>
              )}
            </Panel>
            <div className="flex flex-col gap-4">
              <Panel title="Analyser drift notices" action={<Chip>{mode === 'demo' ? 'Sample' : 'From M4 output'}</Chip>}>
                {meta.data && meta.data.drift.length > 0 ? (
                  <ul className="divide-y divide-separator-border">
                    {meta.data.drift.map((d) => (
                      <li key={d.unit + d.metric} className="flex items-center gap-3 px-3 py-2 text-caption-1-regular">
                        <div className="min-w-0 flex-1"><div className="truncate text-body-2-medium">{d.unit}</div><div className="text-text-secondary">{d.metric.toUpperCase()} reads {d.bias > 0 ? 'high' : 'low'} against the reference since {d.detected_on}</div></div>
                        <div className="num text-right"><div className="text-body-2-medium">{d.bias > 0 ? '+' : ''}{d.bias.toFixed(2)} pp</div><div className="text-caption-2-regular text-text-secondary">95% CI {d.ci_low.toFixed(2)} to {d.ci_high.toFixed(2)}</div></div>
                      </li>
                    ))}
                  </ul>
                ) : <p className="px-3 py-4 text-caption-1-regular text-text-secondary">The API has no drift data. Load the M4 output in <Link to="/experiments" className="text-status-blue-text">Experiments</Link> to review drift.</p>}
              </Panel>
              <Panel title="Route and facility clusters, common-mode shifts">
                {meta.data && meta.data.routes.length > 0 ? (
                  <ul className="divide-y divide-separator-border">
                    {meta.data.routes.map((r) => (
                      <li key={r.id} className="flex gap-3 px-3 py-2 text-caption-1-regular">
                        <div className="min-w-0 flex-1"><div className="flex items-center gap-2 text-body-2-medium">{r.label}<Chip tone={r.pattern === 'route' ? 'warn' : 'neutral'}>{r.pattern === 'common_mode' ? 'Common mode' : r.pattern === 'route' ? 'Route pattern' : 'Facility'}</Chip></div><div className="text-text-secondary">{r.note}</div></div>
                        <div className="num text-right text-caption-1-regular"><span className="text-headline-medium">{r.pct_flagged}%</span><div className="text-text-secondary">flagged</div></div>
                      </li>
                    ))}
                  </ul>
                ) : <p className="px-3 py-4 text-caption-1-regular text-text-secondary">Route and facility patterns come from the monthly pipeline, not from this API.</p>}
                {common.length > 0 && (
                  <p className="border-t border-separator-border px-3 py-2 text-caption-1-regular text-text-secondary">Society-wide shift noted on {common.length} {common.length === 1 ? 'society' : 'societies'}: {common.slice(0, 3).map(([id, n]) => `${societyName(id)} (${n})`).join(', ')}.</p>
                )}
              </Panel>
            </div>
          </div>
        </div>
      </div>
    </div>
  )
}

