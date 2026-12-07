import { enabledFromError } from '@/lib/providers'
import { RiDownloadLine, RiLoader4Line, RiShieldFlashLine } from '@remixicon/react'
import { useMemo, useState, type FormEvent } from 'react'
import { useSearchParams } from 'react-router'
import { useMutation } from '@tanstack/react-query'
import { useAlerts, useConsoleMeta } from '../api/queries'
import { useSession } from '../api/session'
import { ApiError } from '../api/client'
import type { ReportOut } from '../api/types'
import { SafeMarkdown } from '@/components/markdown'
import { Callout, Chip, EmptyState, Field, inputClass, PageHeader, Panel, Segmented } from '@/components/kit'
import { Button } from '@/components/base/buttons/button'
import { caseTitle, shortId } from '@/lib/domain'

const KNOWN_PROVIDERS = [
  { id: 'template', label: 'Template (no model, nothing leaves the server)', external: false },
  { id: 'anthropic', label: 'Anthropic (facts go to a third party)', external: true },
  { id: 'openai-compatible', label: 'OpenAI-compatible endpoint', external: true },
]

function safeFileName(s: string) {
  return s.replace(/[^a-z0-9_-]+/gi, '-').slice(0, 60)
}

export default function Reports() {
  const { client } = useSession()
  const [params] = useSearchParams()
  const alerts = useAlerts()
  const meta = useConsoleMeta()
  const [type, setType] = useState<'monthly' | 'case'>(params.get('case') ? 'case' : 'monthly')
  const [month, setMonth] = useState(() => new Date().toISOString().slice(0, 7))
  const [societyId, setSocietyId] = useState('')
  const [caseId, setCaseId] = useState(params.get('case') ?? '')
  const [provider, setProvider] = useState('template')
  const [allowed, setAllowed] = useState<string[] | null>(null)
  const [consent, setConsent] = useState(false)
  const [tab, setTab] = useState<'preview' | 'source' | 'facts' | 'provenance'>('preview')

  const gen = useMutation({
    mutationFn: (): Promise<ReportOut> => type === 'monthly' ? client.monthlyReport({ month, society_id: societyId || null, provider }) : client.caseReport({ alert_id: caseId, provider }),
    onError: (err) => {
      if (err instanceof ApiError && err.status === 403) {
        const list = enabledFromError(err.message)
        if (list) { setAllowed(list); if (!list.includes(provider)) setProvider(list[0] ?? 'template') }
      }
    },
  })
  const external = KNOWN_PROVIDERS.find((p) => p.id === provider)?.external ?? false
  const options = KNOWN_PROVIDERS.filter((p) => !allowed || allowed.includes(p.id))
  const caseOptions = useMemo(() => (alerts.data ?? []).slice(0, 200), [alerts.data])
  const report = gen.data
  const ready = (type === 'monthly' ? /^\d{4}-(0[1-9]|1[0-2])$/.test(month) : !!caseId) && (!external || consent)

  function submit(e: FormEvent) {
    e.preventDefault()
    if (ready) gen.mutate()
  }
  function download() {
    if (!report) return
    const blob = new Blob([report.markdown], { type: 'text/markdown;charset=utf-8' })
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = `${safeFileName(report.report_type === 'monthly' ? `monthly-${month}` : `case-${caseId.slice(0, 8)}`)}.md`
    a.click()
    URL.revokeObjectURL(url)
  }

  return (
    <div className="flex h-full flex-col">
      <PageHeader title="Reports" sub="Facts come from code. A model, if enabled, only writes the words between them." />
      <div className="grid min-h-0 flex-1 lg:grid-cols-[320px_minmax(0,1fr)]">
        <form onSubmit={submit} className="flex flex-col gap-3 overflow-auto border-b border-separator-border p-4 lg:border-r lg:border-b-0" aria-label="Generate a report">
          <Field label="Report" htmlFor="rep-type">
            <select id="rep-type" className={inputClass} value={type} onChange={(e) => setType(e.target.value as 'monthly' | 'case')}>
              <option value="monthly">Monthly report</option><option value="case">Case summary</option>
            </select>
          </Field>
          {type === 'monthly' ? (
            <>
              <Field label="Month" htmlFor="rep-month"><input id="rep-month" type="month" className={inputClass} value={month} onChange={(e) => setMonth(e.target.value)} required /></Field>
              <Field label="Society" htmlFor="rep-soc"><select id="rep-soc" className={inputClass} value={societyId} onChange={(e) => setSocietyId(e.target.value)}><option value="">All societies</option>{(meta.data?.societies ?? []).map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}</select></Field>
            </>
          ) : (
            <Field label="Case" htmlFor="rep-case"><select id="rep-case" className={inputClass} value={caseId} onChange={(e) => setCaseId(e.target.value)} required><option value="">Choose a case</option>{caseOptions.map((a) => <option key={a.id} value={a.id}>{shortId(a.id)} {caseTitle(a)}</option>)}</select></Field>
          )}
          <Field label="Provider" htmlFor="rep-provider" hint={allowed ? `This server enables: ${allowed.join(', ')}.` : 'The server decides which providers work. It refuses the others.'}>
            <select id="rep-provider" className={inputClass} value={provider} onChange={(e) => { setProvider(e.target.value); setConsent(false) }}>
              {options.map((p) => <option key={p.id} value={p.id}>{p.label}</option>)}
            </select>
          </Field>
          {external && (
            <Callout tone="warn" title="Facts leave the union">
              <label className="mt-1 flex items-start gap-2"><input type="checkbox" checked={consent} onChange={(e) => setConsent(e.target.checked)} className="mt-0.5 accent-[var(--color-accent-500)]" /> <span>I know that the selected facts go to a third party. My union allows this.</span></label>
            </Callout>
          )}
          <Button type="submit" disabled={!ready || gen.isPending}>{gen.isPending && <RiLoader4Line className="animate-spin" aria-hidden />} Generate report</Button>
          {gen.error && <div role="alert" className="rounded-md border border-status-rose-text/30 bg-status-rose-background px-3 py-2 text-caption-1-regular">{gen.error.message}</div>}
          <p className="text-caption-2-regular text-text-secondary">The server saves who asked, the provider and the number of facts. It does not save the text.</p>
        </form>
        <div className="flex min-h-0 min-w-0 flex-col">
          {!report ? (
            <EmptyState title="No report yet" figure="format">{gen.isPending ? 'Generating the report.' : 'Choose a report and press Generate. Every number in it links to a fact source.'}</EmptyState>
          ) : (
            <>
              <div className="flex min-h-10 shrink-0 flex-wrap items-center gap-2 border-b border-separator-border px-4 py-1.5">
                <Segmented label="Report view" value={tab} onChange={setTab} options={[['preview', 'Preview'], ['source', 'Markdown'], ['facts', `Fact sources (${report.facts_used.length})`], ['provenance', 'Provenance']]} />
                {report.review_status !== 'template' && <Chip tone="warn"><RiShieldFlashLine className="size-3" aria-hidden /> {report.review_status.replaceAll('_', ' ')}</Chip>}
                <Button size="small" variant="secondary" className="ml-auto" onClick={download} leadingIcon={RiDownloadLine}>Download .md</Button>
              </div>
              <div className="min-h-0 flex-1 overflow-auto p-4">
                <div className="mx-auto max-w-[760px]">
                  {tab === 'preview' && <SafeMarkdown source={report.markdown} />}
                  {tab === 'source' && <pre className="overflow-auto rounded-md border border-separator-border bg-background-primary-default p-3 font-mono text-caption-1-regular whitespace-pre-wrap">{report.markdown}</pre>}
                  {tab === 'facts' && (
                    <Panel title="Facts used in this report">
                      <div className="overflow-x-auto"><table className="w-full min-w-[560px] text-caption-1-regular">
                        <thead className="border-b border-separator-border text-left text-text-secondary"><tr>{['Fact', 'Label', 'Value', 'Source'].map((h) => <th key={h} scope="col" className="h-8 px-3 text-body-2-medium">{h}</th>)}</tr></thead>
                        <tbody>{report.facts_used.map((f) => <tr key={f.id} className="border-b border-separator-border"><td className="h-8 px-3 font-mono text-caption-2-regular">{f.id}</td><td className="px-3">{f.label}</td><td className="num px-3">{f.display}</td><td className="px-3 font-mono text-caption-2-regular text-text-secondary">{f.source}</td></tr>)}</tbody>
                      </table></div>
                    </Panel>
                  )}
                  {tab === 'provenance' && (
                    <Panel title="How this report was written">
                      <dl className="grid grid-cols-[160px_1fr] gap-y-1.5 p-3 text-caption-1-regular">
                        {[['Provider', report.provenance.provider], ['Model', report.provenance.model ?? 'none'], ['Mode', report.provenance.mode], ['Attempts', String(report.provenance.attempts)], ['Fallback reason', report.provenance.fallback_reason ?? 'none'], ['Data left the host', report.provenance.data_leaves_host ? 'yes' : 'no'], ['Review status', report.review_status]].map(([k, v]) => <div key={k} className="contents"><dt className="text-text-secondary">{k}</dt><dd>{v}</dd></div>)}
                      </dl>
                    </Panel>
                  )}
                </div>
              </div>
            </>
          )}
        </div>
      </div>
    </div>
  )
}
