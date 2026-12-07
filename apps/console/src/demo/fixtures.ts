// Synthetic sample data for demo mode. It holds no real farmer, society or union.
// All farmer references are pseudonymous codes. The data is the same on each run.
import type {
  Alert,
  AlertEventOut,
  AlertStatus,
  AuditEntry,
  CollectionRecord,
  DecisionLayer,
  FarmerRef,
  LabResult,
  MilkClass,
  NextAction,
  RapidTest,
  Resolution,
  ReferenceReading,
  RunDetail,
  RunSummary,
  Sample,
  Severity,
} from '../api/types'

/** A society of the sample union. The API fields (rates, counts) are computed from the rows, as the real API does. */
export interface DemoSociety {
  id: string
  code: string
  name: string
  milk_class: MilkClass
  analyser: string
  vehicle: string
}
export interface DemoDevice {
  id: string
  label: string
  society_id: string
}
export interface DemoRun {
  summary: RunSummary
  detail: RunDetail
}

export interface DemoWorld {
  unionId: string
  unionName: string
  societies: DemoSociety[]
  devices: DemoDevice[]
  farmers: FarmerRef[]
  alerts: Alert[]
  collections: CollectionRecord[]
  rapidTests: RapidTest[]
  samples: Sample[]
  labResults: LabResult[]
  audit: AuditEntry[]
  referenceReadings: ReferenceReading[]
  runs: DemoRun[]
  chainProblems: Record<string, { chain_index: number; id: string; problem: string }[]>
}

function mulberry32(seed: number) {
  let a = seed
  return () => {
    a |= 0
    a = (a + 0x6d2b79f5) | 0
    let t = Math.imul(a ^ (a >>> 15), 1 | a)
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296
  }
}

export function isoDay(base: Date, offsetDays: number): string {
  const d = new Date(Date.UTC(base.getUTCFullYear(), base.getUTCMonth(), base.getUTCDate() + offsetDays))
  return d.toISOString().slice(0, 10)
}

const CLASS_BASE: Record<MilkClass, { fat: number; snf: number; clr: number; qty: number }> = {
  cow: { fat: 4.1, snf: 8.5, clr: 27.5, qty: 6 },
  buffalo: { fat: 6.6, snf: 9.2, clr: 30.5, qty: 5 },
  mixed: { fat: 5.2, snf: 8.8, clr: 28.8, qty: 5.5 },
}

const SOCIETY_SEED: { code: string; name: string; cls: MilkClass; route: string }[] = [
  { code: 'DCS-1041', name: 'Society 1041', cls: 'buffalo', route: 'R-03' },
  { code: 'DCS-1042', name: 'Society 1042', cls: 'buffalo', route: 'R-03' },
  { code: 'DCS-1057', name: 'Society 1057', cls: 'mixed', route: 'R-03' },
  { code: 'DCS-1103', name: 'Society 1103', cls: 'cow', route: 'R-07' },
  { code: 'DCS-1108', name: 'Society 1108', cls: 'cow', route: 'R-07' },
  { code: 'DCS-1215', name: 'Society 1215', cls: 'mixed', route: 'R-11' },
  { code: 'DCS-1219', name: 'Society 1219', cls: 'buffalo', route: 'R-11' },
  { code: 'DCS-1302', name: 'Society 1302', cls: 'cow', route: 'R-11' },
]

const CODE_SETS: string[][] = [
  ['LOW_FAT_AND_SNF'],
  ['LOW_FAT_AND_SNF', 'LOW_CLR'],
  ['LOW_FAT_AND_SNF', 'PERSISTENT'],
  ['LOW_FAT_AND_SNF', 'VOLUME_UP'],
  ['LOW_FAT_SNF_NOT_LOW'],
  ['LOW_SNF'],
  ['LOW_SNF', 'LOW_CLR'],
  ['COMBINED_PATTERN'],
  ['LOW_FAT_AND_SNF', 'PERSISTENT', 'LOW_CLR'],
  ['LOW_FAT_SNF_NOT_LOW', 'SOCIETY_SHIFT_ACTIVE'],
  ['LOW_FAT_AND_SNF', 'COLD_START'],
]

const RESOLUTIONS: Resolution[] = [
  'confirmed_by_lab',
  'cleared_on_retest',
  'normal_variation',
  'instrument_or_process_issue',
  'cleared_on_retest',
  'confirmed_by_lab',
  'inconclusive',
  'farmer_unreachable',
]

const pad = (n: number, w = 4) => String(n).padStart(w, '0')
const hex = (rnd: () => number, n: number) =>
  Array.from({ length: n }, () => Math.floor(rnd() * 16).toString(16)).join('')
const uuid = (rnd: () => number) =>
  `${hex(rnd, 8)}-${hex(rnd, 4)}-4${hex(rnd, 3)}-a${hex(rnd, 3)}-${hex(rnd, 12)}`

export function buildDemoWorld(now: Date = new Date()): DemoWorld {
  const rnd = mulberry32(20261207)
  const unionId = 'demo-union'
  const societies: DemoSociety[] = SOCIETY_SEED.map((s, i) => ({
    id: `soc-${i + 1}`,
    code: s.code,
    name: s.name,
    milk_class: s.cls,
    analyser: `AMCU-${17 + i * 3}`,
    vehicle: s.route,
  }))
  const devices: DemoDevice[] = societies.map((s) => ({ id: `dev-${s.id.slice(4)}`, label: `${s.code} collection tablet`, society_id: s.id }))

  // Farmers who carry alerts, 6 per society.
  const farmers: FarmerRef[] = []
  const LANGS = ['en', 'hi', 'gu'] as const
  societies.forEach((s, si) => {
    for (let k = 0; k < 6; k++) farmers.push({ id: `far-${si + 1}-${k + 1}`, society_id: s.id, code: `F-${pad(100 + si * 37 + k * 11)}`, language: LANGS[(si + k) % 3]!, notify_consent: k % 2 === 0 })
  })

  // Collections for 45 days, both shifts, for each of these farmers.
  const collections: CollectionRecord[] = []
  const seqByDevice = new Map<string, number>()
  const chainProblems: DemoWorld['chainProblems'] = {}
  const dayList = Array.from({ length: 100 }, (_, i) => isoDay(now, i - 99))
  const farmerBase = new Map<string, { fat: number; snf: number; clr: number; qty: number }>()
  for (const f of farmers) {
    const soc = societies.find((s) => s.id === f.society_id)!
    const b = CLASS_BASE[soc.milk_class]
    farmerBase.set(f.id, {
      fat: b.fat * (0.92 + rnd() * 0.16),
      snf: b.snf * (0.97 + rnd() * 0.06),
      clr: b.clr * (0.97 + rnd() * 0.06),
      qty: b.qty * (0.6 + rnd() * 0.9),
    })
  }
  const recordIndex = new Map<string, CollectionRecord>()
  for (const day of dayList) {
    for (const shift of ['AM', 'PM'] as const) {
      for (const f of farmers) {
        const soc = societies.find((s) => s.id === f.society_id)!
        const dev = devices.find((d) => d.society_id === soc.id)!
        const b = farmerBase.get(f.id)!
        const seq = (seqByDevice.get(dev.id) ?? 0) + 1
        seqByDevice.set(dev.id, seq)
        const noise = () => (rnd() - 0.5) * 2
        const sm = shift === 'PM' ? 0.97 : 1
        const rec: CollectionRecord = {
          id: uuid(rnd),
          society_id: soc.id,
          device_id: dev.id,
          farmer_code: f.code,
          shift,
          collected_at: `${day}T${shift === 'AM' ? '06:' : '17:'}${pad(Math.floor(rnd() * 59), 2)}:00Z`,
          day,
          device_seq: seq,
          quantity_l: +(b.qty * (1 + noise() * 0.1) * sm).toFixed(1),
          fat_pct: +(b.fat * (1 + noise() * 0.025) * sm).toFixed(2),
          snf_pct: +(b.snf * (1 + noise() * 0.012)).toFixed(2),
          clr: +(b.clr * (1 + noise() * 0.012)).toFixed(1),
          amount_inr: null,
          source: 'amcu',
          chain_index: seq - 1,
          record_hash: hex(rnd, 64),
          received_at: `${day}T${shift === 'AM' ? '08:' : '19:'}${pad(Math.floor(rnd() * 59), 2)}:00Z`,
        }
        collections.push(rec)
        recordIndex.set(`${f.id}|${day}|${shift}`, rec)
      }
    }
  }

  // Alerts: spread over 30 days, weighted to recent days.
  const alerts: Alert[] = []
  const events = new Map<string, AlertEventOut[]>()
  const audit: AuditEntry[] = []
  const rapidTests: RapidTest[] = []
  const samples: Sample[] = []
  const labResults: LabResult[] = []
  const usedKeys = new Set<string>()
  let auditId = 1
  const addAudit = (at: string, role: AuditEntry['actor_role'], action: string, entityId: string | null, societyId: string, detail: Record<string, unknown>) =>
    audit.push({ id: auditId++, at, actor_role: role, action, entity_type: action.startsWith('alert') ? 'alert' : action.startsWith('lab') ? 'lab_result' : action.startsWith('sample') ? 'sample' : 'rapid_test', entity_id: entityId, society_id: societyId, detail })

  const total = 104
  for (let n = 0; n < total; n++) {
    const f = farmers[Math.floor(rnd() * farmers.length)]!
    const ageDays = Math.min(29, Math.floor(Math.pow(rnd(), 1.7) * 30))
    const day = isoDay(now, -ageDays)
    const shift = rnd() < 0.55 ? 'AM' : 'PM'
    const key = `${f.id}|${day}|${shift}`
    if (usedKeys.has(key)) continue
    usedKeys.add(key)
    const rec = recordIndex.get(key)
    if (!rec) continue
    const codes = CODE_SETS[Math.floor(rnd() * CODE_SETS.length)]!
    const depth = 0.04 + rnd() * 0.11
    const fatDev = codes.includes('LOW_SNF') && !codes.includes('LOW_FAT_AND_SNF') ? -0.01 - rnd() * 0.01 : -depth
    const snfDev = codes.includes('LOW_FAT_SNF_NOT_LOW') ? 0.005 : -depth * 0.7
    const clrDev = codes.includes('LOW_CLR') ? -depth * 0.55 : -depth * 0.2
    const volDev = codes.includes('VOLUME_UP') ? 0.07 + rnd() * 0.08 : (rnd() - 0.5) * 0.06
    const base = farmerBase.get(f.id)!
    rec.fat_pct = +(base.fat * (1 + fatDev)).toFixed(2)
    rec.snf_pct = +(base.snf * (1 + snfDev)).toFixed(2)
    rec.clr = +(base.clr * (1 + clrDev)).toFixed(1)
    rec.quantity_l = +(base.qty * (1 + volDev)).toFixed(1)

    const score = +(1 + depth * 9 + (codes.includes('PERSISTENT') ? 0.5 : 0) + rnd() * 0.4).toFixed(2)
    const enginePriority = Math.min(5, score >= 2.3 ? 5 : score >= 2.0 ? 4 : score >= 1.7 ? 3 : 2) + (codes.includes('PERSISTENT') && score < 2.0 ? 1 : 0)
    const engineP = Math.min(5, enginePriority)
    const engineAction: NextAction = score >= 1.8 || codes.includes('PERSISTENT') ? 'lab_sample' : 're_test'
    const escalate = rnd() < 0.18
    const lowered = !escalate && rnd() < 0.25 && engineP > 1
    const priority = lowered ? Math.max(1, engineP - 1) : engineP
    const decision: DecisionLayer = {
      priority,
      next_action: lowered && engineAction === 'lab_sample' && rnd() < 0.5 ? 're_test' : engineAction,
      confidence: escalate ? +(0.28 + rnd() * 0.3).toFixed(2) : +(0.72 + rnd() * 0.27).toFixed(2),
      escalate_to_human: escalate,
      lowered,
      engine_priority: engineP,
      engine_next_action: engineAction,
      backend: 'rule',
      model_version: 'rule-v1',
      degraded: n % 17 === 0,
      notes: escalate ? ['low_confidence'] : lowered ? ['priority_lowered_by_one'] : [],
      policy_version: 'decision-policy-v1',
      rescore_pending: n % 29 === 0 ? true : undefined,
    }
    const severity: Severity = engineAction === 'lab_sample' ? 'review' : 'watch'
    const createdAt = `${day}T${shift === 'AM' ? '08:' : '19:'}30:00Z`

    // Older cases are more likely to be resolved.
    const r = rnd()
    let status: AlertStatus
    if (ageDays > 12) status = r < 0.82 ? 'resolved' : r < 0.9 ? 'lab_pending' : 'acknowledged'
    else if (ageDays > 5) status = r < 0.4 ? 'resolved' : r < 0.55 ? 'lab_pending' : r < 0.7 ? 'retest_pending' : r < 0.82 ? 'acknowledged' : 'open'
    else status = r < 0.12 ? 'resolved' : r < 0.2 ? 'lab_pending' : r < 0.36 ? 'retest_pending' : r < 0.5 ? 'acknowledged' : 'open'

    const id = uuid(rnd)
    const alert: Alert = {
      id,
      society_id: f.society_id,
      farmer_id: f.id,
      record_id: rec.id,
      day,
      shift,
      kind: 'farmer_screening',
      severity,
      score,
      message: 'Unusual for this farmer. Screening signal only. Re-test or take a lab sample to check.',
      details: {
        reason_codes: codes,
        fat_vs_usual: +fatDev.toFixed(4),
        snf_vs_usual: +snfDev.toFixed(4),
        clr_vs_usual: +clrDev.toFixed(4),
        volume_vs_usual: +volDev.toFixed(4),
        cold_start: codes.includes('COLD_START'),
        society_shift_day: codes.includes('SOCIETY_SHIFT_ACTIVE'),
        action: engineAction === 'lab_sample' ? 'send lab sample' : 're-test',
      },
      status: 'open',
      resolution: null,
      sample_id: null,
      scorer: 'farmer_screening',
      scorer_version: '2.0+demo',
      decision,
      created_at: createdAt,
      updated_at: createdAt,
    }

    // Build the event path to reach the status.
    const evs: AlertEventOut[] = []
    let cursor = new Date(createdAt).getTime()
    const step = (action: AlertEventOut['action'], from: AlertStatus, to: AlertStatus, role: AlertEventOut['actor_role'], note: string | null) => {
      cursor += (30 + Math.floor(rnd() * 400)) * 60000
      const at = new Date(cursor).toISOString()
      evs.push({ id: uuid(rnd), action, from, to, note, actor_role: role, at })
      addAudit(at, role, `alert.${action}`, id, f.society_id, { from, to })
      alert.status = to
      alert.updated_at = at
    }
    const path: Record<AlertStatus, () => void> = {
      open: () => {},
      acknowledged: () => step('acknowledge', 'open', 'acknowledged', 'dcs_secretary', null),
      retest_pending: () => {
        if (rnd() < 0.6) step('acknowledge', 'open', 'acknowledged', 'dcs_secretary', null)
        step('request_retest', alert.status, 'retest_pending', 'union_qa', 'Repeat the reading with the society analyser.')
      },
      lab_pending: () => {
        if (rnd() < 0.5) step('acknowledge', 'open', 'acknowledged', 'dcs_secretary', null)
        const sid = `S-${day.replaceAll('-', '')}-${id.slice(0, 6).toUpperCase()}`
        step('lab_sample_taken', alert.status, 'lab_pending', 'dcs_secretary', 'Bottle sealed and labelled.')
        alert.sample_id = sid
        samples.push({ id: uuid(rnd), sample_id: sid, society_id: f.society_id, alert_id: id, record_id: rec.id, taken_at: evs[evs.length - 1]!.at })
        addAudit(evs[evs.length - 1]!.at, 'dcs_secretary', 'sample.create', sid, f.society_id, { sample_id: sid })
        if (rnd() < 0.45) {
          const out = rnd() < 0.55 ? 'outside_limits' : 'within_limits'
          labResults.push({
            id: uuid(rnd), sample_id: sid, society_id: f.society_id, test: rnd() < 0.5 ? 'Added water (freezing point)' : 'Urea',
            method: rnd() < 0.5 ? 'Cryoscope' : 'Enzymatic', value: +(rnd() * 0.5 + 0.4).toFixed(3), unit: rnd() < 0.5 ? '°C' : 'mg/dL', outcome: out,
            reported_at: new Date(cursor + 86400000).toISOString(), lab_ref: `LAB-${pad(Math.floor(rnd() * 9000) + 1000)}`, note: null,
          })
          addAudit(new Date(cursor + 86400000).toISOString(), 'lab', 'lab_result.create', labResults[labResults.length - 1]!.id, f.society_id, { sample_id: sid, outcome: out })
        }
      },
      resolved: () => {
        step('acknowledge', 'open', 'acknowledged', 'dcs_secretary', null)
        const res = RESOLUTIONS[Math.floor(rnd() * RESOLUTIONS.length)]!
        if (res === 'confirmed_by_lab' || rnd() < 0.3) {
          path.lab_pending()
          if (res === 'confirmed_by_lab' || rnd() < 0.5) {
            labResults.push({
              id: uuid(rnd), sample_id: alert.sample_id!, society_id: f.society_id, test: 'Added water (freezing point)', method: 'Cryoscope',
              value: res === 'confirmed_by_lab' ? -0.489 : -0.532, unit: '°C', outcome: res === 'confirmed_by_lab' ? 'outside_limits' : 'within_limits',
              reported_at: new Date(cursor + 86400000).toISOString(), lab_ref: `LAB-${pad(Math.floor(rnd() * 9000) + 1000)}`, note: null,
            })
            cursor += 86400000
          }
        } else if (rnd() < 0.5) {
          step('request_retest', 'acknowledged', 'retest_pending', 'union_qa', 'Repeat the reading with the society analyser.')
        }
        step('resolve', alert.status, 'resolved', 'union_qa', null)
        alert.resolution = res
      },
    }
    path[status]()
    events.set(id, evs)
    alerts.push(alert)
    addAudit(createdAt, 'device', 'collections.ingest', rec.id, f.society_id, { received: 1, alerts_created: 1 })

    // Rapid tests on some cases.
    if (rnd() < 0.3) {
      const result = (['positive', 'negative', 'unclear'] as const)[Math.floor(rnd() * 3)]!
      const hasReading = rnd() < 0.7
      const proposed = (['positive', 'negative'] as const)[Math.floor(rnd() * 2)]!
      rapidTests.push({
        id: uuid(rnd), society_id: f.society_id, farmer_code: f.code, record_id: rec.id, alert_id: id,
        analyte: (['urea', 'detergent', 'starch', 'neutraliser'] as const)[Math.floor(rnd() * 4)]!,
        result, tested_at: new Date(new Date(createdAt).getTime() + 3600000).toISOString(), kit_lot: `LOT-${pad(Math.floor(rnd() * 900) + 100, 3)}`, note: null,
        has_photo: hasReading, photo_sha256: hasReading ? hex(rnd, 64) : null,
        proposed_reading: hasReading
          ? { status: 'ok', result: proposed, confidence: +(0.55 + rnd() * 0.4).toFixed(2), kit_id: 'strip-kit-a', calibrated: false, agrees_with_entered_result: result === 'unclear' ? null : proposed === result }
          : null,
      })
      addAudit(rapidTests[rapidTests.length - 1]!.tested_at, 'dcs_secretary', 'rapid_test.create', rapidTests[rapidTests.length - 1]!.id, f.society_id, { result })
    }
  }
  for (const a of alerts) a.events = events.get(a.id)
  alerts.sort((a, b) => (a.day < b.day ? 1 : a.day > b.day ? -1 : b.score - a.score))

  // Device 3 lost two records on the way: a gap in the device sequence.
  const gapDev = devices[2]!
  const gapRecs = collections.filter((c) => c.device_id === gapDev.id)
  const drop = new Set([gapRecs[310]!.id, gapRecs[311]!.id])
  for (let i = collections.length - 1; i >= 0; i--) if (drop.has(collections[i]!.id)) collections.splice(i, 1)
  // Device 6 has one record whose hash does not match.
  const badDev = devices[5]!
  const badRec = collections.filter((c) => c.device_id === badDev.id)[220]!
  chainProblems[badDev.id] = [{ chain_index: badRec.chain_index, id: badRec.id, problem: 'record_hash_mismatch' }]
  // A device that has not synced for three days: drop its newest records.
  const staleDev = devices[6]!
  const staleCut = `${isoDay(now, -3)}T23:59:59Z`
  for (let i = collections.length - 1; i >= 0; i--) if (collections[i]!.device_id === staleDev.id && collections[i]!.received_at > staleCut) collections.splice(i, 1)

  const referenceReadings = buildReferenceReadings(collections, societies, devices, now)
  const runs = buildRuns(societies, now)

  audit.sort((a, b) => (a.at < b.at ? 1 : -1))
  audit.forEach((a, i) => (a.id = audit.length - i))

  return { unionId, unionName: 'Sample Milk Union', societies, devices, farmers, alerts, collections, rapidTests, samples, labResults, audit, referenceReadings, runs, chainProblems }
}

/** Lab values for the same milk as some collection records. Two analysers drift: DCS-1108 reads fat high, DCS-1215 reads SNF low. */
function buildReferenceReadings(collections: CollectionRecord[], societies: DemoSociety[], devices: DemoDevice[], now: Date): ReferenceReading[] {
  const out: ReferenceReading[] = []
  const plan = [
    { society: 'DCS-1108', fat: 0.31, snf: 0, from: -22 },
    { society: 'DCS-1215', fat: 0, snf: -0.37, from: -10 },
    { society: 'DCS-1041', fat: 0, snf: 0, from: 0 },
  ]
  const rnd = mulberry32(777)
  for (const p of plan) {
    const soc = societies.find((s) => s.code === p.society)!
    const dev = devices.find((d) => d.society_id === soc.id)!
    const codes = [...new Set(collections.filter((c) => c.society_id === soc.id).map((c) => c.farmer_code))].slice(0, 3)
    for (const rec of collections) {
      if (rec.society_id !== soc.id || rec.shift !== 'AM' || !codes.includes(rec.farmer_code) || rec.day < isoDay(now, -60)) continue
      const drifting = rec.day >= isoDay(now, p.from)
      const noise = () => (rnd() - 0.5) * 0.08
      out.push({
        id: `ref-${rec.id.slice(0, 8)}`, society_id: soc.id, society_code: soc.code, record_id: rec.id, day: rec.day, source: 'lab',
        ref_fat_pct: +(rec.fat_pct - (drifting ? p.fat : 0) + noise()).toFixed(2), ref_snf_pct: +(rec.snf_pct - (drifting ? p.snf : 0) + noise()).toFixed(2),
        lab_ref: `LAB-${rec.day.slice(5)}`, duplicate: null,
      })
    }
    void dev
  }
  return out
}

/** Three monthly screening runs: two that only build history, and the newest with review cases and clusters. */
function buildRuns(societies: DemoSociety[], now: Date): DemoRun[] {
  const months = [-3, -2, -1].map((o) => {
    const d = new Date(Date.UTC(now.getUTCFullYear(), now.getUTCMonth() + o, 1))
    return { year: d.getUTCFullYear(), month: d.getUTCMonth() + 1, name: d.toLocaleString('en-US', { month: 'long', timeZone: 'UTC' }) }
  })
  const dcs = societies.slice(0, 5)
  return months.map((m, i): DemoRun => {
    const last = i === months.length - 1
    const created = new Date(Date.UTC(m.year, m.month, 2, 9, 0, 0)).toISOString()
    const summary: RunSummary = {
      id: `run-${i + 1}`, status: 'done', filename: `SampleFacility milk collection for the month of ${m.name} ${m.year}.xlsx`, facility: 'SampleFacility',
      file_year: m.year, file_month: m.month, size_bytes: 180_000 + i * 9000, created_at: created, started_at: created, finished_at: created, error: null,
      mode: last ? 'detection' : 'seed_only', rows_seen: 3100, accepted_rows: 3096, rejected_rows: 4, review_case_count: last ? 2 : 0,
    }
    const caseBase = { pct_flagged: null, society_id: null, alert_ids: [] as string[], vehicle: null as string | null, next_step: 'Take a lab sample', priority: 'HIGH' }
    const detail: RunDetail = {
      ...summary,
      rejection_counts: { missing_fat: 3, negative_quantity: 1 },
      methodology_version: 'society-screening-v1', disclaimer: 'A review case is a screening signal. It needs a person to check it.',
      rejected: [
        { source_row: 212, reason: 'missing_fat', dcs: dcs[1]!.code, society_name: dcs[1]!.name, date: `${m.year}-${String(m.month).padStart(2, '0')}-04`, shift: 'Morning' },
        { source_row: 640, reason: 'missing_fat', dcs: dcs[2]!.code, society_name: dcs[2]!.name, date: `${m.year}-${String(m.month).padStart(2, '0')}-09`, shift: 'Evening' },
        { source_row: 1051, reason: 'negative_quantity', dcs: dcs[0]!.code, society_name: dcs[0]!.name, date: `${m.year}-${String(m.month).padStart(2, '0')}-15`, shift: 'Morning' },
        { source_row: 2203, reason: 'missing_fat', dcs: dcs[3]!.code, society_name: dcs[3]!.name, date: `${m.year}-${String(m.month).padStart(2, '0')}-21`, shift: 'Morning' },
      ],
      rejected_truncated: false,
      review_cases: last ? [
        { ...caseBase, case_id: 'RC-0001', scope: 'SOCIETY', pattern: 'SOCIETY_SHIFT', dcs: dcs[3]!.code, society_name: dcs[3]!.name, screening_date: `${m.year}-${String(m.month).padStart(2, '0')}-18`, shift: 'Morning', category: 'LOW_SNF_AND_CLR', societies_affected: 1, pct_flagged: 22, society_id: dcs[3]!.id },
        { ...caseBase, case_id: 'RC-0002', scope: 'SOCIETY', pattern: 'SOCIETY_SHIFT', dcs: dcs[4]!.code, society_name: dcs[4]!.name, screening_date: `${m.year}-${String(m.month).padStart(2, '0')}-23`, shift: 'Evening', category: 'LOW_FAT', priority: 'MEDIUM', next_step: 'Repeat the reading', societies_affected: 1, pct_flagged: 15 },
      ] : [],
      facility_clusters: last ? [{ ...caseBase, case_id: 'RC-F01', scope: 'FACILITY', pattern: 'FACILITY_CLUSTER', dcs: null, society_name: 'SampleFacility', screening_date: `${m.year}-${String(m.month).padStart(2, '0')}-18`, shift: 'Morning', category: 'LOW_SNF_AND_CLR', priority: 'MEDIUM', next_step: 'Check the chilling centre', societies_affected: 3, pct_flagged: 12 }] : [],
      route_clusters: last ? [{ ...caseBase, case_id: 'RC-R01', scope: 'ROUTE', pattern: 'ROUTE_CLUSTER', dcs: null, society_name: 'Route R-03', screening_date: `${m.year}-${String(m.month).padStart(2, '0')}-12`, shift: 'Morning', category: 'LOW_FAT_AND_SNF', vehicle: 'R-03', priority: 'HIGH', next_step: 'Check the vehicle and the chilling', societies_affected: 3, pct_flagged: 18 }] : [],
      common_mode_shifts: last ? [{ case_id: 'CM-01', screening_date: `${m.year}-${String(m.month).padStart(2, '0')}-12`, shift: 'Morning', channel: 'snf', direction: 'down', statistic: 4.1, shift_pct: -3.2 }] : [],
      routes: [...new Set(societies.map((s) => s.vehicle))].map((v) => {
        const members = societies.filter((s) => s.vehicle === v)
        const clustered = last && v === 'R-03'
        return { vehicle: v, societies: members.map((s) => ({ dcs: s.code, society_name: s.name, clustered })), clustered, case_ids: clustered ? ['RC-R01'] : [], pct_flagged: clustered ? 18 : null }
      }),
      societies: societies.map((s) => ({ dcs: s.code, society_name: s.name, vehicle: s.vehicle, milk_class: s.milk_class, milk_class_source: 'inferred', records: 380, flagged: s.vehicle === 'R-03' && last ? 18 : 3 })),
    }
    return { summary, detail }
  })
}
