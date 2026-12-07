// Cloudflare Worker in front of the console's static files.
// It forwards /api/healthz and /api/v1/* to the API at API_ORIGIN (a Worker variable), so the console always calls
// its own origin. When the API moves (for example a new tunnel URL), update API_ORIGIN: no rebuild is needed.
//   npx wrangler deploy --var API_ORIGIN:https://example.trycloudflare.com
// Every other path is a static asset (wrangler.jsonc sends only /api/* to this script).

const json = (status, detail) =>
  new Response(JSON.stringify({ detail }), {
    status,
    headers: { 'content-type': 'application/json', 'cache-control': 'no-store' },
  })

const BODYLESS = new Set(['GET', 'HEAD'])

export default {
  async fetch(request, env) {
    const url = new URL(request.url)
    if (!url.pathname.startsWith('/api/')) return env.ASSETS.fetch(request)

    const upstream = String(env.API_ORIGIN || '').replace(/\/+$/, '')
    if (!/^https:\/\/[^/]+$/.test(upstream)) {
      return json(503, 'The API is not connected yet. Start it with deploy/laptop/start-api.sh.')
    }
    const path = url.pathname.slice('/api'.length)
    if (path !== '/healthz' && !path.startsWith('/v1/')) return json(404, 'Not found')

    const headers = new Headers(request.headers)
    headers.delete('cookie') // the console never sends cookies; do not pass any on
    headers.set('x-forwarded-host', url.host)
    try {
      const answer = await fetch(upstream + path + url.search, {
        method: request.method,
        headers,
        body: BODYLESS.has(request.method) ? undefined : request.body,
        redirect: 'manual',
      })
      const out = new Response(answer.body, answer)
      out.headers.set('cache-control', 'no-store')
      return out
    } catch {
      return json(502, 'The API did not answer. Check that the server and the tunnel run on the host computer.')
    }
  },
}
