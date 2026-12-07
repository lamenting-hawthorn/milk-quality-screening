import { RiAddLine, RiLoader4Line } from '@remixicon/react'
import { useMemo, useState, type FormEvent } from 'react'
import { useCreateFarmer, useFarmerCodes, useSocieties, useSocietyName } from '../api/queries'
import { useSession } from '../api/session'
import type { FarmerIn } from '../api/types'
import { Button } from '@/components/base/buttons/button'
import { Checkbox, Input, SelectField } from '@/components/form'
import { Callout, Chip, EmptyState, ErrorState, LoadingBlock, PageHeader, Panel, ScrollRegion } from '@/components/kit'
import { Modal } from '@/components/modal'
import { canCreateFarmer } from '@/lib/domain'
import { toast } from '@/components/base/toast/toast'

const LANG_LABEL = { en: 'English', hi: 'Hindi', gu: 'Gujarati' } as const
const LANG_OPTIONS = (Object.keys(LANG_LABEL) as (keyof typeof LANG_LABEL)[]).map((k) => [k, LANG_LABEL[k]] as const)
const EMPTY: { code: string; name: string; phone: string; language: FarmerIn['language']; consent: boolean; society: string } = { code: '', name: '', phone: '', language: 'en', consent: false, society: '' }

export default function Farmers() {
  const { me } = useSession()
  const codes = useFarmerCodes()
  const create = useCreateFarmer()
  const societyName = useSocietyName()
  const societies = useSocieties(30, me.role === 'union_qa')
  const [open, setOpen] = useState(false)
  const [form, setForm] = useState(EMPTY)
  const [filter, setFilter] = useState('')
  const canCreate = canCreateFarmer(me.role)
  const needsSociety = me.role === 'union_qa'
  const rows = useMemo(() => (codes.data ?? []).filter((f) => f.code.toLowerCase().includes(filter.trim().toLowerCase())).sort((a, b) => a.code.localeCompare(b.code)), [codes.data, filter])

  async function submit(e: FormEvent) {
    e.preventDefault()
    // Phone is optional. It goes to the server and is never shown again here. The list holds codes only.
    await create.mutateAsync({ code: form.code.trim(), name: form.name.trim(), phone: form.phone.trim() || null, language: form.language, notify_consent: form.consent, society_id: needsSociety ? form.society : null })
    toast(`Farmer ${form.code.trim()} added`, { status: 'success' })
    setOpen(false)
    setForm(EMPTY)
    create.reset()
  }
  const valid = form.code.trim() !== '' && form.name.trim() !== '' && (!needsSociety || form.society !== '')

  if (codes.isLoading) return <LoadingBlock rows={8} label="Loading farmers" />
  if (codes.error) return <ErrorState error={codes.error} onRetry={() => void codes.refetch()} />
  return (
    <div className="flex h-full flex-col">
      <PageHeader title="Farmers" sub={<span className="num">{rows.length} of {(codes.data ?? []).length} codes</span>}>
        <Input size="small" aria-label="Filter by code" placeholder="Filter by code" value={filter} onChange={setFilter} className="w-40" />
        {canCreate && <Button size="small" onClick={() => setOpen(true)} data-testid="farmer-add"><RiAddLine aria-hidden /> Add a farmer</Button>}
      </PageHeader>
      <ScrollRegion>
        <div className="mx-auto flex max-w-[960px] flex-col gap-3 p-4">
          <Callout title="Codes only">This list shows farmer codes. A name or a phone number never reaches this screen after you save it.</Callout>
          {rows.length === 0 ? <EmptyState title="No farmer to show" figure="basket">{canCreate ? 'Add a farmer, or change the filter.' : 'Change the filter.'}</EmptyState> : (
            <Panel>
              <div className="overflow-x-auto"><table className="w-full min-w-[560px] text-body-2-regular" data-testid="farmers-table">
                <thead className="border-b border-separator-border text-left text-caption-1-regular text-text-secondary"><tr>{['Code', 'Society', 'Language', 'Messages'].map((h) => <th key={h} scope="col" className="h-8 px-3 text-body-2-medium">{h}</th>)}</tr></thead>
                <tbody>{rows.map((f) => <tr key={f.id} className="border-b border-separator-border" data-testid="farmer-row"><td className="num h-9 px-3 text-body-2-medium">{f.code}</td><td className="px-3 text-text-secondary">{societyName(f.society_id)}</td><td className="px-3">{LANG_LABEL[f.language]}</td><td className="px-3">{f.notify_consent ? <Chip tone="ok">Agreed</Chip> : <Chip>No consent</Chip>}</td></tr>)}</tbody>
              </table></div>
            </Panel>
          )}
        </div>
      </ScrollRegion>
      <Modal open={open} onOpenChange={(o) => { setOpen(o); if (!o) create.reset() }} title="Add a farmer" description="The farmer must agree before the system sends a message.">
        <form onSubmit={(e) => void submit(e)} className="flex flex-col gap-3" aria-label="Add a farmer">
          {needsSociety && <SelectField label="Society" value={form.society} onChange={(v) => setForm({ ...form, society: v })} options={(societies.data?.societies ?? []).map((s) => [s.id, s.name] as const)} isRequired />}
          <div className="grid gap-3 sm:grid-cols-2">
            <Input label="Code" value={form.code} onChange={(v) => setForm({ ...form, code: v })} maxLength={32} isRequired autoComplete="off" inputTestId="farmer-code" />
            <Input label="Name" value={form.name} onChange={(v) => setForm({ ...form, name: v })} maxLength={120} isRequired autoComplete="off" />
            <Input label="Phone (optional)" type="tel" value={form.phone} onChange={(v) => setForm({ ...form, phone: v })} maxLength={20} autoComplete="off" />
            <SelectField label="Language of messages" value={form.language} onChange={(v) => setForm({ ...form, language: v })} options={LANG_OPTIONS} />
          </div>
          <Checkbox isSelected={form.consent} onChange={(v) => setForm({ ...form, consent: v })}>The farmer agreed to receive messages about milk readings.</Checkbox>
          {create.error && <div role="alert" className="rounded-md border border-status-rose-text/30 bg-status-rose-background px-3 py-2 text-caption-1-regular">{create.error.message}</div>}
          <div className="flex justify-end gap-2"><Button type="button" variant="ghost" size="small" onClick={() => setOpen(false)}>Cancel</Button><Button type="submit" size="small" disabled={!valid || create.isPending} data-testid="farmer-save">{create.isPending && <RiLoader4Line className="animate-spin" aria-hidden />} Save farmer</Button></div>
        </form>
      </Modal>
    </div>
  )
}
