import { RiAddLine, RiCheckLine, RiCircleLine, RiLoader4Line } from '@remixicon/react'
import { useMemo, useState, type FormEvent } from 'react'
import { Link } from 'react-router'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useAlerts, useLabResults, useSamples, useScope, useSocietyName } from '../api/queries'
import { useSession } from '../api/session'
import type { LabOutcome } from '../api/types'
import { OUTCOME_LABEL } from '@/components/case-parts'
import { Chip, EmptyState, ErrorState, Field, inputClass, LoadingBlock, PageHeader, Panel, Segmented } from '@/components/kit'
import { Modal } from '@/components/modal'
import { Button } from '@/components/base/buttons/button'
import { canPostLabResult, fmtDateTime, shortId } from '@/lib/domain'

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
  const { me, client } = useSession()
  const samples = useSamples()
  const results = useLabResults()
  const alerts = useAlerts()
  const society = useSocietyName()
  const scope = useScope()
  const qc = useQueryClient()
  const [tab, setTab] = useState<'samples' | 'results'>('samples')
  const [open, setOpen] = useState(false)
  const canSeeCases = me.role !== 'lab'
  const alertById = useMemo(() => new Map((alerts.data ?? []).map((a) => [a.id, a])), [alerts.data])
  const bySample = useMemo(() => {
    const m = new Map<string, NonNullable<typeof results.data>>()
    for (const r of results.data ?? []) m.set(r.sample_id, [...(m.get(r.sample_id) ?? []), r])
    return m
  }, [results.data])
  const waiting = (samples.data ?? []).filter((s) => !bySample.has(s.sample_id))

  const post = useMutation({
    mutationFn: (b: Parameters<typeof client.postLabResult>[0]) => client.postLabResult(b),
    onSuccess: () => void qc.invalidateQueries({ queryKey: [...scope, 'lab-results'] }),
  })
  const [form, setForm] = useState({ sample_id: '', test: '', method: '', value: '', unit: '', outcome: 'within_limits' as LabOutcome, lab_ref: '', note: '' })
  async function submit(e: FormEvent) {
    e.preventDefault()
    await post.mutateAsync({
      sample_id: form.sample_id, test: form.test, method: form.method || null, value: form.value === '' ? null : Number(form.value), unit: form.unit || null,
      outcome: form.outcome, reported_at: new Date().toISOString(), lab_ref: form.lab_ref || null, note: form.note || null,
    })
    setOpen(false)
    setForm({ ...form, test: '', method: '', value: '', unit: '', lab_ref: '', note: '' })
  }

  if (samples.isLoading || results.isLoading) return <LoadingBlock rows={8} />
  if (samples.error || results.error) return <ErrorState error={samples.error ?? results.error} onRetry={() => { void samples.refetch(); void results.refetch() }} />
  return (
    <div className="flex h-full flex-col">
      <PageHeader title="Lab" sub={<span className="num">{waiting.length} waiting for a result</span>}>
        <Segmented label="Lab view" value={tab} onChange={setTab} options={[['samples', 'Samples'], ['results', 'Results']]} />
        {canPostLabResult(me.role) && <Button size="small" onClick={() => setOpen(true)}><RiAddLine aria-hidden /> Record result</Button>}
      </PageHeader>
      <div className="min-h-0 flex-1 overflow-auto p-4">
        <div className="mx-auto max-w-[1100px]">
          {tab === 'samples' ? (
            (samples.data ?? []).length === 0 ? <EmptyState title="No sample yet" figure="basket">A sample shows here after a person records it on a case.</EmptyState> : (
              <Panel>
                <ul className="divide-y divide-separator-border">
                  {(samples.data ?? []).map((s) => {
                    const r = bySample.get(s.sample_id)
                    const alert = s.alert_id ? alertById.get(s.alert_id) : undefined
                    return (
                      <li key={s.id} className="flex flex-wrap items-center gap-x-6 gap-y-1 px-3 py-2.5 text-body-2-regular">
                        <div className="w-[210px]"><div className="num text-body-2-medium">{s.sample_id}</div><div className="text-caption-1-regular text-text-secondary">{society(s.society_id)}</div></div>
                        <ol className="flex flex-1 flex-wrap items-center gap-x-5 gap-y-1" aria-label="Chain of custody">
                          <Step done label="Sample taken" when={fmtDateTime(s.taken_at)} />
                          <Step done={!!r} label="Result reported" when={r ? fmtDateTime(r[0]!.reported_at) : undefined} />
                          <Step done={alert?.status === 'resolved'} label="Case resolved" />
                        </ol>
                        {r ? <Chip tone={r.some((x) => x.outcome === 'outside_limits') ? 'bad' : 'ok'}>{r.some((x) => x.outcome === 'outside_limits') ? 'Outside limits' : 'Within limits'}</Chip> : <Chip tone="warn">Awaiting result</Chip>}
                        {canSeeCases && s.alert_id && <Link to={`/cases/${s.alert_id}`} className="num text-caption-1-regular text-status-blue-text hover:underline">{shortId(s.alert_id)}</Link>}
                      </li>
                    )
                  })}
                </ul>
                <p className="border-t border-separator-border px-3 py-2 text-caption-2-regular text-text-secondary">The API records when a sample is taken and when a result is reported. It does not record the sample arriving at the lab or its hand-over.</p>
              </Panel>
            )
          ) : (results.data ?? []).length === 0 ? <EmptyState title="No lab result yet" figure="sieve">Results show here after the lab reports them.</EmptyState> : (
            <Panel>
              <div className="overflow-x-auto"><table className="w-full min-w-[720px] text-body-2-regular">
                <thead className="border-b border-separator-border text-left text-caption-1-regular text-text-secondary"><tr>{['Sample', 'Test', 'Method', 'Value', 'Outcome', 'Reported', 'Lab reference'].map((h) => <th key={h} scope="col" className="h-8 px-3 text-body-2-medium">{h}</th>)}</tr></thead>
                <tbody>{(results.data ?? []).map((r) => (
                  <tr key={r.id} className="border-b border-separator-border"><td className="num h-9 px-3">{r.sample_id}</td><td className="px-3">{r.test}</td><td className="px-3 text-text-secondary">{r.method ?? '—'}</td>
                    <td className="num px-3">{r.value ?? '—'} {r.unit}</td><td className="px-3"><Chip tone={r.outcome === 'outside_limits' ? 'bad' : r.outcome === 'within_limits' ? 'ok' : 'warn'}>{OUTCOME_LABEL[r.outcome]}</Chip></td>
                    <td className="num px-3 text-text-secondary">{fmtDateTime(r.reported_at)}</td><td className="num px-3 text-text-secondary">{r.lab_ref ?? '—'}</td></tr>
                ))}</tbody>
              </table></div>
            </Panel>
          )}
        </div>
      </div>
      <Modal open={open} onOpenChange={setOpen} title="Record a lab result" description="The server accepts this only from a lab key.">
        <form onSubmit={submit} className="flex flex-col gap-3">
          <Field label="Sample" htmlFor="lab-sample"><select id="lab-sample" required className={inputClass} value={form.sample_id} onChange={(e) => setForm({ ...form, sample_id: e.target.value })}><option value="">Choose a sample</option>{waiting.map((s) => <option key={s.id} value={s.sample_id}>{s.sample_id}</option>)}</select></Field>
          <div className="grid grid-cols-2 gap-3">
            <Field label="Test" htmlFor="lab-test"><input id="lab-test" required maxLength={60} className={inputClass} value={form.test} onChange={(e) => setForm({ ...form, test: e.target.value })} /></Field>
            <Field label="Method" htmlFor="lab-method"><input id="lab-method" maxLength={120} className={inputClass} value={form.method} onChange={(e) => setForm({ ...form, method: e.target.value })} /></Field>
            <Field label="Value" htmlFor="lab-value"><input id="lab-value" type="number" step="any" className={inputClass} value={form.value} onChange={(e) => setForm({ ...form, value: e.target.value })} /></Field>
            <Field label="Unit" htmlFor="lab-unit"><input id="lab-unit" maxLength={20} className={inputClass} value={form.unit} onChange={(e) => setForm({ ...form, unit: e.target.value })} /></Field>
          </div>
          <Field label="Outcome" htmlFor="lab-outcome"><select id="lab-outcome" className={inputClass} value={form.outcome} onChange={(e) => setForm({ ...form, outcome: e.target.value as LabOutcome })}>{(Object.keys(OUTCOME_LABEL) as LabOutcome[]).map((o) => <option key={o} value={o}>{OUTCOME_LABEL[o]}</option>)}</select></Field>
          <Field label="Lab reference" htmlFor="lab-ref"><input id="lab-ref" maxLength={80} className={inputClass} value={form.lab_ref} onChange={(e) => setForm({ ...form, lab_ref: e.target.value })} /></Field>
          {post.error && <div role="alert" className="rounded-md border border-status-rose-text/30 bg-status-rose-background px-3 py-2 text-caption-1-regular">{post.error.message}</div>}
          <div className="flex justify-end gap-2"><Button type="button" variant="ghost" size="small" onClick={() => setOpen(false)}>Cancel</Button><Button type="submit" size="small" disabled={post.isPending}>{post.isPending && <RiLoader4Line className="animate-spin" aria-hidden />} Save result</Button></div>
        </form>
      </Modal>
    </div>
  )
}
