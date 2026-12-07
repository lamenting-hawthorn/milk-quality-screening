import { RiDownloadLine, RiLoader4Line, RiShieldFlashLine } from '@remixicon/react'
import { useMemo, useState, type FormEvent } from 'react'
import { useSearchParams } from 'react-router'
import { useMutation } from '@tanstack/react-query'
import { useAlerts, useSocieties } from '../api/queries'
import { useSession } from '../api/session'
import type { ReportOut } from '../api/types'
import { SafeMarkdown } from '@/components/markdown'
import { Checkbox, Input, SelectField } from '@/components/form'
import { Callout, Chip, EmptyState, PageHeader, Panel, ScrollRegion, Segmented } from '@/components/kit'
import { Button } from '@/components/base/buttons/button'
import { caseTitle, shortId } from '@/lib/domain'

// The API lists the providers that the server enables (/v1/me). Only these names need a label here.
const PROVIDER_LABEL: Record<string, { label: string; external: boolean }> = {
  template: { label: 'Template (no model, nothing leaves the server)', external: false },
  anthropic: { label: 'Anthropic (facts go to a third party)', external: true },
  'openai-compatible': { label: 'OpenAI-compatible endpoint', external: true },
}
const providerInfo = (id: string) => PROVIDER_LABEL[id] ?? { label: id, external: true }
/** The month of the person's own calendar, as YYYY-MM. toISOString gives UTC, which is the wrong month near midnight. */
const localMonth = (d = new Date()) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}`

function safeFileName(s: string) {
  return s.replace(/[^a-z0-9_-]+/gi, '-').slice(0, 60)
}

export default function Reports() {
  const { client, me } = useSession()
  const [params] = useSearchParams()
  const alerts = useAlerts()
  const societies = useSocieties(30)
  const providers = me.enabled_report_providers
  const [type, setType] = useState<'monthly' | 'case'>(params.get('case') ? 'case' : 'monthly')
  const [month, setMonth] = useState(() => localMonth())
  const [societyId, setSocietyId] = useState('')
  const [caseId, setCaseId] = useState(params.get('case') ?? '')
  const [chosen, setChosen] = useState('template')
  const [consent, setConsent] = useState(false)
  const [tab, setTab] = useState<'preview' | 'source' | 'facts' | 'provenance'>('preview')
  const provider = providers.includes(chosen) ? chosen : (providers[0] ?? '')

  const gen = useMutation({
    mutationFn: (): Promise<ReportOut> => type === 'monthly' ? client.monthlyReport({ month, society_id: societyId || null, provider }) : client.caseReport({ alert_id: caseId, provider }),
  })
  const external = providerInfo(provider).external
  const caseOptions = useMemo(() => (alerts.data ?? []).slice(0, 200), [alerts.data])
  const report = gen.data
  const ready = provider !== '' && (type === 'monthly' ? /^\d{4}-(0[1-9]|1[0-2])$/.test(month) : !!caseId) && (!external || consent)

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
          <SelectField label="Report" value={type} onChange={setType} options={[['monthly', 'Monthly report'], ['case', 'Case summary']]} />
          {type === 'monthly' ? (
            <>
              <Input label="Month" type="month" value={month} onChange={setMonth} isRequired data-testid="report-month" />
              <SelectField label="Society" value={societyId} onChange={setSocietyId} placeholder="All societies" options={[['', 'All societies'], ...(societies.data?.societies ?? []).map((s) => [s.id, s.name] as const)]} />
            </>
          ) : (
            <SelectField label="Case" value={caseId} onChange={setCaseId} isRequired placeholder="Choose a case" options={caseOptions.map((a) => [a.id, `${shortId(a.id)} ${caseTitle(a)}`] as const)} />
          )}
          <SelectField label="Provider" value={provider} onChange={(v) => { setChosen(v); setConsent(false) }} options={providers.map((id) => [id, providerInfo(id).label] as const)} hint={`This server enables: ${providers.join(', ') || 'no provider'}.`} />
          {external && (
            <Callout tone="warn" title="Facts leave the union">
              <Checkbox isSelected={consent} onChange={setConsent} className="mt-1">I know that the selected facts go to a third party. My union allows this.</Checkbox>
            </Callout>
          )}
          <Button type="submit" disabled={!ready || gen.isPending} data-testid="generate-report">{gen.isPending && <RiLoader4Line className="animate-spin" aria-hidden />} Generate report</Button>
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
              <ScrollRegion>
                <div className="mx-auto max-w-[760px] p-4">
                  {tab === 'preview' && <div data-testid="report-preview"><SafeMarkdown source={report.markdown} /></div>}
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
              </ScrollRegion>
            </>
          )}
        </div>
      </div>
    </div>
  )
}
