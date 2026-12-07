import { useState, type ReactNode } from 'react'
import { Link } from 'react-router'
import { useDrift, useLatestRun, useOverview, useSocieties } from '../api/queries'
import type { AttentionItem } from '../api/types'
import { CasesPerDayChart, ConfidenceMark, DriftChart, RouteGrid } from '@/components/charts'
import { Dots } from '@/components/dots'
import { EscalatedMark, PriorityIcon, StatusIcon } from '@/components/icons'
import { Chip, CountUp, EmptyState, ErrorState, LoadingBlock, PageHeader, Panel, ScrollRegion, Segmented } from '@/components/kit'
import { ago, PRIORITY_LABEL, REASON_SHORT, shortId, STATUS_LABEL, STATUSES, pct, fmtDay } from '@/lib/domain'

const PERIODS = [7, 14, 30] as const
const HERO_LATTICE = { cols: 56, rows: 7, mask: 'rect' } as const

function Kpi({ label, value, count, sub, to, testId }: { label: string; value?: string; count?: number; sub?: ReactNode; to?: string; testId?: string }) {
  const body = (
    <div className="flex h-full flex-col gap-0.5 p-3">
      <div className="text-caption-1-regular text-text-secondary">{label}</div>
      <div className="num text-title-1-medium" data-testid={testId}>{count !== undefined ? <CountUp value={count} /> : value}</div>
      {sub && <div className="text-caption-2-regular text-text-secondary">{sub}</div>}
    </div>
  )
  const frame = 'rounded-xl border border-separator-border bg-background-primary-default'
  return to ? <Link to={to} className={`t-fast block hover:bg-background-secondary-hover ${frame}`}>{body}</Link> : <div className={frame}>{body}</div>
}

const titleOf = (a: AttentionItem) => {
  const code = a.reason_codes.find((c) => c in REASON_SHORT) ?? a.reason_codes[0]
  return (code && REASON_SHORT[code]) || 'Unusual readings'
}

export default function Overview() {
  const [period, setPeriod] = useState<(typeof PERIODS)[number]>(30)
  const q = useOverview(period)
  const societies = useSocieties(period)
  const drift = useDrift(90)
  const { detail: run, latest } = useLatestRun()
  const o = q.data
  if (q.isLoading) return <LoadingBlock rows={8} label="Loading overview" />
  if (q.error || !o) return <ErrorState error={q.error} onRetry={() => q.refetch()} />
  const count = (key: string) => o.by_priority.find((c) => c.key === key)?.count ?? 0
  const status = (key: string) => o.by_status.find((c) => c.key === key)?.count ?? 0
  const activity = Math.min(1, Math.max(0.15, o.total_cases / (period * 3.5)))
  const flagged = (drift.data?.units ?? []).filter((u) => u.flagged)
  const hours = o.median_hours_to_resolve
  const showUnit = flagged[0] ?? drift.data?.units[0]

  return (
    <div className="flex h-full flex-col">
      <PageHeader title="Overview" sub={<span>{fmtDay(o.since)} to {fmtDay(o.until)}</span>}>
        <Segmented label="Period" value={period} onChange={setPeriod} options={PERIODS.map((p) => [p, `${p}d`] as const)} />
      </PageHeader>
      <ScrollRegion>
        <div className="mx-auto flex max-w-[1240px] flex-col gap-4 p-4">
          <section className="relative flex flex-col gap-3 overflow-hidden rounded-3xl border border-border-button-default bg-background-primary-default p-4 sm:flex-row sm:items-center sm:justify-between" aria-label="Screening activity">
            <div className="max-w-md">
              <h2 className="text-headline-medium">Screening activity</h2>
              <p className="mt-1 text-body-2-regular text-text-secondary">
                <span className="num text-text-primary">{o.total_cases}</span> cases in {period} days. <span className="num text-text-primary">{o.needs_attention_count}</span> need attention and <span className="num text-text-primary">{o.escalations}</span> wait for a person. A signal is not proof.
              </p>
            </div>
            <Dots pattern="wave" lattice={HERO_LATTICE} size={63} color="var(--color-accent-500)" value={activity} className="max-w-full shrink-0 overflow-hidden" />
          </section>
          <div className="grid grid-cols-2 gap-3 lg:grid-cols-5">
            <Kpi label="Cases in period" count={o.total_cases} testId="overview-total-cases" sub={<><span data-testid="overview-active-cases">{o.active_cases}</span> still open</>} to="/cases" />
            <Kpi label="Needs attention" count={o.needs_attention_count} testId="overview-needs-attention" sub="High or urgent, or escalated" to="/cases?attn=1&group=priority" />
            <Kpi label="Escalated to a person" count={o.escalations} testId="overview-escalations" sub="Layer was not sure" to="/cases?escalated=1" />
            <Kpi label="Lab confirmation rate" value={o.lab_confirmation.rate === null ? '—' : pct(o.lab_confirmation.rate)} sub={o.lab_confirmation.resolved_with_sample ? `${o.lab_confirmation.resolved_with_sample} resolved with a lab sample` : 'No resolved case has a lab sample yet'} />
            <Kpi label="Median time to resolve" value={hours === null ? '—' : hours < 48 ? `${Math.round(hours)} h` : `${(hours / 24).toFixed(1)} d`} sub="Flag to resolution" />
          </div>
          <div className="grid gap-4 lg:grid-cols-[minmax(0,1.6fr)_minmax(0,1fr)]">
            <Panel title="Cases per day, by priority"><CasesPerDayChart days={o.cases_per_day} /></Panel>
            <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-1">
              <Panel title="By priority">
                <ul className="flex flex-col gap-1.5 p-3">
                  {[5, 4, 3, 2, 1].map((p) => (
                    <li key={p}>
                      <Link to={`/cases?priority=${p}`} className="t-fast flex min-h-6 items-center gap-2 rounded px-1 py-0.5 text-caption-1-regular hover:bg-background-secondary-hover">
                        <PriorityIcon priority={p} /> <span className="w-16">{PRIORITY_LABEL[p]}</span>
                        <span className="h-1.5 flex-1 overflow-hidden rounded-full bg-background-secondary-default"><span className="block h-full rounded-full" style={{ width: `${(count(String(p)) / Math.max(1, o.total_cases)) * 100}%`, background: 'var(--color-chart-5)' }} /></span>
                        <span className="num w-6 text-right text-text-secondary">{count(String(p))}</span>
                      </Link>
                    </li>
                  ))}
                </ul>
              </Panel>
              <Panel title="By status">
                <ul className="flex flex-col gap-1 p-3">
                  {STATUSES.map((s) => (
                    <li key={s}>
                      <Link to={`/cases?status=${s}`} className="t-fast flex min-h-6 items-center gap-2 rounded px-1 py-0.5 text-caption-1-regular hover:bg-background-secondary-hover">
                        <StatusIcon status={s} /> <span className="flex-1">{STATUS_LABEL[s]}</span><span className="num text-text-secondary">{status(s)}</span>
                      </Link>
                    </li>
                  ))}
                </ul>
              </Panel>
            </div>
          </div>
          <div className="grid gap-4 lg:grid-cols-2">
            <Panel title="Needs attention" action={<Link to="/cases?attn=1&group=priority" className="text-caption-1-regular text-text-secondary hover:text-text-primary">View all</Link>}>
              {o.needs_attention.length === 0 ? <EmptyState title="Nothing needs attention" figure="drawer">High and urgent cases show here until a person acts.</EmptyState> : (
                <ul className="divide-y divide-separator-border">
                  {o.needs_attention.slice(0, 7).map((a) => (
                    <li key={a.id}>
                      <Link to={`/cases?peek=${a.id}&attn=1&group=priority`} className="t-fast flex min-h-9 items-center gap-2 px-3 py-1 text-body-2-regular hover:bg-background-secondary-hover">
                        <PriorityIcon priority={a.priority} /> <span className="num w-[56px] shrink-0 whitespace-nowrap text-caption-1-regular text-text-secondary">{shortId(a.id)}</span>
                        <StatusIcon status={a.status} />
                        <span className="min-w-0 flex-1 truncate">{titleOf(a)}</span>
                        <ConfidenceMark value={a.confidence} />
                        {a.escalated && <EscalatedMark />}
                        <span className="hidden truncate text-caption-1-regular text-text-secondary sm:block sm:max-w-[110px]">{a.society_name}</span>
                        <span className="num w-7 text-right text-caption-1-regular text-text-secondary">{ago(a.updated_at)}</span>
                      </Link>
                    </li>
                  ))}
                </ul>
              )}
            </Panel>
            <Panel title="Cases per 1,000 readings, by society" action={<Link to="/societies" className="text-caption-1-regular text-text-secondary hover:text-text-primary">All societies</Link>}>
              <SocietyMini data={societies} />
            </Panel>
          </div>
          <div className="grid gap-4 lg:grid-cols-2">
            <Panel title="Analyser drift" action={showUnit ? <Chip tone={showUnit.flagged ? 'bad' : 'ok'}>{showUnit.flagged ? 'Flagged' : 'Not flagged'}</Chip> : undefined}>
              <DriftChart unit={showUnit} loading={drift.isLoading} error={drift.error} onRetry={() => void drift.refetch()} />
              <div className="border-t border-separator-border px-3 py-2 text-caption-1-regular text-text-secondary">
                {showUnit ? (
                  <>
                    <span className="text-text-primary">{showUnit.unit}, {showUnit.metric.toUpperCase()}.</span>{' '}
                    {showUnit.flagged ? `Reads ${showUnit.bias_estimate !== null && showUnit.bias_estimate > 0 ? 'high' : 'low'} against the lab since ${showUnit.detection_date}.` : 'Within the band.'}{' '}
                    {flagged.length > 1 && `${flagged.length - 1} more unit${flagged.length > 2 ? 's are' : ' is'} flagged.`} {drift.data?.caveat}
                  </>
                ) : 'No drift data. A lab key adds reference readings in the Lab screen.'}
              </div>
            </Panel>
            <Panel title="Route clusters" action={latest ? <Chip>{latest.facility}, {String(latest.file_month).padStart(2, '0')}/{latest.file_year}</Chip> : <Link to="/runs" className="text-caption-1-regular text-text-secondary hover:text-text-primary">Screening runs</Link>}>
              <RouteGrid routes={run.data?.routes} loading={run.isLoading} error={run.error} />
              {run.data && (run.data.route_clusters?.length ?? 0) > 0 && (
                <p className="border-t border-separator-border px-3 py-2 text-caption-1-regular text-text-secondary">
                  {(run.data.route_clusters?.length ?? 0)} route cluster{(run.data.route_clusters?.length ?? 0) === 1 ? '' : 's'} in the newest run. <Link to={`/runs?run=${run.data.id}`} className="text-status-blue-text">Open the run</Link>
                </p>
              )}
            </Panel>
          </div>
        </div>
      </ScrollRegion>
    </div>
  )
}

function SocietyMini({ data }: { data: ReturnType<typeof useSocieties> }) {
  const rows = [...(data.data?.societies ?? [])].filter((s) => s.alert_rate_per_1000 !== null).sort((a, b) => (b.alert_rate_per_1000 ?? 0) - (a.alert_rate_per_1000 ?? 0)).slice(0, 6)
  if (data.isLoading) return <LoadingBlock rows={4} />
  if (data.error) return <ErrorState error={data.error} onRetry={() => void data.refetch()} />
  if (rows.length === 0) return <EmptyState title="No society has readings in this window" figure="hub" />
  return (
    <ul className="divide-y divide-separator-border">
      {rows.map((s) => (
        <li key={s.id}>
          <Link to={`/cases?society=${s.id}`} className="t-fast flex min-h-9 items-center gap-3 px-3 text-body-2-regular hover:bg-background-secondary-hover">
            <span className="min-w-0 flex-1 truncate">{s.name}</span>
            <span className="num text-text-secondary">{s.alert_rate_per_1000?.toFixed(1)}</span>
            {s.rate_vs_baseline !== null && <Chip tone={s.rate_vs_baseline > 1.5 ? 'warn' : 'neutral'}>{s.rate_vs_baseline.toFixed(1)}x baseline</Chip>}
          </Link>
        </li>
      ))}
    </ul>
  )
}
