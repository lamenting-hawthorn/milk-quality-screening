# Deploy the console

The console is a static site. `npm run build` writes it to `dist/`. Any web server can host it.
The server must send the security headers below and must return `index.html` for unknown paths
(single-page routing).

## Set the API origin at build time

Set `VITE_API_BASE_URL` when you build. The build reads the origin from it and writes it
into `connect-src` in two places:

- `dist/_headers` (for Netlify and Cloudflare Pages), and
- the `<meta http-equiv="Content-Security-Policy">` tag in `dist/index.html` (a fallback for hosts that send no header).

```bash
VITE_API_BASE_URL=https://api.example.org npm run build
```

- Use `https://`. `http://` is for localhost only.
- Only the origin is used. The path is dropped.
- To allow more origins, set `VITE_CSP_CONNECT_EXTRA` (separate them with spaces).
- If you do not set `VITE_API_BASE_URL`, the build prints a warning. The browser then blocks all calls to the API.

## Files

| File | Use |
|---|---|
| `public/_headers` | The one source of the policy. Netlify and Cloudflare Pages read the built copy `dist/_headers`. The build also uses it for the meta tag. |
| `deploy/nginx.conf.snippet` | The same headers for nginx. |
| `deploy/Caddyfile.snippet` | The same headers for Caddy. |

For nginx and Caddy, replace `__API_ORIGINS__` with the API origin, for example:

```bash
sed 's|__API_ORIGINS__|https://api.example.org|' deploy/nginx.conf.snippet \
  | sudo tee /etc/nginx/snippets/console-headers.conf
```

The token must not stay in the file. Check with `grep __API_ORIGINS__`.
In nginx, add `include snippets/console-headers.conf;` to every `location` block that sends files.
nginx does not inherit `add_header` lines into a block that has its own `add_header`.

`build-tests/headers.test.ts` checks that the three files carry the same policy.

## What each header does

| Header | Value | Why |
|---|---|---|
| `Content-Security-Policy` | see below | Limits what the page can load and where it can send data. |
| `X-Content-Type-Options` | `nosniff` | The browser does not guess file types. |
| `X-Frame-Options` | `DENY` | Old browsers that ignore `frame-ancestors`. |
| `Referrer-Policy` | `no-referrer` | No address leaves the console in a Referer header. |
| `Strict-Transport-Security` | `max-age=63072000; includeSubDomains` | HTTPS only for two years. The `preload` flag is not set. Add it only after you decide that every subdomain stays on HTTPS. |
| `Permissions-Policy` | `camera=(), microphone=(), geolocation=(), payment=(), usb=()` | The console uses none of these. |

### Camera

Camera access stays off. The experiments screen opens files with `<input type="file">` and has no
`capture` attribute. No code calls `getUserMedia`. If the console later reads a document with the
camera, change the policy to `camera=(self)` in all three files.

### Content Security Policy

| Directive | Value | Why |
|---|---|---|
| `default-src` | `'none'` | Everything not listed is blocked. |
| `script-src` | `'self'` | No inline script. The theme script is the file `theme-init.js`. |
| `worker-src` | `'self'` | The DotMatrix bake worker loads from a file with `new Worker(new URL(...))`. It does not use a `blob:` URL, so `blob:` is not allowed. |
| `connect-src` | `'self' <API origin>` | The only place the console may send data. |
| `img-src` | `'self' blob: data:` | Pictures from the build, and canvas or `blob:` images from the browser. |
| `style-src` | `'self' 'unsafe-inline'` | See below. |
| `font-src` | `'self'` | Fonts come from the build (`@fontsource-variable`). |
| `frame-ancestors` | `'none'` | No site can put the console in a frame. A meta tag cannot set this, so only the header has it. |
| `base-uri` | `'none'` | No `<base>` tag can change relative links. |
| `form-action` | `'none'` | The console submits no HTML form. |
| `object-src` | `'none'` | No plug-ins. |

#### Why `style-src` has `'unsafe-inline'`

The theme toggle (`components/application/theme/theme-toggle.tsx`) adds a `<style>` element at run time
for the view-transition reveal. A browser blocks that element unless `style-src` allows inline styles.
Chart and UI libraries can also write style text. A nonce does not work on a static host, because the
server would have to make a new nonce for each response.

The risk is small: `script-src 'self'` still blocks all script injection, and `default-src 'none'`
blocks outside loads from CSS. To remove `'unsafe-inline'` later, move the toggle rule into a
stylesheet file, drive it with a CSS variable, and test every screen in both themes.

## Check a deployed site

```bash
curl -sI https://console.example.org/ | grep -iE 'content-security|nosniff|referrer|strict-transport|permissions|frame'
```

Open the console with the browser developer tools and look for `Content Security Policy` messages
in the console. There must be none.
