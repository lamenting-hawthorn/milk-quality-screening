import { RiLoader4Line } from '@remixicon/react'
import { useMemo } from 'react'
import { useSearchParams } from 'react-router'
import { isRunActive, useScreeningRun, useScreeningRuns, useUploadScreeningRun } from '../api/queries'
import type { RunCase, RunDetail, RunSummary } from '../api/types'
import { RouteGrid } from '@/components/charts'
import { FilePickButton } from '@/components/form'
import { Callout, Chip, EmptyState, ErrorState, LoadingBlock, PageHeader, Panel, ScrollRegion } from '@/components/kit'
import { fmtDateTime } from '@/lib/domain'
import { cx } from '@/utils/cx'

const ACCEPT = ['.xlsx', 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet']
const STATUS_TONE = { queued: 'neutral', running: 'brand', done: 'ok', failed: 'bad' } as const
const STATUS_LABEL = { queued: 'Queued', running: 'Running', done: 'Done', failed: 'Failed' } as const
const REJECT_TEXT: Record<string, string> = { missing_date: 'No date', missing_dcs: 'No society code', bad_number: 'A value is not a number', out_of_range: 'A value is outside the possible range', unknown_shift: 'Unknown shift', duplicate: 'Duplicate row' }
const monthLabel = (r: Pick<RunSummary, 'file_month' | 'file_year'>) => `${String(r.file_month).padStart(2, '0')}/${r.file_year}`

export default function Runs() {
  const [params, setParams] = useSearchParams()
  const runs = useScreeningRuns()
  const upload = useUploadScreeningRun()
  const selected = params.get('run') ?? undefined
  const list = useMemo(() => [...(runs.data ?? [])].sort((a, b) => (a.created_at < b.created_at ? 1 : -1)), [runs.data])
  const activeId = selected ?? list[0]?.id
  const detail = useScreeningRun(activeId)

  if (runs.isLoading) return <LoadingBlock rows={6} label="Loading screening runs" />
  if (runs.error) return <ErrorState error={runs.error} onRetry={() => void runs.refetch()} />
  return (
    <div className="flex h-full flex-col">
      <PageHeader title="Screening runs" sub={<span>Upload a monthly workbook. The server screens every row and lists what it did not accept.</span>}>
        <FilePickButton label="Upload a workbook" accept={ACCEPT} onFile={(f) => upload.mutate(f, { onSuccess: (r) => setParams({ run: r.id }) })} isDisabled={upload.isPending} testId="run-upload-submit" inputTestId="run-upload-input" />
      </PageHeader>
      <ScrollRegion>
        <div className="mx-auto flex max-w-[1180px] flex-col gap-4 p-4">
          {upload.error && <div role="alert" className="rounded-md border border-status-rose-text/30 bg-status-rose-background px-3 py-2 text-caption-1-regular" data-testid="run-upload-error">{upload.error.message}</div>}
          {list.length === 0 ? <EmptyState title="No screening run yet" figure="sieve">Upload an Excel workbook of one month. The file name holds the facility, the month and the year.</EmptyState> : (
            <div className="grid gap-4 lg:grid-cols-[300px_minmax(0,1fr)]">
              <Panel title="Runs">
                <ul className="divide-y divide-separator-border" data-testid="run-list">
                  {list.map((r) => (
                    <li key={r.id}>
                      <button onClick={() => setParams({ run: r.id })} aria-current={r.id === activeId ? 'true' : undefined} data-testid="run-row" className={cx('t-fast flex min-h-11 w-full flex-col gap-0.5 px-3 py-2 text-left hover:bg-background-secondary-hover', r.id === activeId && 'bg-background-secondary-hover')}>
                        <span className="flex items-center gap-2 text-body-2-medium"><span className="min-w-0 flex-1 truncate">{r.facility} {monthLabel(r)}</span><Chip tone={STATUS_TONE[r.status]}>{isRunActive(r.status) && <RiLoader4Line className="size-3 animate-spin" aria-hidden />}{STATUS_LABEL[r.status]}</Chip></span>
                        <span className="num truncate text-caption-1-regular text-text-secondary">{r.filename}</span>
                        <span className="num text-caption-2-regular text-text-secondary">{fmtDateTime(r.created_at)}{r.rows_seen != null ? `, ${r.rows_seen} rows` : ''}</span>
                      </button>
                    </li>
                  ))}
                </ul>
              </Panel>
              <RunView run={detail.data} loading={detail.isLoading} error={detail.error} onRetry={() => void detail.refetch()} />
            </div>
          )}
        </div>
      </ScrollRegion>
    </div>
  )
}

function Stat({ label, value }: { label: string; value: string | number }) {
  return <div className="rounded-xl border border-separator-border p-3"><div className="text-caption-1-regular text-text-secondary">{label}</div><div className="num text-title-2-medium">{value}</div></div>
}

function CaseRows({ title, cases, rowTestId }: { title: string; cases: RunCase[]; rowTestId?: string }) {
  if (cases.length === 0) return null
  return (
    <Panel title={title}>
      <ul className="divide-y divide-separator-border">
        {cases.map((c) => (
          <li key={c.case_id} data-testid={rowTestId} className="flex flex-col gap-0.5 px-3 py-2 text-caption-1-regular">
            <div className="flex flex-wrap items-center gap-2"><Chip tone={c.scope === 'SOCIETY' ? 'neutral' : 'warn'}>{c.scope === 'SOCIETY' ? 'Society' : c.scope === 'ROUTE' ? 'Route' : 'Facility'}</Chip><span className="text-body-2-medium">{c.vehicle ?? c.society_name}</span><span className="num text-text-secondary">{c.screening_date}, {c.shift}</span><span className="text-text-secondary">{c.category}</span></div>
            <p className="text-text-secondary">{c.next_step}</p>
          </li>
        ))}
      </ul>
    </Panel>
  )
}

function RunView({ run, loading, error, onRetry }: { run: RunDetail | undefined; loading: boolean; error: unknown; onRetry: () => void }) {
  if (loading) return <LoadingBlock rows={6} />
  if (error || !run) return <ErrorState error={error} onRetry={onRetry} />
  const rejected = run.rejected ?? []
  return (
    <div className="flex min-w-0 flex-col gap-4" data-testid="run-detail" data-status={run.status}>
      <div className="flex flex-wrap items-center gap-2"><h2 className="text-headline-medium">{run.facility} {monthLabel(run)}</h2><span data-testid="run-status"><Chip tone={STATUS_TONE[run.status]}>{STATUS_LABEL[run.status]}</Chip></span>{run.mode === 'seed_only' && <Chip tone="warn" title="The file had too few days to screen. It only builds a baseline.">Baseline only</Chip>}</div>
      {isRunActive(run.status) && <p role="status" className="inline-flex items-center gap-2 text-body-2-regular text-text-secondary"><RiLoader4Line className="size-4 animate-spin" aria-hidden /> The server is screening this file. This page updates by itself.</p>}
      {run.status === 'failed' && <Callout tone="warn" title="The run failed">{run.error ?? 'The server gave no reason.'}</Callout>}
      {run.status === 'done' && (
        <div className="flex flex-col gap-4" data-testid="run-results">
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
            <Stat label="Rows read" value={run.rows_seen ?? 0} /><Stat label="Rows accepted" value={run.accepted_rows ?? 0} /><Stat label="Rows rejected" value={run.rejected_rows ?? 0} /><Stat label="Cases to review" value={run.review_case_count ?? 0} />
          </div>
          {run.disclaimer && <Callout>{run.disclaimer}</Callout>}
          <Panel title="Routes"><RouteGrid routes={run.routes} /></Panel>
          <CaseRows title="Route clusters" cases={run.route_clusters ?? []} />
          <CaseRows title="Facility clusters" cases={run.facility_clusters ?? []} />
          {(run.common_mode_shifts ?? []).length > 0 && (
            <Panel title="Common-mode shifts">
              <ul className="divide-y divide-separator-border">{(run.common_mode_shifts ?? []).map((c) => <li key={c.case_id} className="num px-3 py-2 text-caption-1-regular">{c.screening_date}, {c.shift}: {c.channel ?? 'a channel'} {c.direction ?? 'moved'}{c.shift_pct != null ? ` by ${c.shift_pct}%` : ''} in every society.</li>)}</ul>
            </Panel>
          )}
          <CaseRows title="Cases for review" cases={run.review_cases ?? []} rowTestId="run-review-row" />
          <Panel title="Societies in this file">
            <div className="overflow-x-auto"><table className="w-full min-w-[560px] text-body-2-regular">
              <thead className="border-b border-separator-border text-left text-caption-1-regular text-text-secondary"><tr>{['Society', 'Vehicle', 'Milk class', 'Records', 'Flagged'].map((h, i) => <th key={h} scope="col" className={cx('h-8 px-3 text-body-2-medium', i > 2 && 'text-right')}>{h}</th>)}</tr></thead>
              <tbody>{(run.societies ?? []).map((s) => <tr key={s.dcs} className="border-b border-separator-border"><td className="h-9 px-3">{s.society_name} <span className="num text-caption-1-regular text-text-secondary">{s.dcs}</span></td><td className="num px-3 text-text-secondary">{s.vehicle ?? '—'}</td><td className="px-3">{s.milk_class ?? '—'}</td><td className="num px-3 text-right">{s.records}</td><td className="num px-3 text-right">{s.flagged}</td></tr>)}</tbody>
            </table></div>
          </Panel>
          <Panel title="Rows that the server did not accept" action={<span className="num text-caption-2-regular text-text-secondary">{run.rejected_rows ?? 0} rows{run.rejected_truncated ? ', first rows shown' : ''}</span>}>
            {rejected.length === 0 ? <p className="px-3 py-3 text-body-2-regular text-text-secondary">The server accepted every row.</p> : (
              <div className="overflow-x-auto"><table className="w-full min-w-[560px] text-caption-1-regular" data-testid="rejected-rows">
                <thead className="border-b border-separator-border text-left text-text-secondary"><tr>{['Row', 'Date', 'Society', 'Shift', 'Reason'].map((h) => <th key={h} scope="col" className="h-8 px-3 text-body-2-medium">{h}</th>)}</tr></thead>
                <tbody>{rejected.map((r) => <tr key={r.source_row} className="border-b border-separator-border"><td className="num h-8 px-3">{r.source_row}</td><td className="num px-3">{r.date ?? '—'}</td><td className="px-3">{r.society_name ?? r.dcs ?? '—'}</td><td className="px-3">{r.shift ?? '—'}</td><td className="px-3">{REJECT_TEXT[r.reason] ?? r.reason.replaceAll('_', ' ')}</td></tr>)}</tbody>
              </table></div>
            )}
          </Panel>
        </div>
      )}
    </div>
  )
}
