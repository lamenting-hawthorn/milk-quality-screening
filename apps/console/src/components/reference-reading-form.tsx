// A lab or plant value for milk that a device also measured. The drift check compares the two.
import { RiLoader4Line } from '@remixicon/react'
import { useState, type FormEvent } from 'react'
import { usePostReferenceReading } from '../api/queries'
import type { ReferenceReadingIn } from '../api/types'
import { Button } from '@/components/base/buttons/button'
import { Input, SelectField } from '@/components/form'
import { Panel } from '@/components/kit'
import { toast } from '@/components/base/toast/toast'

const today = () => new Date().toISOString().slice(0, 10)
const blank = () => ({ society_code: '', farmer_code: '', day: today(), shift: 'AM' as ReferenceReadingIn['shift'], source: 'lab' as ReferenceReadingIn['source'], fat: '', snf: '', lab_ref: '', note: '' })
const num = (s: string) => (s.trim() === '' ? null : Number(s))
const validPct = (s: string) => s.trim() === '' || (Number.isFinite(Number(s)) && Number(s) > 0 && Number(s) < 20)

export function ReferenceReadingForm() {
  const post = usePostReferenceReading()
  const [f, setF] = useState(blank)
  const set = <K extends keyof ReturnType<typeof blank>>(k: K, v: ReturnType<typeof blank>[K]) => setF((x) => ({ ...x, [k]: v }))
  const hasValue = f.fat.trim() !== '' || f.snf.trim() !== ''
  const valid = f.society_code.trim() !== '' && f.farmer_code.trim() !== '' && f.day !== '' && hasValue && validPct(f.fat) && validPct(f.snf)

  async function submit(e: FormEvent) {
    e.preventDefault()
    if (!valid) return
    await post.mutateAsync({ society_code: f.society_code.trim(), farmer_code: f.farmer_code.trim(), day: f.day, shift: f.shift, source: f.source, ref_fat_pct: num(f.fat), ref_snf_pct: num(f.snf), lab_ref: f.lab_ref.trim() || null, note: f.note.trim() || null })
    toast('Reference reading saved', { status: 'success' })
    setF((x) => ({ ...blank(), society_code: x.society_code, day: x.day }))
  }
  return (
    <Panel title="Add a reference reading" action={<span className="text-caption-2-regular text-text-secondary">For milk that a society device also measured.</span>}>
      <form onSubmit={(e) => void submit(e)} className="grid gap-3 p-3 sm:grid-cols-2 lg:grid-cols-4" aria-label="Add a reference reading">
        <Input label="Society code" value={f.society_code} onChange={(v) => set('society_code', v)} isRequired autoComplete="off" inputTestId="ref-society" />
        <Input label="Farmer code" value={f.farmer_code} onChange={(v) => set('farmer_code', v)} isRequired autoComplete="off" inputTestId="ref-farmer" />
        <Input label="Day" type="date" value={f.day} onChange={(v) => set('day', v)} isRequired />
        <SelectField label="Shift" value={f.shift} onChange={(v) => set('shift', v)} options={[['AM', 'Morning'], ['PM', 'Evening']]} />
        <Input label="Fat (%)" type="number" inputMode="decimal" value={f.fat} onChange={(v) => set('fat', v)} isInvalid={!validPct(f.fat)} inputTestId="ref-fat" />
        <Input label="SNF (%)" type="number" inputMode="decimal" value={f.snf} onChange={(v) => set('snf', v)} isInvalid={!validPct(f.snf)} />
        <SelectField label="Source" value={f.source} onChange={(v) => set('source', v)} options={[['lab', 'Laboratory'], ['plant', 'Plant']]} />
        <Input label="Lab reference" value={f.lab_ref} onChange={(v) => set('lab_ref', v)} maxLength={80} />
        <div className="flex items-end gap-3 sm:col-span-2 lg:col-span-4">
          <Button type="submit" size="small" disabled={!valid || post.isPending} data-testid="ref-save">{post.isPending && <RiLoader4Line className="animate-spin" aria-hidden />} Save reading</Button>
          {!hasValue && <span className="text-caption-1-regular text-text-secondary">Enter a fat value, an SNF value, or both.</span>}
        </div>
        {post.error && <div role="alert" className="rounded-md border border-status-rose-text/30 bg-status-rose-background px-3 py-2 text-caption-1-regular sm:col-span-2 lg:col-span-4">{post.error.message}</div>}
      </form>
    </Panel>
  )
}
