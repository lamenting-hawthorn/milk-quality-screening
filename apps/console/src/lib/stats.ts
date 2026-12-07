// Key numbers for the overview screen.
import type { Alert } from '../api/types'
import { isActive, isEscalated, median, needsAttention, priorityOf, STATUSES } from './domain'

export interface OverviewStats {
  total: number
  active: number
  attention: number
  escalated: number
  confirmation: { rate: number | null; n: number }
  medianHoursToResolve: number | null
  byPriority: Record<number, number>
  byStatus: Record<string, number>
}

/** The key numbers for one period. Pure, so it is easy to test. */
export function computeStats(alerts: Alert[]): OverviewStats {
  const byPriority: Record<number, number> = { 1: 0, 2: 0, 3: 0, 4: 0, 5: 0 }
  const byStatus: Record<string, number> = Object.fromEntries(STATUSES.map((s) => [s, 0]))
  for (const a of alerts) {
    byPriority[priorityOf(a)] = (byPriority[priorityOf(a)] ?? 0) + 1
    byStatus[a.status] = (byStatus[a.status] ?? 0) + 1
  }
  const resolved = alerts.filter((a) => a.status === 'resolved')
  const sampled = resolved.filter((a) => a.sample_id)
  const confirmed = sampled.filter((a) => a.resolution === 'confirmed_by_lab').length
  const hours = resolved.map((a) => (new Date(a.updated_at).getTime() - new Date(a.created_at).getTime()) / 3_600_000)
  return {
    total: alerts.length,
    active: alerts.filter(isActive).length,
    attention: alerts.filter(needsAttention).length,
    escalated: alerts.filter((a) => isEscalated(a) && isActive(a)).length,
    confirmation: { rate: sampled.length ? confirmed / sampled.length : null, n: sampled.length },
    medianHoursToResolve: hours.length ? median(hours) : null,
    byPriority,
    byStatus,
  }
}
