import { RiAlertLine, RiInformationLine, RiRefreshLine } from '@remixicon/react'
import { useEffect, useState, type ReactNode } from 'react'
import { useCountUp } from '@/hooks/use-count-up'
import { usePrefersReducedMotion } from '@/lib/prefs'
import { cx } from '@/utils/cx'
import { Button } from '@/components/base/buttons/button'
import { Figure, type FigureName } from './figure'
import { Kbd as BoardKbd } from '@/components/base/kbd/kbd'
import { Chip as BoardChip, type ChipColor } from '@/components/base/badges/chip'
import { SegmentedControl, SegmentedControlItem } from '@/components/base/segmented-control/segmented-control'
import { Select as BoardSelect, SelectItem } from '@/components/base/select/select'
import { Skeleton as BoardSkeleton } from '@/components/base/skeleton/skeleton'
import { isMac } from '@/lib/hotkeys'
import { ScrollFade, useScrollFade } from '@/components/foundations/scroll-fade/scroll-fade'

export function Kbd({ children, className }: { children: ReactNode; className?: string }) {
  return <BoardKbd className={className}>{children}</BoardKbd>
}
export const Mod = () => <>{isMac() ? '⌘' : 'Ctrl'}</>

const CHIP_COLOR: Record<'neutral' | 'brand' | 'warn' | 'bad' | 'ok', ChipColor> = { neutral: 'soft', brand: 'cyan', warn: 'yellow', bad: 'rose', ok: 'lime' }

export function Chip({ children, tone = 'neutral', className, title }: { children: ReactNode; tone?: 'neutral' | 'brand' | 'warn' | 'bad' | 'ok'; className?: string; title?: string }) {
  return (
    <BoardChip variant="caption" color={CHIP_COLOR[tone]} title={title} className={cx('shrink-0 gap-1', className)}>
      {children}
    </BoardChip>
  )
}

export function Skeleton({ className }: { className?: string }) {
  return <BoardSkeleton className={className} />
}

export function LoadingBlock({ label = 'Loading', rows = 6 }: { label?: string; rows?: number }) {
  return (
    <div role="status" aria-live="polite" className="blur-in flex flex-col gap-1.5 p-4">
      <span className="sr-only">{label}</span>
      {Array.from({ length: rows }, (_, i) => (
        <Skeleton key={i} className="h-8" />
      ))}
    </div>
  )
}

export function EmptyState({ title, children, action, figure }: { title: string; children?: ReactNode; action?: ReactNode; figure?: FigureName }) {
  return (
    <div className="flex flex-col items-center justify-center gap-3 px-6 py-14 text-center">
      {figure && <Figure name={figure} />}
      <div className="text-body-medium">{title}</div>
      {children && <div className="max-w-sm text-body-2-regular text-text-secondary">{children}</div>}
      {action}
    </div>
  )
}

export function ErrorState({ error, onRetry, title = 'Could not load this view' }: { error: unknown; onRetry?: () => void; title?: string }) {
  const offline = typeof navigator !== 'undefined' && !navigator.onLine
  const message = error instanceof Error ? error.message : 'Unknown error'
  return (
    <div role="alert" className="flex flex-col items-center gap-3 px-6 py-14 text-center">
      <Figure name={offline ? 'plug' : 'query'} width={150} />
      <div className="text-body-medium">{offline ? 'You are offline' : title}</div>
      <div className="max-w-md text-body-2-regular text-text-secondary">{offline ? 'Reconnect to load fresh data. Data you already opened stays visible.' : message}</div>
      {onRetry && (
        <Button size="small" variant="secondary" onClick={onRetry} leadingIcon={RiRefreshLine}>Try again</Button>
      )}
    </div>
  )
}

export function Callout({ tone = 'info', children, className, title }: { tone?: 'info' | 'warn'; children: ReactNode; className?: string; title?: string }) {
  const Icon = tone === 'warn' ? RiAlertLine :RiInformationLine
  return (
    <div className={cx('flex gap-2 rounded-md border px-3 py-2 text-caption-1-regular', tone === 'warn' ? 'border-status-orange-text/30 bg-status-orange-background' : 'border-separator-border bg-background-secondary-default text-text-secondary', className)}>
      <Icon className={cx('mt-[1px] size-3.5 shrink-0', tone === 'warn' ? 'text-status-orange-text' : 'text-text-secondary')} aria-hidden />
      <div>
        {title && <div className="text-text-primary text-body-2-medium">{title}</div>}
        {children}
      </div>
    </div>
  )
}

export function PageHeader({ title, children, sub }: { title: string; sub?: ReactNode; children?: ReactNode }) {
  return (
    <header className="flex min-h-11 shrink-0 flex-wrap items-center gap-x-3 gap-y-1 border-b border-separator-border px-4 py-1">
      <h1 className="text-body-2-medium whitespace-nowrap">{title}</h1>
      {sub && <div className="text-caption-1-regular text-text-secondary">{sub}</div>}
      <div className="ml-auto flex flex-wrap items-center justify-end gap-2 max-sm:ml-0 max-sm:w-full max-sm:justify-start">{children}</div>
    </header>
  )
}

export function Panel({ title, children, className, action }: { title?: string; children: ReactNode; className?: string; action?: ReactNode }) {
  return (
    <section className={cx('enter rounded-xl border border-separator-border bg-background-primary-default', className)}>
      {title && (
        <div className="flex h-9 items-center justify-between border-b border-separator-border px-3">
          <h2 className="text-caption-1-medium text-text-primary">{title}</h2>
          {action}
        </div>
      )}
      {children}
    </section>
  )
}

/** An internal scroll region. The top edge softens once the content scrolls (BoardUI ScrollFade). Keep headers outside it. */
export function ScrollRegion({ children, className, surface = 'from-background-full', label, regionRef }: { children: ReactNode; className?: string; surface?: string; label?: string; regionRef?: (el: HTMLDivElement | null) => void }) {
  const { progress, onScroll } = useScrollFade()
  return (
    <div className="relative min-h-0 flex-1">
      <ScrollFade progress={progress} surfaceClassName={surface} />
      <div ref={regionRef} onScroll={onScroll} role={label ? 'region' : undefined} aria-label={label} tabIndex={label ? 0 : undefined} className={cx('h-full overflow-auto outline-none focus-visible:ring-2 focus-visible:ring-border-focus-ring', className)}>
        {children}
      </div>
    </div>
  )
}

/** Single-choice switcher. It draws the BoardUI segmented control. */
export function Segmented<T extends string | number>({ label, value, onChange, options }: { label: string; value: T; onChange: (v: T) => void; options: readonly (readonly [T, string])[] }) {
  return (
    <SegmentedControl aria-label={label} selectedKeys={[String(value)]} onSelectionChange={(keys) => {
      const next = options.find(([v]) => keys.has(String(v)) && v !== value)
      if (next) onChange(next[0])
    }}>
      {options.map(([v, text]) => (
        <SegmentedControlItem key={String(v)} id={String(v)}>
          {text}
        </SegmentedControlItem>
      ))}
    </SegmentedControl>
  )
}

/** Single-choice menu. It draws the BoardUI select. */
export function Choice<T extends string>({ label, value, onChange, options, className }: { label: string; value: T; onChange: (v: T) => void; options: readonly (readonly [T, string])[]; className?: string }) {
  return (
    <BoardSelect aria-label={label} selectedKey={value} onSelectionChange={(key) => key != null && onChange(String(key) as T)} className={cx('w-full', className)} triggerClassName="w-full">
      {options.map(([v, text]) => (
        <SelectItem key={v} id={v} textValue={text}>
          {text}
        </SelectItem>
      ))}
    </BoardSelect>
  )
}

/** A number that rolls up to its value on first show. Reduced motion shows the value at once. */
export function CountUp({ value }: { value: number }) {
  const reduced = usePrefersReducedMotion()
  const [started, setStarted] = useState(false)
  // oxlint-disable-next-line react/set-state-in-effect -- Start the roll after the first paint, so it rolls from zero.
  useEffect(() => setStarted(true), [])
  const shown = useCountUp(started || reduced ? value : 0, 420)
  return <>{reduced ? value : shown}</>
}
