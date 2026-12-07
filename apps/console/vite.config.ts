import path from 'node:path'
import tailwindcss from '@tailwindcss/vite'
import react from '@vitejs/plugin-react'
import { defineConfig, loadEnv, type Plugin } from 'vite'
import { defineConfig as defineTestConfig, mergeConfig } from 'vitest/config'

// Build the Content Security Policy for the production HTML.
// The API origin comes from the build environment. No other origin may receive data.
function securityPolicy(connectOrigins: string[]): string {
  return [
    "default-src 'none'",
    "script-src 'self'",
    "style-src 'self' 'unsafe-inline'",
    "img-src 'self' data: blob:",
    "font-src 'self'",
    `connect-src 'self' ${connectOrigins.join(' ')}`.trim(),
    "worker-src 'self'",
    "manifest-src 'self'",
    "base-uri 'none'",
    "form-action 'none'",
    "object-src 'none'",
  ].join('; ')
}

function cspPlugin(connectOrigins: string[]): Plugin {
  return {
    name: 'console-csp',
    apply: 'build',
    transformIndexHtml() {
      return [
        {
          tag: 'meta',
          attrs: { 'http-equiv': 'Content-Security-Policy', content: securityPolicy(connectOrigins) },
          injectTo: 'head-prepend',
        },
      ]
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

// https://vite.dev/config/
export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, process.cwd(), 'VITE_')
  const extra = (env.VITE_CSP_CONNECT_EXTRA ?? '').split(/\s+/).filter(Boolean)
  const base = defineConfig({
    plugins: [react(), tailwindcss(), cspPlugin([...originOf(env.VITE_API_BASE_URL), ...extra])],
    resolve: { alias: { '@': path.resolve(__dirname, './src') } },
    build: { chunkSizeWarningLimit: 700 },
  })
  return mergeConfig(
    base,
    defineTestConfig({
      test: {
        environment: 'jsdom',
        globals: true,
        setupFiles: ['./src/test/setup.ts'],
        css: false,
        restoreMocks: true,
      },
    }),
  )
})
