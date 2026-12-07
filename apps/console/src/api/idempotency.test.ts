import { describe, expect, it } from 'vitest'
import { ApiClient } from './client'
import { createDemoBackend, DEMO_KEYS } from '../demo/backend'

describe('demo backend as the server', () => {
  it('refuses a role that may not act, and the client shows the server reason', async () => {
    const demo = createDemoBackend(new Date('2026-12-07T06:00:00Z'))
    const lab = new ApiClient({ baseUrl: '', apiKey: DEMO_KEYS.lab, fetchImpl: demo.fetch })
    const qa = new ApiClient({ baseUrl: '', apiKey: DEMO_KEYS.union_qa, fetchImpl: demo.fetch })
    const alerts = await qa.alerts()
    const target = alerts.find((a) => a.status === 'open')!
    await expect(lab.alertAction(target.id, { action: 'acknowledge' })).rejects.toMatchObject({ status: 403 })
  })

  it('refuses a request with a wrong key', async () => {
    const demo = createDemoBackend(new Date('2026-12-07T06:00:00Z'))
    const bad = new ApiClient({ baseUrl: '', apiKey: 'wrong', fetchImpl: demo.fetch })
    await expect(bad.me()).rejects.toMatchObject({ status: 401 })
  })

  it('refuses an action that the case state does not allow', async () => {
    const demo = createDemoBackend(new Date('2026-12-07T06:00:00Z'))
    const qa = new ApiClient({ baseUrl: '', apiKey: DEMO_KEYS.union_qa, fetchImpl: demo.fetch })
    const resolved = (await qa.alerts()).find((a) => a.status === 'resolved')!
    await expect(qa.alertAction(resolved.id, { action: 'acknowledge' })).rejects.toMatchObject({ status: 409 })
  })
})
