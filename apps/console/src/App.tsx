import { lazy, Suspense, type ComponentType, type ReactNode } from 'react'
import { BrowserRouter, Navigate, Route, Routes } from 'react-router'
import type { QueryClient } from '@tanstack/react-query'
import { makeQueryClient, SessionProvider, useSessionApi } from './api/session'
import { I18nProvider } from './i18n'
import { PrefsProvider } from './lib/prefs'
import { canUse, homeFor, type Feature } from './lib/domain'
import { Shell } from './components/shell'
import { CaseActionProvider } from './components/action-dialog'
import { Dots } from './components/dots'
import { EmptyState, LoadingBlock } from './components/kit'

const SignIn = lazy(() => import('./routes/sign-in'))
const Overview = lazy(() => import('./routes/overview'))
const Cases = lazy(() => import('./routes/cases'))
const CaseDetail = lazy(() => import('./routes/case-detail'))
const Societies = lazy(() => import('./routes/societies'))
const Runs = lazy(() => import('./routes/runs'))
const Farmers = lazy(() => import('./routes/farmers'))
const Receipts = lazy(() => import('./routes/receipts'))
const Lab = lazy(() => import('./routes/lab'))
const Reports = lazy(() => import('./routes/reports'))
const Experiments = lazy(() => import('./routes/experiments'))
const Devices = lazy(() => import('./routes/devices'))
const Settings = lazy(() => import('./routes/settings'))

function Splash() {
  return (
    <div className="grid h-full place-items-center" role="status" aria-label="Loading">
      <Dots pattern="orbit" size={36} lattice="circle" />
    </div>
  )
}

function RequireSession({ children }: { children: ReactNode }) {
  const { session, restoring } = useSessionApi()
  if (restoring) return <Splash />
  if (!session) return <Navigate to="/sign-in" replace />
  return <>{children}</>
}

/** Hide a screen from a role. This is a convenience. The server refuses the data anyway. */
export function Gated({ feature, children }: { feature: Feature; children: ReactNode }) {
  const { session } = useSessionApi()
  if (!session) return null
  if (!canUse(session.me.role, feature)) {
    return (
      <EmptyState title="Your role cannot open this screen" figure="padlock">
        The role {session.me.role.replace('_', ' ')} has no access here. Ask a union QA user if you need it.
      </EmptyState>
    )
  }
  return <>{children}</>
}

function Home() {
  const { session } = useSessionApi()
  if (session && !canUse(session.me.role, 'overview')) return <Navigate to={homeFor(session.me.role)} replace />
  return <Overview />
}

const page = (feature: Feature, Page: ComponentType) => (
  <Gated feature={feature}>
    <Page />
  </Gated>
)

export function AppRoutes() {
  return (
    <Suspense fallback={<LoadingBlock />}>
      <Routes>
        <Route path="/sign-in" element={<SignIn />} />
        <Route
          element={
            <RequireSession>
              <CaseActionProvider>
                <Shell />
              </CaseActionProvider>
            </RequireSession>
          }
        >
          <Route index element={<Home />} />
          <Route path="cases" element={page('inbox', Cases)} />
          <Route path="cases/:id" element={page('inbox', CaseDetail)} />
          <Route path="societies" element={page('societies', Societies)} />
          <Route path="runs" element={page('runs', Runs)} />
          <Route path="farmers" element={page('farmers', Farmers)} />
          <Route path="receipts" element={page('receipts', Receipts)} />
          <Route path="lab" element={page('lab', Lab)} />
          <Route path="reports" element={page('reports', Reports)} />
          <Route path="experiments" element={page('experiments', Experiments)} />
          <Route path="devices" element={page('devices', Devices)} />
          <Route path="settings" element={page('settings', Settings)} />
          <Route path="*" element={<EmptyState title="This page does not exist" figure="query" />} />
        </Route>
      </Routes>
    </Suspense>
  )
}

export default function App({ queryClient }: { queryClient?: QueryClient }) {
  const qc = queryClient ?? makeQueryClient()
  return (
    <PrefsProvider>
      <I18nProvider>
        <SessionProvider queryClient={qc}>
          <BrowserRouter>
            <AppRoutes />
          </BrowserRouter>
        </SessionProvider>
      </I18nProvider>
    </PrefsProvider>
  )
}
