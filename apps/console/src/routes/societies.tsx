import { RiArrowDownLine, RiArrowUpLine } from '@remixicon/react'
import { useMemo, useState } from 'react'
import { Link, useNavigate } from 'react-router'
import { useAlerts, useConsoleMeta } from '../api/queries'
import { useSession } from '../api/session'
import { Callout, Chip, EmptyState, ErrorState, LoadingBlock, PageHeader, Panel, Segmented } from '@/components/kit'
import { agoLong, isActive } from '@/lib/domain'
import { cx } from '@/utils/cx'

type SortKey = 'name' | 'cases' | 'open' | 'rate'
const CLASS_LABEL = { cow: 'Cow', buffalo: 'Buffalo', mixed: 'Mixed' } as const

export default function Societies() {
  const { mode } = useSession()
  const meta = useConsoleMeta()
  const alerts = useAlerts()
  const nav = useNavigate()
  const [tab, setTab] = useState<'societies' | 'routes'>('societies')
  const [sort, setSort] = useState<{ key: SortKey; dir: 1 | -1 }>({ key: 'rate', dir: -1 })

  const rows = useMemo(() => {
    const list = meta.data?.societies ?? []
    return list.map((s) => {
      const mine = (alerts.data ?? []).filter((a) => a.society_id === s.id)
      const cases = mine.length
      const rate = s.records_30d ? (cases / s.records_30d) * 1000 : null
      return { s, cases, open: mine.filter(isActive).length, rate, last: mine.map((a) => a.updated_at).sort().pop() }
    })
  }, [meta.data, alerts.data])
  const sorted = useMemo(() => {
    const v = (r: (typeof rows)[number]) => (sort.key === 'name' ? r.s.name : sort.key === 'cases' ? r.cases : sort.key === 'open' ? r.open : (r.rate ?? -1))
    return [...rows].sort((a, b) => (v(a) < v(b) ? -1 : v(a) > v(b) ? 1 : 0) * sort.dir)
  }, [rows, sort])
  const routes = useMemo(() => {
    const map = new Map<string, typeof rows>()
    for (const r of rows) {
      const k = r.s.route_id ?? 'none'
      map.set(k, [...(map.get(k) ?? []), r])
    }
    return [...map.entries()].sort()
  }, [rows])

  if (meta.isLoading || alerts.isLoading) return <LoadingBlock rows={8} />
  if (meta.error || alerts.error) return <ErrorState error={meta.error ?? alerts.error} onRetry={() => alerts.refetch()} />
  const sortBtn = (key: SortKey, label: string, right = false) => (
    <th scope="col" aria-sort={sort.key === key ? (sort.dir === 1 ? 'ascending' : 'descending') : 'none'} className={cx('h-8 px-3 text-body-2-medium', right && 'text-right')}>
      <button className="t-fast inline-flex items-center gap-1 hover:text-text-primary" onClick={() => setSort((s) => ({ key, dir: s.key === key ? (-s.dir as 1 | -1) : -1 }))}>
        {label}{sort.key === key && (sort.dir === 1 ? <RiArrowUpLine className="size-3" aria-hidden /> : <RiArrowDownLine className="size-3" aria-hidden />)}
      </button>
    </th>
  )
  return (
    <div className="flex h-full flex-col">
      <PageHeader title="Societies and routes" sub={<span className="num">{rows.length} societies</span>}>
        <Segmented label="View" value={tab} onChange={setTab} options={[['societies', 'Societies'], ['routes', 'Routes']]} />
      </PageHeader>
      <div className="min-h-0 flex-1 overflow-auto p-4">
        <div className="mx-auto flex max-w-[1180px] flex-col gap-3">
          {meta.data?.derived && <Callout tone="warn" title="The API does not list societies">This list comes from the cases and records that you can read. Milk class, analyser and route are not in the API, so those columns are empty.</Callout>}
          {rows.length === 0 ? <EmptyState title="No society to show" figure="hub">Societies show here after they send records or have cases.</EmptyState> : tab === 'societies' ? (
            <Panel>
              <div className="overflow-x-auto">
                <table className="w-full min-w-[760px] text-body-2-regular">
                  <thead className="border-b border-separator-border text-left text-caption-1-regular text-text-secondary"><tr>
                    {sortBtn('name', 'Society')}
                    <th scope="col" className="h-8 px-3 text-body-2-medium">Milk class</th><th scope="col" className="h-8 px-3 text-body-2-medium">Analyser</th><th scope="col" className="h-8 px-3 text-body-2-medium">Route</th>
                    {sortBtn('cases', 'Cases', true)}{sortBtn('open', 'Open', true)}{sortBtn('rate', 'Cases per 1,000 readings', true)}<th scope="col" className="h-8 px-3 text-right text-body-2-medium">Last case</th>
                  </tr></thead>
                  <tbody>
                    {sorted.map(({ s, cases, open, rate, last }) => (
                      <tr key={s.id} tabIndex={0} onClick={() => nav(`/cases?society=${s.id}`)} onKeyDown={(e) => e.key === 'Enter' && nav(`/cases?society=${s.id}`)} className="t-fast cursor-default border-b border-separator-border hover:bg-background-secondary-hover focus-visible:bg-background-secondary-hover">
                        <td className="h-9 px-3"><span className="text-body-2-medium">{s.name}</span><span className="num ml-2 text-caption-1-regular text-text-secondary">{s.code}</span></td>
                        <td className="px-3">{s.milk_class ? <Chip>{CLASS_LABEL[s.milk_class]}</Chip> : <span className="text-text-secondary">—</span>}</td>
                        <td className="num px-3 text-text-secondary">{s.analyser ?? '—'}</td>
                        <td className="num px-3 text-text-secondary">{s.route_id ?? '—'}</td>
                        <td className="num px-3 text-right">{cases}</td><td className="num px-3 text-right">{open}</td>
                        <td className="num px-3 text-right">{rate === null ? '—' : rate.toFixed(1)}</td>
                        <td className="num px-3 text-right text-text-secondary">{last ? agoLong(last) : '—'}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </Panel>
          ) : (
            <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-3">
              {routes.map(([id, list]) => {
                const cluster = meta.data?.routes.find((r) => r.id === id)
                const cases = list.reduce((n, r) => n + r.cases, 0)
                return (
                  <Panel key={id} title={id === 'none' ? 'No route known' : `Route ${id}`} action={cluster ? <Chip tone={cluster.pattern === 'route' ? 'warn' : 'neutral'}>{cluster.pattern === 'common_mode' ? 'Common mode' : cluster.pattern === 'route' ? 'Route pattern' : 'Facility'}</Chip> : undefined}>
                    <div className="flex flex-col gap-2 p-3 text-caption-1-regular">
                      {cluster && <p className="text-text-secondary">{cluster.vehicle ? `Vehicle ${cluster.vehicle}. ` : ''}{cluster.note}</p>}
                      <ul className="flex flex-col gap-1">
                        {list.map(({ s, cases: c }) => (
                          <li key={s.id}><Link to={`/cases?society=${s.id}`} className="t-fast flex items-center justify-between rounded px-1 py-0.5 hover:bg-background-secondary-hover"><span>{s.name}</span><span className="num text-text-secondary">{c} cases</span></Link></li>
                        ))}
                      </ul>
                      <div className="num border-t border-separator-border pt-2 text-text-secondary">{cases} cases{cluster ? `, ${cluster.pct_flagged}% of readings flagged` : ''}</div>
                    </div>
                  </Panel>
                )
              })}
            </div>
          )}
          {mode === 'demo' && <p className="text-caption-2-regular text-text-secondary">Sample data: milk class, analyser and route are made up for this demo.</p>}
        </div>
      </div>
    </div>
  )
}
