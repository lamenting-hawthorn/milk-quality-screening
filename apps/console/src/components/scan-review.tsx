// Read a lab printout from a photo, then let a person check every flagged value before anything is saved.
// The extraction only proposes. The review gate keeps a row from saving until each flagged field is confirmed or edited.
import { RiCheckLine, RiLoader4Line, RiSaveLine } from '@remixicon/react'
import { useState } from 'react'
import { ApiError } from '../api/client'
import { useExtract, usePostLabResult } from '../api/queries'
import type { Extraction, LabOutcome } from '../api/types'
import { Button } from '@/components/base/buttons/button'
import { Checkbox, FilePickButton, Input, SelectField } from '@/components/form'
import { OUTCOME_LABEL } from '@/components/case-parts'
import { Callout, Chip, Panel } from '@/components/kit'
import { editField, evaluateSave, confirmField, isFlagged, type Gate } from '@/lib/review-gate'
import { fieldKey, hasImplausibleValue, rowReady, rowsFromExtraction, SCAN_FIELD_LABEL, SCAN_FIELDS, type ScanFieldName, type ScanRow } from '@/lib/lab-scan'
import { toast } from '@/components/base/toast/toast'

const OUTCOMES = (Object.keys(OUTCOME_LABEL) as LabOutcome[]).map((o) => [o, OUTCOME_LABEL[o]] as const)
const ACCEPT = ['image/jpeg', 'image/png', 'image/webp']

export function ScanReview({ onSaved }: { onSaved?: () => void }) {
  const extract = useExtract()
  const post = usePostLabResult()
  const [proposal, setProposal] = useState<Extraction | null>(null)
  const [rows, setRows] = useState<ScanRow[]>([])
  const [gate, setGate] = useState<Gate>({ flagged: new Set(), rangeAsked: false })
  const [notice, setNotice] = useState<'unchecked' | 'range' | null>(null)
  const [errors, setErrors] = useState<Record<string, string>>({})
  const [saving, setSaving] = useState(false)

  function onFile(file: File) {
    setNotice(null)
    setErrors({})
    extract.mutate({ file, docType: 'lab_result' }, {
      onSuccess: (x) => {
        const next = rowsFromExtraction(x)
        setProposal(x)
        setRows(next.rows)
        setGate(next.gate)
      },
    })
  }
  const patch = (key: string, fn: (r: ScanRow) => ScanRow) => setRows((rs) => rs.map((r) => (r.key === key ? fn(r) : r)))
  function edit(row: ScanRow, name: ScanFieldName, value: string) {
    patch(row.key, (r) => ({ ...r, values: { ...r.values, [name]: value } }))
    setGate((g) => editField(g, fieldKey(row.key, name)))
    setNotice(null)
  }

  const chosen = rows.filter((r) => r.include)
  const pending = chosen.flatMap((r) => SCAN_FIELDS.filter((n) => isFlagged(gate, fieldKey(r.key, n))))
  const readyRows = chosen.filter(rowReady)

  async function save() {
    // A row that is not included never blocks the save. Its flags are dropped from the check.
    const active = rows.filter((r) => r.include)
    const gateForSave: Gate = { ...gate, flagged: new Set([...gate.flagged].filter((k) => active.some((r) => k.startsWith(`${r.key}:`)))) }
    const { check, gate: next } = evaluateSave(gateForSave, active.some(hasImplausibleValue))
    setGate({ ...gate, rangeAsked: next.rangeAsked })
    if (check !== 'ok') return setNotice(check)
    setNotice(null)
    setSaving(true)
    const failed: Record<string, string> = {}
    let saved = 0
    for (const r of readyRows) {
      try {
        await post.mutateAsync({
          sample_id: r.values.sample_id.trim(), test: r.values.test.trim(), method: r.values.method.trim() || null,
          value: r.values.result.trim() !== '' && Number.isFinite(Number(r.values.result)) ? Number(r.values.result) : null,
          unit: r.values.unit.trim() || null, outcome: r.outcome as LabOutcome, reported_at: new Date().toISOString(),
          note: r.values.result.trim() !== '' && !Number.isFinite(Number(r.values.result)) ? `Printout result: ${r.values.result.trim()}` : null,
        })
        saved += 1
        patch(r.key, (x) => ({ ...x, include: false }))
      } catch (e) {
        failed[r.key] = e instanceof ApiError ? `${e.status}: ${e.message}` : e instanceof Error ? e.message : 'Save failed'
      }
    }
    setSaving(false)
    setErrors(failed)
    if (saved > 0) { toast(`${saved} lab ${saved === 1 ? 'result' : 'results'} saved`, { status: 'success' }); onSaved?.() }
  }

  return (
    <Panel title="Scan a printout" action={<span className="text-caption-2-regular text-text-secondary">The photo goes to the server. The values are proposals.</span>}>
      <div className="flex flex-col gap-3 p-3">
        <div className="flex flex-wrap items-center gap-3">
          <FilePickButton label="Choose a photo" accept={ACCEPT} onFile={onFile} isDisabled={extract.isPending || saving} testId="lab-scan-button" inputTestId="lab-scan-input" />
          {extract.isPending && <span role="status" className="inline-flex items-center gap-1.5 text-caption-1-regular text-text-secondary"><RiLoader4Line className="size-3.5 animate-spin" aria-hidden /> Reading the photo</span>}
        </div>
        {extract.error && <div role="alert" className="rounded-md border border-status-rose-text/30 bg-status-rose-background px-3 py-2 text-caption-1-regular" data-testid="scan-error">{extract.error.message}</div>}
        {proposal && (
          <div className="flex flex-col gap-3" data-testid="lab-extraction">
            <Callout tone="warn" title="Proposed values. Nothing is saved yet.">{proposal.disclaimer ?? 'A person must check each value.'} Confirm or edit each marked field. Choose the outcome for each row.</Callout>
            {(proposal.warnings ?? []).map((w) => <p key={w} className="text-caption-1-regular text-status-orange-text">{w}</p>)}
            {rows.length === 0 && <p className="text-body-2-regular text-text-secondary">The reader found no result row in this photo. Try a flatter, sharper photo.</p>}
            {rows.map((r, i) => (
              <fieldset key={r.key} className="flex flex-col gap-2 rounded-xl border border-separator-border p-3" data-testid="scan-row">
                <legend className="px-1 text-caption-1-medium">Row {i + 1}</legend>
                <Checkbox isSelected={r.include} onChange={(v) => patch(r.key, (x) => ({ ...x, include: v }))} aria-label={`Save row ${i + 1}`}>Save this row</Checkbox>
                <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-5">
                  {SCAN_FIELDS.map((name) => {
                    const key = fieldKey(r.key, name)
                    const flagged = isFlagged(gate, key)
                    const p = r.proposed[name]
                    return (
                      <div key={name} className="flex flex-col gap-1" data-field={key} data-flagged={flagged ? 'true' : 'false'}>
                        <Input size="small" label={SCAN_FIELD_LABEL[name]} value={r.values[name]} onChange={(v) => edit(r, name, v)} isDisabled={!r.include} isInvalid={flagged} hint={p?.issues?.length ? p.issues.join(', ').replaceAll('_', ' ') : p ? `Read at ${Math.round(p.confidence * 100)}%` : 'Not found'} />
                        {flagged && r.include && <Button size="xs" variant="secondary" leadingIcon={RiCheckLine} data-testid="field-confirm" onClick={() => { setGate((g) => confirmField(g, key)); setNotice(null) }}>This is correct</Button>}
                      </div>
                    )
                  })}
                </div>
                <SelectField label="Outcome" className="max-w-xs" value={r.outcome} onChange={(v) => patch(r.key, (x) => ({ ...x, outcome: v }))} options={OUTCOMES} isRequired isDisabled={!r.include} hint="The printout does not say. You choose." testId="lab-outcome" />
                {errors[r.key] && <p role="alert" className="text-caption-1-regular text-status-rose-text">{errors[r.key]}</p>}
              </fieldset>
            ))}
            {notice === 'unchecked' && <div role="alert" className="rounded-md border border-status-orange-text/30 bg-status-orange-background px-3 py-2 text-caption-1-regular" data-testid="scan-unchecked">{pending.length} marked {pending.length === 1 ? 'field is' : 'fields are'} not checked. Confirm or edit each one, then save.</div>}
            {notice === 'range' && <div role="alert" className="rounded-md border border-status-orange-text/30 bg-status-orange-background px-3 py-2 text-caption-1-regular" data-testid="scan-range">A value is outside the normal range and you left it as read. Check it. Press Save again to keep it.</div>}
            <div className="flex flex-wrap items-center gap-3">
              <Button size="small" onClick={() => void save()} disabled={saving || readyRows.length === 0} data-testid="lab-save">{saving ? <RiLoader4Line className="animate-spin" aria-hidden /> : <RiSaveLine aria-hidden />} Save {readyRows.length} {readyRows.length === 1 ? 'result' : 'results'}</Button>
              {chosen.length > readyRows.length && <Chip tone="warn">{chosen.length - readyRows.length} row needs a sample, a test and an outcome</Chip>}
            </div>
          </div>
        )}
      </div>
    </Panel>
  )
}
