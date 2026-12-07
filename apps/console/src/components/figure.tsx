// Hairline line figures. They are the illustration language of the console.
// DotMatrix stays the brand and activity mark. These figures only explain empty and error states.
// A figure is decorative here: the text next to it says the same thing, so it is hidden from screen readers.
// Hairline holds the figures still for people who prefer less motion.
import { Basket, Cabinet, Drawer, Format, Hub, Loupe, Padlock, Plot, Plug, Query, Sieve, Vault } from '@lucasmarkes/hairline/react'
import type { ComponentType, CSSProperties } from 'react'
import { cx } from '@/utils/cx'

const FIGURES = { basket: Basket, cabinet: Cabinet, drawer: Drawer, format: Format, hub: Hub, loupe: Loupe, padlock: Padlock, plot: Plot, plug: Plug, query: Query, sieve: Sieve, vault: Vault } as const
export type FigureName = keyof typeof FIGURES

// The plate colour must match the surface under the figure. The theme tokens give that in both themes.
const THEME_VARS = {
  '--hairline-plate': 'var(--color-background-full)',
  '--hairline-hi': 'var(--color-text-primary)',
  '--hairline-edge': 'var(--color-text-secondary)',
  '--hairline-mid': 'color-mix(in oklab, var(--color-text-secondary) 55%, var(--color-background-full))',
  '--hairline-lo': 'var(--color-separator-border)',
} as CSSProperties

export function Figure({ name, width = 176, className, plate }: { name: FigureName; width?: number; className?: string; plate?: string }) {
  const Shape = FIGURES[name] as ComponentType<{ intensity?: number }>
  // The box has a fixed width and a 5:4 ratio, so nothing shifts when the figure draws.
  return (
    <div aria-hidden className={cx('pointer-events-auto mx-auto max-w-full shrink-0', className)} style={{ width, ...THEME_VARS, ...(plate ? ({ '--hairline-plate': plate } as CSSProperties) : null) }}>
      <Shape intensity={0.5} />
    </div>
  )
}
