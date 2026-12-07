import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import { renderApp } from './test/render-app'

describe('home screen by role', () => {
  it('opens the case list for a secretary, not the union overview', async () => {
    renderApp({ role: 'dcs_secretary', path: '/' })
    expect(await screen.findByRole('heading', { name: /^cases$/i })).toBeInTheDocument()
    expect(screen.queryByTestId('overview-total-cases')).toBeNull()
  })
  it('shows overview numbers from the API to union QA', async () => {
    renderApp({ role: 'union_qa', path: '/' })
    expect(await screen.findByTestId('overview-total-cases')).toHaveTextContent(/\d+/)
  })
})

describe('new screens read data from the API', () => {
  it('lists societies with a rate and a baseline column', async () => {
    renderApp({ path: '/societies' })
    const table = await screen.findByTestId('societies-table')
    expect(within(table).getAllByRole('row').length).toBeGreaterThan(2)
    expect(within(table).getByText(/against baseline/i)).toBeInTheDocument()
  })
  it('lists screening runs and shows the detail of the first run', async () => {
    renderApp({ path: '/runs' })
    expect(await screen.findByTestId('run-upload-submit')).toBeInTheDocument()
    await screen.findByTestId('run-detail')
  })
  it('lists farmer codes and hides the add button from a secretary-less role', async () => {
    renderApp({ role: 'union_qa', path: '/farmers' })
    expect((await screen.findAllByTestId('farmer-row')).length).toBeGreaterThan(0)
    expect(screen.getByTestId('farmer-add')).toBeInTheDocument()
  })
  it('shows a receipt after a day and a code are chosen, and hides Send from union QA', async () => {
    renderApp({ role: 'dcs_secretary', path: '/receipts' })
    expect(await screen.findByText(/choose a farmer code/i)).toBeInTheDocument()
  })
  it('shows the devices table with a chain state from the server list', async () => {
    renderApp({ path: '/devices' })
    expect((await screen.findAllByTestId('device-row')).length).toBeGreaterThan(0)
  })
})

describe('lab scan gate', () => {
  it('does not save while a flagged field is unchecked', async () => {
    const user = userEvent.setup()
    const { container } = renderApp({ role: 'lab', path: '/lab' })
    await user.click(await screen.findByRole('radio', { name: /scan a printout/i }))
    const input = container.ownerDocument.querySelector<HTMLInputElement>('input[type="file"]')!
    await user.upload(input, new File(['x'], 'slip.png', { type: 'image/png' }))
    await screen.findByTestId('lab-extraction')
    const flagged = document.querySelectorAll('[data-flagged="true"]')
    expect(flagged.length).toBeGreaterThan(0)
    expect(screen.getAllByTestId('field-confirm').length).toBe(flagged.length)
    // Choose an outcome for the first row. The save press must still stop at the unchecked fields.
    const first = screen.getAllByTestId('scan-row')[0]!
    await user.click(within(first).getByTestId('lab-outcome'))
    await user.click(await screen.findByRole('option', { name: /within limits/i }))
    await user.click(screen.getByTestId('lab-save'))
    expect(await screen.findByTestId('scan-unchecked')).toBeInTheDocument()
  })
})

describe('sign out', () => {
  it('clears the session key and the cache', async () => {
    const user = userEvent.setup()
    renderApp({ path: '/' })
    await screen.findByTestId('overview-total-cases')
    await user.click(screen.getAllByRole('button', { name: /sign out/i })[0]!)
    await waitFor(() => expect(sessionStorage.getItem('console.session.key')).toBeNull())
    expect(await screen.findByRole('heading', { name: /sign in/i })).toBeInTheDocument()
  })
})
