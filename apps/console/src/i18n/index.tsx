// Small i18n layer. English is complete. Hindi and Gujarati hold stubs for review by a native speaker.
import { createContext, useContext, useEffect, useMemo, useState, type ReactNode } from 'react'
import { en, type Messages } from './en'
import { hi } from './hi'
import { gu } from './gu'

export type Lang = 'en' | 'hi' | 'gu'
export const LANGS: { code: Lang; label: string; reviewed: boolean }[] = [
  { code: 'en', label: 'English', reviewed: true },
  { code: 'hi', label: 'हिन्दी (Hindi)', reviewed: false },
  { code: 'gu', label: 'ગુજરાતી (Gujarati)', reviewed: false },
]
const TABLES: Record<Lang, Partial<Messages>> = { en, hi, gu }
const STORE = 'console.lang'

export function translate(lang: Lang, key: keyof Messages): string {
  return TABLES[lang][key] ?? en[key]
}

interface I18n {
  lang: Lang
  setLang: (l: Lang) => void
  t: (key: keyof Messages) => string
}
const Ctx = createContext<I18n>({ lang: 'en', setLang: () => {}, t: (k) => en[k] })

export function I18nProvider({ children }: { children: ReactNode }) {
  const [lang, setLangState] = useState<Lang>(() => {
    const saved = localStorage.getItem(STORE)
    return saved === 'hi' || saved === 'gu' ? saved : 'en'
  })
  // All three languages read left to right. The dir attribute stays explicit, so a later right-to-left table needs one change.
  useEffect(() => {
    document.documentElement.lang = lang
    document.documentElement.dir = 'ltr'
  }, [lang])
  const value = useMemo<I18n>(
    () => ({
      lang,
      setLang: (l) => {
        localStorage.setItem(STORE, l)
        setLangState(l)
      },
      t: (key) => translate(lang, key),
    }),
    [lang],
  )
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>
}
export const useI18n = () => useContext(Ctx)
