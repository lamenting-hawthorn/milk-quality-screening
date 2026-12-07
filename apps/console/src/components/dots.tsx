// A guarded wrapper for the DotMatrix renderer.
// It stops the motion for people who prefer less motion and shows a static grid
// when the canvas is not available or the renderer throws.
import { Component, useMemo, type ReactNode } from 'react'
import { DotMatrix } from '@/components/ui/dot-matrix/dot-matrix'
import type { DotMatrixLatticeName, DotMatrixLatticeSpec } from '@/components/ui/dot-matrix/dot-matrix-lattice'
import type { DotMatrixPatternName } from '@/components/ui/dot-matrix/dot-matrix-patterns'
import { usePrefersReducedMotion } from '@/lib/prefs'

let canvasChecked: boolean | null = null
/** True when a 2D canvas context exists. The result is cached. */
export function canvasAvailable(): boolean {
  if (canvasChecked !== null) return canvasChecked
  try {
    canvasChecked = !!document.createElement('canvas').getContext('2d')
  } catch {
    canvasChecked = false
  }
  return canvasChecked
}
export function resetCanvasCheck() {
  canvasChecked = null
}

export interface DotsProps {
  pattern?: DotMatrixPatternName
  lattice?: DotMatrixLatticeName | DotMatrixLatticeSpec
  size?: number
  color?: string
  value?: number
  /** Hold the animation on one frame. */
  paused?: boolean
  className?: string
  ariaHidden?: boolean
  label?: string
}

/** Static dots. They use the same lattice size, with a fixed pattern of light. */
export function StaticDots({ cols = 5, rows = 5, size = 20, color = 'var(--color-accent-500)', value = 0.6, className }: { cols?: number; rows?: number; size?: number; color?: string; value?: number; className?: string }) {
  const cells = useMemo(
    () =>
      Array.from({ length: cols * rows }, (_, i) => {
        const x = i % cols
        const y = Math.floor(i / cols)
        const d = Math.hypot(x - (cols - 1) / 2, y - (rows - 1) / 2) / Math.hypot(cols / 2, rows / 2)
        return Math.max(0.12, 1 - d * (1.6 - value))
      }),
    [cols, rows, value],
  )
  return (
    <span aria-hidden className={className} style={{ display: 'inline-grid', gridTemplateColumns: `repeat(${cols}, 1fr)`, gap: size / 12, width: size, height: (size * rows) / cols }}>
      {cells.map((o, i) => (
        <span key={i} style={{ background: color, opacity: o, borderRadius: '50%' }} />
      ))}
    </span>
  )
}

class Guard extends Component<{ fallback: ReactNode; children: ReactNode }, { failed: boolean }> {
  state = { failed: false }
  static getDerivedStateFromError() {
    return { failed: true }
  }
  componentDidCatch() {
    // The decoration failed. Show the static grid. Do not log a message that could hold data.
  }
  render() {
    return this.state.failed ? this.props.fallback : this.props.children
  }
}

export function Dots({ pattern = 'orbit', lattice, size = 20, color = 'var(--color-accent-500)', value, paused, className, ariaHidden = true, label }: DotsProps) {
  const reduced = usePrefersReducedMotion()
  const spec = typeof lattice === 'object' ? lattice : undefined
  const fallback = <StaticDots cols={spec?.cols ?? 5} rows={spec?.rows ?? 5} size={size} color={color} value={value ?? 0.6} className={className} />
  if (!canvasAvailable()) return fallback
  return (
    <Guard fallback={fallback}>
      <span className={className} style={{ display: 'inline-flex' }} aria-hidden={ariaHidden || undefined} role={ariaHidden ? undefined : 'img'} aria-label={ariaHidden ? undefined : label}>
        <DotMatrix pattern={pattern} lattice={lattice} size={size} color={color} value={value} state={paused || reduced ? 'paused' : 'running'} aria-hidden="true" />
      </span>
    </Guard>
  )
}
