import { render, screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import { SafeMarkdown } from './markdown'

describe('SafeMarkdown', () => {
  it('drops raw HTML and scripts', () => {
    const { container } = render(<SafeMarkdown source={'Hello <script>window.x=1</script><img src=x onerror=alert(1)> world'} />)
    expect(container.querySelector('script')).toBeNull()
    expect(container.querySelector('img')).toBeNull()
    expect(container.innerHTML).not.toContain('onerror')
  })
  it('does not load images', () => {
    const { container } = render(<SafeMarkdown source={'![chart](https://evil.example/p.png)'} />)
    expect(container.querySelector('img')).toBeNull()
    expect(screen.getByText(/\[image: chart\]/)).toBeInTheDocument()
  })
  it('does not make a link for a javascript: URL', () => {
    render(<SafeMarkdown source={'[click](javascript:alert(1))'} />)
    expect(screen.queryByRole('link')).toBeNull()
    expect(screen.getByText('click')).toBeInTheDocument()
  })
  it('opens a safe link with noopener', () => {
    render(<SafeMarkdown source={'[docs](https://example.org)'} />)
    expect(screen.getByRole('link', { name: 'docs' })).toHaveAttribute('rel', expect.stringContaining('noopener'))
  })
  it('renders a table', () => {
    render(<SafeMarkdown source={'| a | b |\n|---|---|\n| 1 | 2 |'} />)
    expect(screen.getByRole('table')).toBeInTheDocument()
  })
})
