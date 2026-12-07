import type { AlertStatus } from '../api/types'
import { cx } from '@/utils/cx'
import { PRIORITY_LABEL, STATUS_LABEL } from '@/lib/domain'

const STATUS_COLOR: Record<AlertStatus, string> = {
  open: 'text-text-secondary',
  acknowledged: 'text-status-blue-text',
  retest_pending: 'text-status-orange-text',
  lab_pending: 'text-status-purple-text',
  resolved: 'text-status-lime-text',
}
export const statusColorClass = (s: AlertStatus) => STATUS_COLOR[s]

/** A small round icon. The shape tells the status, so colour is not the only signal. */
export function StatusIcon({ status, className, label = false }: { status: AlertStatus; className?: string; label?: boolean }) {
  return (
    <svg
      viewBox="0 0 16 16"
      width="14"
      height="14"
      className={cx('shrink-0 transition-colors duration-150', STATUS_COLOR[status], className)}
      role={label ? 'img' : undefined}
      aria-label={label ? STATUS_LABEL[status] : undefined}
      aria-hidden={label ? undefined : true}
      fill="none"
      stroke="currentColor"
      strokeWidth="1.5"
    >
      {status === 'open' && <circle cx="8" cy="8" r="5.6" strokeDasharray="2.2 2" />}
      {status === 'acknowledged' && (
        <>
          <circle cx="8" cy="8" r="5.6" />
          <path d="M8 8 V2.4 A5.6 5.6 0 0 1 8 13.6 Z" fill="currentColor" stroke="none" />
        </>
      )}
      {status === 'retest_pending' && (
        <>
          <circle cx="8" cy="8" r="5.6" />
          <path d="M8 8 L8 4.2 M8 8 L10.6 9.6" strokeLinecap="round" />
        </>
      )}
      {status === 'lab_pending' && (
        <>
          <circle cx="8" cy="8" r="5.6" />
          <circle cx="8" cy="8" r="2" fill="currentColor" stroke="none" />
        </>
      )}
      {status === 'resolved' && (
        <>
          <circle cx="8" cy="8" r="6.2" fill="currentColor" stroke="none" />
          <path d="M5.2 8.2 L7.2 10.2 L10.9 6" stroke="var(--color-background-full)" strokeLinecap="round" strokeLinejoin="round" />
        </>
      )}
    </svg>
  )
}

const P_COLOR: Record<number, string> = { 5: 'text-status-rose-text', 4: 'text-status-orange-text', 3: 'text-status-yellow-text', 2: 'text-text-secondary', 1: 'text-text-secondary' }

/** Priority icon: signal bars, and a filled square with a mark for urgent. */
export function PriorityIcon({ priority, className, label = false }: { priority: number; className?: string; label?: boolean }) {
  const name = PRIORITY_LABEL[priority] ?? 'Priority'
  const common = {
    viewBox: '0 0 16 16',
    width: 14,
    height: 14,
    className: cx('shrink-0', P_COLOR[priority] ?? 'text-text-secondary', className),
    role: label ? ('img' as const) : undefined,
    'aria-label': label ? `${name} priority` : undefined,
    'aria-hidden': label ? undefined : (true as const),
  }
  if (priority >= 5) {
    return (
      <svg {...common}>
        <rect x="2" y="2" width="12" height="12" rx="3" fill="currentColor" />
        <path d="M8 4.8 V8.6" stroke="var(--color-background-full)" strokeWidth="1.6" strokeLinecap="round" />
        <circle cx="8" cy="11" r="0.9" fill="var(--color-background-full)" />
      </svg>
    )
  }
  return (
    <svg {...common} fill="currentColor">
      {[0, 1, 2, 3].map((i) => (
        <rect key={i} x={2.2 + i * 3.2} y={11.5 - i * 2.6 - 1.5} width="2" height={3 + i * 2.6} rx="0.6" opacity={i < priority ? 1 : 0.22} />
      ))}
    </svg>
  )
}

/** Mark for a case that the decision layer sent to a person. */
export function EscalatedMark({ className }: { className?: string }) {
  return (
    <svg viewBox="0 0 16 16" width="14" height="14" className={cx('shrink-0 text-status-blue-text', className)} fill="none" stroke="currentColor" strokeWidth="1.5" role="img" aria-label="Escalated to a person">
      <circle cx="8" cy="5.4" r="2.3" />
      <path d="M3.2 13 c0.4-2.6 2.3-4 4.8-4 s4.4 1.4 4.8 4" strokeLinecap="round" />
    </svg>
  )
}
