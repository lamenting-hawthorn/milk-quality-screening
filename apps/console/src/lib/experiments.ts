// Read the files that the experiment tools write (M1, M2, M4, M7) and check them against the pass marks.
// A file from a user is data. It is parsed with a size limit and no value is trusted.
import { parseCsv } from './csv'

export const MAX_FILE_BYTES = 5 * 1024 * 1024
export const MAX_ROWS = 50_000

export type CheckStatus = 'pass' | 'fail' | 'uncertain' | 'info'
export interface Check {
  label: string
  value: number | null
  ci?: [number, number] | null
  /** Text of the pass mark, for example "at least 90%". */
  mark: string
  status: CheckStatus
  note?: string
}
export interface Experiment {
  kind: 'm1' | 'm2' | 'm4' | 'm7'
  title: string
  source: string
  summary: string
  checks: Check[]
  caveat: string
  /** Rows for the chart or the table. The page knows the shape for each kind. */
  data: Record<string, unknown>[]
}

const num = (s: string | undefined): number | null => {
  if (s === undefined || s.trim() === '') return null
  const n = Number(s)
  return Number.isFinite(n) ? n : null
}

// ---- M1 detection benchmark. Mark: 90% detection of 10% water in every class, at most 1% false alarms.
export const M1_MARK = { detection: 0.9, falseAlarm: 0.01, level: 0.1 }

export function readM1(rows: Record<string, string>[], source: string): Experiment {
  const det = rows.filter((r) => r.kind === 'detection').map((r) => ({ scenario: r.scenario ?? '', level: num(r.level), cls: r.class ?? '', n: num(r.n), events: num(r.events), rate: num(r.rate), lo: num(r.ci_low), hi: num(r.ci_high) }))
  const fa = rows.filter((r) => r.kind === 'false_alarm').map((r) => ({ cls: r.class ?? '', n: num(r.n), rate: num(r.rate), lo: num(r.ci_low), hi: num(r.ci_high) }))
  const checks: Check[] = []
  const water = det.filter((d) => d.scenario === 'water' && d.level !== null && Math.abs(d.level - M1_MARK.level) < 1e-9 && d.rate !== null)
  for (const d of water) {
    const meets = d.rate! >= M1_MARK.detection
    const lowOk = d.lo !== null && d.lo >= M1_MARK.detection
    checks.push({ label: `Detection of 10% water, ${d.cls}`, value: d.rate, ci: d.lo !== null && d.hi !== null ? [d.lo, d.hi] : null, mark: 'at least 90%', status: !meets ? 'fail' : lowOk ? 'pass' : 'uncertain', note: meets && !lowOk ? 'The estimate meets the mark. The interval reaches below it.' : undefined })
  }
  const all = fa.find((f) => f.cls === 'all') ?? fa[0]
  if (all && all.rate !== null) {
    const meets = all.rate <= M1_MARK.falseAlarm
    const hiOk = all.hi !== null && all.hi <= M1_MARK.falseAlarm
    checks.push({ label: 'False alarms on clean records', value: all.rate, ci: all.lo !== null && all.hi !== null ? [all.lo, all.hi] : null, mark: 'at most 1%', status: !meets ? 'fail' : hiOk ? 'pass' : 'uncertain', note: meets && !hiOk ? 'The estimate meets the mark. The interval reaches above it.' : undefined })
  }
  return {
    kind: 'm1', title: 'M1 Detection benchmark', source,
    summary: `${det.length} detection cells, ${fa.length} false-alarm cells.`,
    checks,
    caveat: 'Synthetic injection. Records in one society share a baseline, so the intervals come from a cluster bootstrap and are rough when there are few seeds.',
    data: det.map((d) => ({ ...d })),
  }
}

// ---- M2 retrospective check. The docs define no pass mark. The numbers are shown with their intervals.
export function readM2(json: unknown, source: string): Experiment {
  const o = (json && typeof json === 'object' ? json : {}) as Record<string, unknown>
  const rate = (k: string, label: string): Check | null => {
    const v = o[k]
    if (!v || typeof v !== 'object') return null
    const r = v as Record<string, unknown>
    const value = typeof r.value === 'number' ? r.value : null
    const lo = typeof r.ci_low === 'number' ? r.ci_low : null
    const hi = typeof r.ci_high === 'number' ? r.ci_high : null
    const n = typeof r.denominator === 'number' ? ` of ${r.denominator}` : ''
    return { label, value, ci: lo !== null && hi !== null ? [lo, hi] : null, mark: 'none defined', status: 'info', note: `Over lab-tested consignments only${n}.` }
  }
  const checks = [rate('recall_lab_tested_only', 'Recall'), rate('precision_lab_tested_only', 'Precision'), rate('specificity_lab_tested_only', 'Specificity')].filter((c): c is Check => c !== null)
  const flags = typeof o.flags_total === 'number' ? o.flags_total : null
  return {
    kind: 'm2', title: 'M2 Retrospective check against lab records', source,
    summary: `${flags ?? '?'} flags in ${typeof o.records_screened === 'number' ? o.records_screened : '?'} screened records.`,
    checks,
    caveat: 'Selection bias: the lab tests only some consignments, usually ones that were already suspicious. These rates say nothing sure about all milk.',
    data: [],
  }
}

// ---- M4 analyser drift. Mark from the tests: a planted drift is found within 7 days.
export const M4_MARK_DAYS = 7
export function readM4(rows: Record<string, string>[], source: string): Experiment {
  const series = rows.map((r) => ({ unit: r.unit ?? '', metric: r.metric ?? '', flagged: r.flagged === 'True' || r.flagged === 'true' || r.flagged === '1', bias: num(r.bias_estimate), lo: num(r.ci_low), hi: num(r.ci_high), days: num(r.days_onset_to_detection), p: num(r.prob_exceeds_threshold), threshold: num(r.threshold), detected: r.detection_date ?? '' }))
  const flagged = series.filter((s) => s.flagged)
  const checks: Check[] = flagged.map((s) => ({
    label: `${s.unit} ${s.metric}: days from onset to detection`, value: s.days, mark: `at most ${M4_MARK_DAYS} days`,
    ci: s.lo !== null && s.hi !== null ? [s.lo, s.hi] : null,
    status: s.days === null ? 'uncertain' : s.days <= M4_MARK_DAYS ? 'pass' : 'fail',
    note: `Bias ${s.bias === null ? 'unknown' : s.bias.toFixed(2)} pp${s.lo !== null && s.hi !== null ? ` (95% CI ${s.lo.toFixed(2)} to ${s.hi.toFixed(2)})` : ''}. The interval shown on this row is for the bias, not for the days.`,
  }))
  return {
    kind: 'm4', title: 'M4 Analyser drift', source,
    summary: `${series.length} series monitored, ${flagged.length} flagged.`,
    checks,
    caveat: 'Bias is measured against the plant reference. The reference has its own error. The days-to-detection mark applies to planted drift in synthetic data.',
    data: series.map((s) => ({ ...s })),
  }
}

// ---- M7 decision layer against ranking by engine score.
export function readM7(rows: Record<string, string>[], source: string): Experiment {
  const baseline = rows.find((r) => r.backend === 'engine-score')
  const baseAp = num(baseline?.avg_precision)
  const checks: Check[] = []
  for (const r of rows.filter((x) => x.ranking === 'layer priority after safety policy')) {
    const ap = num(r.avg_precision)
    const sd = num(r.p_at_100_seed_sd)
    if (ap === null || baseAp === null) continue
    checks.push({ label: `${r.backend}: not worse than engine ranking`, value: ap, mark: `at least ${baseAp.toFixed(3)} (engine average precision)`, status: ap >= baseAp ? 'pass' : sd !== null && baseAp - ap <= sd ? 'uncertain' : 'fail', note: sd !== null ? `Seed spread of precision at 100: ${sd.toFixed(3)}.` : undefined })
    checks.push({ label: `${r.backend}: adds value over engine ranking`, value: ap, mark: `above ${baseAp.toFixed(3)}`, status: ap > baseAp ? 'pass' : 'fail' })
  }
  return {
    kind: 'm7', title: 'M7 Decision layer against engine ranking', source,
    summary: `${rows.length} rows, ${new Set(rows.map((r) => r.backend)).size} backends.`,
    checks,
    caveat: 'Synthetic ground truth cannot validate real performance. The real M7 protocol in docs/decision-layer.md has not run.',
    data: rows.map((r) => ({ backend: r.backend, ranking: r.ranking, ap: num(r.avg_precision), p100: num(r.p_at_100), escalation: num(r.escalation_rate), n: num(r.n_alerts) })),
  }
}

export type ReadResult = { ok: true; experiment: Experiment } | { ok: true; markdown: string; source: string } | { ok: false; error: string }

/** Read one uploaded file. The kind comes from the columns or keys, not from the file name. */
export function readExperimentFile(name: string, text: string): ReadResult {
  if (new Blob([text]).size > MAX_FILE_BYTES) return { ok: false, error: 'The file is larger than 5 MB.' }
  const lower = name.toLowerCase()
  if (lower.endsWith('.md') || lower.endsWith('.markdown')) return { ok: true, markdown: text, source: name }
  if (lower.endsWith('.json')) {
    let parsed: unknown
    try { parsed = JSON.parse(text) } catch { return { ok: false, error: 'The file is not valid JSON.' } }
    if (parsed && typeof parsed === 'object' && 'recall_lab_tested_only' in parsed) return { ok: true, experiment: readM2(parsed, name) }
    return { ok: false, error: 'This JSON file is not an M2 summary (retrospective_summary.json).' }
  }
  if (lower.endsWith('.csv')) {
    const rows = parseCsv(text)
    if (rows.length > MAX_ROWS) return { ok: false, error: 'The file has more than 50,000 rows.' }
    const cols = new Set(Object.keys(rows[0] ?? {}))
    if (cols.has('kind') && cols.has('scenario') && cols.has('level')) return { ok: true, experiment: readM1(rows, name) }
    if (cols.has('unit') && cols.has('metric') && cols.has('flagged')) return { ok: true, experiment: readM4(rows, name) }
    if (cols.has('backend') && cols.has('ranking') && cols.has('avg_precision')) return { ok: true, experiment: readM7(rows, name) }
    return { ok: false, error: 'The columns do not match benchmark_results.csv, drift_results.csv or m7_results.csv.' }
  }
  return { ok: false, error: 'Use a .csv, .json or .md file from the experiment tools.' }
}
