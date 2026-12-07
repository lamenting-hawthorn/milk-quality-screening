// Domain rules for the console. They mirror the backend. The server stays the authority.
import type { Alert, AlertAction, AlertStatus, NextAction, Resolution, Role } from '../api/types'

export const STATUSES: AlertStatus[] = ['open', 'acknowledged', 'retest_pending', 'lab_pending', 'resolved']
export const STATUS_LABEL: Record<AlertStatus, string> = {
  open: 'Open',
  acknowledged: 'Acknowledged',
  retest_pending: 'Re-test pending',
  lab_pending: 'Lab pending',
  resolved: 'Resolved',
}
export const ACTION_LABEL: Record<AlertAction, string> = {
  acknowledge: 'Acknowledge',
  request_retest: 'Request re-test',
  lab_sample_taken: 'Record lab sample',
  resolve: 'Resolve',
  reopen: 'Reopen',
}
/** The status that each action leads to. Same table as the backend. */
export const TRANSITIONS: Record<AlertAction, Partial<Record<AlertStatus, AlertStatus>>> = {
  acknowledge: { open: 'acknowledged' },
  request_retest: { open: 'retest_pending', acknowledged: 'retest_pending' },
  lab_sample_taken: { open: 'lab_pending', acknowledged: 'lab_pending', retest_pending: 'lab_pending' },
  resolve: { open: 'resolved', acknowledged: 'resolved', retest_pending: 'resolved', lab_pending: 'resolved' },
  reopen: { resolved: 'open' },
}
export const ACTION_FOR_TARGET: Record<AlertStatus, AlertAction> = {
  open: 'reopen',
  acknowledged: 'acknowledge',
  retest_pending: 'request_retest',
  lab_pending: 'lab_sample_taken',
  resolved: 'resolve',
}
export const RESOLUTIONS: { value: Resolution; label: string; hint: string }[] = [
  { value: 'cleared_on_retest', label: 'Cleared on re-test', hint: 'The repeat reading was normal.' },
  { value: 'confirmed_by_lab', label: 'Confirmed by lab', hint: 'A lab result is outside limits.' },
  { value: 'normal_variation', label: 'Normal variation', hint: 'The change has a normal cause.' },
  { value: 'instrument_or_process_issue', label: 'Instrument or process issue', hint: 'The analyser or the handling caused it.' },
  { value: 'farmer_unreachable', label: 'Farmer unreachable', hint: 'No follow-up was possible.' },
  { value: 'inconclusive', label: 'Inconclusive', hint: 'The evidence does not decide.' },
  { value: 'other', label: 'Other', hint: 'Add the reason in the note.' },
]
export const RESOLUTION_LABEL: Record<string, string> = Object.fromEntries(RESOLUTIONS.map((r) => [r.value, r.label]))

export const PRIORITY_LABEL: Record<number, string> = { 5: 'Urgent', 4: 'High', 3: 'Medium', 2: 'Low', 1: 'Minimal' }
export const NEXT_ACTION_LABEL: Record<NextAction, string> = { re_test: 'Re-test', lab_sample: 'Take a lab sample', monitor: 'Monitor' }

/** Fixed wording for the reason codes. Same list as reports/lang.py. Unknown codes are dropped. */
export const REASON_TEXT: Record<string, string> = {
  LOW_FAT_AND_SNF: "Fat and SNF were both lower than this farmer's usual",
  LOW_FAT_SNF_NOT_LOW: "Fat was lower than this farmer's usual while SNF was not",
  LOW_SNF: "SNF was lower than this farmer's usual",
  LOW_CLR: 'CLR was lower than usual',
  VOLUME_UP: 'Volume was higher than usual',
  COMBINED_PATTERN: "The combined pattern of readings was unusual for this farmer",
  PERSISTENT: 'The pattern has repeated over several days',
  COLD_START: 'There is limited history for this farmer',
  SOCIETY_SHIFT_ACTIVE: 'A society-wide shift was also active',
}
export const REASON_SHORT: Record<string, string> = {
  LOW_FAT_AND_SNF: 'Fat and SNF below usual',
  LOW_FAT_SNF_NOT_LOW: 'Fat below usual, SNF normal',
  LOW_SNF: 'SNF below usual',
  LOW_CLR: 'CLR below usual',
  VOLUME_UP: 'Volume up',
  COMBINED_PATTERN: 'Unusual combined pattern',
  PERSISTENT: 'Repeating',
  COLD_START: 'Limited history',
  SOCIETY_SHIFT_ACTIVE: 'Society-wide shift',
}

export function reasonCodes(a: Alert): string[] {
  const codes = a.details?.reason_codes
  return Array.isArray(codes) ? codes.filter((c): c is string => typeof c === 'string' && c in REASON_TEXT) : []
}

/** A short plain-language title for a case. */
export function caseTitle(a: Alert): string {
  const codes = reasonCodes(a)
  const lead = codes.find((c) => !['PERSISTENT', 'COLD_START', 'SOCIETY_SHIFT_ACTIVE'].includes(c)) ?? codes[0]
  const base = lead ? REASON_SHORT[lead]! : 'Unusual readings'
  return codes.includes('PERSISTENT') && lead !== 'PERSISTENT' ? `${base}, repeating` : base
}

/** Priority from 1 to 5. The decision layer value wins. Without it, the severity decides. */
export function priorityOf(a: Alert): number {
  if (a.decision) return a.decision.priority
  return a.severity === 'review' ? 4 : a.severity === 'watch' ? 3 : 2
}
export const isEscalated = (a: Alert) => a.decision?.escalate_to_human === true
export const isActive = (a: Alert) => a.status !== 'resolved'
/** Short label for a case, taken from the case id. */
export const shortId = (id: string) => `C-${id.replaceAll('-', '').slice(0, 5).toUpperCase()}`

export const needsAttention = (a: Alert) => isActive(a) && (isEscalated(a) || priorityOf(a) >= 4) && a.status !== 'lab_pending'

// ---- Roles. These checks only hide controls. The server decides.
export type Feature = 'overview' | 'inbox' | 'societies' | 'runs' | 'farmers' | 'receipts' | 'lab' | 'reports' | 'experiments' | 'devices' | 'settings'
const STAFF: Role[] = ['union_qa', 'dcs_secretary', 'device']
// The lists follow the role checks of the API (apps/api/dcs_api). The API stays the authority.
const FEATURE_ROLES: Record<Feature, Role[]> = {
  overview: ['union_qa'],
  inbox: STAFF,
  societies: ['union_qa'],
  runs: ['union_qa'],
  farmers: STAFF,
  receipts: STAFF,
  lab: ['union_qa', 'lab', 'dcs_secretary', 'device'],
  reports: ['union_qa'],
  experiments: ['union_qa'],
  devices: STAFF,
  settings: ['union_qa', 'dcs_secretary', 'device', 'lab'],
}
export const canUse = (role: Role, feature: Feature) => FEATURE_ROLES[feature].includes(role)
export const canAct = (role: Role, action: AlertAction) =>
  action === 'reopen' ? role === 'union_qa' : STAFF.includes(role)
export const canPostLabResult = (role: Role) => role === 'lab'
/** The API lets a secretary or union QA create a farmer. A bare device key cannot. */
export const canCreateFarmer = (role: Role) => role === 'union_qa' || role === 'dcs_secretary'
/** The API lets a secretary or a device send a receipt. Union QA reads receipts only. */
export const canSendReceipt = (role: Role) => role === 'dcs_secretary' || role === 'device'
export const ROLE_LABEL: Record<Role, string> = {
  union_qa: 'Union QA',
  dcs_secretary: 'Society secretary',
  lab: 'Lab',
  device: 'Device',
}
export function homeFor(role: Role): string {
  if (canUse(role, 'overview')) return '/'
  return canUse(role, 'inbox') ? '/cases' : '/lab'
}

/** Why an action is not possible now. Returns null when it is possible. */
export function actionBlocker(role: Role, status: AlertStatus, action: AlertAction): string | null {
  if (!canAct(role, action)) return action === 'reopen' ? 'Only union QA can reopen a case' : 'Your role cannot do this'
  if (!TRANSITIONS[action][status]) return `Not possible while the case is ${STATUS_LABEL[status].toLowerCase()}`
  return null
}

// ---- Time
const MIN = 60_000
export function ago(iso: string, now = Date.now()): string {
  const diff = Math.max(0, now - new Date(iso).getTime())
  if (diff < MIN) return 'now'
  if (diff < 60 * MIN) return `${Math.floor(diff / MIN)}m`
  if (diff < 24 * 60 * MIN) return `${Math.floor(diff / (60 * MIN))}h`
  if (diff < 30 * 24 * 60 * MIN) return `${Math.floor(diff / (24 * 60 * MIN))}d`
  return `${Math.floor(diff / (30 * 24 * 60 * MIN))}mo`
}
/** Long form for sentences: "just now" or "5m ago". */
export function agoLong(iso: string, now = Date.now()): string {
  const short = ago(iso, now)
  return short === 'now' ? 'just now' : `${short} ago`
}
export function fmtDateTime(iso: string): string {
  return new Date(iso).toLocaleString('en-IN', { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit', hour12: false, timeZone: 'Asia/Kolkata' })
}
export function fmtDay(day: string): string {
  return new Date(`${day}T00:00:00Z`).toLocaleDateString('en-IN', { day: 'numeric', month: 'short', timeZone: 'UTC' })
}
export const pct = (v: number, digits = 0) => `${(v * 100).toFixed(digits)}%`
export const signedPct = (v: number) => `${v > 0 ? '+' : v < 0 ? '−' : ''}${Math.abs(v * 100).toFixed(0)}%`

export function median(xs: number[]): number {
  if (!xs.length) return NaN
  const s = [...xs].sort((a, b) => a - b)
  const m = Math.floor(s.length / 2)
  return s.length % 2 ? s[m]! : (s[m - 1]! + s[m]!) / 2
}
