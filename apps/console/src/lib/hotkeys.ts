import { useEffect, useRef } from 'react'

export interface Hotkey {
  /** One key such as "j" or "Enter", or a two-key sequence such as "g i". Use "mod+k" for Cmd or Ctrl. */
  keys: string
  handler: (e: KeyboardEvent) => void
  /** Text for the shortcut sheet. */
  label?: string
  group?: string
  enabled?: boolean
}

export function isTypingTarget(el: EventTarget | null): boolean {
  if (!(el instanceof HTMLElement)) return false
  return el.isContentEditable || ['INPUT', 'TEXTAREA', 'SELECT'].includes(el.tagName) || el.getAttribute('role') === 'combobox'
}

/** Match one key press against one binding such as "mod+k", "shift+j" or "?". */
export function matches(e: KeyboardEvent, binding: string): boolean {
  const parts = binding.toLowerCase().split('+')
  const key = parts[parts.length - 1]!
  const wantMod = parts.includes('mod')
  const wantShift = parts.includes('shift')
  if (wantMod !== (e.metaKey || e.ctrlKey)) return false
  if (!wantMod && (e.altKey || e.metaKey || e.ctrlKey)) return false
  if (/^[a-z]$/.test(key) && wantShift !== e.shiftKey) return false
  return e.key.toLowerCase() === key
}

/**
 * Register keyboard shortcuts for as long as the component is mounted.
 * Shortcuts without Cmd or Ctrl do not fire while the user types in a field.
 */
export function useHotkeys(keys: Hotkey[]) {
  const ref = useRef(keys)
  // Keep the latest list for the key handler. Do it after render, not during it.
  useEffect(() => {
    ref.current = keys
  })
  const pending = useRef<{ first: string; at: number } | null>(null)

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.defaultPrevented || e.isComposing) return
      const typing = isTypingTarget(e.target)
      for (const hk of ref.current) {
        if (hk.enabled === false) continue
        const seq = hk.keys.split(' ')
        if (seq.length === 2) {
          if (typing || e.metaKey || e.ctrlKey || e.altKey) continue
          const now = Date.now()
          if (pending.current && now - pending.current.at < 1000 && pending.current.first === seq[0] && e.key.toLowerCase() === seq[1]) {
            pending.current = null
            e.preventDefault()
            hk.handler(e)
            return
          }
          continue
        }
        if (typing && !hk.keys.startsWith('mod+') && hk.keys !== 'Escape') continue
        if (hk.keys === 'Escape' ? e.key === 'Escape' : matches(e, hk.keys)) {
          e.preventDefault()
          hk.handler(e)
          return
        }
      }
      // Remember a first key of a sequence such as "g".
      if (!typing && !e.metaKey && !e.ctrlKey && !e.altKey && ref.current.some((h) => h.enabled !== false && h.keys.split(' ')[0] === e.key.toLowerCase() && h.keys.includes(' '))) {
        pending.current = { first: e.key.toLowerCase(), at: Date.now() }
      }
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [])
}

export const isMac = () => typeof navigator !== 'undefined' && /mac|iphone|ipad/i.test(navigator.platform || navigator.userAgent)
