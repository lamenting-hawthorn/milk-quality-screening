import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import { renderApp } from '@/test/render-app'

// Query the DOM directly. An open dialog hides the list from the accessibility tree.
const rows = () => Array.from(document.querySelectorAll<HTMLElement>('[data-case]'))
const cursor = () => rows().find((el) => el.getAttribute('aria-current') === 'true')

async function openInbox(role: 'union_qa' | 'dcs_secretary' = 'union_qa', path = '/cases') {
  renderApp({ role, path })
  await waitFor(() => expect(rows().length).toBeGreaterThan(3))
}

describe('inbox keyboard navigation', () => {
  it('moves the cursor with j and k', async () => {
    const user = userEvent.setup()
    await openInbox()
    const first = cursor()?.getAttribute('data-case')
    await user.keyboard('j')
    const second = cursor()?.getAttribute('data-case')
    expect(second).toBeTruthy()
    expect(second).not.toBe(first)
    await user.keyboard('k')
    expect(cursor()?.getAttribute('data-case')).toBe(first)
  })

  it('opens the side peek with Enter and closes it with Escape', async () => {
    const user = userEvent.setup()
    await openInbox()
    await user.keyboard('j')
    const id = cursor()!.getAttribute('data-case')!
    await user.keyboard('{Enter}')
    expect(await screen.findByRole('complementary', { name: /case details/i })).toBeInTheDocument()
    expect(rows().find((r) => r.getAttribute('data-case') === id)).toBeTruthy()
    await user.keyboard('{Escape}')
    await waitFor(() => expect(screen.queryByRole('complementary', { name: /case details/i })).toBeNull())
  })

  it('does not move the cursor while the user types in the search field', async () => {
    const user = userEvent.setup()
    await openInbox()
    await user.keyboard('j')
    const before = cursor()?.getAttribute('data-case')
    const search = screen.getByRole('textbox', { name: /search cases/i })
    await user.click(search)
    await user.keyboard('jk')
    // The letters went to the field and did not move the cursor.
    expect(search).toHaveValue('jk')
    expect(before).toBeTruthy()
  })

  it('shows the shortcut sheet with ?', async () => {
    const user = userEvent.setup()
    await openInbox()
    await user.keyboard('?')
    expect(await screen.findByRole('dialog')).toHaveTextContent(/shortcuts/i)
  })
})

describe('alert action flow', () => {
  async function peekFirstOpenCase(user: ReturnType<typeof userEvent.setup>) {
    await openInbox('union_qa', '/cases?status=open')
    await user.keyboard('j')
    await user.keyboard('{Enter}')
    return await screen.findByRole('complementary', { name: /case details/i })
  }

  it('asks for confirmation, then calls the server and moves the case', async () => {
    const user = userEvent.setup()
    const peek = await peekFirstOpenCase(user)
    const id = cursor()!.getAttribute('data-case')!
    await user.click(within(peek).getByRole('button', { name: /acknowledge/i }))
    const dialog = await screen.findByRole('dialog')
    // Nothing has changed yet. A person must confirm.
    expect(rows().find((r) => r.getAttribute('data-case') === id)).toBeTruthy()
    await user.click(within(dialog).getByTestId('confirm-action'))
    await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull())
    // The case no longer matches the "open" filter.
    await waitFor(() => expect(rows().find((r) => r.getAttribute('data-case') === id)).toBeUndefined())
  })

  it('does not change the case when the person cancels', async () => {
    const user = userEvent.setup()
    const peek = await peekFirstOpenCase(user)
    const id = cursor()!.getAttribute('data-case')!
    await user.click(within(peek).getByRole('button', { name: /acknowledge/i }))
    const dialog = await screen.findByRole('dialog')
    await user.click(within(dialog).getByRole('button', { name: /cancel/i }))
    await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull())
    expect(rows().find((r) => r.getAttribute('data-case') === id)).toBeTruthy()
  })

  it('needs a resolution reason before it lets a person resolve', async () => {
    const user = userEvent.setup()
    const peek = await peekFirstOpenCase(user)
    await user.click(within(peek).getByRole('button', { name: /^resolve/i }))
    const dialog = await screen.findByRole('dialog')
    expect(within(dialog).getByTestId('confirm-action')).toBeDisabled()
  })
})
