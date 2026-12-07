// Test helper. It opens the whole app in demo mode with a chosen role and start path.
import { render } from '@testing-library/react'
import { MemoryRouter } from 'react-router'
import { AppRoutes } from '@/App'
import { makeQueryClient, resetDemoBackend, SessionProvider } from '@/api/session'
import { I18nProvider } from '@/i18n'
import { PrefsProvider } from '@/lib/prefs'
import { DEMO_KEYS } from '@/demo/backend'
import type { Role } from '@/api/types'

export function renderApp(opts: { role?: Role; path?: string } = {}) {
  const { role = 'union_qa', path = '/' } = opts
  resetDemoBackend()
  // A stored key and mode make the session provider restore a demo session.
  sessionStorage.setItem('console.session.key', DEMO_KEYS[role])
  sessionStorage.setItem('console.session.mode', 'demo')
  const queryClient = makeQueryClient()
  queryClient.setDefaultOptions({ queries: { retry: false, staleTime: 15_000 } })
  return render(
    <PrefsProvider>
      <I18nProvider>
        <SessionProvider queryClient={queryClient}>
          <MemoryRouter initialEntries={[path]}>
            <AppRoutes />
          </MemoryRouter>
        </SessionProvider>
      </I18nProvider>
    </PrefsProvider>,
  )
}
