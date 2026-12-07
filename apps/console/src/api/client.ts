// Typed API client. It uses fetch and the X-API-Key header.
// The key never goes in a URL and never goes in a log line or an error message.
import type {
  Alert,
  AlertAction,
  AuditEntry,
  ChainReport,
  CollectionRecord,
  FarmerRef,
  LabResult,
  Me,
  RapidTest,
  ReportOut,
  Resolution,
  Sample,
} from './types'

export class ApiError extends Error {
  readonly status: number
  constructor(status: number, message: string) {
    super(message)
    this.name = 'ApiError'
    this.status = status
  }
  get isAuth() {
    return this.status === 401
  }
  get isForbidden() {
    return this.status === 403
  }
}

export class NetworkError extends Error {
  constructor(message = 'The server did not answer. Check the network and the API address.') {
    super(message)
    this.name = 'NetworkError'
  }
}

export type FetchLike = (input: string, init?: RequestInit) => Promise<Response>

export interface ClientOptions {
  baseUrl: string
  apiKey: string
  fetchImpl?: FetchLike
  onUnauthorized?: () => void
}

/** Accept https, or http on a local host only. Reject user names and passwords in the URL. */
export function parseBaseUrl(value: string): URL | null {
  const text = value.trim()
  if (text === '') return null
  try {
    const url = new URL(text)
    const local = ['localhost', '127.0.0.1', '[::1]'].includes(url.hostname) || url.hostname.endsWith('.localhost')
    if (url.protocol !== 'https:' && !(url.protocol === 'http:' && local)) return null
    if (url.username || url.password) return null
    return url
  } catch {
    return null
  }
}

function toQuery(params?: Record<string, string | number | undefined | null>): string {
  if (!params) return ''
  const q = new URLSearchParams()
  for (const [k, v] of Object.entries(params)) {
    if (v !== undefined && v !== null && v !== '') q.set(k, String(v))
  }
  const s = q.toString()
  return s ? `?${s}` : ''
}

async function errorMessage(res: Response): Promise<string> {
  try {
    const body: unknown = await res.json()
    if (body && typeof body === 'object' && 'detail' in body) {
      const detail = (body as { detail: unknown }).detail
      if (typeof detail === 'string') return detail
      if (Array.isArray(detail)) {
        return detail
          .map((d) => (d && typeof d === 'object' && 'msg' in d ? String((d as { msg: unknown }).msg) : ''))
          .filter(Boolean)
          .join('; ')
      }
    }
  } catch {
    // The body is not JSON. Use the status text.
  }
  return res.statusText || `Request failed (${res.status})`
}

export class ApiClient {
  private readonly base: string
  private readonly key: string
  private readonly doFetch: FetchLike
  private readonly onUnauthorized?: () => void

  constructor(opts: ClientOptions) {
    this.base = opts.baseUrl.replace(/\/+$/, '')
    this.key = opts.apiKey
    this.doFetch = opts.fetchImpl ?? ((i, init) => fetch(i, init))
    this.onUnauthorized = opts.onUnauthorized
  }

  private async raw(path: string, init: RequestInit = {}): Promise<Response> {
    const headers = new Headers(init.headers)
    headers.set('X-API-Key', this.key)
    let res: Response
    try {
      res = await this.doFetch(`${this.base}${path}`, { ...init, headers, credentials: 'omit', referrerPolicy: 'no-referrer' })
    } catch (err) {
      if (err instanceof DOMException && err.name === 'AbortError') throw err
      throw new NetworkError()
    }
    if (!res.ok) {
      if (res.status === 401) this.onUnauthorized?.()
      throw new ApiError(res.status, await errorMessage(res))
    }
    return res
  }

  private async json<T>(path: string, init?: RequestInit): Promise<T> {
    const res = await this.raw(path, init)
    return (await res.json()) as T
  }

  private post<T>(path: string, body: unknown): Promise<T> {
    return this.json<T>(path, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    })
  }

  me() {
    return this.json<Me>('/v1/me')
  }

  alerts(p?: { day?: string; status?: string; society_id?: string }) {
    return this.json<Alert[]>(`/v1/alerts${toQuery(p)}`)
  }
  alert(id: string) {
    return this.json<Alert>(`/v1/alerts/${encodeURIComponent(id)}`)
  }
  alertAction(id: string, body: { action: AlertAction; note?: string; resolution?: Resolution; sample_id?: string }) {
    return this.post<Alert>(`/v1/alerts/${encodeURIComponent(id)}/actions`, { action_id: crypto.randomUUID(), ...body })
  }

  collections(p?: { day?: string; shift?: string; farmer_code?: string; society_id?: string; limit?: number }) {
    return this.json<CollectionRecord[]>(`/v1/collections${toQuery(p)}`)
  }
  verifyChain(deviceId?: string) {
    return this.json<ChainReport>(`/v1/collections/verify-chain${toQuery({ device_id: deviceId })}`)
  }

  /** Read the farmer list and keep the code only. Names and phone numbers are dropped at once. */
  async farmerRefs(societyId?: string): Promise<FarmerRef[]> {
    const rows = await this.json<{ id: string; society_id: string; code: string }[]>(
      `/v1/farmers${toQuery({ society_id: societyId })}`,
    )
    return rows.map(({ id, society_id, code }) => ({ id, society_id, code }))
  }

  rapidTests(p?: { alert_id?: string; farmer_code?: string; society_id?: string }) {
    return this.json<RapidTest[]>(`/v1/rapid-tests${toQuery(p)}`)
  }
  async rapidTestPhoto(id: string): Promise<Blob> {
    const res = await this.raw(`/v1/rapid-tests/${encodeURIComponent(id)}/photo`)
    return res.blob()
  }

  samples(p?: { society_id?: string }) {
    return this.json<Sample[]>(`/v1/samples${toQuery(p)}`)
  }
  labResults(p?: { sample_id?: string; society_id?: string }) {
    return this.json<LabResult[]>(`/v1/lab-results${toQuery(p)}`)
  }
  postLabResult(body: Omit<LabResult, 'id' | 'society_id'> & { id?: string }) {
    return this.post<{ id: string; sample_id: string }>('/v1/lab-results', body)
  }

  audit(p?: { entity_type?: string; entity_id?: string; limit?: number }) {
    return this.json<AuditEntry[]>(`/v1/audit${toQuery(p)}`)
  }

  caseReport(body: { alert_id: string; provider: string }) {
    return this.post<ReportOut>('/v1/reports/case', { lang: 'en', ...body })
  }
  monthlyReport(body: { month: string; society_id?: string | null; provider: string }) {
    return this.post<ReportOut>('/v1/reports/monthly', { lang: 'en', ...body, society_id: body.society_id ?? null })
  }
}
