import { mkdtempSync, readFileSync, readdirSync, rmSync, statSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join, resolve } from 'node:path'
import { afterAll, beforeAll, describe, expect, it } from 'vitest'
import { build } from 'vite'

// These tests run the real production build. They check the output, not the config.

const root = resolve(import.meta.dirname, '..')
const API_ORIGIN = 'https://api.example.org'
const EXTRA_ORIGIN = 'https://lab.example.org'
const ENTRY_BUDGET_BYTES = 400 * 1000

type Built = { dir: string; headers: string; html: string }

async function buildInto(outDir: string, env: Record<string, string | undefined>): Promise<Built> {
  const saved = Object.fromEntries(Object.keys(env).map((k) => [k, process.env[k]]))
  for (const [k, v] of Object.entries(env)) {
    if (v === undefined) delete process.env[k]
    else process.env[k] = v
  }
  try {
    await build({ root, logLevel: 'silent', build: { outDir, emptyOutDir: true } })
  } finally {
    for (const [k, v] of Object.entries(saved)) {
      if (v === undefined) delete process.env[k]
      else process.env[k] = v
    }
  }
  return {
    dir: outDir,
    headers: readFileSync(join(outDir, '_headers'), 'utf8'),
    html: readFileSync(join(outDir, 'index.html'), 'utf8').replaceAll('&#39;', "'"),
  }
}

const policyIn = (text: string, pattern: RegExp): string => {
  const m = pattern.exec(text)
  if (!m) throw new Error(`No policy found with ${pattern}`)
  return m[1]!.trim()
}
const headerPolicy = (text: string) => policyIn(text, /Content-Security-Policy:\s*(.+)$/m)
const metaPolicy = (html: string) => policyIn(html, /http-equiv="Content-Security-Policy"\s+content="([^"]+)"/)
const directive = (policy: string, name: string): string[] => {
  const found = policy.split(';').map((d) => d.trim().split(/\s+/)).find((d) => d[0] === name)
  if (!found) throw new Error(`No ${name} directive in: ${policy}`)
  return found.slice(1)
}

let withApi: Built
let withoutApi: Built
let scratch: string

beforeAll(async () => {
  scratch = mkdtempSync(join(tmpdir(), 'console-build-test-'))
  withApi = await buildInto(join(scratch, 'with-api'), {
    VITE_API_BASE_URL: `${API_ORIGIN}/v1`,
    VITE_CSP_CONNECT_EXTRA: EXTRA_ORIGIN,
  })
  withoutApi = await buildInto(join(scratch, 'without-api'), { VITE_API_BASE_URL: undefined, VITE_CSP_CONNECT_EXTRA: undefined })
})

afterAll(() => rmSync(scratch, { recursive: true, force: true }))

describe('dist/_headers', () => {
  it('puts the API origin and the extra origin in connect-src', () => {
    expect(directive(headerPolicy(withApi.headers), 'connect-src')).toEqual(["'self'", API_ORIGIN, EXTRA_ORIGIN])
  })
  it('drops the path of the API address', () => {
    expect(withApi.headers).not.toContain('/v1')
  })
  it('keeps only self when no API address is set', () => {
    expect(directive(headerPolicy(withoutApi.headers), 'connect-src')).toEqual(["'self'"])
  })
  it('leaves no placeholder token', () => {
    expect(withApi.headers).not.toContain('__API_ORIGINS__')
    expect(withoutApi.headers).not.toContain('__API_ORIGINS__')
  })
  it("has frame-ancestors 'none'", () => {
    expect(directive(headerPolicy(withApi.headers), 'frame-ancestors')).toEqual(["'none'"])
  })
  it('has the other required directives', () => {
    const policy = headerPolicy(withApi.headers)
    expect(directive(policy, 'default-src')).toEqual(["'none'"])
    expect(directive(policy, 'script-src')).toEqual(["'self'"])
    expect(directive(policy, 'img-src')).toEqual(["'self'", 'blob:', 'data:'])
    expect(directive(policy, 'style-src')).toEqual(["'self'", "'unsafe-inline'"])
    expect(directive(policy, 'font-src')).toEqual(["'self'"])
    expect(directive(policy, 'base-uri')).toEqual(["'none'"])
    expect(directive(policy, 'form-action')).toEqual(["'none'"])
    expect(directive(policy, 'object-src')).toEqual(["'none'"])
  })
  it('does not allow blob: workers or any wildcard or inline script', () => {
    const policy = headerPolicy(withApi.headers)
    expect(directive(policy, 'worker-src')).toEqual(["'self'"])
    expect(directive(policy, 'script-src')).not.toContain("'unsafe-inline'")
    expect(directive(policy, 'script-src')).not.toContain("'unsafe-eval'")
    expect(policy).not.toMatch(/(^|\s)\*(\s|;|$)/)
  })
  it('has the other security headers', () => {
    const h = withApi.headers
    expect(h).toMatch(/X-Content-Type-Options: nosniff/)
    expect(h).toMatch(/Referrer-Policy: no-referrer/)
    expect(h).toMatch(/Strict-Transport-Security: max-age=\d{7,}/)
    expect(h).toMatch(/Permissions-Policy: .*camera=\(\)/)
  })
})

describe('meta tag in dist/index.html', () => {
  it('has the same connect-src as the header file', () => {
    expect(directive(metaPolicy(withApi.html), 'connect-src')).toEqual(directive(headerPolicy(withApi.headers), 'connect-src'))
  })
  it('has no frame-ancestors, because a meta tag ignores it', () => {
    expect(metaPolicy(withApi.html)).not.toContain('frame-ancestors')
  })
  it('is the header policy without frame-ancestors', () => {
    const fromHeader = headerPolicy(withApi.headers).split(';').map((d) => d.trim()).filter((d) => !d.startsWith('frame-ancestors'))
    expect(metaPolicy(withApi.html).split(';').map((d) => d.trim())).toEqual(fromHeader)
  })
})

describe('deploy snippets', () => {
  const templatePolicy = headerPolicy(readFileSync(join(root, 'public/_headers'), 'utf8'))
  const nginx = readFileSync(join(root, 'deploy/nginx.conf.snippet'), 'utf8')
  const caddy = readFileSync(join(root, 'deploy/Caddyfile.snippet'), 'utf8')

  it('nginx carries the same policy as public/_headers', () => {
    expect(policyIn(nginx, /add_header Content-Security-Policy "([^"]+)"/)).toBe(templatePolicy)
  })
  it('Caddy carries the same policy as public/_headers', () => {
    expect(policyIn(caddy, /Content-Security-Policy "([^"]+)"/)).toBe(templatePolicy)
  })
  it('both carry the other headers', () => {
    for (const text of [nginx, caddy]) {
      expect(text).toContain('nosniff')
      expect(text).toContain('no-referrer')
      expect(text).toContain('Strict-Transport-Security')
      expect(text).toContain('camera=()')
    }
  })
})

describe('bundle size', () => {
  const assets = () => readdirSync(join(withApi.dir, 'assets'))
  const entryFile = () => {
    const m = /<script[^>]+type="module"[^>]+src="\/assets\/([^"]+\.js)"/.exec(withApi.html)
    if (!m) throw new Error('No module script in index.html')
    return m[1]!
  }

  it(`keeps the entry chunk under ${ENTRY_BUDGET_BYTES / 1000} kB`, () => {
    expect(statSync(join(withApi.dir, 'assets', entryFile())).size).toBeLessThan(ENTRY_BUDGET_BYTES)
  })
  it('does not preload the chart or the Markdown chunk on the first screen', () => {
    const preloads = [...withApi.html.matchAll(/rel="modulepreload"[^>]+href="\/assets\/([^"]+)"/g)].map((m) => m[1]!)
    expect(preloads.filter((f) => /^vendor-(charts|markdown)-/.test(f))).toEqual([])
  })
  it('builds a separate chunk for each vendor group', () => {
    for (const group of ['react-aria', 'charts', 'markdown', 'dot-matrix', 'tanstack', 'react']) {
      expect(assets().some((f) => f.startsWith(`vendor-${group}-`)), `vendor-${group}`).toBe(true)
    }
  })
})
