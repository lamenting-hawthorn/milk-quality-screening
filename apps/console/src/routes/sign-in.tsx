import { RiEyeLine, RiEyeOffLine, RiLoader4Line } from '@remixicon/react'
import { useState, type FormEvent } from 'react'
import { Navigate, useNavigate } from 'react-router'
import { defaultBaseUrl, demoModeDefault, useSessionApi } from '../api/session'
import { ApiError } from '../api/client'
import { Button } from '@/components/base/buttons/button'
import { Dots } from '@/components/dots'
import { Figure } from '@/components/figure'
import { Callout, Kbd } from '@/components/kit'
import { Input, SelectField } from '@/components/form'
import { homeFor, ROLE_LABEL } from '@/lib/domain'
import type { Role } from '../api/types'

const ART_LATTICE = { cols: 44, rows: 12, mask: 'rect' } as const

export default function SignIn() {
  const { session, signIn } = useSessionApi()
  const nav = useNavigate()
  const [key, setKey] = useState('')
  const [show, setShow] = useState(false)
  const [base, setBase] = useState(defaultBaseUrl)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [role, setRole] = useState<Role>('union_qa')

  if (session) return <Navigate to={homeFor(session.me.role)} replace />

  async function submitLive(e: FormEvent) {
    e.preventDefault()
    setBusy(true)
    setError(null)
    try {
      await signIn({ mode: 'live', apiKey: key, baseUrl: base })
      nav('/', { replace: true })
    } catch (err) {
      setKey('')
      setError(err instanceof ApiError && err.status === 401 ? 'The server did not accept this key. Check the key and try again.' : err instanceof Error ? err.message : 'Sign-in failed')
    } finally {
      setBusy(false)
    }
  }
  async function submitDemo() {
    setBusy(true)
    try {
      await signIn({ mode: 'demo', role })
      nav('/', { replace: true })
    } finally {
      setBusy(false)
    }
  }

  return (
    <main className="grid h-full overflow-auto lg:grid-cols-[minmax(0,1fr)_minmax(420px,520px)]">
      <section className="relative hidden flex-col justify-between overflow-hidden border-r border-separator-border bg-background-secondary-default p-10 lg:flex" aria-hidden>
        <div className="flex items-center gap-2 text-body-2-medium">
          <Dots pattern="orbit" size={20} lattice="circle" /> Milk quality console
        </div>
        <div className="flex flex-col gap-6">
          <Figure name="padlock" width={220} plate="var(--color-background-secondary-default)" className="mx-0" />
          <Dots pattern="wave" lattice={ART_LATTICE} size={144} color="var(--color-accent-500)" className="opacity-90" />
          <p className="max-w-md text-headline-regular text-text-secondary">
            Review screening signals from village dairy societies. A person decides every action. A signal is not proof.
          </p>
        </div>
        <p className="text-caption-1-regular text-text-secondary">Open-source screening platform for dairy cooperative unions.</p>
      </section>
      <section className="flex flex-col justify-center gap-6 p-6 sm:p-12">
        <div className="mx-auto flex w-full max-w-sm flex-col gap-6">
          <Figure name="padlock" width={120} className="mx-0 lg:hidden" />
          <div>
            <h1 className="text-title-2-medium">Sign in</h1>
            <p className="mt-1 text-body-2-regular text-text-secondary">Use the API key that your union gave you. The key stays in this browser tab and ends when you close it.</p>
          </div>
          <form onSubmit={submitLive} className="flex flex-col gap-3" aria-label="Sign in with an API key">
            <Input
              label="API key" type={show ? 'text' : 'password'} autoComplete="off" spellCheck="false" value={key} onChange={setKey} placeholder="dcs_union_qa_…" isRequired inputTestId="sign-in-key"
              trailingIcon={show ? RiEyeOffLine : RiEyeLine}
              hint={<button type="button" onClick={() => setShow((v) => !v)} className="t-fast min-h-6 text-status-blue-text hover:underline" aria-pressed={show}>{show ? 'Hide the key' : 'Show the key'}</button>}
            />
            <Input label="API address" hint="https:// only. http:// works for localhost." value={base} onChange={setBase} inputMode="url" type="url" autoComplete="off" inputTestId="sign-in-base" />
            {error && (
              <div role="alert" data-testid="sign-in-error" className="rounded-md border border-status-rose-text/30 bg-status-rose-background px-3 py-2 text-caption-1-regular">
                {error}
              </div>
            )}
            <Button type="submit" disabled={busy || !key} data-testid="sign-in-submit">
              {busy && <RiLoader4Line className="animate-spin" aria-hidden />} Sign in
            </Button>
          </form>
          <div className="flex items-center gap-3 text-caption-1-regular text-text-secondary">
            <span className="h-px flex-1 bg-border" /> or <span className="h-px flex-1 bg-border" />
          </div>
          <div className="flex flex-col gap-3">
            <SelectField label="View sample data as" value={role} onChange={setRole} options={(['union_qa', 'dcs_secretary', 'lab'] as Role[]).map((r) => [r, ROLE_LABEL[r]] as const)} />
            <Button variant="secondary" onClick={submitDemo} disabled={busy} data-testid="open-demo">
              Explore with sample data
            </Button>
            <Callout>
              Sample data is synthetic. It needs no server and sends nothing out. {demoModeDefault() ? 'This build opens in sample mode by default.' : null} Press <Kbd>?</Kbd> after sign-in for shortcuts.
            </Callout>
          </div>
        </div>
      </section>
    </main>
  )
}
