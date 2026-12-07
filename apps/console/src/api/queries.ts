import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useEffect, useMemo, useState } from 'react'
import { useSession } from './session'
import type { Alert, AlertAction, DeviceInfo, DriftNotice, RouteCluster, SocietyInfo, Resolution } from './types'

/** Query keys start with the union and the role, so cached rows never mix between sessions. */
export function useScope() {
  const { me, mode } = useSession()
  return [mode, me.union_id, me.role, me.society_id ?? 'all'] as const
}

export function useAlerts() {
  const { client } = useSession()
  const scope = useScope()
  return useQuery({ queryKey: [...scope, 'alerts'], queryFn: () => client.alerts() })
}

export function useAlert(id: string | undefined) {
  const { client } = useSession()
  const scope = useScope()
  return useQuery({ queryKey: [...scope, 'alert', id], queryFn: () => client.alert(id!), enabled: !!id })
}

export function useFarmerCodes() {
  const { client, me } = useSession()
  const scope = useScope()
  const allowed = me.role === 'union_qa' || me.role === 'dcs_secretary'
  const q = useQuery({ queryKey: [...scope, 'farmers'], queryFn: () => client.farmerRefs(), enabled: allowed, staleTime: 5 * 60_000 })
  const byId = useMemo(() => new Map((q.data ?? []).map((f) => [f.id, f.code])), [q.data])
  return { byId, ...q }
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

export function useAudit(entityType?: string, entityId?: string, enabled = true) {
  const { client } = useSession()
  const scope = useScope()
  return useQuery({
    queryKey: [...scope, 'audit', entityType, entityId],
    queryFn: () => client.audit({ entity_type: entityType, entity_id: entityId, limit: 200 }),
    enabled,
  })
}

export function useChain(deviceId: string | undefined) {
  const { client } = useSession()
  const scope = useScope()
  return useQuery({ queryKey: [...scope, 'chain', deviceId], queryFn: () => client.verifyChain(deviceId), enabled: !!deviceId, staleTime: 60_000 })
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
    },
  })
}

export interface ConsoleMeta {
  societies: SocietyInfo[]
  devices: DeviceInfo[]
  routes: RouteCluster[]
  drift: DriftNotice[]
  /** True when the lists come from the cases and the records. The API has no lists for them. */
  derived: boolean
}

/** Societies, devices, routes and drift. Sample data has them all. Live mode derives what it can. */
export function useConsoleMeta() {
  const { client, me, mode, demo } = useSession()
  const scope = useScope()
  const alerts = useAlerts()
  const records = useQuery({
    queryKey: [...scope, 'recent-records'],
    queryFn: () => client.collections({ limit: 2000 }),
    enabled: mode === 'live' && me.role !== 'lab',
  })
  const sample = useQuery({
    queryKey: [...scope, 'demo-meta'],
    queryFn: async (): Promise<Omit<ConsoleMeta, 'derived'>> => {
      const res = await demo!.fetch('/demo/meta', { headers: { 'X-API-Key': 'demo-key-union-qa' } })
      return (await res.json()) as Omit<ConsoleMeta, 'derived'>
    },
    enabled: mode === 'demo',
    staleTime: Infinity,
  })
  const data = useMemo<ConsoleMeta | undefined>(() => {
    if (mode === 'demo') return sample.data ? { ...sample.data, derived: false } : undefined
    if (!alerts.data) return undefined
    const ids = new Set(alerts.data.map((a) => a.society_id))
    for (const r of records.data ?? []) ids.add(r.society_id)
    const societies: SocietyInfo[] = [...ids].map((id) => ({
      id,
      code: id.slice(0, 8),
      name: id === me.society_id && me.society_name ? me.society_name : `Society ${id.slice(0, 4)}`,
      milk_class: null,
      analyser: null,
      route_id: null,
      farmers: null,
      records_30d: (records.data ?? []).filter((r) => r.society_id === id).length || null,
    }))
    const byDevice = new Map<string, DeviceInfo>()
    for (const r of records.data ?? []) {
      const d = byDevice.get(r.device_id) ?? { id: r.device_id, label: `Device ${r.device_id.slice(0, 6)}`, society_id: r.society_id, last_sync: null, max_seq: null, records: 0 }
      d.records += 1
      d.max_seq = Math.max(d.max_seq ?? 0, r.device_seq)
      if (!d.last_sync || r.received_at > d.last_sync) d.last_sync = r.received_at
      byDevice.set(r.device_id, d)
    }
    return { societies, devices: [...byDevice.values()], routes: [], drift: [], derived: true }
  }, [mode, sample.data, alerts.data, records.data, me.society_id, me.society_name])
  return { data, isLoading: mode === 'demo' ? sample.isLoading : alerts.isLoading || records.isLoading, error: sample.error ?? alerts.error ?? records.error }
}

export function useSocietyName() {
  const { data } = useConsoleMeta()
  return useMemo(() => {
    const map = new Map((data?.societies ?? []).map((s) => [s.id, s]))
    return (id: string) => map.get(id)?.name ?? `Society ${id.slice(0, 4)}`
  }, [data])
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
