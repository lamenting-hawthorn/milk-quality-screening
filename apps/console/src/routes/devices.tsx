import { useQuery, useQueryClient } from '@tanstack/react-query'
import { RiCheckboxCircleLine, RiLoader4Line, RiShieldCheckLine, RiShieldFlashLine } from '@remixicon/react'
import { useMemo, useState } from 'react'
import { useAudit, useConsoleMeta, useScope, useSocietyName } from '../api/queries'
import { useSession } from '../api/session'
import type { ChainReport, DeviceInfo } from '../api/types'
import { Callout, Chip, EmptyState, ErrorState, LoadingBlock, PageHeader, Panel, Segmented } from '@/components/kit'
import { Button } from '@/components/base/buttons/button'
import { agoLong, fmtDateTime, ROLE_LABEL } from '@/lib/domain'
import { cx } from '@/utils/cx'

const STALE_MS = 24 * 3_600_000
const PROBLEM_TEXT: Record<string, string> = {
  index_gap_or_reorder: 'Record order changed or a record is missing in the chain',
  prev_hash_mismatch: 'A record does not link to the one before it',
  record_hash_mismatch: 'The content of a record does not match its hash',
}

export default function Devices() {
  const { client } = useSession()
  const meta = useConsoleMeta()
  const society = useSocietyName()
  const scope = useScope()
  const qc = useQueryClient()
  const [tab, setTab] = useState<'devices' | 'audit'>('devices')
  const [busy, setBusy] = useState<Set<string>>(new Set())
  const [selected, setSelected] = useState<string | null>(null)
  const audit = useAudit(undefined, undefined, tab === 'audit')

  const results = useQuery({ queryKey: [...scope, 'chain-results'], queryFn: async () => ({}) as Record<string, ChainReport | { error: string }>, staleTime: Infinity, initialData: {} })
  const store = results.data

  async function verify(ids: string[]) {
    setBusy((b) => new Set([...b, ...ids]))
    const next = { ...(qc.getQueryData<typeof store>([...scope, 'chain-results']) ?? {}) }
    await Promise.all(ids.map(async (id) => {
      try { next[id] = await client.verifyChain(id) } catch (e) { next[id] = { error: e instanceof Error ? e.message : 'Check failed' } }
    }))
    qc.setQueryData([...scope, 'chain-results'], next)
    setBusy((b) => { const n = new Set(b); ids.forEach((i) => n.delete(i)); return n })
  }

  const devices = meta.data?.devices ?? []
  const [now] = useState(() => Date.now())
  const summary = useMemo(() => {
    const done = Object.values(store)
    return { checked: done.length, failed: done.filter((r) => 'ok' in r && !r.ok).length, gaps: done.filter((r) => 'missing_device_seqs' in r && r.missing_device_seqs.length).length }
  }, [store])
  const sel = devices.find((d) => d.id === selected)
  const selReport = selected ? store[selected] : undefined

  if (meta.isLoading) return <LoadingBlock rows={6} />
  if (meta.error) return <ErrorState error={meta.error} />
  return (
    <div className="flex h-full flex-col">
      <PageHeader title="Devices and integrity" sub={<span className="num">{devices.length} devices</span>}>
        <Segmented label="View" value={tab} onChange={setTab} options={[['devices', 'Devices'], ['audit', 'Audit log']]} />
        {tab === 'devices' && <Button size="small" onClick={() => verify(devices.map((d) => d.id))} disabled={busy.size > 0 || devices.length === 0}>{busy.size > 0 ? <RiLoader4Line className="animate-spin" aria-hidden /> : <RiShieldCheckLine aria-hidden />} Verify all chains</Button>}
      </PageHeader>
      <div className="min-h-0 flex-1 overflow-auto p-4">
        <div className="mx-auto flex max-w-[1100px] flex-col gap-3">
          {tab === 'devices' ? (
            <>
              {meta.data?.derived && <Callout tone="warn" title="The API has no device list">This list comes from the records that you can read. A device with no recent record is not shown.</Callout>}
              {summary.checked > 0 && (
                <div role="status" className={cx('flex items-center gap-2 rounded-xl border px-3 py-2 text-body-2-regular', summary.failed ? 'border-status-rose-text/30 bg-status-rose-background' : 'border-status-lime-text/30 bg-status-lime-background')}>
                  {summary.failed ? <RiShieldFlashLine className="size-4 text-status-rose-text" aria-hidden /> : <RiCheckboxCircleLine className="size-4 text-status-lime-text" aria-hidden />}
                  <span>{summary.checked} chains checked. {summary.failed ? `${summary.failed} failed the check.` : 'All chains are intact.'} {summary.gaps ? `${summary.gaps} have gaps in the device sequence.` : ''}</span>
                </div>
              )}
              {devices.length === 0 ? <EmptyState title="No device to show" figure="cabinet">Devices show here after they send records.</EmptyState> : (
                <Panel>
                  <div className="overflow-x-auto"><table className="w-full min-w-[820px] text-body-2-regular">
                    <thead className="border-b border-separator-border text-left text-caption-1-regular text-text-secondary"><tr>{['Device', 'Society', 'Last sync', 'Last sequence', 'Records', 'Chain', ''].map((h, i) => <th key={i} scope="col" className="h-8 px-3 text-body-2-medium">{h}</th>)}</tr></thead>
                    <tbody>{devices.map((d) => <Row key={d.id} d={d} society={society(d.society_id)} report={store[d.id]} busy={busy.has(d.id)} stale={!d.last_sync || now - new Date(d.last_sync).getTime() > STALE_MS} onVerify={() => verify([d.id])} onSelect={() => setSelected(d.id)} active={selected === d.id} />)}</tbody>
                  </table></div>
                </Panel>
              )}
              {sel && selReport && (
                <Panel title={`Chain check: ${sel.label}`}>
                  {'error' in selReport ? <p className="px-3 py-3 text-caption-1-regular">{selReport.error}</p> : (
                    <div className="flex flex-col gap-3 px-3 py-3 text-caption-1-regular">
                      <div className="flex flex-wrap items-center gap-2"><Chip tone={selReport.ok ? 'ok' : 'bad'}>{selReport.ok ? 'Chain is intact' : 'Chain check failed'}</Chip><span className="num text-text-secondary">{selReport.records} records</span></div>
                      <div>Head hash <code className="num rounded bg-background-secondary-default px-1 font-mono text-caption-2-regular break-all">{selReport.head_hash}</code></div>
                      {selReport.problems.length > 0 && <ul className="list-disc pl-5">{selReport.problems.map((p) => <li key={p.id}>Record {p.chain_index}: {PROBLEM_TEXT[p.problem] ?? p.problem}</li>)}</ul>}
                      <div>{selReport.missing_device_seqs.length === 0 ? 'No gap in the device sequence.' : <>Missing device sequence numbers: <span className="num text-body-2-medium">{selReport.missing_device_seqs.slice(0, 20).join(', ')}{selReport.missing_device_seqs.length > 20 ? ' …' : ''}</span>. The device has not synced these records, or they were held back.</>}</div>
                      <p className="text-caption-2-regular text-text-secondary">The check finds changes in the middle of the chain. It cannot find records removed from the end, and it does not prove the device sent true readings.</p>
                    </div>
                  )}
                </Panel>
              )}
            </>
          ) : audit.isLoading ? <LoadingBlock rows={8} /> : audit.error ? <ErrorState error={audit.error} onRetry={() => audit.refetch()} /> : (audit.data ?? []).length === 0 ? <EmptyState title="The audit log is empty" /> : (
            <Panel title="Audit log" action={<span className="text-caption-2-regular text-text-secondary">Newest first. Append only.</span>}>
              <div className="overflow-x-auto"><table className="w-full min-w-[700px] text-body-2-regular">
                <thead className="border-b border-separator-border text-left text-caption-1-regular text-text-secondary"><tr>{['Time', 'Role', 'Action', 'Entity', 'Society'].map((h) => <th key={h} scope="col" className="h-8 px-3 text-body-2-medium">{h}</th>)}</tr></thead>
                <tbody>{(audit.data ?? []).slice(0, 100).map((a) => <tr key={a.id} className="border-b border-separator-border"><td className="num h-8 px-3 text-text-secondary">{fmtDateTime(a.at)}</td><td className="px-3">{ROLE_LABEL[a.actor_role]}</td><td className="px-3 font-mono text-caption-1-regular">{a.action}</td><td className="num px-3 text-text-secondary">{a.entity_type} {a.entity_id?.slice(0, 8)}</td><td className="px-3 text-text-secondary">{a.society_id ? society(a.society_id) : '—'}</td></tr>)}</tbody>
              </table></div>
            </Panel>
          )}
        </div>
      </div>
    </div>
  )
}

function Row({ d, society, report, busy, stale, onVerify, onSelect, active }: { d: DeviceInfo; society: string; report?: ChainReport | { error: string }; busy: boolean; stale: boolean; onVerify: () => void; onSelect: () => void; active: boolean }) {
  const gaps = report && 'missing_device_seqs' in report ? report.missing_device_seqs.length : 0
  return (
    <tr className={cx('t-fast border-b border-separator-border hover:bg-background-secondary-hover', active && 'bg-background-secondary-hover')}>
      <td className="h-9 px-3 text-body-2-medium">{d.label}</td>
      <td className="px-3 text-text-secondary">{society}</td>
      <td className="px-3">{d.last_sync ? <span className={cx('num', stale && 'text-status-orange-text')}>{agoLong(d.last_sync)}{stale && <Chip tone="warn" className="ml-2">Stale</Chip>}</span> : <span className="text-text-secondary">Never</span>}</td>
      <td className="num px-3">{d.max_seq ?? '—'}</td>
      <td className="num px-3">{d.records}</td>
      <td className="px-3">{busy ? <RiLoader4Line className="size-3.5 animate-spin text-text-secondary" aria-label="Checking" /> : !report ? <span className="text-text-secondary">Not checked</span> : 'error' in report ? <Chip tone="warn">Could not check</Chip> : <span className="inline-flex gap-1.5"><Chip tone={report.ok ? 'ok' : 'bad'}>{report.ok ? 'Intact' : 'Failed'}</Chip>{gaps > 0 && <Chip tone="warn">{gaps} missing</Chip>}</span>}</td>
      <td className="px-3 text-right"><Button size="xs" variant="ghost" onClick={onVerify} disabled={busy}>Verify</Button>{report && <Button size="xs" variant="ghost" onClick={onSelect}>Details</Button>}</td>
    </tr>
  )
}
