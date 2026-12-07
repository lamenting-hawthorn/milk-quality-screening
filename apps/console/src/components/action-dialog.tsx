// One place for every case action. A person always confirms. The server checks the rule again.
import { createContext, useCallback, useContext, useMemo, useState, type ReactNode } from 'react'
import { RiLoader4Line } from '@remixicon/react'
import type { Alert, AlertAction, Resolution } from '../api/types'
import { ApiError } from '../api/client'
import { useAlertAction } from '../api/queries'
import { useSession } from '../api/session'
import { ACTION_LABEL, actionBlocker, RESOLUTIONS, shortId, STATUS_LABEL, TRANSITIONS } from '@/lib/domain'
import { Button } from '@/components/base/buttons/button'
import { Modal } from './modal'
import { toast } from '@/components/base/toast/toast'
import { Callout, Field, inputClass } from './kit'

interface Pending {
  alerts: Alert[]
  action: AlertAction
}
interface ActionApi {
  request: (alerts: Alert[], action: AlertAction) => void
}
const Ctx = createContext<ActionApi | null>(null)
export const useCaseActions = () => {
  const v = useContext(Ctx)
  if (!v) throw new Error('CaseActionProvider is missing')
  return v
}

const CONFIRM_HELP: Record<AlertAction, string> = {
  acknowledge: 'The case moves to Acknowledged. This shows that a person has seen it.',
  request_retest: 'The case moves to Re-test pending. The society repeats the reading.',
  lab_sample_taken: 'The case moves to Lab pending. Record the sample that was taken.',
  resolve: 'The case moves to Resolved. Choose the reason from the list.',
  reopen: 'The case moves back to Open.',
}

export function CaseActionProvider({ children, onDone }: { children: ReactNode; onDone?: (r: { ok: number; failed: number; action: AlertAction }) => void }) {
  const [pending, setPending] = useState<Pending | null>(null)
  const request = useCallback((alerts: Alert[], action: AlertAction) => setPending({ alerts, action }), [])
  const api = useMemo(() => ({ request }), [request])
  return (
    <Ctx.Provider value={api}>
      {children}
      {pending && <ActionDialog key={`${pending.action}:${pending.alerts.map((a) => a.id).join(',')}`} pending={pending} onClose={() => setPending(null)} onDone={onDone} />}
    </Ctx.Provider>
  )
}

function ActionDialog({ pending, onClose, onDone }: { pending: Pending; onClose: () => void; onDone?: (r: { ok: number; failed: number; action: AlertAction }) => void }) {
  const { me } = useSession()
  const mutation = useAlertAction()
  const { action } = pending
  const eligible = pending.alerts.filter((a) => !actionBlocker(me.role, a.status, action))
  const skipped = pending.alerts.length - eligible.length
  const [note, setNote] = useState('')
  const [resolution, setResolution] = useState<Resolution | ''>('')
  const [sampleId, setSampleId] = useState('')
  const [busy, setBusy] = useState(false)
  const [errors, setErrors] = useState<{ id: string; message: string }[]>([])
  const single = eligible.length === 1
  const needsResolution = action === 'resolve'
  const ready = eligible.length > 0 && (!needsResolution || resolution !== '')

  async function submit() {
    if (!ready || busy) return
    setBusy(true)
    const failures: { id: string; message: string }[] = []
    let ok = 0
    for (const a of eligible) {
      try {
        await mutation.mutateAsync({ id: a.id, action, note: note.trim() || undefined, resolution: needsResolution ? (resolution as Resolution) : undefined, sample_id: action === 'lab_sample_taken' && single && sampleId.trim() ? sampleId.trim() : undefined })
        ok += 1
      } catch (err) {
        // The server is the authority. Show its reason as text.
        failures.push({ id: a.id, message: err instanceof ApiError ? `${err.status}: ${err.message}` : err instanceof Error ? err.message : 'Request failed' })
      }
    }
    setBusy(false)
    onDone?.({ ok, failed: failures.length, action })
    if (ok > 0) toast(`${ACTION_LABEL[action]}: ${ok} ${ok === 1 ? 'case' : 'cases'} done`, { status: failures.length ? 'error' : 'success' })
    if (failures.length === 0) onClose()
    else setErrors(failures)
  }

  const label = ACTION_LABEL[action]
  return (
    <Modal
      open
      onOpenChange={(o) => !o && !busy && onClose()}
      title={single ? `${label}: ${shortId(eligible[0]!.id)}` : `${label}: ${eligible.length} cases`}
      description={CONFIRM_HELP[action]}
      footer={
        <>
          <Button variant="ghost" size="small" onClick={onClose} disabled={busy}>
            Cancel
          </Button>
          <Button size="small" onClick={submit} disabled={!ready || busy} data-testid="confirm-action">
            {busy && <RiLoader4Line className="animate-spin" aria-hidden />}
            Confirm {label.toLowerCase()}
          </Button>
        </>
      }
    >
      <form
        className="flex flex-col gap-3"
        onSubmit={(e) => {
          e.preventDefault()
          void submit()
        }}
      >
        {eligible.length === 0 && <Callout tone="warn">No selected case can take this action. {actionBlocker(me.role, pending.alerts[0]!.status, action)}.</Callout>}
        {skipped > 0 && eligible.length > 0 && (
          <Callout tone="warn">
            {skipped} selected {skipped === 1 ? 'case is' : 'cases are'} skipped. {skipped === 1 ? 'It is' : 'They are'} not in a status that allows this action.
          </Callout>
        )}
        {!single && eligible.length > 1 && (
          <p className="text-caption-1-regular text-text-secondary">
            From {[...new Set(eligible.map((a) => STATUS_LABEL[a.status]))].join(', ')} to {STATUS_LABEL[TRANSITIONS[action][eligible[0]!.status]!]}.
          </p>
        )}
        {needsResolution && (
          <Field label="Resolution" htmlFor="resolution">
            <select id="resolution" className={inputClass} value={resolution} onChange={(e) => setResolution(e.target.value as Resolution)} required>
              <option value="">Choose a reason</option>
              {RESOLUTIONS.map((r) => (
                <option key={r.value} value={r.value}>
                  {r.label}
                </option>
              ))}
            </select>
          </Field>
        )}
        {action === 'lab_sample_taken' && single && (
          <Field label="Sample ID (optional)" htmlFor="sample-id" hint="Leave empty to let the server make one from the date and the case.">
            <input id="sample-id" className={inputClass} value={sampleId} maxLength={64} onChange={(e) => setSampleId(e.target.value)} autoComplete="off" />
          </Field>
        )}
        <Field label="Note (optional)" htmlFor="note">
          <textarea id="note" className={`${inputClass} h-20 resize-none py-1.5`} value={note} maxLength={1000} onChange={(e) => setNote(e.target.value)} placeholder="Do not write a farmer name or phone number." />
        </Field>
        <p className="text-caption-2-regular text-text-secondary">This is saved in the audit log with your role. The server checks that your role may do it.</p>
        {errors.length > 0 && (
          <div role="alert" className="rounded-md border border-status-rose-text/30 bg-status-rose-background px-3 py-2 text-caption-1-regular">
            <div className="text-body-2-medium">The server did not accept {errors.length} {errors.length === 1 ? 'case' : 'cases'}.</div>
            <ul className="mt-1 list-disc pl-4 text-text-secondary">
              {errors.slice(0, 5).map((e) => (
                <li key={e.id}>
                  {shortId(e.id)}: {e.message}
                </li>
              ))}
            </ul>
          </div>
        )}
        <button type="submit" hidden />
      </form>
    </Modal>
  )
}
