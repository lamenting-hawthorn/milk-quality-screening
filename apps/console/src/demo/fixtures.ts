// Synthetic sample data for demo mode. It holds no real farmer, society or union.
// All farmer references are pseudonymous codes. The data is the same on each run.
import type {
  Alert,
  AlertEventOut,
  AlertStatus,
  AuditEntry,
  CollectionRecord,
  DecisionLayer,
  DeviceInfo,
  DriftNotice,
  FarmerRef,
  LabResult,
  MilkClass,
  NextAction,
  RapidTest,
  Resolution,
  RouteCluster,
  Sample,
  Severity,
  SocietyInfo,
} from '../api/types'

export interface DemoWorld {
  unionId: string
  unionName: string
  societies: SocietyInfo[]
  devices: DeviceInfo[]
  farmers: FarmerRef[]
  alerts: Alert[]
  collections: CollectionRecord[]
  rapidTests: RapidTest[]
  samples: Sample[]
  labResults: LabResult[]
  audit: AuditEntry[]
  routes: RouteCluster[]
  drift: DriftNotice[]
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
  const societies: SocietyInfo[] = SOCIETY_SEED.map((s, i) => ({
    id: `soc-${i + 1}`,
    code: s.code,
    name: s.name,
    milk_class: s.cls,
    analyser: `AMCU-${17 + i * 3}`,
    route_id: s.route,
    farmers: 60 + Math.floor(rnd() * 140),
    records_30d: 0,
  }))
  const devices: DeviceInfo[] = societies.map((s, i) => ({
    id: `dev-${i + 1}`,
    label: `${s.code} collection tablet`,
    society_id: s.id,
    last_sync: null,
    max_seq: null,
    records: 0,
  }))

  // Farmers who carry alerts, 6 per society.
  const farmers: FarmerRef[] = []
  societies.forEach((s, si) => {
    for (let k = 0; k < 6; k++) farmers.push({ id: `far-${si + 1}-${k + 1}`, society_id: s.id, code: `F-${pad(100 + si * 37 + k * 11)}` })
  })

  // Collections for 45 days, both shifts, for each of these farmers.
  const collections: CollectionRecord[] = []
  const seqByDevice = new Map<string, number>()
  const chainProblems: DemoWorld['chainProblems'] = {}
  const dayList = Array.from({ length: 45 }, (_, i) => isoDay(now, i - 44))
  const farmerBase = new Map<string, { fat: number; snf: number; clr: number; qty: number }>()
  for (const f of farmers) {
    const soc = societies.find((s) => s.id === f.society_id)!
    const b = CLASS_BASE[soc.milk_class ?? 'mixed']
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

  // Device sync state and chain integrity.
  for (const d of devices) {
    const recs = collections.filter((c) => c.device_id === d.id)
    d.records = recs.length
    d.max_seq = recs.length ? Math.max(...recs.map((r) => r.device_seq)) : null
    d.last_sync = recs.length ? recs[recs.length - 1]!.received_at : null
  }
  // Device 3 lost two records on the way: a gap in the device sequence.
  const gapDev = devices[2]!
  const gapRecs = collections.filter((c) => c.device_id === gapDev.id)
  const drop = new Set([gapRecs[310]!.id, gapRecs[311]!.id])
  for (let i = collections.length - 1; i >= 0; i--) if (drop.has(collections[i]!.id)) collections.splice(i, 1)
  // Device 6 has one record whose hash does not match.
  const badDev = devices[5]!
  const badRec = collections.filter((c) => c.device_id === badDev.id)[220]!
  chainProblems[badDev.id] = [{ chain_index: badRec.chain_index, id: badRec.id, problem: 'record_hash_mismatch' }]
  // A device that has not synced for three days.
  devices[6]!.last_sync = `${isoDay(now, -3)}T07:14:00Z`

  for (const s of societies) s.records_30d = collections.filter((c) => c.society_id === s.id && c.day >= isoDay(now, -29)).length * 4

  const routes: RouteCluster[] = [
    { id: 'R-03', label: 'Route R-03', vehicle: 'V3', societies: ['DCS-1041', 'DCS-1042', 'DCS-1057'], pattern: 'route', pct_flagged: 18, note: 'Flag rate is high on the three societies of this vehicle in the last 9 days.' },
    { id: 'R-07', label: 'Route R-07', vehicle: 'V7', societies: ['DCS-1103', 'DCS-1108'], pattern: 'common_mode', pct_flagged: 9, note: 'A shared drop in fat and SNF on both shifts. The society common mode explains most of it.' },
    { id: 'F-02', label: 'Chilling centre 2', vehicle: 'V11', societies: ['DCS-1215', 'DCS-1219', 'DCS-1302'], pattern: 'facility', pct_flagged: 6, note: 'No shared pattern above the usual level.' },
  ]
  const drift: DriftNotice[] = [
    { unit: 'DCS-1108 / AMCU-32', metric: 'fat', bias: 0.31, ci_low: 0.22, ci_high: 0.4, detected_on: isoDay(now, -6), threshold: 0.2 },
    { unit: 'DCS-1215 / AMCU-38', metric: 'snf', bias: -0.37, ci_low: -0.52, ci_high: -0.21, detected_on: isoDay(now, -2), threshold: 0.3 },
  ]

  audit.sort((a, b) => (a.at < b.at ? 1 : -1))
  audit.forEach((a, i) => (a.id = audit.length - i))

  return { unionId, unionName: 'Sample Milk Union', societies, devices, farmers, alerts, collections, rapidTests, samples, labResults, audit, routes, drift, chainProblems }
}
