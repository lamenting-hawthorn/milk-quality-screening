// A small in-memory stand-in for apps/api. It answers the same paths with the same shapes
// and applies the same role rules, so the client code is identical in demo mode and live mode.
import type { Alert, AlertAction, AlertStatus, LabResult, Me, ReportOut, Role } from '../api/types'
import { buildDemoWorld, type DemoWorld } from './fixtures'
import type { FetchLike } from '../api/client'

export const DEMO_KEYS: Record<Role, string> = {
  union_qa: 'demo-key-union-qa',
  dcs_secretary: 'demo-key-secretary',
  lab: 'demo-key-lab',
  device: 'demo-key-device',
}

const TRANSITIONS: Record<AlertAction, Partial<Record<AlertStatus, AlertStatus>>> = {
  acknowledge: { open: 'acknowledged' },
  request_retest: { open: 'retest_pending', acknowledged: 'retest_pending' },
  lab_sample_taken: { open: 'lab_pending', acknowledged: 'lab_pending', retest_pending: 'lab_pending' },
  resolve: { open: 'resolved', acknowledged: 'resolved', retest_pending: 'resolved', lab_pending: 'resolved' },
  reopen: { resolved: 'open' },
}

function json(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } })
}
const fail = (status: number, detail: string) => json({ detail }, status)

export interface DemoBackend {
  fetch: FetchLike
  world: DemoWorld
}

export function createDemoBackend(now: Date = new Date(), latencyMs = 0): DemoBackend {
  const world = buildDemoWorld(now)
  const lag = () => (latencyMs > 0 ? new Promise((r) => setTimeout(r, latencyMs)) : Promise.resolve())

  function principal(key: string | null): { role: Role; societyId: string | null } | null {
    const role = (Object.keys(DEMO_KEYS) as Role[]).find((r) => DEMO_KEYS[r] === key)
    if (!role) return null
    return { role, societyId: role === 'dcs_secretary' || role === 'device' ? world.societies[0]!.id : null }
  }
  const inScope = (p: { societyId: string | null }, societyId: string) => p.societyId === null || p.societyId === societyId
  const scopeFilter = <T extends { society_id: string }>(p: { societyId: string | null }, rows: T[], q: URLSearchParams) => {
    const want = q.get('society_id')
    return rows.filter((r) => inScope(p, r.society_id) && (!want || p.societyId !== null || r.society_id === want))
  }

  const fetchImpl: FetchLike = async (input, init) => {
    await lag()
    const url = new URL(input, 'http://demo.invalid')
    const path = url.pathname
    const q = url.searchParams
    const method = (init?.method ?? 'GET').toUpperCase()
    const headers = new Headers(init?.headers)
    const p = principal(headers.get('X-API-Key'))
    if (!p) return fail(401, headers.get('X-API-Key') ? 'Invalid API key' : 'Missing X-API-Key')
    const needs = (...roles: Role[]) => (roles.includes(p.role) ? null : fail(403, `Role '${p.role}' may not do this`))
    const secOrQa = () => needs('device', 'dcs_secretary', 'union_qa')

    if (path === '/v1/me') {
      const soc = p.societyId ? world.societies.find((s) => s.id === p.societyId) : null
      const me: Me = { role: p.role, union_id: world.unionId, society_id: p.societyId, device_id: p.societyId ? world.devices[0]!.id : null, society_name: soc?.name ?? null }
      return json(me)
    }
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
      const body = JSON.parse(String(init?.body ?? '{}')) as { action: AlertAction; action_id: string; note?: string; resolution?: Alert['resolution']; sample_id?: string }
      if (body.action === 'reopen' && p.role !== 'union_qa') return fail(403, `Role '${p.role}' may not 'reopen'`)
      if (alert.events?.some((e) => e.id === body.action_id)) return json({ ...alert, idempotent_replay: true })
      const to = TRANSITIONS[body.action]?.[alert.status]
      if (!to) return fail(409, `Cannot '${body.action}' while alert is '${alert.status}'`)
      if (body.action === 'resolve' && !body.resolution) return fail(422, 'resolution is required to resolve an alert')
      if (body.action === 'lab_sample_taken') {
        const sid = body.sample_id || `S-${alert.day.replaceAll('-', '')}-${alert.id.slice(0, 6).toUpperCase()}`
        if (world.samples.some((s) => s.sample_id === sid)) return fail(409, 'sample_id already registered')
        const at = new Date().toISOString()
        world.samples.unshift({ id: `smp-${sid}`, sample_id: sid, society_id: alert.society_id, alert_id: alert.id, record_id: alert.record_id, taken_at: at })
        alert.sample_id = sid
      }
      const at = new Date().toISOString()
      alert.events = [...(alert.events ?? []), { id: body.action_id, action: body.action, from: alert.status, to, note: body.note ?? null, actor_role: p.role, at }]
      world.audit.unshift({ id: world.audit.length + 1, at, actor_role: p.role, action: `alert.${body.action}`, entity_type: 'alert', entity_id: alert.id, society_id: alert.society_id, detail: { from: alert.status, to, resolution: body.resolution ?? null } })
      alert.status = to
      alert.updated_at = at
      if (body.action === 'resolve') alert.resolution = body.resolution ?? null
      if (body.action === 'reopen') alert.resolution = null
      return json(alert)
    }
    if (path === '/v1/farmers') {
      const denied = needs('dcs_secretary', 'union_qa')
      if (denied) return denied
      // The real API also sends names and phone numbers. The sample data has none.
      return json(scopeFilter(p, world.farmers, q))
    }
    if (path === '/v1/collections') {
      const denied = secOrQa()
      if (denied) return denied
      let rows = scopeFilter(p, world.collections, q)
      for (const k of ['day', 'shift', 'farmer_code'] as const) if (q.get(k)) rows = rows.filter((r) => r[k] === q.get(k))
      rows = [...rows].sort((a, b) => (a.collected_at < b.collected_at ? -1 : 1))
      return json(rows.slice(-Number(q.get('limit') ?? 500)))
    }
    if (path === '/v1/collections/verify-chain') {
      const denied = secOrQa()
      if (denied) return denied
      const id = q.get('device_id') ?? world.devices[0]!.id
      const dev = world.devices.find((d) => d.id === id)
      if (!dev || !inScope(p, dev.society_id)) return fail(404, 'Not found')
      const recs = world.collections.filter((c) => c.device_id === id)
      const seqs = new Set(recs.map((r) => r.device_seq))
      const missing: number[] = []
      for (let s = Math.min(...seqs); s <= Math.max(...seqs); s++) if (!seqs.has(s)) missing.push(s)
      const problems = world.chainProblems[id] ?? []
      return json({ device_id: id, ok: problems.length === 0, records: recs.length, head_hash: recs[recs.length - 1]?.record_hash ?? '0'.repeat(64), problems, missing_device_seqs: missing })
    }
    if (path === '/v1/rapid-tests') {
      const denied = secOrQa()
      if (denied) return denied
      let rows = scopeFilter(p, world.rapidTests, q)
      if (q.get('alert_id')) rows = rows.filter((r) => r.alert_id === q.get('alert_id'))
      return json(rows)
    }
    if (/^\/v1\/rapid-tests\/[^/]+\/photo$/.test(path)) return fail(404, 'No photo in sample data')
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
      const body = JSON.parse(String(init?.body ?? '{}')) as LabResult
      const sample = world.samples.find((s) => s.sample_id === body.sample_id)
      if (!sample) return fail(404, 'Unknown sample_id')
      const id = `lab-${world.labResults.length + 1}`
      world.labResults.unshift({ ...body, id, society_id: sample.society_id })
      return json({ id, sample_id: body.sample_id }, 201)
    }
    if (path === '/v1/audit') {
      const denied = secOrQa()
      if (denied) return denied
      let rows = world.audit.filter((a) => a.society_id === null || inScope(p, a.society_id))
      if (q.get('entity_type')) rows = rows.filter((a) => a.entity_type === q.get('entity_type'))
      if (q.get('entity_id')) rows = rows.filter((a) => a.entity_id === q.get('entity_id'))
      return json(rows.slice(0, Number(q.get('limit') ?? 200)))
    }
    if (path.startsWith('/v1/reports/')) {
      const denied = needs('union_qa')
      if (denied) return denied
      const body = JSON.parse(String(init?.body ?? '{}')) as { provider: string; alert_id?: string; month?: string }
      if (body.provider !== 'template') return fail(403, `Provider '${body.provider}' is not enabled on this server (enabled: template)`)
      return json(demoReport(world, path.endsWith('/case') ? 'case' : 'monthly', body))
    }
    // Sample-data extras. The real API has no such paths. Live mode never calls them.
    if (path === '/demo/meta') return json({ unionName: world.unionName, societies: world.societies, devices: world.devices, routes: world.routes, drift: world.drift })
    return fail(404, 'Not found')
  }
  return { fetch: fetchImpl, world }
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
