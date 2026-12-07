// A small in-memory stand-in for apps/api. It answers the same paths with the same shapes (the generated types make
// the compiler check them) and applies the same role, scope and validation rules, so the client code is identical in
// sample mode and live mode. It has no path of its own: every path here exists in the real API.
import type {
  Alert,
  AlertAction,
  AlertStatus,
  Drift,
  Extraction,
  ExtractionField,
  Farmer,
  FarmerIn,
  Health,
  LabResultIn,
  Me,
  Receipt,
  ReferenceReading,
  ReferenceReadingIn,
  ReportOut,
  Role,
  RunDetail,
  RunSummary,
} from '../api/types'
import type { FetchLike } from '../api/client'
import * as analytics from './analytics'
import { buildDemoWorld, type DemoWorld } from './fixtures'
import { DEMO_KEYS } from './keys'

export { DEMO_KEYS }

const TRANSITIONS: Record<AlertAction, Partial<Record<AlertStatus, AlertStatus>>> = {
  acknowledge: { open: 'acknowledged' },
  request_retest: { open: 'retest_pending', acknowledged: 'retest_pending' },
  lab_sample_taken: { open: 'lab_pending', acknowledged: 'lab_pending', retest_pending: 'lab_pending' },
  resolve: { open: 'resolved', acknowledged: 'resolved', retest_pending: 'resolved', lab_pending: 'resolved' },
  reopen: { resolved: 'open' },
}
const REPORT_PROVIDERS = ['template']
const MAX_WORKBOOK_BYTES = 10 * 1024 * 1024
const MAX_PHOTO_BYTES = 5 * 1024 * 1024
const RESOLUTIONS = ['cleared_on_retest', 'confirmed_by_lab', 'normal_variation', 'instrument_or_process_issue', 'farmer_unreachable', 'inconclusive', 'other']

function json(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } })
}
const fail = (status: number, detail: string) => json({ detail }, status)
const inRange = (v: number | null | undefined, lo: number, hi: number) => v === null || v === undefined || (Number.isFinite(v) && v >= lo && v <= hi)

export interface DemoBackend {
  fetch: FetchLike
  world: DemoWorld
}

interface Principal {
  role: Role
  societyId: string | null
  deviceId: string | null
}

const RECEIPT_TEXT: Record<string, (r: { day: string; shift: string; qty: number; fat: number; snf: number; amt: number | null }) => string> = {
  en: (r) => `Milk receipt ${r.day} ${r.shift}: ${r.qty} L, fat ${r.fat}%, SNF ${r.snf}%${r.amt !== null ? `, amount Rs ${r.amt}` : ''}.`,
  hi: (r) => `दूध रसीद ${r.day} ${r.shift}: ${r.qty} लीटर, फैट ${r.fat}%, एसएनएफ ${r.snf}%${r.amt !== null ? `, राशि ₹${r.amt}` : ''}।`,
  gu: (r) => `દૂધ રસીદ ${r.day} ${r.shift}: ${r.qty} લિટર, ફેટ ${r.fat}%, એસએનએફ ${r.snf}%${r.amt !== null ? `, રકમ ₹${r.amt}` : ''}.`,
}

const field = (value: unknown, confidence: number, status: ExtractionField['status'], issues: string[] = [], raw: string | null = null): ExtractionField => ({
  value, raw_text: raw ?? (value === null ? null : String(value)), confidence, status, issues, bbox: null,
})

function demoPhoto(label: string): Blob {
  const svg = `<svg xmlns="http://www.w3.org/2000/svg" width="320" height="180" viewBox="0 0 320 180"><rect width="320" height="180" fill="#e8e6df"/><rect x="40" y="70" width="240" height="40" rx="6" fill="#f4f1ea" stroke="#8a867a"/><rect x="70" y="70" width="14" height="40" fill="#b84a5a"/><rect x="130" y="70" width="14" height="40" fill="#b84a5a" opacity=".35"/><text x="160" y="150" font-family="monospace" font-size="14" text-anchor="middle" fill="#55524a">${label}</text></svg>`
  return new Blob([svg], { type: 'image/svg+xml' })
}

export function createDemoBackend(now: Date = new Date(), latencyMs = 0): DemoBackend {
  const world = buildDemoWorld(now)
  const lag = () => (latencyMs > 0 ? new Promise((r) => setTimeout(r, latencyMs)) : Promise.resolve())
  const uploaded = new Map<string, { reads: number; detail: RunDetail }>()
  let auditSeq = world.audit.length

  function principal(key: string | null): Principal | null {
    const role = (Object.keys(DEMO_KEYS) as Role[]).find((r) => DEMO_KEYS[r] === key)
    if (!role) return null
    const bound = role === 'dcs_secretary' || role === 'device'
    return { role, societyId: bound ? world.societies[0]!.id : null, deviceId: bound ? world.devices[0]!.id : null }
  }
  const inScope = (p: Principal, societyId: string) => p.societyId === null || p.societyId === societyId
  const scopeFilter = <T extends { society_id: string }>(p: Principal, rows: T[], q: URLSearchParams) => {
    const want = q.get('society_id')
    return rows.filter((r) => inScope(p, r.society_id) && (!want || p.societyId !== null || r.society_id === want))
  }
  const record = (action: string, p: Principal, entityType: string, entityId: string | null, societyId: string | null, detail: Record<string, unknown>) => {
    world.audit.unshift({ id: ++auditSeq, at: new Date().toISOString(), actor_role: p.role, action, entity_type: entityType, entity_id: entityId, society_id: societyId, detail })
  }
  const today = () => analytics.todayOf(new Date())

  function runView(id: string): { summary: RunSummary; detail: RunDetail } | null {
    const done = world.runs.find((r) => r.summary.id === id)
    if (done) return done
    const up = uploaded.get(id)
    if (!up) return null
    const status = up.reads === 0 ? 'queued' : up.reads === 1 ? 'running' : 'done'
    up.reads += 1
    const now = new Date().toISOString()
    const detail: RunDetail = status === 'done' ? up.detail : { ...up.detail, status, finished_at: null, mode: null, rows_seen: null, accepted_rows: null, rejected_rows: null, review_case_count: null, review_cases: [], facility_clusters: [], route_clusters: [], common_mode_shifts: [], routes: [], societies: [], rejected: [], rejection_counts: {} }
    detail.status = status
    detail.started_at = status === 'queued' ? null : now
    if (status === 'done') detail.finished_at = now
    const { review_cases: _a, facility_clusters: _b, route_clusters: _c, common_mode_shifts: _d, routes: _e, societies: _f, rejected: _g, rejection_counts: _h, rejected_truncated: _i, methodology_version: _j, disclaimer: _k, ...summary } = detail
    return { summary, detail }
  }

  const fetchImpl: FetchLike = async (input, init) => {
    await lag()
    const url = new URL(input, 'http://demo.invalid')
    const path = url.pathname
    const q = url.searchParams
    const method = (init?.method ?? 'GET').toUpperCase()
    const headers = new Headers(init?.headers)
    if (path === '/healthz') return json({ ok: true, version: '0.2.0-sample', scorer: 'sample@1', decision_backend: 'rule' } satisfies Health)
    const p = principal(headers.get('X-API-Key'))
    if (!p) return fail(401, headers.get('X-API-Key') ? 'Invalid API key' : 'Missing X-API-Key')
    const needs = (...roles: Role[]) => (roles.includes(p.role) ? null : fail(403, `Role '${p.role}' may not do this`))
    const secOrQa = () => needs('device', 'dcs_secretary', 'union_qa')
    const body = <T,>() => JSON.parse(String(init?.body ?? '{}')) as T
    const days = (lo: number, hi: number, dflt: number) => {
      const raw = q.get('days')
      const n = raw === null ? dflt : Number(raw)
      return Number.isInteger(n) && n >= lo && n <= hi ? n : null
    }
    const asOf = () => q.get('as_of') ?? today()

    if (path === '/v1/me') {
      const soc = p.societyId ? world.societies.find((s) => s.id === p.societyId) : null
      const me: Me = { role: p.role, union_id: world.unionId, society_id: p.societyId, device_id: p.deviceId, society_name: soc?.name ?? null, enabled_report_providers: p.role === 'union_qa' ? REPORT_PROVIDERS : [] }
      return json(me)
    }

    // ---- cases
    if (path === '/v1/alerts' && method === 'GET') {
      const denied = secOrQa()
      if (denied) return denied
      const status = q.get('status')?.split(',')
      const rows = scopeFilter(p, world.alerts, q).filter((a) => (!q.get('day') || a.day === q.get('day')) && (!status || status.includes(a.status)))
      return json(rows.map(({ events: _events, ...a }) => a))
    }
    const alertMatch = path.match(/^\/v1\/alerts\/([^/]+)(\/actions)?$/)
    if (alertMatch) {
      const denied = secOrQa()
      if (denied) return denied
      const alert = world.alerts.find((a) => a.id === alertMatch[1])
      if (!alert || !inScope(p, alert.society_id)) return fail(404, 'Not found')
      if (!alertMatch[2]) return json(alert)
      const b = body<{ action: AlertAction; action_id: string; note?: string; resolution?: Alert['resolution']; sample_id?: string }>()
      if (!TRANSITIONS[b.action]) return fail(422, 'Input should be a valid action')
      if (b.resolution && !RESOLUTIONS.includes(b.resolution)) return fail(422, 'Input should be a valid resolution')
      if (b.action === 'reopen' && p.role !== 'union_qa') return fail(403, `Role '${p.role}' may not 'reopen'`)
      if (alert.events?.some((e) => e.id === b.action_id)) return json({ ...alert, idempotent_replay: true })
      const to = TRANSITIONS[b.action][alert.status]
      if (!to) return fail(409, `Cannot '${b.action}' while alert is '${alert.status}'`)
      if (b.action === 'resolve' && !b.resolution) return fail(422, 'resolution is required to resolve an alert')
      if (b.action === 'lab_sample_taken') {
        const sid = b.sample_id || `S-${alert.day.replaceAll('-', '')}-${alert.id.slice(0, 6).toUpperCase()}`
        if (world.samples.some((s) => s.sample_id === sid)) return fail(409, 'sample_id already registered')
        world.samples.unshift({ id: `smp-${sid}`, sample_id: sid, society_id: alert.society_id, alert_id: alert.id, record_id: alert.record_id, taken_at: new Date().toISOString() })
        alert.sample_id = sid
      }
      const at = new Date().toISOString()
      alert.events = [...(alert.events ?? []), { id: b.action_id, action: b.action, from: alert.status, to, note: b.note ?? null, actor_role: p.role, at }]
      record(`alert.${b.action}`, p, 'alert', alert.id, alert.society_id, { from: alert.status, to, resolution: b.resolution ?? null })
      alert.status = to
      alert.updated_at = at
      if (b.action === 'resolve') alert.resolution = b.resolution ?? null
      if (b.action === 'reopen') alert.resolution = null
      return json(alert)
    }

    // ---- dashboards
    if (path === '/v1/overview') {
      const denied = needs('union_qa')
      if (denied) return denied
      const d = days(1, 365, 30)
      return d === null ? fail(422, 'Input should be between 1 and 365') : json(analytics.overview(world, p, d, asOf()))
    }
    if (path === '/v1/societies') {
      const denied = needs('union_qa')
      if (denied) return denied
      const d = days(1, 365, 30)
      return d === null ? fail(422, 'Input should be between 1 and 365') : json(analytics.societies(world, p, d, asOf()))
    }
    if (path === '/v1/devices') {
      const denied = secOrQa()
      if (denied) return denied
      return json({ devices: analytics.devices(world, p) })
    }
    if (path === '/v1/drift') {
      const denied = needs('union_qa', 'lab')
      if (denied) return denied
      const d = days(7, 365, 90)
      if (d === null) return fail(422, 'Input should be between 7 and 365')
      const sid = q.get('society_id')
      if (sid && !world.societies.some((s) => s.id === sid)) return fail(404, 'Not found')
      const source = q.get('source') ?? 'lab'
      if (source !== 'lab' && source !== 'plant') return fail(422, "Input should be 'lab' or 'plant'")
      return json(analytics.drift(world, p, d, asOf(), sid, source) satisfies Drift)
    }

    // ---- farmers
    if (path === '/v1/farmers' && method === 'GET') {
      const denied = secOrQa()
      if (denied) return denied
      const rows: Farmer[] = scopeFilter(p, world.farmers, q).map((f) => ({ ...f, name: `Sample farmer ${f.code}`, phone: null, active: true }))
      return json(rows)
    }
    if (path === '/v1/farmers/codes') {
      const denied = secOrQa()
      if (denied) return denied
      return json(scopeFilter(p, world.farmers, q))
    }
    if (path === '/v1/farmers' && method === 'POST') {
      const denied = needs('dcs_secretary', 'union_qa')
      if (denied) return denied
      const b = body<FarmerIn>()
      if (!b.code || b.code.length > 32 || !b.name || b.name.length > 200) return fail(422, 'code and name are required')
      if (b.language && !['en', 'hi', 'gu'].includes(b.language)) return fail(422, "Input should be 'en', 'hi' or 'gu'")
      const societyId = p.societyId ?? b.society_id
      if (!societyId || !world.societies.some((s) => s.id === societyId)) return fail(422, 'society_id required and must belong to your union')
      if (world.farmers.some((f) => f.society_id === societyId && f.code === b.code)) return fail(409, 'Farmer code already exists in this society')
      const farmer = { id: `far-new-${world.farmers.length + 1}`, society_id: societyId, code: b.code, language: b.language ?? 'en', notify_consent: b.notify_consent ?? false }
      world.farmers.push(farmer)
      record('farmer.create', p, 'farmer', farmer.id, societyId, { code: b.code })
      const out: Farmer = { ...farmer, name: b.name, phone: b.phone ?? null, active: true }
      return json(out, 201)
    }

    // ---- collections
    if (path === '/v1/collections') {
      const denied = secOrQa()
      if (denied) return denied
      let rows = scopeFilter(p, world.collections, q)
      for (const k of ['day', 'shift', 'farmer_code'] as const) if (q.get(k)) rows = rows.filter((r) => r[k] === q.get(k))
      const limit = Number(q.get('limit') ?? 500)
      if (!Number.isInteger(limit) || limit > 2000) return fail(422, 'Input should be less than or equal to 2000')
      // The limit keeps the NEWEST rows. The reply is oldest first.
      const newest = [...rows].sort((a, b) => (a.collected_at === b.collected_at ? b.device_seq - a.device_seq : a.collected_at < b.collected_at ? 1 : -1)).slice(0, limit)
      return json(newest.reverse())
    }
    if (path === '/v1/collections/verify-chain') {
      const denied = secOrQa()
      if (denied) return denied
      const id = q.get('device_id') ?? p.deviceId
      if (!id) return fail(422, 'device_id required')
      const dev = world.devices.find((d) => d.id === id)
      if (!dev || !inScope(p, dev.society_id)) return fail(404, 'Not found')
      const recs = world.collections.filter((c) => c.device_id === id)
      const problems = world.chainProblems[id] ?? []
      return json({ device_id: id, ok: problems.length === 0, records: recs.length, head_hash: recs[recs.length - 1]?.record_hash ?? '0'.repeat(64), problems, missing_device_seqs: analytics.missingSeqs(recs) })
    }

    // ---- rapid tests, samples, lab results, reference readings
    if (path === '/v1/rapid-tests') {
      const denied = secOrQa()
      if (denied) return denied
      let rows = scopeFilter(p, world.rapidTests, q)
      if (q.get('alert_id')) rows = rows.filter((r) => r.alert_id === q.get('alert_id'))
      return json(rows)
    }
    const photo = path.match(/^\/v1\/rapid-tests\/([^/]+)\/photo$/)
    if (photo) {
      const denied = secOrQa()
      if (denied) return denied
      const t = world.rapidTests.find((r) => r.id === photo[1])
      if (!t || !inScope(p, t.society_id)) return fail(404, 'Not found')
      if (!t.has_photo) return fail(404, 'No photo')
      return new Response(demoPhoto(`${t.analyte} strip ${t.kit_lot ?? ''}`), { status: 200, headers: { 'Content-Type': 'image/svg+xml', 'X-Content-Type-Options': 'nosniff' } })
    }
    if (path === '/v1/samples') {
      const denied = needs('union_qa', 'lab', 'dcs_secretary', 'device')
      if (denied) return denied
      return json(scopeFilter(p, world.samples, q))
    }
    if (path === '/v1/lab-results' && method === 'GET') {
      const denied = needs('union_qa', 'lab', 'dcs_secretary', 'device')
      if (denied) return denied
      let rows = scopeFilter(p, world.labResults, q)
      if (q.get('sample_id')) rows = rows.filter((r) => r.sample_id === q.get('sample_id'))
      return json(rows)
    }
    if (path === '/v1/lab-results' && method === 'POST') {
      const denied = needs('lab')
      if (denied) return denied
      const b = body<LabResultIn>()
      if (!b.test || b.test.length > 60 || !['within_limits', 'outside_limits', 'inconclusive'].includes(b.outcome) || Number.isNaN(Date.parse(b.reported_at))) return fail(422, 'test, outcome and reported_at are required')
      const sample = world.samples.find((s) => s.sample_id === b.sample_id)
      if (!sample) return fail(404, 'Unknown sample_id')
      if (b.id) {
        const prior = world.labResults.find((r) => r.id === b.id)
        if (prior) return prior.sample_id === sample.sample_id ? json({ id: prior.id, sample_id: prior.sample_id, duplicate: true }, 201) : fail(409, 'id_unavailable')
      }
      const id = b.id ?? `lab-${world.labResults.length + 1}`
      world.labResults.unshift({ id, sample_id: b.sample_id, society_id: sample.society_id, test: b.test, method: b.method ?? null, value: b.value ?? null, unit: b.unit ?? null, outcome: b.outcome, reported_at: b.reported_at, lab_ref: b.lab_ref ?? null, note: b.note ?? null })
      record('lab_result.create', p, 'lab_result', id, sample.society_id, { sample_id: sample.sample_id, test: b.test, outcome: b.outcome })
      return json({ id, sample_id: b.sample_id }, 201)
    }
    if (path === '/v1/reference-readings' && method === 'GET') {
      const denied = needs('union_qa', 'lab')
      if (denied) return denied
      const limit = Number(q.get('limit') ?? 100)
      if (!Number.isInteger(limit) || limit < 1 || limit > 500) return fail(422, 'Input should be between 1 and 500')
      return json([...world.referenceReadings].sort((a, b) => (a.day < b.day ? 1 : -1)).slice(0, limit))
    }
    if (path === '/v1/reference-readings' && method === 'POST') {
      const denied = needs('lab')
      if (denied) return denied
      const b = body<ReferenceReadingIn>()
      if (!b.society_code || !b.farmer_code || !/^\d{4}-\d{2}-\d{2}$/.test(b.day ?? '') || !['AM', 'PM'].includes(b.shift) || !['lab', 'plant', undefined].includes(b.source)) return fail(422, 'society_code, farmer_code, day and shift are required')
      if (!inRange(b.ref_fat_pct, 0, 15) || !inRange(b.ref_snf_pct, 0, 15)) return fail(422, 'Input should be between 0 and 15')
      if ((b.ref_fat_pct ?? null) === null && (b.ref_snf_pct ?? null) === null) return fail(422, 'Give ref_fat_pct, ref_snf_pct or both')
      const soc = world.societies.find((s) => s.code === b.society_code)
      if (!soc) return fail(404, 'Unknown society_code')
      const recs = world.collections.filter((c) => c.society_id === soc.id && c.farmer_code === b.farmer_code && c.day === b.day && c.shift === b.shift)
      if (recs.length === 0) return fail(404, 'No collection record matches that society, farmer, day and shift')
      const rec = recs[0]!
      if (b.id) {
        const prior = world.referenceReadings.find((r) => r.id === b.id)
        if (prior) return prior.record_id === rec.id ? json({ ...prior, duplicate: true }, 201) : fail(409, 'id_unavailable')
      }
      const source = b.source ?? 'lab'
      if (world.referenceReadings.some((r) => r.record_id === rec.id && r.source === source)) return fail(409, 'This record already has a reference reading from this source')
      const row: ReferenceReading = { id: b.id ?? `ref-new-${world.referenceReadings.length + 1}`, society_id: soc.id, society_code: soc.code, record_id: rec.id, day: rec.day, source, ref_fat_pct: b.ref_fat_pct ?? null, ref_snf_pct: b.ref_snf_pct ?? null, lab_ref: b.lab_ref ?? null, duplicate: null }
      world.referenceReadings.push(row)
      record('reference_reading.create', p, 'reference_reading', row.id, soc.id, { source })
      return json(row, 201)
    }

    // ---- photo extraction (proposals only; nothing is saved)
    if (path === '/v1/extractions' && method === 'POST') {
      const denied = needs('device', 'dcs_secretary', 'lab')
      if (denied) return denied
      const form = init?.body instanceof FormData ? init.body : null
      const file = form?.get('photo')
      if (!(file instanceof Blob)) return fail(422, 'Field required: photo')
      if (file.size > MAX_PHOTO_BYTES) return fail(413, 'The photo is larger than 5 MiB')
      const kind = String(form?.get('doc_type') ?? 'auto')
      return json(demoExtraction(world, kind))
    }

    // ---- receipts
    if (path === '/v1/receipts' && method === 'GET') {
      const denied = secOrQa()
      if (denied) return denied
      const day = q.get('day')
      const code = q.get('farmer_code')
      if (!day || !code) return fail(422, 'day and farmer_code are required')
      const recs = world.collections.filter((c) => inScope(p, c.society_id) && c.day === day && c.farmer_code === code).sort((a, b) => (a.collected_at < b.collected_at ? -1 : 1))
      const lang = q.get('lang')
      if (lang && !RECEIPT_TEXT[lang]) return fail(422, "lang must be one of ('en', 'hi', 'gu')")
      return json(recs.map((r) => receiptOf(world, r.id, lang)!))
    }
    const rc = path.match(/^\/v1\/receipts\/([^/]+)(\/send)?$/)
    if (rc) {
      const send = !!rc[2]
      const denied = send ? needs('device', 'dcs_secretary') : secOrQa()
      if (denied) return denied
      const rec = world.collections.find((c) => c.id === rc[1])
      if (!rec || !inScope(p, rec.society_id)) return fail(404, 'Not found')
      const lang = q.get('lang')
      if (lang && !RECEIPT_TEXT[lang]) return fail(422, "lang must be one of ('en', 'hi', 'gu')")
      const r = receiptOf(world, rec.id, lang)!
      if (!send) return json(r)
      const farmer = world.farmers.find((f) => f.society_id === rec.society_id && f.code === rec.farmer_code)!
      if (!farmer.notify_consent) return fail(409, 'Farmer has no recorded notification consent / phone number')
      record('receipt.send', p, 'collection_record', rec.id, rec.society_id, { channel: q.get('channel') ?? 'sms', status: 'stubbed_not_sent' })
      return json({ ...r, status: 'stubbed_not_sent' })
    }

    // ---- audit
    if (path === '/v1/audit') {
      const denied = secOrQa()
      if (denied) return denied
      let rows = world.audit.filter((a) => a.society_id === null || inScope(p, a.society_id))
      if (q.get('entity_type')) rows = rows.filter((a) => a.entity_type === q.get('entity_type'))
      if (q.get('entity_id')) rows = rows.filter((a) => a.entity_id === q.get('entity_id'))
      return json(rows.slice(0, Number(q.get('limit') ?? 200)))
    }

    // ---- reports
    if (path === '/v1/reports/case' || path === '/v1/reports/monthly') {
      const denied = needs('union_qa')
      if (denied) return denied
      const b = body<{ provider?: string; alert_id?: string; month?: string }>()
      const type = path.endsWith('/case') ? 'case' : 'monthly'
      if (type === 'monthly' && !/^\d{4}-(0[1-9]|1[0-2])$/.test(b.month ?? '')) return fail(422, "String should match pattern '^\\d{4}-(0[1-9]|1[0-2])$'")
      if (type === 'case' && !b.alert_id) return fail(422, 'alert_id is required')
      const provider = b.provider ?? 'template'
      if (!REPORT_PROVIDERS.includes(provider)) return fail(403, `Provider '${provider}' is not enabled on this server (enabled: ${REPORT_PROVIDERS.join(', ')})`)
      if (type === 'case' && !world.alerts.some((a) => a.id === b.alert_id)) return fail(404, 'Not found')
      return json(demoReport(world, type, b))
    }

    // ---- screening runs
    if (path === '/v1/screening-runs' && method === 'GET') {
      const denied = needs('union_qa')
      if (denied) return denied
      const all = [...world.runs.map((r) => r.summary), ...[...uploaded.keys()].map((id) => runView(id)!.summary)]
      return json({ runs: all.sort((a, b) => (a.created_at < b.created_at ? 1 : -1)) })
    }
    if (path === '/v1/screening-runs' && method === 'POST') {
      const denied = needs('union_qa')
      if (denied) return denied
      const form = init?.body instanceof FormData ? init.body : null
      const file = form?.get('file')
      if (!(file instanceof File)) return fail(422, 'Field required: file')
      return startRun(file)
    }
    const runMatch = path.match(/^\/v1\/screening-runs\/([^/]+)$/)
    if (runMatch) {
      const denied = needs('union_qa')
      if (denied) return denied
      const run = runView(runMatch[1]!)
      return run ? json(run.detail) : fail(404, 'Not found')
    }
    return fail(404, 'Not found')
  }

  async function startRun(file: File): Promise<Response> {
    const name = file.name.split(/[\\/]/).pop()!
    if (!name.toLowerCase().endsWith('.xlsx')) return fail(415, 'The workbook must be an .xlsx file')
    if (file.size > MAX_WORKBOOK_BYTES) return fail(413, 'The workbook is larger than 10 MiB')
    const magic = new TextDecoder('latin1').decode(await file.slice(0, 2).arrayBuffer())
    if (magic !== 'PK') return fail(415, 'The file is not an .xlsx workbook')
    const m = name.match(/month of ([A-Za-z]+) (\d{4})/i)
    const monthIndex = m ? ['january', 'february', 'march', 'april', 'may', 'june', 'july', 'august', 'september', 'october', 'november', 'december'].indexOf(m[1]!.toLowerCase()) : -1
    if (!m || monthIndex < 0) return fail(422, "The file name must include 'month of <Month> <Year>', for example 'FacilityAlpha milk collection for the month of April 2026.xlsx'")
    const facility = name.split(/[\s_]/)[0]!
    if (!/^[A-Za-z0-9_.-]{1,40}$/.test(facility)) return fail(422, 'The first word of the file name must be a facility name (letters, digits, - _ .)')
    const all = [...world.runs.map((r) => r.summary), ...[...uploaded.keys()].map((id) => runView(id)!.summary)]
    if (all.some((r) => r.status === 'queued' || r.status === 'running')) return fail(409, 'Another run for this union is still in progress')
    const year = Number(m[2])
    if (all.some((r) => r.facility === facility && r.file_year === year && r.file_month === monthIndex + 1 && r.status === 'done')) return fail(409, 'This facility and month were already screened')
    const template = world.runs[world.runs.length - 1]!.detail
    const id = `run-up-${uploaded.size + 1}`
    const created = new Date().toISOString()
    const history = all.filter((r) => r.status === 'done').length
    const detection = history >= 3
    const detail: RunDetail = {
      ...template, id, status: 'done', filename: name, facility, file_year: year, file_month: monthIndex + 1, size_bytes: file.size, created_at: created, started_at: created, finished_at: created,
      mode: detection ? 'detection' : 'seed_only', review_case_count: detection ? (template.review_cases ?? []).length : 0,
      review_cases: detection ? template.review_cases : [], facility_clusters: detection ? template.facility_clusters : [], route_clusters: detection ? template.route_clusters : [], common_mode_shifts: detection ? template.common_mode_shifts : [],
    }
    uploaded.set(id, { reads: 0, detail })
    const view = runView(id)!
    return json(view.summary, 202)
  }

  return { fetch: fetchImpl, world }
}

function receiptOf(world: DemoWorld, recordId: string, lang: string | null): Receipt | null {
  const rec = world.collections.find((c) => c.id === recordId)
  if (!rec) return null
  const farmer = world.farmers.find((f) => f.society_id === rec.society_id && f.code === rec.farmer_code)!
  const use = lang ?? farmer.language
  const text = RECEIPT_TEXT[use]!({ day: rec.day, shift: rec.shift, qty: rec.quantity_l, fat: rec.fat_pct, snf: rec.snf_pct, amt: rec.amount_inr })
  return { record_id: rec.id, farmer_code: rec.farmer_code, lang: use, text, chars: text.length, sms_segments_estimate: Math.ceil(text.length / (use === 'en' ? 160 : 70)), translation_review: use === 'en' ? 'reviewed' : 'draft_not_reviewed' }
}

/** A fixed proposal that looks like a real one: one clean row, and rows with flagged fields. */
function demoExtraction(world: DemoWorld, kind: string): Extraction {
  const waiting = world.samples.filter((s) => !world.labResults.some((r) => r.sample_id === s.sample_id))
  const sid = waiting[0]?.sample_id ?? 'S-DEMO-0001'
  const base = { schema_version: 1, status: 'proposed', requires_confirmation: true, disclaimer: 'Proposed values from a photo. A person must check each one. Not a laboratory report.', backend: 'sample', ocr_latency_ms: 0, photo_sha256: 'a'.repeat(64), meta: {}, summary: null, review_fields: [] }
  if (kind === 'receipt' || kind === 'register' || kind === 'label') {
    return { ...base, doc_type: kind, proposed: {}, fields: { farmer_id: field('F-0100', 0.9, 'ok'), quantity_l: field(12.5, 0.62, 'review', ['low_confidence']), fat_pct: field(4.2, 0.95, 'ok'), snf_pct: field(8.6, 0.94, 'ok') }, rows: [], warnings: [] }
  }
  const date = new Date().toISOString().slice(0, 10)
  const row = (test: string, result: number | string, unit: string | null, method: string | null, status: ExtractionField['status'], rIssues: string[] = [], conf = 0.93) => ({
    sample_id: field(sid, 0.97, 'ok'),
    test: field(test, conf, rIssues.includes('unrecognised_test_name') ? 'review' : 'ok', rIssues.filter((i) => i === 'unrecognised_test_name')),
    result: field(result, status === 'ok' ? conf : 0.58, status, status === 'ok' ? [] : rIssues.filter((i) => i !== 'unrecognised_test_name')),
    unit: field(unit, 0.9, unit ? 'ok' : 'missing'),
    method: field(method, 0.8, method ? 'review' : 'missing', method ? ['free_text_unverified'] : []),
    date: field(date, 0.9, 'ok'),
  })
  return {
    ...base, doc_type: 'lab_result', proposed: {}, fields: { sample_id: field(sid, 0.97, 'ok'), date: field(date, 0.9, 'ok') },
    rows: [row('Added water (freezing point)', -0.512, '°C', 'Cryoscope', 'ok'), row('Urea', 36.9, 'mg/100mL', null, 'review', ['low_confidence']), row('Starch test', 'negative', null, 'Iodine', 'ok', ['unrecognised_test_name'])],
    warnings: [],
  }
}

function demoReport(world: DemoWorld, type: 'case' | 'monthly', body: { alert_id?: string; month?: string }): ReportOut {
  const total = world.alerts.length
  const open = world.alerts.filter((a) => a.status !== 'resolved').length
  const alert = world.alerts.find((a) => a.id === body.alert_id)
  const facts = type === 'case' && alert
    ? [
        { id: `case_${alert.id.slice(0, 10)}_date`, label: 'Case date', value: alert.day, unit: null, source: `case:${alert.id}`, display: alert.day },
        { id: `case_${alert.id.slice(0, 10)}_score`, label: 'Engine score', value: alert.score, unit: null, source: `case:${alert.id}`, display: alert.score.toFixed(2) },
        { id: `case_${alert.id.slice(0, 10)}_status`, label: 'Status', value: alert.status, unit: null, source: `case:${alert.id}`, display: alert.status.replace('_', ' ') },
      ]
    : [
        { id: 'cases_total_count', label: 'Cases in the month', value: total, unit: 'cases', source: 'api:alerts', display: String(total) },
        { id: 'cases_open_count', label: 'Cases still open', value: open, unit: 'cases', source: 'api:alerts', display: String(open) },
        { id: 'lab_results_count', label: 'Lab results reported', value: world.labResults.length, unit: 'results', source: 'api:lab-results', display: String(world.labResults.length) },
      ]
  const f = (i: number) => facts[i]!.display
  const markdown = type === 'case'
    ? `# Case summary\n\n> A screening signal is not proof. This summary does not change payment or reject milk.\n\n## Summary\n\nThe case dated ${f(0)} has an engine score of ${f(1)} and the status **${f(2)}**.\n\n## Follow-up\n\n- Repeat the reading on the society analyser.\n- Take a lab sample if the repeat reading is also unusual.\n\n## Appendix: fact sources\n\n| Fact | Value | Source |\n|---|---|---|\n${facts.map((x) => `| ${x.id} | ${x.display} | ${x.source} |`).join('\n')}\n`
    : `# Monthly screening report: ${body.month ?? ''}\n\n> A screening signal is not proof. Nothing in this report rejects milk or changes a payment.\n\n## Key numbers\n\n| Measure | Value |\n|---|---|\n| Cases in the month | ${f(0)} |\n| Cases still open | ${f(1)} |\n| Lab results reported | ${f(2)} |\n\n## Open items\n\n${f(1)} cases need a decision from a person in the union.\n\n## Appendix: fact sources\n\n| Fact | Value | Source |\n|---|---|---|\n${facts.map((x) => `| ${x.id} | ${x.display} | ${x.source} |`).join('\n')}\n`
  return {
    report_type: type, lang: 'en', title: type === 'case' ? 'Case summary' : `Monthly screening report ${body.month ?? ''}`, markdown, review_status: 'template',
    provenance: { provider: 'template', model: null, mode: 'template', attempts: 0, fallback_reason: null, data_leaves_host: false, report_type: type },
    facts_used: facts,
  }
}
