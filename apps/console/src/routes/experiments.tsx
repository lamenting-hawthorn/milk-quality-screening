import { Figure } from '@/components/figure'
import { FileUpload } from '@/components/base/file-upload/file-upload'
import { RiCheckboxCircleLine, RiCloseCircleLine, RiFileUploadLine, RiInformationLine, RiQuestionLine } from '@remixicon/react'
import { useRef, useState, type ChangeEvent } from 'react'
import { Area, CartesianGrid, ComposedChart, Legend, Line, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { SAMPLE_M1, SAMPLE_M2, SAMPLE_M4, SAMPLE_M7 } from '../demo/experiment-samples'
import { useSession } from '../api/session'
import { SafeMarkdown } from '@/components/markdown'
import { Callout, Chip, PageHeader, Panel } from '@/components/kit'
import { Button } from '@/components/base/buttons/button'
import { MAX_FILE_BYTES, readExperimentFile, type Check, type CheckStatus, type Experiment } from '@/lib/experiments'
import { pct } from '@/lib/domain'

const STATUS: Record<CheckStatus, { label: string; tone: 'ok' | 'bad' | 'warn' | 'neutral'; Icon: typeof RiInformationLine }> = {
  pass: { label: 'Pass', tone: 'ok', Icon:RiCheckboxCircleLine },
  fail: { label: 'Fail', tone: 'bad', Icon:RiCloseCircleLine },
  uncertain: { label: 'Uncertain', tone: 'warn', Icon:RiQuestionLine },
  info: { label: 'No pass mark', tone: 'neutral', Icon:RiInformationLine },
}
const CLASS_COLOR: Record<string, string> = { cow: 'var(--color-chart-1)', mixed: 'var(--color-chart-3)', buffalo: 'var(--color-chart-4)' }
const tooltipStyle = { background: 'var(--color-background-primary-default)', border: '1px solid var(--color-separator-border)', borderRadius: 6, fontSize: 12, color: 'var(--color-text-primary)' }

function fmt(c: Check) {
  if (c.value === null) return '—'
  const isRate = c.mark.includes('%')  || c.label.startsWith('Recall') || c.label.startsWith('Precision') || c.label.startsWith('Specificity')
  return isRate ? pct(c.value, 1) : c.value.toFixed(c.mark.includes('days') ? 0 : 3)
}

function CheckRow({ c }: { c: Check }) {
  const s = STATUS[c.status]
  return (
    <li className="grid grid-cols-[1fr_auto] items-start gap-x-4 gap-y-0.5 px-3 py-2.5 text-body-2-regular sm:grid-cols-[minmax(0,1fr)_120px_150px_110px]">
      <div className="min-w-0"><div className="text-body-2-medium">{c.label}</div>{c.note && <div className="text-caption-1-regular text-text-secondary">{c.note}</div>}</div>
      <div className="num text-right sm:text-left"><span className="text-body-2-medium">{fmt(c)}</span>{c.ci && c.mark.includes('%') && <span className="text-caption-1-regular text-text-secondary"> [{pct(c.ci[0], 1)}, {pct(c.ci[1], 1)}]</span>}</div>
      <div className="col-span-2 text-caption-1-regular text-text-secondary sm:col-span-1">Mark: {c.mark}</div>
      <div className="col-start-2 row-start-1 justify-self-end sm:col-start-auto sm:row-start-auto"><Chip tone={s.tone}><s.Icon className="size-3" aria-hidden /> {s.label}</Chip></div>
    </li>
  )
}

function M1Chart({ e }: { e: Experiment }) {
  const rows = e.data as { scenario: string; level: number | null; cls: string; rate: number | null; lo: number | null; hi: number | null }[]
  const water = rows.filter((r) => r.scenario === 'water' && r.level !== null)
  const levels = [...new Set(water.map((r) => r.level!))].sort((a, b) => a - b)
  const classes = [...new Set(water.map((r) => r.cls))]
  const data = levels.map((l) => {
    const row: Record<string, number | number[]> = { level: Math.round(l * 100) }
    for (const c of classes) { const r = water.find((x) => x.level === l && x.cls === c); if (r?.rate != null) { row[c] = r.rate * 100; if (r.lo != null && r.hi != null) row[`${c}_ci`] = [r.lo * 100, r.hi * 100] } }
    return row
  })
  return (
    <div className="h-[290px] px-2 pt-3" role="img" aria-label="Detection rate of added water by level and milk class, with confidence intervals. The pass mark is 90 percent at 10 percent water.">
      <ResponsiveContainer width="100%" height="100%">
        <ComposedChart data={data} margin={{ top: 4, right: 12, left: -14, bottom: 22 }}>
          <CartesianGrid stroke="var(--color-separator-border)" vertical={false} />
          <XAxis dataKey="level" tickFormatter={(v) => `${v}%`} tick={{ fontSize: 11, fill: 'var(--color-text-secondary)' }} tickLine={false} axisLine={false} label={{ value: 'Water added', position: 'insideBottom', offset: -14, fontSize: 11, fill: 'var(--color-text-secondary)' }} />
          <YAxis domain={[0, 100]} tickFormatter={(v) => `${v}%`} tick={{ fontSize: 11, fill: 'var(--color-text-secondary)' }} tickLine={false} axisLine={false} />
          <Tooltip contentStyle={tooltipStyle} formatter={(v) => (Array.isArray(v) ? `${Number(v[0]).toFixed(1)} to ${Number(v[1]).toFixed(1)}%` : `${Number(v).toFixed(1)}%`)} />
          <ReferenceLine y={90} stroke="var(--color-status-lime-text)" strokeDasharray="4 3" label={{ value: 'Mark 90%', position: 'insideTopRight', fontSize: 11, fill: 'var(--color-status-lime-text)' }} />
          {classes.map((c) => <Area key={`${c}_ci`} dataKey={`${c}_ci`} stroke="none" fill={CLASS_COLOR[c] ?? 'var(--color-chart-5)'} fillOpacity={0.14} name={`${c} 95% CI`} legendType="none" isAnimationActive={false} />)}
          {classes.map((c) => <Line key={c} dataKey={c} name={c} stroke={CLASS_COLOR[c] ?? 'var(--color-chart-5)'} strokeWidth={2} dot={{ r: 3 }} isAnimationActive={false} />)}
          <Legend verticalAlign="top" align="right" height={24} wrapperStyle={{ fontSize: 12 }} />
        </ComposedChart>
      </ResponsiveContainer>
    </div>
  )
}

export default function Experiments() {
  const { mode } = useSession()
  const input = useRef<HTMLInputElement>(null)
  const [items, setItems] = useState<Experiment[]>([])
  const [docs, setDocs] = useState<{ source: string; markdown: string }[]>([])
  const [errors, setErrors] = useState<string[]>([])

  const ingest = (name: string, text: string) => {
    const r = readExperimentFile(name, text)
    if (!r.ok) return setErrors((e) => [...e, `${name}: ${r.error}`])
    if ('markdown' in r) return setDocs((d) => [...d.filter((x) => x.source !== r.source), { source: r.source, markdown: r.markdown }])
    setItems((list) => [...list.filter((x) => x.kind !== r.experiment.kind), r.experiment].sort((a, b) => a.kind.localeCompare(b.kind)))
  }
  async function onFiles(e: ChangeEvent<HTMLInputElement>) {
    setErrors([])
    for (const f of Array.from(e.target.files ?? [])) {
      if (f.size > MAX_FILE_BYTES) { setErrors((x) => [...x, `${f.name}: The file is larger than 5 MB.`]); continue }
      ingest(f.name, await f.text())
    }
    e.target.value = ''
  }
  const loadSamples = () => {
    setErrors([])
    ingest('benchmark_results.csv', SAMPLE_M1); ingest('retrospective_summary.json', SAMPLE_M2); ingest('drift_results.csv', SAMPLE_M4); ingest('m7_results.csv', SAMPLE_M7)
  }

  return (
    <div className="flex h-full flex-col">
      <PageHeader title="Experiments" sub="M1, M2, M4 and M7 outputs">
        {mode === 'demo' && <Button size="small" variant="secondary" onClick={loadSamples}>Load sample outputs</Button>}
        <Button size="small" onClick={() => input.current?.click()}><RiFileUploadLine aria-hidden /> Open files</Button>
        <input ref={input} type="file" accept=".csv,.json,.md,.markdown" multiple className="sr-only" onChange={onFiles} aria-label="Open experiment output files" data-testid="experiment-file" />
      </PageHeader>
      <div className="min-h-0 flex-1 overflow-auto p-4">
        <div className="mx-auto flex max-w-[1100px] flex-col gap-4">
          <Callout>Open the files that the tools write: <span className="font-mono text-caption-1-regular">benchmark_results.csv</span> (M1), <span className="font-mono text-caption-1-regular">retrospective_summary.json</span> (M2), <span className="font-mono text-caption-1-regular">drift_results.csv</span> (M4), <span className="font-mono text-caption-1-regular">m7_results.csv</span> (M7), and any <span className="font-mono text-caption-1-regular">.md</span> report. Files are read in this browser. Nothing is uploaded.</Callout>
          {errors.length > 0 && <div role="alert" className="rounded-md border border-status-rose-text/30 bg-status-rose-background px-3 py-2 text-caption-1-regular">{errors.map((e) => <div key={e}>{e}</div>)}</div>}
          {items.length === 0 && docs.length === 0 && (
            <div className="mx-auto w-full max-w-[560px]">
              <Figure name="plot" className="mb-2" />
              <FileUpload
                allowedExtensions={['csv', 'json', 'md', 'markdown']}
                maxBytes={MAX_FILE_BYTES}
                onUploadComplete={(f) => { setErrors([]); void f.text().then((t) => ingest(f.name, t)) }}
              />
              {mode === 'demo' && <p className="mt-2 text-center text-caption-1-regular text-text-secondary">Or use “Load sample outputs” to see how a result looks against its pass mark.</p>}
            </div>
          )}
          {items.map((e) => (
            <Panel key={e.kind} title={e.title} action={<span className="text-caption-2-regular text-text-secondary">{e.source}</span>}>
              <p className="px-3 pt-3 text-caption-1-regular text-text-secondary">{e.summary}</p>
              {e.kind === 'm1' && <M1Chart e={e} />}
              {e.checks.length > 0 ? <ul className="mt-2 divide-y divide-separator-border border-t border-separator-border" aria-label={`${e.title} checks`}>{e.checks.map((c) => <CheckRow key={c.label} c={c} />)}</ul> : <p className="px-3 py-3 text-caption-1-regular text-text-secondary">No series was flagged, so there is nothing to check against the mark.</p>}
              <p className="border-t border-separator-border px-3 py-2 text-caption-2-regular text-text-secondary">{e.caveat}</p>
            </Panel>
          ))}
          {docs.map((d) => <Panel key={d.source} title={d.source}><div className="px-4 py-3"><SafeMarkdown source={d.markdown} /></div></Panel>)}
        </div>
      </div>
    </div>
  )
}
