import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import { renderApp } from './test/render-app'

async function nav() {
  return within(await screen.findByRole('navigation', { name: /main/i }))
}

describe('demo mode label', () => {
  it('shows the Sample data banner on every screen', async () => {
    renderApp({ path: '/cases' })
    expect(await screen.findByTestId('demo-banner')).toHaveTextContent('Sample data')
  })
})

describe('role gating', () => {
  it('shows every screen to union QA', async () => {
    renderApp({ role: 'union_qa' })
    const n = await nav()
    for (const name of [/overview/i, /cases/i, /societies/i, /lab/i, /reports/i, /experiments/i, /devices/i]) {
      expect(n.getByRole('link', { name })).toBeInTheDocument()
    }
  })
  it('hides reports, experiments and societies from a society secretary', async () => {
    renderApp({ role: 'dcs_secretary' })
    const n = await nav()
    expect(n.getByRole('link', { name: /cases/i })).toBeInTheDocument()
    expect(n.queryByRole('link', { name: /reports/i })).toBeNull()
    expect(n.queryByRole('link', { name: /experiments/i })).toBeNull()
    expect(n.queryByRole('link', { name: /societies/i })).toBeNull()
  })
  it('sends a lab user to the lab screen and hides the inbox', async () => {
    renderApp({ role: 'lab' })
    const n = await nav()
    expect(n.queryByRole('link', { name: /^cases/i })).toBeNull()
    await waitFor(() => expect(n.getByRole('link', { name: /^lab/i })).toHaveAttribute('aria-current', 'page'))
  })
  it('shows a message when a role opens a screen by URL', async () => {
    renderApp({ role: 'dcs_secretary', path: '/experiments' })
    expect(await screen.findByText(/role cannot open this screen/i)).toBeInTheDocument()
  })
})

describe('session storage', () => {
  it('keeps the key in sessionStorage only', async () => {
    const user = userEvent.setup()
    renderApp({ path: '/' })
    await nav()
    expect(sessionStorage.getItem('console.session.key')).toBeTruthy()
    expect(JSON.stringify({ ...localStorage })).not.toContain('demo-key')
    await user.keyboard('{Control>}k{/Control}')
    expect(await screen.findByRole('dialog')).toBeInTheDocument()
  })
})
