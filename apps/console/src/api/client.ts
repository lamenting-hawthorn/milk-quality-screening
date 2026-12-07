// Typed API client. It uses fetch and the X-API-Key header.
// The key never goes in a URL and never goes in a log line or an error message.
import { parseAlert, parseAlerts, parseMe, ShapeError } from './guards'
import type {
  Alert,
  AlertAction,
  AuditEntry,
  ChainReport,
  CollectionRecord,
  DocType,
  Drift,
  DeviceRow,
  Extraction,
  Farmer,
  FarmerIn,
  FarmerRef,
  Health,
  LabResult,
  LabResultIn,
  Me,
  Overview,
  RapidTest,
  Receipt,
  ReferenceReading,
  ReferenceReadingIn,
  ReportOut,
  Resolution,
  RunDetail,
  RunSummary,
  Sample,
  Societies,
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

/** The request did not reach an API. `reason` tells a wrong address from a blocked one. */
export class NetworkError extends Error {
  readonly reason: 'unreachable' | 'blocked_by_csp'
  constructor(message = 'The server did not answer. Check the network and the API address.', reason: 'unreachable' | 'blocked_by_csp' = 'unreachable') {
    super(message)
    this.name = 'NetworkError'
    this.reason = reason
  }
}

export type FetchLike = (input: string, init?: RequestInit) => Promise<Response>

export interface ClientOptions {
  baseUrl: string
  apiKey: string
  fetchImpl?: FetchLike
  onUnauthorized?: () => void
}

// The browser reports a request that the Content Security Policy blocks as a plain network error. It also fires a
// "securitypolicyviolation" event. Keep the last blocked address so the error text can name the real cause.
let lastBlocked: { origin: string; at: number } | null = null
if (typeof document !== 'undefined') {
  document.addEventListener('securitypolicyviolation', (e) => {
    if (!e.effectiveDirective.startsWith('connect-src')) return
    try {
      lastBlocked = { origin: new URL(e.blockedURI).origin, at: Date.now() }
    } catch {
      lastBlocked = null
    }
  })
}
function blockedByPolicy(url: string): boolean {
  try {
    return !!lastBlocked && lastBlocked.origin === new URL(url).origin && Date.now() - lastBlocked.at < 5000
  } catch {
    return false
  }
}
export function describeNetworkFailure(url: string): NetworkError {
  const origin = (() => {
    try {
      return new URL(url).origin
    } catch {
      return url
    }
  })()
  if (blockedByPolicy(url)) {
    return new NetworkError(
      `The browser blocked the connection to ${origin} because the Content Security Policy of this console does not allow it. Add the origin to VITE_CSP_CONNECT_EXTRA and build again.`,
      'blocked_by_csp',
    )
  }
  return new NetworkError(`No answer from ${origin}. Check the API address, that the server runs, and that it allows this origin (DCS_CORS_ORIGINS).`)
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

type Params = Record<string, string | number | undefined | null>

function toQuery(params?: Params): string {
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

  /** `anonymous` leaves the key out. /healthz needs none, so the key is not sent there. */
  private async raw(path: string, init: RequestInit = {}, anonymous = false): Promise<Response> {
    const headers = new Headers(init.headers)
    if (!anonymous) headers.set('X-API-Key', this.key)
    const url = `${this.base}${path}`
    let res: Response
    try {
      res = await this.doFetch(url, { ...init, headers, credentials: 'omit', referrerPolicy: 'no-referrer' })
    } catch (err) {
      if (err instanceof DOMException && err.name === 'AbortError') throw err
      throw describeNetworkFailure(url || this.base)
    }
    if (!res.ok) {
      if (res.status === 401 && !anonymous) this.onUnauthorized?.()
      throw new ApiError(res.status, await errorMessage(res))
    }
    return res
  }

  private async json<T = unknown>(path: string, init?: RequestInit, anonymous = false): Promise<T> {
    const res = await this.raw(path, init, anonymous)
    try {
      return (await res.json()) as T
    } catch {
      throw new ShapeError(path, 'the body is not JSON')
    }
  }

  private post<T>(path: string, body: unknown): Promise<T> {
    return this.json<T>(path, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) })
  }
  /** The browser sets the multipart boundary. Do not set Content-Type here. */
  private upload<T>(path: string, form: FormData): Promise<T> {
    return this.json<T>(path, { method: 'POST', body: form })
  }

  health() {
    return this.json<Health>('/healthz', undefined, true)
  }
  async me(): Promise<Me> {
    return parseMe(await this.json('/v1/me'))
  }

  async alerts(p?: { day?: string; status?: string; society_id?: string }): Promise<Alert[]> {
    return parseAlerts(await this.json(`/v1/alerts${toQuery(p)}`))
  }
  async alert(id: string): Promise<Alert> {
    return parseAlert(await this.json(`/v1/alerts/${encodeURIComponent(id)}`))
  }
  async alertAction(id: string, body: { action: AlertAction; note?: string; resolution?: Resolution; sample_id?: string }): Promise<Alert> {
    return parseAlert(await this.post(`/v1/alerts/${encodeURIComponent(id)}/actions`, { action_id: crypto.randomUUID(), ...body }))
  }

  overview(p?: { days?: number; as_of?: string }) {
    return this.json<Overview>(`/v1/overview${toQuery(p)}`)
  }
  societies(p?: { days?: number; as_of?: string }) {
    return this.json<Societies>(`/v1/societies${toQuery(p)}`)
  }
  async devices(): Promise<DeviceRow[]> {
    return (await this.json<{ devices: DeviceRow[] }>('/v1/devices')).devices
  }
  drift(p?: { days?: number; as_of?: string; society_id?: string; source?: 'lab' | 'plant' }) {
    return this.json<Drift>(`/v1/drift${toQuery(p)}`)
  }

  collections(p?: { day?: string; shift?: string; farmer_code?: string; society_id?: string; limit?: number }) {
    return this.json<CollectionRecord[]>(`/v1/collections${toQuery(p)}`)
  }
  verifyChain(deviceId: string) {
    return this.json<ChainReport>(`/v1/collections/verify-chain${toQuery({ device_id: deviceId })}`)
  }

  /** Farmer ids and codes. The API sends no name and no phone number on this path. */
  farmerCodes(societyId?: string) {
    return this.json<FarmerRef[]>(`/v1/farmers/codes${toQuery({ society_id: societyId })}`)
  }
  createFarmer(body: FarmerIn) {
    return this.post<Farmer>('/v1/farmers', body)
  }

  rapidTests(p?: { alert_id?: string; farmer_code?: string; society_id?: string }) {
    return this.json<RapidTest[]>(`/v1/rapid-tests${toQuery(p)}`)
  }
  async rapidTestPhoto(id: string): Promise<Blob> {
    return (await this.raw(`/v1/rapid-tests/${encodeURIComponent(id)}/photo`)).blob()
  }

  samples(p?: { society_id?: string }) {
    return this.json<Sample[]>(`/v1/samples${toQuery(p)}`)
  }
  labResults(p?: { sample_id?: string; society_id?: string }) {
    return this.json<LabResult[]>(`/v1/lab-results${toQuery(p)}`)
  }
  postLabResult(body: LabResultIn) {
    return this.post<{ id: string; sample_id: string; duplicate?: boolean | null }>('/v1/lab-results', body)
  }
  referenceReadings(limit = 100) {
    return this.json<ReferenceReading[]>(`/v1/reference-readings${toQuery({ limit })}`)
  }
  postReferenceReading(body: ReferenceReadingIn) {
    return this.post<ReferenceReading>('/v1/reference-readings', body)
  }

  /** Propose field values from a photo. The server saves nothing. A person confirms each flagged field. */
  extract(photo: File, docType: DocType = 'lab_result') {
    const form = new FormData()
    form.set('doc_type', docType)
    form.set('photo', photo, photo.name)
    return this.upload<Extraction>('/v1/extractions', form)
  }

  async screeningRuns(): Promise<RunSummary[]> {
    return (await this.json<{ runs: RunSummary[] }>('/v1/screening-runs')).runs
  }
  screeningRun(id: string) {
    return this.json<RunDetail>(`/v1/screening-runs/${encodeURIComponent(id)}`)
  }
  uploadScreeningRun(file: File) {
    const form = new FormData()
    form.set('file', file, file.name)
    return this.upload<RunSummary>('/v1/screening-runs', form)
  }

  receipts(p: { day: string; farmer_code: string; lang?: string }) {
    return this.json<Receipt[]>(`/v1/receipts${toQuery(p)}`)
  }
  sendReceipt(recordId: string, p?: { channel?: string; lang?: string }) {
    return this.json<Receipt>(`/v1/receipts/${encodeURIComponent(recordId)}/send${toQuery(p)}`, { method: 'POST' })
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
