import { useState } from 'react'
import { defaultBaseUrl, storeBaseUrl, useSession, useSessionApi } from '../api/session'
import { parseBaseUrl } from '../api/client'
import { Callout, Chip, Kbd, PageHeader, Panel, Choice, ScrollRegion } from '@/components/kit'
import { Input } from '@/components/form'
import { Mod } from '@/components/kit'
import { SHORTCUT_GROUPS } from '@/components/shortcut-sheet'
import { Button } from '@/components/base/buttons/button'
import { LANGS, useI18n, type Lang } from '../i18n'
import { ROLE_LABEL } from '@/lib/domain'
import { usePrefs, type ThemePref } from '@/lib/prefs'

export default function Settings() {
  const { me, mode } = useSession()
  const { signOut } = useSessionApi()
  const { theme, setTheme } = usePrefs()
  const { lang, setLang } = useI18n()
  const [base, setBase] = useState(defaultBaseUrl)
  const [saved, setSaved] = useState(false)
  const valid = !!parseBaseUrl(base)
  const current = LANGS.find((l) => l.code === lang)
  return (
    <div className="flex h-full flex-col">
      <PageHeader title="Settings" />
      <ScrollRegion>
        <div className="mx-auto flex max-w-[760px] flex-col gap-4 p-4">
          <Panel title="Session">
            <dl className="grid grid-cols-[160px_1fr] gap-y-2 p-3 text-body-2-regular">
              <dt className="text-text-secondary">Role</dt><dd>{ROLE_LABEL[me.role]}</dd>
              <dt className="text-text-secondary">Scope</dt><dd>{me.society_name ?? (me.society_id ? 'One society' : 'All societies of the union')}</dd>
              <dt className="text-text-secondary">Data</dt><dd>{mode === 'demo' ? <Chip tone="brand">Sample data</Chip> : 'Live server'}</dd>
              <dt className="text-text-secondary">API key</dt><dd className="text-text-secondary">Kept in this tab only. It ends when you close the tab or sign out.</dd>
            </dl>
            <div className="border-t border-separator-border p-3"><Button size="small" variant="secondary" onClick={signOut}>Sign out</Button></div>
          </Panel>
          <Panel title="API address">
            <div className="flex flex-col gap-2 p-3">
              <div className="flex items-end gap-2">
                <Input label="Base URL" className="flex-1" value={base} onChange={(v) => { setBase(v); setSaved(false) }} isDisabled={mode === 'demo'} isInvalid={!valid} hint={mode === 'demo' ? 'Sample data does not use a server.' : 'Applies at the next sign-in. The page security policy lists the servers that the build allows.'} data-testid="settings-base-url" />
                <Button size="small" disabled={!valid || mode === 'demo'} onClick={() => { storeBaseUrl(base); setSaved(true) }}>Save</Button>
              </div>
              {!valid && <p role="alert" className="text-caption-1-regular text-status-rose-text">Use https://. http:// is allowed for localhost. Do not put a user name or password in the address.</p>}
              {saved && <p role="status" className="text-caption-1-regular text-status-lime-text">Saved. Sign in again to use it.</p>}
            </div>
          </Panel>
          <Panel title="Appearance and language">
            <div className="grid gap-3 p-3 sm:grid-cols-2">
              <div className="flex flex-col gap-1"><span className="text-body-2-medium">Theme</span><Choice label="Theme" value={theme} onChange={(v) => setTheme(v as ThemePref)} options={[['dark', 'Dark'], ['light', 'Light'], ['system', 'Match the system']]} /></div>
              <div className="flex flex-col gap-1"><span className="text-body-2-medium">Language</span><Choice label="Language" value={lang} onChange={(v) => setLang(v as Lang)} options={LANGS.map((l) => [l.code, l.label] as const)} /></div>
              {current && !current.reviewed && <div className="sm:col-span-2"><Callout tone="warn" title="Draft translation">Only a few strings are translated. A native speaker has not reviewed them. The rest of the console stays in English.</Callout></div>}
            </div>
          </Panel>
          <Panel title="Keyboard shortcuts" action={<span className="text-caption-2-regular text-text-secondary">Press <Kbd>?</Kbd> anywhere. <Kbd><Mod /></Kbd> <Kbd>K</Kbd> opens the palette.</span>}>
            <div className="grid gap-4 p-3 sm:grid-cols-2">
              {SHORTCUT_GROUPS.map((g) => (
                <section key={g.title}><h3 className="mb-1 text-caption-1-medium text-text-secondary">{g.title}</h3>
                  <ul>{g.rows.map((r) => <li key={r.label} className="flex h-7 items-center justify-between gap-2 text-caption-1-regular"><span>{r.label}</span><span className="flex gap-1">{r.keys.map((k) => <Kbd key={k}>{k === 'mod' ? <Mod /> : k}</Kbd>)}</span></li>)}</ul>
                </section>
              ))}
            </div>
          </Panel>
        </div>
      </ScrollRegion>
    </div>
  )
}
