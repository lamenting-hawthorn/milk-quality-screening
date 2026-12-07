import { RiLoader4Line, RiSendPlaneLine } from '@remixicon/react'
import { useState } from 'react'
import { ApiError } from '../api/client'
import { useFarmerCodes, useReceipts, useSendReceipt } from '../api/queries'
import { useSession } from '../api/session'
import type { Receipt } from '../api/types'
import { Button } from '@/components/base/buttons/button'
import { Input, SelectField } from '@/components/form'
import { Callout, Chip, EmptyState, ErrorState, LoadingBlock, PageHeader, Panel, ScrollRegion } from '@/components/kit'
import { Modal } from '@/components/modal'
import { toast } from '@/components/base/toast/toast'
import { canSendReceipt } from '@/lib/domain'

const LANGS = [['', 'Farmer language'], ['en', 'English'], ['hi', 'Hindi'], ['gu', 'Gujarati']] as const
const today = () => new Date().toISOString().slice(0, 10)

export default function Receipts() {
  const { me } = useSession()
  const farmers = useFarmerCodes()
  const [day, setDay] = useState(today)
  const [code, setCode] = useState('')
  const [lang, setLang] = useState<string>('')
  const q = useReceipts(day, code, lang)
  const send = useSendReceipt()
  const [target, setTarget] = useState<Receipt | null>(null)
  const [sendError, setSendError] = useState<string | null>(null)
  const canSend = canSendReceipt(me.role)

  async function confirmSend() {
    if (!target) return
    setSendError(null)
    try {
      const r = await send.mutateAsync({ recordId: target.record_id, lang: lang || undefined })
      toast(`Message ${r.status ?? 'queued'} for ${r.farmer_code}`, { status: 'success' })
      setTarget(null)
      void q.refetch()
    } catch (e) {
      setSendError(e instanceof ApiError ? `${e.status}: ${e.message}` : e instanceof Error ? e.message : 'The message was not sent')
    }
  }

  if (farmers.isLoading) return <LoadingBlock rows={4} label="Loading farmers" />
  if (farmers.error) return <ErrorState error={farmers.error} onRetry={() => void farmers.refetch()} />
  return (
    <div className="flex h-full flex-col">
      <PageHeader title="Receipts" sub="The text that a farmer gets for a day of readings." />
      <ScrollRegion>
        <div className="mx-auto flex max-w-[900px] flex-col gap-4 p-4">
          <div className="grid gap-3 sm:grid-cols-3">
            <Input label="Day" type="date" value={day} onChange={setDay} isRequired inputTestId="receipt-day" />
            <SelectField label="Farmer code" value={code} onChange={setCode} placeholder="Choose a code" options={[...(farmers.data ?? [])].sort((a, b) => a.code.localeCompare(b.code)).map((f) => [f.code, f.code] as const)} isRequired />
            <SelectField label="Language" value={lang} onChange={setLang} options={LANGS} />
          </div>
          {!code ? <EmptyState title="Choose a farmer code" figure="query">The receipt shows after you choose a day and a code.</EmptyState> : q.isLoading ? <LoadingBlock rows={3} /> : q.error ? <ErrorState error={q.error} onRetry={() => void q.refetch()} /> : (q.data ?? []).length === 0 ? <EmptyState title="No reading on this day" figure="basket">This farmer has no record for {day}.</EmptyState> : (
            <div className="flex flex-col gap-3" data-testid="receipt-list">
              {(q.data ?? []).map((r) => (
                <Panel key={r.record_id} title={`Record ${r.record_id.slice(0, 8)}`} action={<span className="num text-caption-2-regular text-text-secondary">{r.chars} characters, about {r.sms_segments_estimate} SMS</span>}>
                  <div className="flex flex-col gap-3 p-3">
                    <p className="rounded-xl bg-background-secondary-default p-3 text-body-2-regular whitespace-pre-wrap" data-testid="receipt-text">{r.text}</p>
                    <div className="flex flex-wrap items-center gap-2 text-caption-1-regular text-text-secondary">
                      <Chip tone={r.translation_review === 'reviewed' ? 'ok' : 'warn'} title="Whether a native speaker has checked this wording">{r.translation_review === 'reviewed' ? 'Wording reviewed' : 'Wording not reviewed'}</Chip>
                      {r.status && <Chip>{r.status}</Chip>}
                      {canSend && <Button size="small" className="ml-auto" leadingIcon={RiSendPlaneLine} onClick={() => { setSendError(null); setTarget(r) }} data-testid="receipt-send">Send as a message</Button>}
                    </div>
                  </div>
                </Panel>
              ))}
              {!canSend && <Callout>Your role reads receipts. A secretary sends them.</Callout>}
            </div>
          )}
        </div>
      </ScrollRegion>
      <Modal open={!!target} onOpenChange={(o) => !o && !send.isPending && setTarget(null)} title="Send this message?" description="The server sends the text to the farmer. It sends only if the farmer agreed to messages."
        footer={<><Button variant="ghost" size="small" onClick={() => setTarget(null)} disabled={send.isPending}>Cancel</Button><Button size="small" onClick={() => void confirmSend()} disabled={send.isPending} data-testid="confirm-send">{send.isPending && <RiLoader4Line className="animate-spin" aria-hidden />} Send message</Button></>}>
        <p className="rounded-xl bg-background-secondary-default p-3 text-body-2-regular whitespace-pre-wrap">{target?.text}</p>
        {sendError && <div role="alert" className="mt-3 rounded-md border border-status-rose-text/30 bg-status-rose-background px-3 py-2 text-caption-1-regular">{sendError}</div>}
      </Modal>
    </div>
  )
}
