// Shape checks at the client boundary. The OpenAPI types describe what the server should send. A wrong API address
// (a web page, another service) or a server of another version can send something else. These guards turn that into
// one clear error before any screen reads a field that is not there. Only the two payloads that every screen needs
// are checked in full: /v1/me and /v1/alerts.
import type { Alert, Me } from './types'

/** The server answered, but not with the shape that this console needs. */
export class ShapeError extends Error {
  constructor(what: string, detail: string) {
    super(`The server answered ${what} with an unexpected shape (${detail}). Check that the API address points to the milk quality API of the same version.`)
    this.name = 'ShapeError'
  }
}

const ROLES = ['device', 'dcs_secretary', 'union_qa', 'lab']
const STATUSES = ['open', 'acknowledged', 'retest_pending', 'lab_pending', 'resolved']
const SEVERITIES = ['info', 'watch', 'review']

const isRecord = (v: unknown): v is Record<string, unknown> => typeof v === 'object' && v !== null && !Array.isArray(v)
const isString = (v: unknown): v is string => typeof v === 'string'
const isNullableString = (v: unknown): v is string | null => v === null || typeof v === 'string'

export function parseMe(value: unknown): Me {
  if (!isRecord(value)) throw new ShapeError('/v1/me', 'not an object')
  if (!isString(value.role) || !ROLES.includes(value.role)) throw new ShapeError('/v1/me', 'unknown role')
  if (!isString(value.union_id)) throw new ShapeError('/v1/me', 'union_id is missing')
  for (const k of ['society_id', 'device_id', 'society_name'] as const) {
    if (!isNullableString(value[k])) throw new ShapeError('/v1/me', `${k} is not text or null`)
  }
  const providers = value.enabled_report_providers
  if (!Array.isArray(providers) || !providers.every(isString)) throw new ShapeError('/v1/me', 'enabled_report_providers is not a list of text')
  return value as unknown as Me
}

function checkAlert(a: unknown, i: number): asserts a is Alert {
  const where = `alert ${i}`
  if (!isRecord(a)) throw new ShapeError('/v1/alerts', `${where} is not an object`)
  for (const k of ['id', 'society_id', 'farmer_id', 'record_id', 'day', 'kind', 'created_at', 'updated_at'] as const) {
    if (!isString(a[k])) throw new ShapeError('/v1/alerts', `${where}: ${k} is not text`)
  }
  if (a.shift !== 'AM' && a.shift !== 'PM') throw new ShapeError('/v1/alerts', `${where}: shift`)
  if (!isString(a.status) || !STATUSES.includes(a.status)) throw new ShapeError('/v1/alerts', `${where}: status`)
  if (!isString(a.severity) || !SEVERITIES.includes(a.severity)) throw new ShapeError('/v1/alerts', `${where}: severity`)
  if (typeof a.score !== 'number') throw new ShapeError('/v1/alerts', `${where}: score is not a number`)
  if (!isRecord(a.details)) throw new ShapeError('/v1/alerts', `${where}: details is not an object`)
  const d = a.decision
  if (d !== null && d !== undefined && (!isRecord(d) || typeof d.priority !== 'number' || typeof d.confidence !== 'number')) {
    throw new ShapeError('/v1/alerts', `${where}: decision`)
  }
}

export function parseAlerts(value: unknown): Alert[] {
  if (!Array.isArray(value)) throw new ShapeError('/v1/alerts', 'not a list')
  for (let i = 0; i < value.length; i++) checkAlert(value[i], i)
  return value as Alert[]
}

export function parseAlert(value: unknown): Alert {
  checkAlert(value, 0)
  return value
}
