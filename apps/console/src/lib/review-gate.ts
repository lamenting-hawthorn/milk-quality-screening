// The gate between "values proposed from a photo" and "a saved record". It follows the ReviewGate of the PWA
// (apps/dcs-pwa/src/scan.ts). Every flagged field must be confirmed or edited one by one. A second, separate check
// asks for one more deliberate save when a confirmed value is still outside the plausible range.
// The gate is a plain value. Each function returns a new gate, so React state can hold it.

export interface Gate {
  /** Keys that a person has not yet confirmed or edited. */
  readonly flagged: ReadonlySet<string>
  /** True after the plausibility question was asked once. Any edit asks again. */
  readonly rangeAsked: boolean
}
export type SaveCheck = 'ok' | 'unchecked' | 'range'

export const loadGate = (flaggedKeys: Iterable<string>): Gate => ({ flagged: new Set(flaggedKeys), rangeAsked: false })

const without = (set: ReadonlySet<string>, key: string): ReadonlySet<string> => {
  const next = new Set(set)
  next.delete(key)
  return next
}

/** The person says that the value is correct. */
export const confirmField = (g: Gate, key: string): Gate => ({ ...g, flagged: without(g.flagged, key) })
/** An edit counts as a look at the field. It also asks the range question again. */
export const editField = (g: Gate, key: string): Gate => ({ flagged: without(g.flagged, key), rangeAsked: false })
export const isFlagged = (g: Gate, key: string) => g.flagged.has(key)

/** Decide what a save press does. The returned gate remembers that the range question was asked. */
export function evaluateSave(g: Gate, outOfRange: boolean): { check: SaveCheck; gate: Gate } {
  if (g.flagged.size > 0) return { check: 'unchecked', gate: g }
  if (outOfRange && !g.rangeAsked) return { check: 'range', gate: { ...g, rangeAsked: true } }
  return { check: 'ok', gate: g }
}
