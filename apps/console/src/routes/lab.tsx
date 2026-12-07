import { RiAddLine, RiCheckLine, RiCircleLine, RiLoader4Line } from '@remixicon/react'
import { useMemo, useState, type FormEvent } from 'react'
import { Link } from 'react-router'
import { useAlerts, useDrift, useLabResults, usePostLabResult, useReferenceReadings, useSamples, useSocietyName } from '../api/queries'
import { useSession } from '../api/session'
import type { LabOutcome } from '../api/types'
import { OUTCOME_LABEL } from '@/components/case-parts'
import { DriftChart } from '@/components/charts'
import { Input, SelectField } from '@/components/form'
import { ReferenceReadingForm } from '@/components/reference-reading-form'
import { ScanReview } from '@/components/scan-review'
import { Callout, Chip, EmptyState, ErrorState, LoadingBlock, PageHeader, Panel, ScrollRegion, Segmented } from '@/components/kit'
import { Modal } from '@/components/modal'
import { Button } from '@/components/base/buttons/button'
import { canPostLabResult, fmtDay, fmtDateTime, shortId } from '@/lib/domain'

type Tab = 'samples' | 'results' | 'scan' | 'drift'
const OUTCOMES = (Object.keys(OUTCOME_LABEL) as LabOutcome[]).map((o) => [o, OUTCOME_LABEL[o]] as const)
const BLANK = { sample_id: '', test: '', method: '', value: '', unit: '', outcome: '' as LabOutcome | '', lab_ref: '', note: '' }

function Step({ done, label, when }: { done: boolean; label: string; when?: string }) {
  return (
    <li className="flex items-center gap-1.5 text-caption-1-regular">
      {done ? <RiCheckLine className="size-3.5 text-status-lime-text" aria-hidden /> : <RiCircleLine className="size-3 text-text-secondary" aria-hidden />}
      <span className={done ? '' : 'text-text-secondary'}>{label}</span>
      {when && <span className="num text-text-secondary">{when}</span>}
    </li>
  )
}

export default function Lab() {
  const { me } = useSession()
  const isLab = canPostLabResult(me.role)
  const canSeeCases = me.role !== 'lab'
  const canSeeDrift = me.role === 'union_qa' || isLab
  const samples = useSamples()
  const results = useLabResults()
  const alerts = useAlerts(canSeeCases)
  const society = useSocietyName()
  const post = usePostLabResult()
  const [tab, setTab] = useState<Tab>(isLab ? 'scan' : 'samples')
  const [open, setOpen] = useState(false)
  const [form, setForm] = useState(BLANK)
  const alertById = useMemo(() => new Map((alerts.data ?? []).map((a) => [a.id, a])), [alerts.data])
  const bySample = useMemo(() => {
    const m = new Map<string, NonNullable<typeof results.data>>()
    for (const r of results.data ?? []) m.set(r.sample_id, [...(m.get(r.sample_id) ?? []), r])
    return m
  }, [results.data])
  const waiting = (samples.data ?? []).filter((s) => !bySample.has(s.sample_id))
  const tabs: (readonly [Tab, string])[] = [['samples', 'Samples'], ['results', 'Results'], ...(isLab ? [['scan', 'Scan a printout'] as const] : []), ...(canSeeDrift ? [['drift', 'Analyser drift'] as const] : [])]

  async function submit(e: FormEvent) {
    e.preventDefault()
    if (form.outcome === '') return
    await post.mutateAsync({
      sample_id: form.sample_id, test: form.test.trim(), method: form.method.trim() || null, value: form.value.trim() === '' ? null : Number(form.value), unit: form.unit.trim() || null,
      outcome: form.outcome, reported_at: new Date().toISOString(), lab_ref: form.lab_ref.trim() || null, note: form.note.trim() || null,
    })
    setOpen(false)
    setForm(BLANK)
    post.reset()
  }

  if (samples.isLoading || results.isLoading) return <LoadingBlock rows={8} label="Loading the lab" />
  if (samples.error || results.error) return <ErrorState error={samples.error ?? results.error} onRetry={() => { void samples.refetch(); void results.refetch() }} />
  return (
    <div className="flex h-full flex-col">
      <PageHeader title="Lab" sub={<span className="num">{waiting.length} waiting for a result</span>}>
        <Segmented label="Lab view" value={tab} onChange={setTab} options={tabs} />
        {isLab && <Button size="small" onClick={() => setOpen(true)} data-testid="lab-record"><RiAddLine aria-hidden /> Add a result by hand</Button>}
      </PageHeader>
      <ScrollRegion>
        <div className="mx-auto max-w-[1100px] p-4">
          {tab === 'samples' && ((samples.data ?? []).length === 0 ? <EmptyState title="No sample yet" figure="basket">A sample shows here after a person records it on a case.</EmptyState> : (
            <Panel>
              <ul className="divide-y divide-separator-border" data-testid="sample-list">
                {(samples.data ?? []).map((s) => {
                  const r = bySample.get(s.sample_id)
                  const alert = s.alert_id ? alertById.get(s.alert_id) : undefined
                  return (
                    <li key={s.id} className="flex flex-wrap items-center gap-x-6 gap-y-1 px-3 py-2.5 text-body-2-regular" data-testid="sample-row">
                      <div className="w-[210px]"><div className="num text-body-2-medium">{s.sample_id}</div><div className="text-caption-1-regular text-text-secondary">{society(s.society_id)}</div></div>
                      <ol className="flex flex-1 flex-wrap items-center gap-x-5 gap-y-1" aria-label="Chain of custody">
                        <Step done label="Sample taken" when={fmtDateTime(s.taken_at)} />
                        <Step done={!!r} label="Result reported" when={r ? fmtDateTime(r[0]!.reported_at) : undefined} />
                        {canSeeCases && <Step done={alert?.status === 'resolved'} label="Case resolved" />}
                      </ol>
                      {r ? <Chip tone={r.some((x) => x.outcome === 'outside_limits') ? 'bad' : 'ok'}>{r.some((x) => x.outcome === 'outside_limits') ? 'Outside limits' : 'Within limits'}</Chip> : <Chip tone="warn">Awaiting result</Chip>}
                      {canSeeCases && s.alert_id && <Link to={`/cases/${s.alert_id}`} className="num text-caption-1-regular text-status-blue-text hover:underline">{shortId(s.alert_id)}</Link>}
                    </li>
                  )
                })}
              </ul>
              <p className="border-t border-separator-border px-3 py-2 text-caption-2-regular text-text-secondary">The API records when a sample is taken and when a result is reported. It does not record the sample arriving at the lab or its hand-over.</p>
            </Panel>
          ))}
          {tab === 'results' && ((results.data ?? []).length === 0 ? <EmptyState title="No lab result yet" figure="sieve">Results show here after the lab reports them.</EmptyState> : (
            <Panel>
              <div className="overflow-x-auto"><table className="w-full min-w-[720px] text-body-2-regular" data-testid="result-table">
                <thead className="border-b border-separator-border text-left text-caption-1-regular text-text-secondary"><tr>{['Sample', 'Test', 'Method', 'Value', 'Outcome', 'Reported', 'Lab reference'].map((h) => <th key={h} scope="col" className="h-8 px-3 text-body-2-medium">{h}</th>)}</tr></thead>
                <tbody>{(results.data ?? []).map((r) => (
                  <tr key={r.id} className="border-b border-separator-border"><td className="num h-9 px-3">{r.sample_id}</td><td className="px-3">{r.test}</td><td className="px-3 text-text-secondary">{r.method ?? '—'}</td>
                    <td className="num px-3">{r.value ?? '—'} {r.unit}</td><td className="px-3"><Chip tone={r.outcome === 'outside_limits' ? 'bad' : r.outcome === 'within_limits' ? 'ok' : 'warn'}>{OUTCOME_LABEL[r.outcome]}</Chip></td>
                    <td className="num px-3 text-text-secondary">{fmtDateTime(r.reported_at)}</td><td className="num px-3 text-text-secondary">{r.lab_ref ?? '—'}</td></tr>
                ))}</tbody>
              </table></div>
            </Panel>
          ))}
          {tab === 'scan' && isLab && <ScanReview />}
          {tab === 'drift' && canSeeDrift && <DriftTab isLab={isLab} />}
        </div>
      </ScrollRegion>
      <Modal open={open} onOpenChange={(o) => { setOpen(o); if (!o) post.reset() }} title="Record a lab result" description="The server accepts this only from a lab key.">
        <form onSubmit={(e) => void submit(e)} className="flex flex-col gap-3" aria-label="Record a lab result">
          <SelectField label="Sample" value={form.sample_id} onChange={(v) => setForm({ ...form, sample_id: v })} options={waiting.map((s) => [s.sample_id, s.sample_id] as const)} isRequired placeholder="Choose a sample" hint={waiting.length === 0 ? 'No sample is waiting for a result.' : undefined} />
          <div className="grid grid-cols-2 gap-3">
            <Input label="Test" isRequired maxLength={60} value={form.test} onChange={(v) => setForm({ ...form, test: v })} />
            <Input label="Method" maxLength={120} value={form.method} onChange={(v) => setForm({ ...form, method: v })} />
            <Input label="Value" type="number" inputMode="decimal" value={form.value} onChange={(v) => setForm({ ...form, value: v })} />
            <Input label="Unit" maxLength={20} value={form.unit} onChange={(v) => setForm({ ...form, unit: v })} />
          </div>
          <SelectField label="Outcome" value={form.outcome} onChange={(v) => setForm({ ...form, outcome: v })} options={OUTCOMES} isRequired placeholder="Choose the outcome" />
          <Input label="Lab reference" maxLength={80} value={form.lab_ref} onChange={(v) => setForm({ ...form, lab_ref: v })} />
          {post.error && <div role="alert" className="rounded-md border border-status-rose-text/30 bg-status-rose-background px-3 py-2 text-caption-1-regular">{post.error.message}</div>}
          <div className="flex justify-end gap-2"><Button type="button" variant="ghost" size="small" onClick={() => setOpen(false)}>Cancel</Button><Button type="submit" size="small" disabled={post.isPending || form.sample_id === '' || form.test.trim() === '' || form.outcome === ''} data-testid="lab-save-manual">{post.isPending && <RiLoader4Line className="animate-spin" aria-hidden />} Save result</Button></div>
        </form>
      </Modal>
    </div>
  )
}

function DriftTab({ isLab }: { isLab: boolean }) {
  const drift = useDrift(90)
  const refs = useReferenceReadings()
  const [pick, setPick] = useState('')
  const units = drift.data?.units ?? []
  const key = (u: (typeof units)[number]) => `${u.device_id}:${u.metric}`
  const unit = units.find((u) => key(u) === pick) ?? units.find((u) => u.flagged) ?? units[0]
  return (
    <div className="flex flex-col gap-4">
      {isLab && <ReferenceReadingForm />}
      <Panel title="Analyser drift" action={unit ? <Chip tone={unit.flagged ? 'bad' : 'ok'}>{unit.flagged ? 'Flagged' : 'Not flagged'}</Chip> : undefined}>
        {units.length > 1 && <div className="max-w-sm p-3"><SelectField label="Analyser and metric" value={unit ? key(unit) : ''} onChange={setPick} options={units.map((u) => [key(u), `${u.device_label}, ${u.metric.toUpperCase()}${u.flagged ? ' (flagged)' : ''}`] as const)} /></div>}
        <DriftChart unit={unit} loading={drift.isLoading} error={drift.error} onRetry={() => void drift.refetch()} />
        {unit && (
          <dl className="grid grid-cols-2 gap-x-6 gap-y-1 border-t border-separator-border px-3 py-3 text-caption-1-regular sm:grid-cols-4">
            <div><dt className="text-text-secondary">Pairs compared</dt><dd className="num">{unit.pairs}</dd></div>
            <div><dt className="text-text-secondary">Mean bias</dt><dd className="num">{unit.overall_mean_bias === null ? '—' : unit.overall_mean_bias.toFixed(2)} pp</dd></div>
            <div><dt className="text-text-secondary">Detected on</dt><dd className="num">{unit.detection_date ? fmtDay(unit.detection_date) : 'No detection'}</dd></div>
            <div><dt className="text-text-secondary">Estimated start</dt><dd className="num">{unit.onset_estimate_date ? fmtDay(unit.onset_estimate_date) : '—'}</dd></div>
          </dl>
        )}
        {drift.data && <p className="border-t border-separator-border px-3 py-2 text-caption-2-regular text-text-secondary">{drift.data.caveat}</p>}
      </Panel>
      <Panel title="Recent reference readings">
        {refs.isLoading ? <LoadingBlock rows={3} /> : refs.error ? <ErrorState error={refs.error} onRetry={() => void refs.refetch()} /> : (refs.data ?? []).length === 0 ? <Callout>No reference reading yet. A lab adds one for milk that a device also measured.</Callout> : (
          <div className="overflow-x-auto"><table className="w-full min-w-[560px] text-body-2-regular" data-testid="reference-table">
            <thead className="border-b border-separator-border text-left text-caption-1-regular text-text-secondary"><tr>{['Day', 'Society', 'Fat', 'SNF', 'Source', 'Lab reference'].map((h) => <th key={h} scope="col" className="h-8 px-3 text-body-2-medium">{h}</th>)}</tr></thead>
            <tbody>{(refs.data ?? []).slice(0, 25).map((r) => <tr key={r.id} className="border-b border-separator-border"><td className="num h-8 px-3">{r.day}</td><td className="num px-3">{r.society_code}</td><td className="num px-3">{r.ref_fat_pct ?? '—'}</td><td className="num px-3">{r.ref_snf_pct ?? '—'}</td><td className="px-3">{r.source}</td><td className="num px-3 text-text-secondary">{r.lab_ref ?? '—'}</td></tr>)}</tbody>
          </table></div>
        )}
      </Panel>
    </div>
  )
}
