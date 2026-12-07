// Turn the proposal of a lab-result printout into editable rows. Nothing here is saved. A field that is not clean
// ("review" or "missing") is flagged, and the gate keeps the row from saving until a person looks at it.
import type { Extraction, ExtractionField, LabOutcome } from '../api/types'
import { loadGate, type Gate } from './review-gate'

export const SCAN_FIELDS = ['sample_id', 'test', 'result', 'unit', 'method'] as const
export type ScanFieldName = (typeof SCAN_FIELDS)[number]
export const SCAN_FIELD_LABEL: Record<ScanFieldName, string> = { sample_id: 'Sample', test: 'Test', result: 'Result', unit: 'Unit', method: 'Method' }

export interface ScanRow {
  /** Stable key of the row inside this proposal. */
  key: string
  include: boolean
  values: Record<ScanFieldName, string>
  /** What the reader said about each field. Shown next to the field. */
  proposed: Partial<Record<ScanFieldName, ExtractionField>>
  /** A person must choose this. The printout does not say if the result is inside the limits. */
  outcome: LabOutcome | ''
}

const asText = (f: ExtractionField | undefined) => (f?.value === null || f?.value === undefined ? '' : String(f.value))

export function rowsFromExtraction(x: Extraction): { rows: ScanRow[]; gate: Gate } {
  const rows: ScanRow[] = (x.rows ?? []).map((r, i) => {
    const proposed: ScanRow['proposed'] = {}
    const values = {} as ScanRow['values']
    for (const name of SCAN_FIELDS) {
      const f = r[name]
      if (f) proposed[name] = f
      values[name] = asText(f)
    }
    return { key: `r${i}`, include: true, values, proposed, outcome: '' }
  })
  const flagged = rows.flatMap((r) => SCAN_FIELDS.filter((n) => r.proposed[n]?.status !== 'ok' && !(n === 'method' && !r.proposed[n]?.value)).map((n) => fieldKey(r.key, n)))
  return { rows, gate: loadGate(flagged) }
}

export const fieldKey = (rowKey: string, name: ScanFieldName) => `${rowKey}:${name}`

/** True when a row still holds a value that the reader called implausible and a person left it unchanged. */
export const hasImplausibleValue = (r: ScanRow) => r.proposed.result?.issues?.some((i) => i.startsWith('implausible')) === true && r.values.result === asText(r.proposed.result)

/** Rows that a save would send: included, with a sample, a test and an outcome. */
export const rowReady = (r: ScanRow) => r.include && r.values.sample_id.trim() !== '' && r.values.test.trim() !== '' && r.outcome !== ''
