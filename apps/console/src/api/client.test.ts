import { describe, expect, it, vi } from 'vitest'
import { ApiClient, ApiError, NetworkError, parseBaseUrl, type FetchLike } from './client'

const ok = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } })

const ME = { role: 'union_qa', union_id: 'u1', society_id: null, society_name: null, device_id: null, enabled_report_providers: ['template'] }
const ALERT = { id: 'a1', society_id: 's1', farmer_id: 'f1', record_id: 'r1', day: '2026-01-01', shift: 'AM', kind: 'x', status: 'open', severity: 'watch', score: 0.5, details: {}, decision: null, created_at: '2026-01-01T00:00:00Z', updated_at: '2026-01-01T00:00:00Z' }

function make(fetchImpl: FetchLike, onUnauthorized?: () => void) {
  return new ApiClient({ baseUrl: 'https://api.example.org/', apiKey: 'secret-key-123', fetchImpl, onUnauthorized })
}

describe('ApiClient', () => {
  it('sends the key in a header and never in the URL', async () => {
    const fetchImpl = vi.fn<FetchLike>().mockResolvedValue(ok(ME))
    await make(fetchImpl).me()
    const [url, init] = fetchImpl.mock.calls[0]!
    expect(url).toBe('https://api.example.org/v1/me')
    expect(url).not.toContain('secret-key-123')
    expect(new Headers(init?.headers).get('X-API-Key')).toBe('secret-key-123')
    expect(init?.credentials).toBe('omit')
    expect(init?.referrerPolicy).toBe('no-referrer')
  })

  it('keeps the key out of the URL for photo requests', async () => {
    const fetchImpl = vi.fn<FetchLike>().mockResolvedValue(new Response('x', { status: 200 }))
    await make(fetchImpl).rapidTestPhoto('abc')
    expect(fetchImpl.mock.calls[0]![0]).not.toContain('secret-key-123')
    expect(new Headers(fetchImpl.mock.calls[0]![1]?.headers).get('X-API-Key')).toBe('secret-key-123')
  })

  it('maps an error status to an ApiError with the server detail', async () => {
    const fetchImpl = vi.fn<FetchLike>().mockResolvedValue(ok({ detail: 'Role may not do this' }, 403))
    await expect(make(fetchImpl).me()).rejects.toMatchObject({ name: 'ApiError', status: 403, message: 'Role may not do this' })
  })

  it('joins validation messages from a list detail', async () => {
    const fetchImpl = vi.fn<FetchLike>().mockResolvedValue(ok({ detail: [{ msg: 'a is bad' }, { msg: 'b is bad' }] }, 422))
    await expect(make(fetchImpl).me()).rejects.toThrow('a is bad; b is bad')
  })

  it('calls onUnauthorized for a 401', async () => {
    const onUnauthorized = vi.fn()
    const fetchImpl = vi.fn<FetchLike>().mockResolvedValue(ok({ detail: 'Invalid API key' }, 401))
    await expect(make(fetchImpl, onUnauthorized).me()).rejects.toBeInstanceOf(ApiError)
    expect(onUnauthorized).toHaveBeenCalledOnce()
  })

  it('does not call onUnauthorized for a 403', async () => {
    const onUnauthorized = vi.fn()
    const fetchImpl = vi.fn<FetchLike>().mockResolvedValue(ok({ detail: 'no' }, 403))
    await expect(make(fetchImpl, onUnauthorized).me()).rejects.toBeInstanceOf(ApiError)
    expect(onUnauthorized).not.toHaveBeenCalled()
  })

  it('maps a failed fetch to a NetworkError that does not hold the key', async () => {
    const fetchImpl = vi.fn<FetchLike>().mockRejectedValue(new TypeError('Failed to fetch'))
    const err = await make(fetchImpl).me().catch((e: unknown) => e)
    expect(err).toBeInstanceOf(NetworkError)
    expect(String((err as Error).message)).not.toContain('secret-key-123')
  })

  it('sends an action with a new action_id each time', async () => {
    const fetchImpl = vi.fn<FetchLike>().mockImplementation(() => Promise.resolve(ok(ALERT)))
    const client = make(fetchImpl)
    await client.alertAction('case-1', { action: 'acknowledge' })
    await client.alertAction('case-1', { action: 'acknowledge' })
    const ids = fetchImpl.mock.calls.map(([, init]) => (JSON.parse(String(init?.body)) as { action_id: string }).action_id)
    expect(ids[0]).toMatch(/^[0-9a-f-]{36}$/)
    expect(ids[0]).not.toBe(ids[1])
    expect(fetchImpl.mock.calls[0]![1]?.method).toBe('POST')
  })

  it('reads farmer codes from the codes endpoint, which holds no name and no phone', async () => {
    const fetchImpl = vi.fn<FetchLike>().mockResolvedValue(ok([{ id: 'f1', society_id: 's1', code: 'F-0001', language: 'hi', notify_consent: true }]))
    const rows = await make(fetchImpl).farmerCodes()
    expect(String(fetchImpl.mock.calls[0]![0])).toContain('/v1/farmers/codes')
    expect(rows).toEqual([{ id: 'f1', society_id: 's1', code: 'F-0001', language: 'hi', notify_consent: true }])
  })
})

describe('malformed payloads', () => {
  it('rejects a /v1/me answer without the provider list', async () => {
    const fetchImpl = vi.fn<FetchLike>().mockResolvedValue(ok({ ...ME, enabled_report_providers: undefined }))
    await expect(make(fetchImpl).me()).rejects.toThrow(/unexpected shape/)
  })
  it('rejects an alert list with a wrong field', async () => {
    const fetchImpl = vi.fn<FetchLike>().mockResolvedValue(ok([{ ...ALERT, score: 'high' }]))
    await expect(make(fetchImpl).alerts()).rejects.toThrow(/unexpected shape/)
  })
  it('rejects an answer that is not a list', async () => {
    const fetchImpl = vi.fn<FetchLike>().mockResolvedValue(ok({ alerts: [] }))
    await expect(make(fetchImpl).alerts()).rejects.toThrow(/unexpected shape/)
  })
})

describe('mid-session 401', () => {
  it('calls onUnauthorized once and throws an ApiError', async () => {
    const onUnauthorized = vi.fn()
    const fetchImpl = vi.fn<FetchLike>().mockResolvedValue(ok({ detail: 'bad key' }, 401))
    await expect(make(fetchImpl, onUnauthorized).alerts()).rejects.toBeInstanceOf(ApiError)
    expect(onUnauthorized).toHaveBeenCalledTimes(1)
  })
})

describe('parseBaseUrl', () => {
  it.each([
    ['https://api.example.org', true],
    ['http://localhost:8000', true],
    ['http://127.0.0.1:8000', true],
    ['http://api.example.org', false],
    ['https://user:pass@api.example.org', false],
    ['ftp://api.example.org', false],
    ['not a url', false],
    ['', false],
  ])('%s -> %s', (value, valid) => {
    expect(parseBaseUrl(value) !== null).toBe(valid)
  })
})
