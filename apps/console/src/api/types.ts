// Types that match the JSON of apps/api (dcs_api/routes.py and report_routes.py).

export type Role = 'device' | 'dcs_secretary' | 'union_qa' | 'lab'

export interface Me {
  role: Role
  union_id: string
  society_id: string | null
  device_id: string | null
  society_name: string | null
}

export type AlertStatus = 'open' | 'acknowledged' | 'retest_pending' | 'lab_pending' | 'resolved'
export type AlertAction = 'acknowledge' | 'request_retest' | 'lab_sample_taken' | 'resolve' | 'reopen'
export type Resolution =
  | 'cleared_on_retest'
  | 'confirmed_by_lab'
  | 'normal_variation'
  | 'instrument_or_process_issue'
  | 'farmer_unreachable'
  | 'inconclusive'
  | 'other'
export type Severity = 'info' | 'watch' | 'review'
export type NextAction = 're_test' | 'lab_sample' | 'monitor'

export interface DecisionLayer {
  priority: number
  next_action: NextAction
  confidence: number
  escalate_to_human: boolean
  lowered: boolean
  action_lowered?: boolean
  priority_lowered?: boolean
  engine_priority: number
  engine_next_action: NextAction
  backend: string
  model_version: string
  audit_id?: string
  degraded: boolean
  notes: string[]
  policy_version: string
  rescore_pending?: boolean
  rescored?: boolean
}

export interface AlertDetails {
  reason_codes?: string[]
  fat_vs_usual?: number
  snf_vs_usual?: number
  clr_vs_usual?: number
  volume_vs_usual?: number
  cold_start?: boolean
  society_shift_day?: boolean
  action?: string
  [key: string]: unknown
}

export interface AlertEventOut {
  id: string
  action: AlertAction
  from: AlertStatus
  to: AlertStatus
  note: string | null
  actor_role: Role
  at: string
}

export interface Alert {
  id: string
  society_id: string
  farmer_id: string
  record_id: string
  day: string
  shift: 'AM' | 'PM'
  kind: string
  severity: Severity
  score: number
  message: string
  details: AlertDetails
  status: AlertStatus
  resolution: Resolution | null
  sample_id: string | null
  scorer: string
  scorer_version: string
  decision: DecisionLayer | null
  created_at: string
  updated_at: string
  events?: AlertEventOut[]
}

export interface CollectionRecord {
  id: string
  society_id: string
  device_id: string
  farmer_code: string
  shift: 'AM' | 'PM'
  collected_at: string
  day: string
  device_seq: number
  quantity_l: number
  fat_pct: number
  snf_pct: number
  clr: number
  amount_inr: number | null
  source: string
  chain_index: number
  record_hash: string
  received_at: string
}

export interface ProposedReading {
  status?: string
  result?: 'positive' | 'negative' | 'unclear' | string
  confidence?: number
  kit_id?: string
  calibrated?: boolean
  agrees_with_entered_result: boolean | null
}

export interface RapidTest {
  id: string
  society_id: string
  farmer_code: string | null
  record_id: string | null
  alert_id: string | null
  analyte: string
  result: 'positive' | 'negative' | 'unclear'
  tested_at: string
  kit_lot: string | null
  note: string | null
  has_photo: boolean
  photo_sha256: string | null
  proposed_reading: ProposedReading | null
}

export interface Sample {
  id: string
  sample_id: string
  society_id: string
  alert_id: string | null
  record_id: string | null
  taken_at: string
}

export type LabOutcome = 'within_limits' | 'outside_limits' | 'inconclusive'

export interface LabResult {
  id: string
  sample_id: string
  society_id: string
  test: string
  method: string | null
  value: number | null
  unit: string | null
  outcome: LabOutcome
  reported_at: string
  lab_ref: string | null
  note: string | null
}

export interface AuditEntry {
  id: number
  at: string
  actor_role: Role
  action: string
  entity_type: string
  entity_id: string | null
  society_id: string | null
  detail: Record<string, unknown>
}

export interface ChainReport {
  device_id: string
  ok: boolean
  records: number
  head_hash: string
  problems: { chain_index: number; id: string; problem: string }[]
  missing_device_seqs: number[]
}

export interface FactUsed {
  id: string
  label: string
  value: unknown
  unit: string | null
  source: string
  display: string
}

export interface ReportOut {
  report_type: 'case' | 'monthly'
  lang: string
  title: string
  markdown: string
  review_status: string
  provenance: {
    provider: string
    model: string | null
    mode: string
    attempts: number
    fallback_reason: string | null
    data_leaves_host: boolean
    report_type: string
  } & Record<string, unknown>
  facts_used: FactUsed[]
}

/** The farmer list holds names and phone numbers. The client keeps only these three fields. */
export interface FarmerRef {
  id: string
  society_id: string
  code: string
}

// ---- Fields that the API does not provide. Sample data fills them. In live mode they are empty.
export type MilkClass = 'cow' | 'buffalo' | 'mixed'

export interface SocietyInfo {
  id: string
  code: string
  name: string
  milk_class: MilkClass | null
  analyser: string | null
  route_id: string | null
  farmers: number | null
  records_30d: number | null
}

export interface RouteCluster {
  id: string
  label: string
  vehicle: string
  societies: string[]
  pattern: 'route' | 'facility' | 'common_mode'
  pct_flagged: number
  note: string
}

export interface DriftNotice {
  unit: string
  metric: 'fat' | 'snf'
  bias: number
  ci_low: number
  ci_high: number
  detected_on: string
  threshold: number
}

export interface DeviceInfo {
  id: string
  label: string
  society_id: string
  last_sync: string | null
  max_seq: number | null
  records: number
}
