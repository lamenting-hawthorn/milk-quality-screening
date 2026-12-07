import { readFileSync, writeFileSync } from 'node:fs'
import path from 'node:path'
import tailwindcss from '@tailwindcss/vite'
import react from '@vitejs/plugin-react'
import { defineConfig, loadEnv, type Plugin } from 'vite'
import { configDefaults, defineConfig as defineTestConfig, mergeConfig } from 'vitest/config'

// The security headers live in one file, public/_headers. Netlify and Cloudflare Pages read it as is.
// This plugin does two jobs with it at build time:
//   1. It puts the Content Security Policy in a <meta> tag, as a fallback for hosts that send no header.
//      A meta tag cannot set frame-ancestors, so that directive is removed from the tag.
//   2. It writes dist/_headers with the API origins filled in.
// The API origin comes from VITE_API_BASE_URL. No other origin may receive data.
const HEADERS_FILE = path.resolve(__dirname, 'public/_headers')
const ORIGINS_TOKEN = '__API_ORIGINS__'
const META_IGNORED_DIRECTIVES = ['frame-ancestors']

function fillOrigins(template: string, origins: string[]): string {
  if (!template.includes(ORIGINS_TOKEN)) {
    throw new Error(`${HEADERS_FILE} must contain ${ORIGINS_TOKEN} in connect-src.`)
  }
  return template.replaceAll(` ${ORIGINS_TOKEN}`, origins.map((o) => ` ${o}`).join(''))
}

function policyOf(headersText: string): string {
  const line = headersText.split('\n').find((l) => l.trim().startsWith('Content-Security-Policy:'))
  if (!line) throw new Error(`${HEADERS_FILE} has no Content-Security-Policy line.`)
  return line.slice(line.indexOf(':') + 1).trim()
}

function metaPolicy(policy: string): string {
  return policy
    .split(';')
    .map((d) => d.trim())
    .filter((d) => d && !META_IGNORED_DIRECTIVES.includes(d.split(' ')[0]!))
    .join('; ')
}

function cspPlugin(connectOrigins: string[]): Plugin {
  let outDir = ''
  return {
    name: 'console-csp',
    apply: 'build',
    configResolved(config) {
      outDir = path.resolve(config.root, config.build.outDir)
      if (!connectOrigins.length) {
        config.logger.warn('VITE_API_BASE_URL is not set to an absolute URL. connect-src allows only this origin.')
      }
    },
    transformIndexHtml() {
      const policy = policyOf(fillOrigins(readFileSync(HEADERS_FILE, 'utf8'), connectOrigins))
      return [
        {
          tag: 'meta',
          attrs: { 'http-equiv': 'Content-Security-Policy', content: metaPolicy(policy) },
          injectTo: 'head-prepend',
        },
      ]
    },
    // closeBundle runs after Vite copies public/, so this write replaces the template copy.
    closeBundle() {
      writeFileSync(path.join(outDir, '_headers'), fillOrigins(readFileSync(HEADERS_FILE, 'utf8'), connectOrigins))
    },
  }
}

function originOf(value: string | undefined): string[] {
  if (!value) return []
  try {
    return [new URL(value).origin]
  } catch {
    return []
  }
}

// Vendor groups for the production bundle. Each group becomes its own chunk, so the entry chunk
// holds only the app shell and the browser can cache the large libraries on their own.
// A higher priority wins when a module matches more than one group.
const VENDOR_CHUNKS = [
  { name: 'vendor-charts', test: /node_modules[\\/](recharts|d3-[^\\/]+|victory-vendor|internmap|decimal\.js-light|es-toolkit|immer|reselect|redux|react-redux|@reduxjs)[\\/]/, priority: 40 },
  { name: 'vendor-markdown', test: /node_modules[\\/](react-markdown|remark-[^\\/]+|rehype-[^\\/]+|micromark[^\\/]*|mdast-[^\\/]+|hast-[^\\/]+|unified|unist-[^\\/]+|vfile[^\\/]*|bail|trough|devlop|decode-named-character-reference|character-entities[^\\/]*|property-information|space-separated-tokens|comma-separated-tokens|trim-lines|ccount|markdown-table|zwitch|longest-streak|estree-util-[^\\/]+|html-url-attributes|is-plain-obj|style-to-[^\\/]+|inline-style-parser)[\\/]/, priority: 40 },
  { name: 'vendor-dot-matrix', test: /[\\/]src[\\/]components[\\/]ui[\\/]dot-matrix[\\/]|node_modules[\\/]@ui-sdk[\\/]/, priority: 40 },
  { name: 'vendor-react-aria', test: /node_modules[\\/](react-aria-components|react-aria|react-stately|@react-aria|@react-stately|@react-types|@internationalized|@swc[\\/]helpers)[\\/]/, priority: 30 },
  { name: 'vendor-tanstack', test: /node_modules[\\/]@tanstack[\\/]/, priority: 30 },
  { name: 'vendor-react', test: /node_modules[\\/](react|react-dom|scheduler|react-router|use-sync-external-store)[\\/]/, priority: 50 },
]

// https://vite.dev/config/
export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, process.cwd(), 'VITE_')
  const extra = (env.VITE_CSP_CONNECT_EXTRA ?? '').split(/\s+/).filter(Boolean)
  const base = defineConfig({
    plugins: [react(), tailwindcss(), cspPlugin([...originOf(env.VITE_API_BASE_URL), ...extra])],
    resolve: { alias: { '@': path.resolve(__dirname, './src') } },
    build: {
      rolldownOptions: {
        output: { codeSplitting: { groups: VENDOR_CHUNKS } },
      },
    },
  })
  return mergeConfig(
    base,
    defineTestConfig({
      test: {
        environment: 'jsdom',
        // Build tests run a real build. Use `npm run test:build` for them.
        exclude: [...configDefaults.exclude, 'build-tests/**', 'e2e/**'],
        globals: true,
        setupFiles: ['./src/test/setup.ts'],
        css: false,
        restoreMocks: true,
      },
    }),
  )
})
