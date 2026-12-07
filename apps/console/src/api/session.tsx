// Session state: API key (sessionStorage only), role and mode (live or sample data).
// The key is never written to local storage, to a URL or to a log.
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from 'react'
import { ApiClient, ApiError, parseBaseUrl } from './client'
import type { Me, Role } from './types'
import { createDemoBackend, DEMO_KEYS, type DemoBackend } from '../demo/backend'

const KEY_STORE = 'console.session.key'
const MODE_STORE = 'console.session.mode'
const BASE_STORE = 'console.apiBase'

export type Mode = 'live' | 'demo'

export function defaultBaseUrl(): string {
  const stored = localStorage.getItem(BASE_STORE)
  return stored ?? (import.meta.env.VITE_API_BASE_URL as string | undefined) ?? 'http://localhost:8000'
}
export function storeBaseUrl(value: string) {
  localStorage.setItem(BASE_STORE, value)
}
export const demoModeDefault = () => (import.meta.env.VITE_DEMO_MODE as string | undefined) === '1'

export interface Session {
  mode: Mode
  me: Me
  client: ApiClient
  demo: DemoBackend | null
  signOut: () => void
}

interface SessionApi {
  session: Session | null
  restoring: boolean
  signIn: (opts: { mode: 'live'; apiKey: string; baseUrl: string } | { mode: 'demo'; role: Role }) => Promise<void>
  signOut: () => void
}

const Ctx = createContext<SessionApi | null>(null)
let demoSingleton: DemoBackend | null = null
function demoBackend() {
  demoSingleton ??= createDemoBackend(new Date(), 40)
  return demoSingleton
}
export function resetDemoBackend() {
  demoSingleton = null
}

export function SessionProvider({ children, queryClient, initial }: { children: ReactNode; queryClient: QueryClient; initial?: Session | null }) {
  const [session, setSession] = useState<Session | null>(initial ?? null)
  const [restored, setRestored] = useState(initial !== undefined)

  const signOut = useCallback(() => {
    sessionStorage.removeItem(KEY_STORE)
    sessionStorage.removeItem(MODE_STORE)
    // Remove all cached rows so the next person on this tab cannot see another union's data.
    queryClient.clear()
    setSession(null)
  }, [queryClient])

  const build = useCallback(
    async (mode: Mode, apiKey: string, baseUrl: string): Promise<Session> => {
      const demo = mode === 'demo' ? demoBackend() : null
      let base = baseUrl
      if (mode === 'live') {
        const url = parseBaseUrl(baseUrl)
        if (!url) throw new Error('The API address must start with https://. http:// is allowed for localhost only.')
        base = url.origin + url.pathname
      }
      const client = new ApiClient({
        baseUrl: mode === 'demo' ? '' : base,
        apiKey,
        fetchImpl: demo?.fetch,
        onUnauthorized: signOut,
      })
      const me = await client.me()
      return { mode, me, client, demo, signOut }
    },
    [signOut],
  )

  // Restore a session from this tab on first load.
  useEffect(() => {
    if (restored) return
    const key = sessionStorage.getItem(KEY_STORE)
    const mode = sessionStorage.getItem(MODE_STORE) as Mode | null
    if (!key || !mode) {
      // oxlint-disable-next-line react/set-state-in-effect -- Restore the session from sessionStorage, an external store, once on load.
      setRestored(true)
      return
    }
    build(mode, key, defaultBaseUrl())
      .then(setSession)
      .catch(() => {
        sessionStorage.removeItem(KEY_STORE)
        sessionStorage.removeItem(MODE_STORE)
      })
      .finally(() => setRestored(true))
  }, [restored, build])

  const signIn = useCallback<SessionApi['signIn']>(
    async (opts) => {
      queryClient.clear()
      const next =
        opts.mode === 'demo'
          ? await build('demo', DEMO_KEYS[opts.role], '')
          : await build('live', opts.apiKey.trim(), opts.baseUrl)
      sessionStorage.setItem(KEY_STORE, opts.mode === 'demo' ? DEMO_KEYS[opts.role] : opts.apiKey.trim())
      sessionStorage.setItem(MODE_STORE, opts.mode)
      if (opts.mode === 'live') storeBaseUrl(opts.baseUrl)
      setSession(next)
    },
    [build, queryClient],
  )

  const value = useMemo(() => ({ session, restoring: !restored, signIn, signOut }), [session, restored, signIn, signOut])
  return (
    <Ctx.Provider value={value}>
      <QueryClientProvider client={queryClient}>{children}</QueryClientProvider>
    </Ctx.Provider>
  )
}

export function useSessionApi() {
  const v = useContext(Ctx)
  if (!v) throw new Error('SessionProvider is missing')
  return v
}
export function useSession(): Session {
  const { session } = useSessionApi()
  if (!session) throw new Error('No active session')
  return session
}

export function makeQueryClient() {
  return new QueryClient({
    defaultOptions: {
      queries: {
        staleTime: 15_000,
        retry: (count, err) => !(err instanceof ApiError && err.status < 500) && count < 2,
        refetchOnWindowFocus: false,
      },
    },
  })
}
