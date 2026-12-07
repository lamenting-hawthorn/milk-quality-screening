// Numbers for the sample world. They follow the rules of apps/api (analytics.py and drift_service.py) on the sample
// rows, so every figure on a screen can be traced to rows. The drift estimate is a simple rolling mean here. The real API
// runs the CUSUM method M4 (experiments/drift.py).
import type { Alert, CollectionRecord, DeviceRow, Drift, DriftUnit, MilkClass, Overview, Societies, SocietyRow } from '../api/types'
import { isActive, isEscalated, needsAttention, priorityOf } from '../lib/domain'
import type { DemoWorld } from './fixtures'
import { isoDay } from './fixtures'

export interface Scope {
  societyId: string | null
}
const inScope = (p: Scope, societyId: string) => p.societyId === null || p.societyId === societyId
const DAY = 86_400_000
export const BASELINE_DAYS = 60
export const MIN_BASELINE_READINGS = 200
const STATUS_ORDER = ['open', 'acknowledged', 'retest_pending', 'lab_pending', 'resolved'] as const

const addDays = (day: string, n: number) => new Date(new Date(`${day}T00:00:00Z`).getTime() + n * DAY).toISOString().slice(0, 10)
export const todayOf = (now: Date) => isoDay(now, 0)

export function overview(world: DemoWorld, p: Scope, days: number, asOf: string): Overview {
  const since = addDays(asOf, -(days - 1))
  const alerts = world.alerts.filter((a) => inScope(p, a.society_id) && a.day >= since && a.day <= asOf)
  const byPriority: Record<number, number> = { 5: 0, 4: 0, 3: 0, 2: 0, 1: 0 }
  const byStatus: Record<string, number> = Object.fromEntries(STATUS_ORDER.map((s) => [s, 0]))
  const perDay = new Map<string, [number, number, number, number]>()
  for (let i = 0; i < days; i++) perDay.set(addDays(since, i), [0, 0, 0, 0])
  for (const a of alerts) {
    const pr = priorityOf(a)
    byPriority[pr] = (byPriority[pr] ?? 0) + 1
    byStatus[a.status] = (byStatus[a.status] ?? 0) + 1
    perDay.get(a.day)![pr >= 5 ? 0 : pr === 4 ? 1 : pr === 3 ? 2 : 3]++
  }
  const resolved = alerts.filter((a) => a.status === 'resolved')
  const sampled = resolved.filter((a) => a.sample_id)
  const confirmed = sampled.filter((a) => a.resolution === 'confirmed_by_lab').length
  const hours = resolved.map((a) => (new Date(a.updated_at).getTime() - new Date(a.created_at).getTime()) / 3_600_000).sort((x, y) => x - y)
  const mid = Math.floor(hours.length / 2)
  const median = hours.length === 0 ? null : hours.length % 2 ? hours[mid]! : (hours[mid - 1]! + hours[mid]!) / 2
  const attention = alerts.filter(needsAttention).sort((a, b) => priorityOf(b) - priorityOf(a) || +isEscalated(b) - +isEscalated(a) || b.score - a.score)
  const names = new Map(world.societies.map((s) => [s.id, s.name]))
  return {
    days, since, until: asOf, total_cases: alerts.length, active_cases: alerts.filter(isActive).length,
    needs_attention_count: attention.length, escalations: alerts.filter((a) => isEscalated(a) && isActive(a)).length,
    by_priority: [5, 4, 3, 2, 1].map((k) => ({ key: String(k), count: byPriority[k] ?? 0 })),
    by_status: STATUS_ORDER.map((k) => ({ key: k, count: byStatus[k] ?? 0 })),
    lab_confirmation: { rate: sampled.length ? confirmed / sampled.length : null, resolved_with_sample: sampled.length },
    median_hours_to_resolve: median === null ? null : Math.round(median * 100) / 100,
    cases_per_day: [...perDay.entries()].map(([day, v]) => ({ day, urgent: v[0], high: v[1], medium: v[2], low: v[3] })),
    needs_attention: attention.slice(0, 10).map((a: Alert) => ({
      id: a.id, society_id: a.society_id, society_name: names.get(a.society_id) ?? '', priority: priorityOf(a), status: a.status,
      escalated: isEscalated(a), kind: a.kind, reason_codes: a.details.reason_codes ?? [], day: a.day, score: a.score,
      confidence: a.decision?.confidence ?? null, updated_at: a.updated_at,
    })),
  }
}

const rate = (alerts: number, readings: number) => (readings ? Math.round((alerts / readings) * 100_000) / 100 : null)

export function societies(world: DemoWorld, p: Scope, days: number, asOf: string): Societies {
  const start = addDays(asOf, -(days - 1))
  const baseStart = addDays(start, -BASELINE_DAYS)
  const baseEnd = addDays(start, -1)
  const rows: SocietyRow[] = world.societies.filter((s) => inScope(p, s.id)).map((s) => {
    const recs = world.collections.filter((c) => c.society_id === s.id)
    const al = world.alerts.filter((a) => a.society_id === s.id)
    const readings = recs.filter((c) => c.day >= start && c.day <= asOf).length
    const baseReadings = recs.filter((c) => c.day >= baseStart && c.day <= baseEnd).length
    const alerts = al.filter((a) => a.day >= start && a.day <= asOf).length
    const baseAlerts = al.filter((a) => a.day >= baseStart && a.day <= baseEnd).length
    const r = rate(alerts, readings)
    const br = rate(baseAlerts, baseReadings)
    const last = recs.reduce<string | null>((m, c) => (m === null || c.collected_at > m ? c.collected_at : m), null)
    return {
      id: s.id, code: s.code, name: s.name, milk_class: s.milk_class as MilkClass, milk_class_source: 'inferred_from_records',
      analyser_ids: world.devices.filter((d) => d.society_id === s.id).map((d) => d.label), member_farmers: world.farmers.filter((f) => f.society_id === s.id).length,
      readings, alerts, alert_rate_per_1000: r, baseline_readings: baseReadings, baseline_alerts: baseAlerts, baseline_rate_per_1000: br,
      rate_vs_baseline: r !== null && br ? Math.round((r / br) * 100) / 100 : null,
      baseline_status: baseReadings >= MIN_BASELINE_READINGS ? 'ok' : 'insufficient', last_collection_at: last,
    }
  })
  return { days, baseline_days: BASELINE_DAYS, min_baseline_readings: MIN_BASELINE_READINGS, societies: rows.sort((a, b) => a.code.localeCompare(b.code)) }
}

export function missingSeqs(recs: CollectionRecord[]): number[] {
  if (!recs.length) return []
  const seen = new Set(recs.map((r) => r.device_seq))
  const out: number[] = []
  let lo = Infinity
  let hi = -Infinity
  for (const s of seen) { lo = Math.min(lo, s); hi = Math.max(hi, s) }
  for (let s = lo; s <= hi; s++) if (!seen.has(s)) out.push(s)
  return out
}

export function devices(world: DemoWorld, p: Scope): DeviceRow[] {
  return world.devices.filter((d) => inScope(p, d.society_id)).map((d) => {
    const recs = world.collections.filter((c) => c.device_id === d.id)
    const soc = world.societies.find((s) => s.id === d.society_id)!
    const missing = missingSeqs(recs)
    const problems = world.chainProblems[d.id] ?? []
    const last = <K extends 'received_at' | 'collected_at'>(k: K) => recs.reduce<string | null>((m, c) => (m === null || c[k] > m ? c[k] : m), null)
    return {
      id: d.id, label: d.label, society_id: soc.id, society_code: soc.code, society_name: soc.name, last_sync: last('received_at'), last_collected_at: last('collected_at'),
      records: recs.length, max_device_seq: recs.length ? Math.max(...recs.map((r) => r.device_seq)) : null, missing_seq_count: missing.length, missing_seqs: missing.slice(0, 50),
      chain: { ok: problems.length === 0, records: recs.length, head_hash: recs[recs.length - 1]?.record_hash ?? '0'.repeat(64), problem_count: problems.length },
    }
  })
}

const THRESHOLDS = { fat: 0.2, snf: 0.3 }
const mean = (xs: number[]) => xs.reduce((a, b) => a + b, 0) / xs.length
const sd = (xs: number[]) => (xs.length < 2 ? 0 : Math.sqrt(xs.reduce((a, b) => a + (b - mean(xs)) ** 2, 0) / (xs.length - 1)))
/** Normal CDF (Abramowitz and Stegun 7.1.26). */
function phi(z: number) {
  const t = 1 / (1 + 0.3275911 * Math.abs(z) / Math.SQRT2)
  const y = 1 - (((((1.061405429 * t - 1.453152027) * t) + 1.421413741) * t - 0.284496736) * t + 0.254829592) * t * Math.exp(-(z * z) / 2)
  return z >= 0 ? (1 + y) / 2 : (1 - y) / 2
}

export function drift(world: DemoWorld, p: Scope, days: number, asOf: string, societyId: string | null, source: 'lab' | 'plant' = 'lab'): Drift {
  const since = addDays(asOf, -(days - 1))
  const recById = new Map(world.collections.map((c) => [c.id, c]))
  const pairs = world.referenceReadings.filter((r) => r.day >= since && r.day <= asOf && r.source === source && (societyId === null || r.society_id === societyId) && inScope(p, r.society_id))
  const groups = new Map<string, { society: string; device: string; fat: Map<string, number[]>; snf: Map<string, number[]> }>()
  for (const r of pairs) {
    const rec = recById.get(r.record_id)
    if (!rec) continue
    const g = groups.get(rec.device_id) ?? { society: rec.society_id, device: rec.device_id, fat: new Map(), snf: new Map() }
    if (r.ref_fat_pct !== null) g.fat.set(r.day, [...(g.fat.get(r.day) ?? []), rec.fat_pct - r.ref_fat_pct])
    if (r.ref_snf_pct !== null) g.snf.set(r.day, [...(g.snf.get(r.day) ?? []), rec.snf_pct - r.ref_snf_pct])
    groups.set(rec.device_id, g)
  }
  const units: DriftUnit[] = []
  for (const g of groups.values()) {
    const soc = world.societies.find((s) => s.id === g.society)!
    const dev = world.devices.find((d) => d.id === g.device)!
    for (const metric of ['fat', 'snf'] as const) {
      const daily = [...g[metric].entries()].sort(([a], [b]) => (a < b ? -1 : 1)).map(([date, v]) => ({ date, bias: Math.round(mean(v) * 10_000) / 10_000, n: v.length }))
      if (!daily.length) continue
      const threshold = THRESHOLDS[metric]
      const roll = daily.map((_, i) => mean(daily.slice(Math.max(0, i - 6), i + 1).map((d) => d.bias)))
      const hit = roll.findIndex((m) => Math.abs(m) > threshold)
      const tail = daily.slice(-14).map((d) => d.bias)
      const est = mean(tail)
      const se = sd(tail) / Math.sqrt(tail.length) || 0.01
      const flagged = hit >= 0 && Math.abs(mean(daily.slice(-7).map((d) => d.bias))) > threshold
      units.push({
        unit: `${soc.code}/${dev.label}`, society_id: soc.id, society_code: soc.code, society_name: soc.name, device_id: dev.id, device_label: dev.label, metric,
        days_observed: daily.length, pairs: daily.reduce((a, d) => a + d.n, 0), sigma: Math.round(sd(daily.map((d) => d.bias)) * 1000) / 1000, threshold,
        overall_mean_bias: Math.round(mean(daily.map((d) => d.bias)) * 1000) / 1000, flagged,
        detection_date: flagged ? daily[hit]!.date : null, onset_estimate_date: flagged ? daily[Math.max(0, hit - 3)]!.date : null, days_onset_to_detection: flagged ? Math.min(3, hit) : null,
        bias_estimate: Math.round(est * 1000) / 1000, ci_low: Math.round((est - 1.96 * se) * 1000) / 1000, ci_high: Math.round((est + 1.96 * se) * 1000) / 1000,
        prob_exceeds_threshold: Math.round(phi((Math.abs(est) - threshold) / se) * 1000) / 1000,
        series: daily.map((d) => ({ date: d.date, bias: d.bias })),
      })
    }
  }
  units.sort((a, b) => +b.flagged - +a.flagged || a.unit.localeCompare(b.unit) || a.metric.localeCompare(b.metric))
  return {
    method: 'cusum', days, thresholds: THRESHOLDS, pairs_total: pairs.length, units,
    caveat: 'Bias is analyser minus reference, so it includes the error of the reference method. A flag means check the calibration. It does not prove that the analyser is faulty.',
  }
}
