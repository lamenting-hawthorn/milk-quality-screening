import { canUse } from '@/lib/domain'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useEffect, useMemo, useState } from 'react'
import { useSession } from './session'
import type { Alert, AlertAction, DocType, FarmerIn, LabResultIn, ReferenceReadingIn, Resolution, RunStatus } from './types'

/** Query keys start with the mode, the union, the role and the society, so cached rows never mix between sessions. */
export function useScope() {
  const { me, mode } = useSession()
  return [mode, me.union_id, me.role, me.society_id ?? 'all'] as const
}

const RUNNING: RunStatus[] = ['queued', 'running']
export const isRunActive = (status: RunStatus | undefined) => !!status && RUNNING.includes(status)

// ---------------------------------------------------------------- cases
/** All cases that the key may read. A lab key has no access to cases, so the hook does not ask the API for that role. */
export function useAlerts(enabled = true) {
  const { client, me } = useSession()
  const scope = useScope()
  return useQuery({ queryKey: [...scope, 'alerts'], queryFn: () => client.alerts(), enabled: enabled && canUse(me.role, 'inbox') })
}

export function useAlert(id: string | undefined) {
  const { client } = useSession()
  const scope = useScope()
  return useQuery({ queryKey: [...scope, 'alert', id], queryFn: () => client.alert(id!), enabled: !!id })
}

export interface ActionInput {
  id: string
  action: AlertAction
  note?: string
  resolution?: Resolution
  sample_id?: string
}

/** Send one action. A person has confirmed it before this runs. The server checks it again. */
export function useAlertAction() {
  const { client } = useSession()
  const scope = useScope()
  const qc = useQueryClient()
  return useMutation({
    mutationFn: ({ id, ...body }: ActionInput) => client.alertAction(id, body),
    onSuccess: (updated: Alert) => {
      qc.setQueryData<Alert[]>([...scope, 'alerts'], (old) => old?.map((a) => (a.id === updated.id ? { ...a, ...updated, events: undefined } : a)))
      qc.setQueryData([...scope, 'alert', updated.id], updated)
      void qc.invalidateQueries({ queryKey: [...scope, 'audit'] })
      void qc.invalidateQueries({ queryKey: [...scope, 'samples'] })
      void qc.invalidateQueries({ queryKey: [...scope, 'overview'] })
    },
  })
}

export function useFarmerHistory(code: string | undefined, societyId: string | undefined) {
  const { client } = useSession()
  const scope = useScope()
  return useQuery({
    queryKey: [...scope, 'history', societyId, code],
    queryFn: () => client.collections({ farmer_code: code, society_id: societyId, limit: 200 }),
    enabled: !!code,
  })
}

export function useRapidTests(alertId: string | undefined) {
  const { client } = useSession()
  const scope = useScope()
  return useQuery({ queryKey: [...scope, 'rapid', alertId], queryFn: () => client.rapidTests({ alert_id: alertId }), enabled: !!alertId })
}

/** The photo of one rapid test as a blob URL. The URL is revoked when the photo or the screen goes away. */
export function useRapidTestPhoto(testId: string | undefined, enabled: boolean) {
  const { client } = useSession()
  const [url, setUrl] = useState<string | null>(null)
  const [error, setError] = useState<Error | null>(null)
  useEffect(() => {
    if (!testId || !enabled) return
    let revoked = false
    let made: string | null = null
    client
      .rapidTestPhoto(testId)
      .then((blob) => {
        if (revoked) return
        made = URL.createObjectURL(blob)
        setUrl(made)
        setError(null)
      })
      .catch((e: unknown) => !revoked && setError(e instanceof Error ? e : new Error('The photo did not load')))
    return () => {
      revoked = true
      if (made) URL.revokeObjectURL(made)
      setUrl(null)
    }
  }, [client, testId, enabled])
  return { url, error }
}

export function useSamples() {
  const { client } = useSession()
  const scope = useScope()
  return useQuery({ queryKey: [...scope, 'samples'], queryFn: () => client.samples() })
}
export function useLabResults() {
  const { client } = useSession()
  const scope = useScope()
  return useQuery({ queryKey: [...scope, 'lab-results'], queryFn: () => client.labResults() })
}
export function usePostLabResult() {
  const { client } = useSession()
  const scope = useScope()
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (body: LabResultIn) => client.postLabResult(body),
    onSuccess: () => void qc.invalidateQueries({ queryKey: [...scope, 'lab-results'] }),
  })
}

export function useAudit(entityType?: string, entityId?: string, enabled = true) {
  const { client } = useSession()
  const scope = useScope()
  return useQuery({
    queryKey: [...scope, 'audit', entityType, entityId],
    queryFn: () => client.audit({ entity_type: entityType, entity_id: entityId, limit: 200 }),
    enabled,
  })
}

// ---------------------------------------------------------------- dashboards (union QA)
export function useOverview(days: number) {
  const { client } = useSession()
  const scope = useScope()
  return useQuery({ queryKey: [...scope, 'overview', days], queryFn: () => client.overview({ days }) })
}
export function useSocieties(days = 30, enabled = true) {
  const { client } = useSession()
  const scope = useScope()
  return useQuery({ queryKey: [...scope, 'societies', days], queryFn: () => client.societies({ days }), enabled })
}
export function useDevices() {
  const { client } = useSession()
  const scope = useScope()
  return useQuery({ queryKey: [...scope, 'devices'], queryFn: () => client.devices() })
}
export function useDrift(days = 90, societyId?: string, source: 'lab' | 'plant' = 'lab') {
  const { client } = useSession()
  const scope = useScope()
  return useQuery({ queryKey: [...scope, 'drift', days, societyId ?? 'all', source], queryFn: () => client.drift({ days, society_id: societyId, source }) })
}
export function useReferenceReadings() {
  const { client } = useSession()
  const scope = useScope()
  return useQuery({ queryKey: [...scope, 'reference-readings'], queryFn: () => client.referenceReadings(100) })
}
export function usePostReferenceReading() {
  const { client } = useSession()
  const scope = useScope()
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (body: ReferenceReadingIn) => client.postReferenceReading(body),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: [...scope, 'reference-readings'] })
      void qc.invalidateQueries({ queryKey: [...scope, 'drift'] })
    },
  })
}

// ---------------------------------------------------------------- screening runs
export function useScreeningRuns(enabled = true) {
  const { client } = useSession()
  const scope = useScope()
  return useQuery({
    queryKey: [...scope, 'runs'],
    queryFn: () => client.screeningRuns(),
    enabled,
    refetchInterval: (q) => (q.state.data?.some((r) => isRunActive(r.status)) ? 1500 : false),
  })
}
/** One run. While it is queued or running, the hook asks again every 1.5 seconds. */
export function useScreeningRun(id: string | undefined) {
  const { client } = useSession()
  const scope = useScope()
  return useQuery({
    queryKey: [...scope, 'run', id],
    queryFn: () => client.screeningRun(id!),
    enabled: !!id,
    refetchInterval: (q) => (isRunActive(q.state.data?.status) ? 1500 : false),
  })
}
export function useUploadScreeningRun() {
  const { client } = useSession()
  const scope = useScope()
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (file: File) => client.uploadScreeningRun(file),
    onSuccess: () => void qc.invalidateQueries({ queryKey: [...scope, 'runs'] }),
  })
}
/** The newest finished run, with its routes and clusters. Union QA only. Null when no run has finished. */
export function useLatestRun(enabled = true) {
  const runs = useScreeningRuns(enabled)
  const latest = useMemo(() => {
    const done = (runs.data ?? []).filter((r) => r.status === 'done')
    return [...done].sort((a, b) => b.file_year - a.file_year || b.file_month - a.file_month || (a.created_at < b.created_at ? 1 : -1))[0]
  }, [runs.data])
  const detail = useScreeningRun(enabled ? latest?.id : undefined)
  return { runs, latest, detail, isLoading: runs.isLoading || (!!latest && detail.isLoading) }
}

// ---------------------------------------------------------------- farmers, extractions, receipts
export function useFarmerCodes() {
  const { client, me } = useSession()
  const scope = useScope()
  const allowed = me.role !== 'lab'
  const q = useQuery({ queryKey: [...scope, 'farmer-codes'], queryFn: () => client.farmerCodes(), enabled: allowed, staleTime: 5 * 60_000 })
  const byId = useMemo(() => new Map((q.data ?? []).map((f) => [f.id, f.code])), [q.data])
  return { byId, ...q }
}
export function useCreateFarmer() {
  const { client } = useSession()
  const scope = useScope()
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (body: FarmerIn) => client.createFarmer(body),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: [...scope, 'farmer-codes'] })
      void qc.invalidateQueries({ queryKey: [...scope, 'societies'] })
    },
  })
}
export function useExtract() {
  const { client } = useSession()
  return useMutation({ mutationFn: ({ file, docType }: { file: File; docType?: DocType }) => client.extract(file, docType) })
}
export function useReceipts(day: string, farmerCode: string, lang: string) {
  const { client } = useSession()
  const scope = useScope()
  return useQuery({
    queryKey: [...scope, 'receipts', day, farmerCode, lang],
    queryFn: () => client.receipts({ day, farmer_code: farmerCode, lang: lang || undefined }),
    enabled: !!day && !!farmerCode,
  })
}
export function useSendReceipt() {
  const { client } = useSession()
  return useMutation({ mutationFn: ({ recordId, lang }: { recordId: string; lang?: string }) => client.sendReceipt(recordId, { lang }) })
}

// ---------------------------------------------------------------- server status, names
export function useHealth() {
  const { client } = useSession()
  const scope = useScope()
  return useQuery({ queryKey: [...scope, 'health'], queryFn: () => client.health(), refetchInterval: 30_000, retry: false, staleTime: 10_000 })
}

/** Society names. Union QA reads them from /v1/societies. A society key knows its own name from /v1/me. */
export function useSocietyName() {
  const { me } = useSession()
  const societies = useSocieties(30, me.role === 'union_qa')
  return useMemo(() => {
    const map = new Map((societies.data?.societies ?? []).map((s) => [s.id, s.name]))
    return (id: string) => map.get(id) ?? (id === me.society_id && me.society_name ? me.society_name : `Society ${id.slice(0, 4)}`)
  }, [societies.data, me.role, me.society_id, me.society_name]) // oxlint-disable-line react/exhaustive-deps
}

/** The vehicle of a society, from the societies table of the newest finished screening run (union QA only). */
export function useRouteOf() {
  const { me } = useSession()
  const societies = useSocieties(30, me.role === 'union_qa')
  const { detail } = useLatestRun(me.role === 'union_qa')
  return useMemo(() => {
    const vehicleByDcs = new Map((detail.data?.societies ?? []).map((s) => [s.dcs, s.vehicle]))
    const codeById = new Map((societies.data?.societies ?? []).map((s) => [s.id, s.code]))
    return (societyId: string): string | null => vehicleByDcs.get(codeById.get(societyId) ?? '') ?? null
  }, [societies.data, detail.data])
}

export function useOnline(): boolean {
  const [online, setOnline] = useState(typeof navigator === 'undefined' ? true : navigator.onLine)
  useEffect(() => {
    const on = () => setOnline(true)
    const off = () => setOnline(false)
    window.addEventListener('online', on)
    window.addEventListener('offline', off)
    return () => {
      window.removeEventListener('online', on)
      window.removeEventListener('offline', off)
    }
  }, [])
  return online
}
