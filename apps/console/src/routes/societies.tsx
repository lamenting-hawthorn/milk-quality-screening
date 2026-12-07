import { RiArrowDownLine, RiArrowUpLine } from '@remixicon/react'
import { useMemo, useState } from 'react'
import { Link, useNavigate } from 'react-router'
import { useLatestRun, useSocieties } from '../api/queries'
import { RouteGrid } from '@/components/charts'
import { Chip, EmptyState, ErrorState, LoadingBlock, PageHeader, Panel, ScrollRegion, Segmented } from '@/components/kit'
import { agoLong } from '@/lib/domain'
import { cx } from '@/utils/cx'

type SortKey = 'name' | 'alerts' | 'readings' | 'rate' | 'baseline'
const CLASS_LABEL = { cow: 'Cow', buffalo: 'Buffalo', mixed: 'Mixed' } as const
const SOURCE_NOTE = { supplied: 'Supplied by the society', inferred: 'Inferred from the society name', inferred_from_records: 'Inferred from the fat and SNF records' } as const
const PERIODS = [30, 60, 90] as const

export default function Societies() {
  const nav = useNavigate()
  const [days, setDays] = useState<(typeof PERIODS)[number]>(30)
  const q = useSocieties(days)
  const { latest, detail } = useLatestRun()
  const [tab, setTab] = useState<'societies' | 'routes'>('societies')
  const [sort, setSort] = useState<{ key: SortKey; dir: 1 | -1 }>({ key: 'rate', dir: -1 })

  const rows = q.data?.societies
  const sorted = useMemo(() => {
    const value = (s: NonNullable<typeof rows>[number]) => {
      if (sort.key === 'name') return s.name
      if (sort.key === 'alerts') return s.alerts
      if (sort.key === 'readings') return s.readings
      if (sort.key === 'baseline') return s.rate_vs_baseline ?? -1
      return s.alert_rate_per_1000 ?? -1
    }
    return [...(rows ?? [])].sort((a, b) => (value(a) < value(b) ? -1 : value(a) > value(b) ? 1 : 0) * sort.dir)
  }, [rows, sort])

  if (q.isLoading) return <LoadingBlock rows={8} label="Loading societies" />
  if (q.error || !q.data) return <ErrorState error={q.error} onRetry={() => void q.refetch()} />
  const sortBtn = (key: SortKey, label: string, right = false) => (
    <th scope="col" aria-sort={sort.key === key ? (sort.dir === 1 ? 'ascending' : 'descending') : 'none'} className={cx('h-8 px-3 text-body-2-medium', right && 'text-right')}>
      <button className="t-fast inline-flex min-h-6 items-center gap-1 hover:text-text-primary" onClick={() => setSort((s) => ({ key, dir: s.key === key ? (-s.dir as 1 | -1) : -1 }))}>
        {label}{sort.key === key && (sort.dir === 1 ? <RiArrowUpLine className="size-3" aria-hidden /> : <RiArrowDownLine className="size-3" aria-hidden />)}
      </button>
    </th>
  )
  return (
    <div className="flex h-full flex-col">
      <PageHeader title="Societies and routes" sub={<span className="num">{q.data.societies.length} societies, {days} days against a {q.data.baseline_days} day baseline</span>}>
        <Segmented label="Window" value={days} onChange={setDays} options={PERIODS.map((p) => [p, `${p}d`] as const)} />
        <Segmented label="View" value={tab} onChange={setTab} options={[['societies', 'Societies'], ['routes', 'Routes']]} />
      </PageHeader>
      <ScrollRegion>
        <div className="mx-auto flex max-w-[1180px] flex-col gap-3 p-4">
          {sorted.length === 0 ? <EmptyState title="No society to show" figure="hub">Societies show here after they send records or have cases.</EmptyState> : tab === 'societies' ? (
            <Panel>
              <div className="overflow-x-auto">
                <table className="w-full min-w-[820px] text-body-2-regular" data-testid="societies-table">
                  <thead className="border-b border-separator-border text-left text-caption-1-regular text-text-secondary"><tr>
                    {sortBtn('name', 'Society')}
                    <th scope="col" className="h-8 px-3 text-body-2-medium">Milk class</th><th scope="col" className="h-8 px-3 text-body-2-medium">Analyser</th>
                    {sortBtn('readings', 'Readings', true)}{sortBtn('alerts', 'Cases', true)}{sortBtn('rate', 'Per 1,000', true)}{sortBtn('baseline', 'Against baseline', true)}
                    <th scope="col" className="h-8 px-3 text-right text-body-2-medium">Last record</th>
                  </tr></thead>
                  <tbody>
                    {sorted.map((s) => (
                      <tr key={s.id} tabIndex={0} onClick={() => nav(`/cases?society=${s.id}`)} onKeyDown={(e) => e.key === 'Enter' && nav(`/cases?society=${s.id}`)} className="t-fast cursor-default border-b border-separator-border hover:bg-background-secondary-hover focus-visible:bg-background-secondary-hover">
                        <td className="h-9 px-3"><span className="text-body-2-medium">{s.name}</span><span className="num ml-2 text-caption-1-regular text-text-secondary">{s.code}</span></td>
                        <td className="px-3">{s.milk_class ? <Chip title={s.milk_class_source ? SOURCE_NOTE[s.milk_class_source] : undefined}>{CLASS_LABEL[s.milk_class]}</Chip> : <span className="text-text-secondary">—</span>}</td>
                        <td className="num px-3 text-text-secondary">{s.analyser_ids.join(', ') || '—'}</td>
                        <td className="num px-3 text-right">{s.readings}</td><td className="num px-3 text-right">{s.alerts}</td>
                        <td className="num px-3 text-right">{s.alert_rate_per_1000 === null ? '—' : s.alert_rate_per_1000.toFixed(1)}</td>
                        <td className="px-3 text-right">{s.baseline_status === 'insufficient' ? <Chip title="Too few readings in the baseline period">Not enough baseline</Chip> : s.rate_vs_baseline === null ? <span className="text-text-secondary">—</span> : <Chip tone={s.rate_vs_baseline > 1.5 ? 'warn' : 'neutral'}>{s.rate_vs_baseline.toFixed(1)}x</Chip>}</td>
                        <td className="num px-3 text-right text-text-secondary">{s.last_collection_at ? agoLong(s.last_collection_at) : '—'}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </Panel>
          ) : (
            <div className="grid gap-3 lg:grid-cols-2">
              <Panel title="Routes by vehicle" action={latest ? <Chip>{latest.facility}, {String(latest.file_month).padStart(2, '0')}/{latest.file_year}</Chip> : undefined}>
                <RouteGrid routes={detail.data?.routes} loading={detail.isLoading} error={detail.error} />
              </Panel>
              <Panel title="Route and facility clusters">
                {[...(detail.data?.route_clusters ?? []), ...(detail.data?.facility_clusters ?? [])].length === 0 ? <EmptyState title="No cluster in the newest run" figure="hub">A run that finds a pattern across societies lists it here.</EmptyState> : (
                  <ul className="divide-y divide-separator-border">
                    {[...(detail.data?.route_clusters ?? []), ...(detail.data?.facility_clusters ?? [])].map((c) => (
                      <li key={c.case_id} className="flex flex-col gap-0.5 px-3 py-2 text-caption-1-regular">
                        <div className="flex items-center gap-2"><Chip tone={c.scope === 'ROUTE' ? 'warn' : 'neutral'}>{c.scope === 'ROUTE' ? 'Route' : 'Facility'}</Chip><span className="text-body-2-medium">{c.vehicle ?? c.society_name}</span><span className="num text-text-secondary">{c.pct_flagged === null ? '' : `${c.pct_flagged}% flagged`}</span></div>
                        <p className="text-text-secondary">{c.next_step}</p>
                        {latest && <Link to={`/runs?run=${latest.id}`} className="text-status-blue-text">Open the run</Link>}
                      </li>
                    ))}
                  </ul>
                )}
              </Panel>
            </div>
          )}
        </div>
      </ScrollRegion>
    </div>
  )
}
