// The state of the case list. It lives in the URL, so a view can be saved, shared and restored.
import type { Alert, AlertStatus } from '../api/types'
import { isActive, isEscalated, needsAttention, priorityOf, reasonCodes, shortId, STATUSES, STATUS_LABEL, PRIORITY_LABEL, caseTitle } from './domain'

export type GroupBy = 'none' | 'status' | 'priority' | 'society' | 'route'
export type SortBy = 'priority' | 'updated' | 'score' | 'day'

export interface ViewState {
  group: GroupBy
  sort: SortBy
  status: AlertStatus[]
  priority: number[]
  society: string[]
  escalated: boolean
  attention: boolean
  q: string
}

export const DEFAULT_VIEW: ViewState = { group: 'status', sort: 'priority', status: [], priority: [], society: [], escalated: false, attention: false, q: '' }

const GROUPS: GroupBy[] = ['none', 'status', 'priority', 'society', 'route']
const SORTS: SortBy[] = ['priority', 'updated', 'score', 'day']

export function parseView(params: URLSearchParams): ViewState {
  const csv = (k: string) => (params.get(k) ?? '').split(',').filter(Boolean)
  const group = params.get('group') as GroupBy
  const sort = params.get('sort') as SortBy
  return {
    group: GROUPS.includes(group) ? group : DEFAULT_VIEW.group,
    sort: SORTS.includes(sort) ? sort : DEFAULT_VIEW.sort,
    status: csv('status').filter((s): s is AlertStatus => STATUSES.includes(s as AlertStatus)),
    priority: csv('priority').map(Number).filter((n) => n >= 1 && n <= 5),
    society: csv('society'),
    escalated: params.get('escalated') === '1',
    attention: params.get('attn') === '1',
    q: params.get('q') ?? '',
  }
}

/** The inverse of parseView. Default values are left out. */
export function viewToParams(v: ViewState, keep?: URLSearchParams): URLSearchParams {
  const p = new URLSearchParams()
  if (keep?.get('peek')) p.set('peek', keep.get('peek')!)
  if (v.group !== DEFAULT_VIEW.group) p.set('group', v.group)
  if (v.sort !== DEFAULT_VIEW.sort) p.set('sort', v.sort)
  if (v.status.length) p.set('status', v.status.join(','))
  if (v.priority.length) p.set('priority', v.priority.join(','))
  if (v.society.length) p.set('society', v.society.join(','))
  if (v.escalated) p.set('escalated', '1')
  if (v.attention) p.set('attn', '1')
  if (v.q) p.set('q', v.q)
  return p
}

export interface Lookups {
  farmerCode: (a: Alert) => string | undefined
  societyName: (id: string) => string
  routeOf: (societyId: string) => string | null
}

export function filterAlerts(alerts: Alert[], v: ViewState, look: Lookups): Alert[] {
  const q = v.q.trim().toLowerCase()
  return alerts.filter((a) => {
    if (v.status.length && !v.status.includes(a.status)) return false
    if (v.priority.length && !v.priority.includes(priorityOf(a))) return false
    if (v.society.length && !v.society.includes(a.society_id)) return false
    if (v.escalated && !(isEscalated(a) && isActive(a))) return false
    if (v.attention && !needsAttention(a)) return false
    if (q) {
      const hay = [shortId(a.id), caseTitle(a), look.farmerCode(a) ?? '', look.societyName(a.society_id), a.sample_id ?? '', ...reasonCodes(a)].join(' ').toLowerCase()
      if (!q.split(/\s+/).every((t) => hay.includes(t))) return false
    }
    return true
  })
}

export function sortAlerts(alerts: Alert[], by: SortBy): Alert[] {
  const out = [...alerts]
  const byUpdated = (a: Alert, b: Alert) => (a.updated_at < b.updated_at ? 1 : -1)
  out.sort((a, b) => {
    switch (by) {
      case 'priority':
        return priorityOf(b) - priorityOf(a) || Number(isEscalated(b)) - Number(isEscalated(a)) || b.score - a.score || byUpdated(a, b)
      case 'score':
        return b.score - a.score
      case 'day':
        return a.day < b.day ? 1 : a.day > b.day ? -1 : b.score - a.score
      default:
        return byUpdated(a, b)
    }
  })
  return out
}

export interface Group {
  key: string
  label: string
  alerts: Alert[]
}

export function groupAlerts(alerts: Alert[], by: GroupBy, look: Lookups): Group[] {
  if (by === 'none') return [{ key: 'all', label: 'All cases', alerts }]
  const map = new Map<string, Group>()
  const put = (key: string, label: string, a: Alert) => {
    const g = map.get(key) ?? { key, label, alerts: [] }
    g.alerts.push(a)
    map.set(key, g)
  }
  for (const a of alerts) {
    if (by === 'status') put(a.status, STATUS_LABEL[a.status], a)
    else if (by === 'priority') put(String(priorityOf(a)), `${PRIORITY_LABEL[priorityOf(a)] ?? 'Priority'}`, a)
    else if (by === 'society') put(a.society_id, look.societyName(a.society_id), a)
    else {
      const r = look.routeOf(a.society_id)
      put(r ?? 'none', r ? `Route ${r}` : 'No route', a)
    }
  }
  const groups = [...map.values()]
  if (by === 'status') groups.sort((x, y) => STATUSES.indexOf(x.key as AlertStatus) - STATUSES.indexOf(y.key as AlertStatus))
  else if (by === 'priority') groups.sort((x, y) => Number(y.key) - Number(x.key))
  else groups.sort((x, y) => x.label.localeCompare(y.label))
  return groups
}

export const BUILTIN_VIEWS = [
  { id: 'attention', name: 'Attention queue', query: 'attn=1&group=priority' },
  { id: 'escalated', name: 'Escalated to a person', query: 'escalated=1&group=society' },
  { id: 'retest', name: 'Re-tests pending', query: 'status=retest_pending&group=society' },
  { id: 'lab', name: 'Waiting for lab', query: 'status=lab_pending&group=society&sort=day' },
  { id: 'resolved', name: 'Recently resolved', query: 'status=resolved&group=none&sort=updated' },
] as const
