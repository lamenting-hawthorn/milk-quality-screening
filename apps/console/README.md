# Milk quality console

A web console for the QA staff of a dairy cooperative union. It shows screening signals
from village societies and lets a person act on them. A signal is not proof. A person
decides every action. Nothing here rejects milk or changes a payment.

The console talks to the API in `../api` (paths under `/v1`). It also has a sample-data mode
that needs no server.

## Run

You need Node 22.12 or later. Vitest 5 and Wrangler do not run on Node 20.

```bash
cd apps/console
npm ci
npm run dev -- --port 5174 --strictPort   # development server on http://localhost:5174
npm test           # unit and component tests (vitest)
npm run lint       # oxlint
npm run build      # type check, then production build in dist/
npm run preview    # serve dist/ on http://localhost:4173
```

To use the console with a real API:

1. Start the API (`make dev` in `apps/`). It listens on `http://localhost:8000`.
   The PWA uses port 5173. Run the console on port 5174 (see above). The API allows `http://localhost:5174` by default.
   For another origin, add it to `DCS_CORS_ORIGINS`.
2. Open the console and sign in with an API key. Set the API address on the sign-in screen.

To try the console without a server, push **Explore with sample data** on the sign-in screen.
Choose the role to view as: Union QA, Society secretary or Lab.

## Environment variables

| Name | Use |
|---|---|
| `VITE_API_BASE_URL` | Default API address. Example: `https://api.example.org`. Use `https://`. `http://` works for localhost only. |
| `VITE_DEMO_MODE` | Set to `1` to make sample data the default on the sign-in screen. |
| `VITE_CSP_CONNECT_EXTRA` | Extra origins for the `connect-src` rule of the Content Security Policy. Separate them with spaces. |

Vite writes these values into the build. Do not put a secret in any of them.

## Screens and their data

Each screen reads real API data through the generated types in `src/api/schema.d.ts`. The client checks the full shape of the answers of
`GET /v1/me` and `GET /v1/alerts` and shows an error when a field has the wrong type. The other answers are not checked at run time:
the generated types check them at compile time. The roles are the ones that the API allows. The UI only hides controls.

| Screen | Roles | Endpoints |
|---|---|---|
| Sign in | all | `GET /v1/me`, `GET /healthz` |
| Overview | union QA | `GET /v1/overview`, `GET /v1/societies`, `GET /v1/drift`, `GET /v1/screening-runs` and one run |
| Cases | union QA, secretary, device | `GET /v1/alerts`, `GET /v1/farmers/codes`, `GET /v1/societies` and the latest run (route filter) |
| Case detail | same | `GET /v1/alerts/{id}`, `POST /v1/alerts/{id}/actions`, `GET /v1/rapid-tests` and the photo, `GET /v1/lab-results`, `GET /v1/audit` |
| Societies and routes | union QA | `GET /v1/societies`, `GET /v1/screening-runs/{id}` (routes, clusters) |
| Screening runs | union QA | `POST /v1/screening-runs`, `GET /v1/screening-runs`, `GET /v1/screening-runs/{id}` (polled while queued or running) |
| Farmers | union QA, secretary, device (add: union QA, secretary) | `GET /v1/farmers/codes`, `POST /v1/farmers` |
| Receipts | union QA, secretary, device (send: secretary, device) | `GET /v1/receipts`, `POST /v1/receipts/{id}/send` |
| Lab | union QA, lab, secretary, device | `GET /v1/samples`, `GET`/`POST /v1/lab-results`, `POST /v1/extractions` (scan a printout, lab key), `GET /v1/drift`, `GET`/`POST /v1/reference-readings` (post: lab) |
| Reports | union QA | `POST /v1/reports/case`, `POST /v1/reports/monthly`. The provider list comes from `enabled_report_providers` in `/v1/me` |
| Experiments | union QA | None. It reads result files from your computer in the browser |
| Devices and integrity | union QA, secretary, device | `GET /v1/devices`, `GET /v1/collections/verify-chain?device_id=`, `GET /v1/audit` |
| Settings | all | None. API address, theme, language and shortcuts |

If the server refuses an action, the console shows the server reason as text.

### Scan a printout

The lab screen reads a photo of a lab printout. The reader only proposes values. The review gate (`src/lib/review-gate.ts`)
follows the gate of the PWA. A person must confirm or edit each marked field, and choose the outcome of each row. The printout
does not give it. A value that the reader called implausible and that nobody changed asks for a second save.

## Keyboard

Press `?` on any screen for the full list. The main keys are:

- `Ctrl+K` or `Cmd+K`: command palette.
- `j` and `k`, or the arrow keys: move in the case list.
- `Enter`: open the side peek. `o`: open the full case. `Esc`: close.
- `s`: change status. `p`: show priority. `x`: select. `/`: search.
- `g` then `o`, `g` then `c`: go to Overview or Cases.

Shortcuts without `Ctrl` or `Cmd` do not run while you type in a field.

## Sample data

Sample data is made in the browser by `src/demo/`. A fake `fetch` answers the same `/v1`
paths as the real API and applies the same role rules (401, 403, 404, 409 and 422).
So the client code is the same in both modes.

- A banner and the sidebar say **Sample data** on every screen.
- The fixtures have no farmer names and no phone numbers. Farmers are pseudonymous codes such as `F-0123`.
- The random generator has a fixed seed. The data is the same each time. Dates move with the current day.
- Sample data has the same shapes as the API. The types from `schema.d.ts` check the fake server, so a change in the API
  breaks the build of the sample data too. `src/demo/analytics.ts` mirrors the maths of `apps/api/dcs_api/analytics.py`.
- The contract is checked at compile time through the generated types. There is no run-time contract test for the sample data.

## Architecture

```
src/
  api/        typed client, TanStack Query hooks, session (key, role, tenant)
  demo/       sample-data world, fake server, example experiment files
  lib/        pure code: domain rules, view codec, hotkeys, CSV, experiments, review gate, lab scan rows
  components/ shell, palette, pickers, case parts, safe Markdown, dots wrapper
  routes/     one file per screen, loaded on demand
  i18n/       English, Hindi and Gujarati strings
```

- The case list state (group, sort, filters, search, peek) is in the URL. A link restores a view.
- Every status change goes through one confirm dialog. The dialog sends an idempotent `action_id`.
- Priority comes from the decision layer (`decision.priority`). The API has no priority override,
  so the priority control is read-only. It filters the list.
- Query keys include the mode, union, role and society. Sign-out and sign-in clear the cache.

## Design

The look follows a dense, calm, keyboard-first tool style. The design is original.

- Neutral greys, hairline borders, one teal accent, 13 px text, Geist and Geist Mono.
- Dark mode is the default. A light mode and a system mode are in Settings.
- Transitions last 120 to 180 ms. Focus rings are always visible.
- The design aims at WCAG 2.1 AA: text contrast is tested against the tokens, controls have labels, and hit areas are 24 px or more.
  No full audit with a screen reader has been done. Treat AA as a goal, not as a claim.
- The layout works on a tablet. On a phone the sidebar becomes a drawer.

### Component sources

- BoardUI (`src/components/base`, `application`, `foundations`) gives the dialog, command palette, toast, input, select,
  file upload, segmented control, chip, kbd, skeleton and ScrollFade. The source is vendored. Lint skips it.
  Screens use BoardUI semantic tokens only. Form controls come from `src/components/form.tsx` (React Aria through BoardUI).
  Setup on Vite: run `npx boardui@latest init -d src -y`, then `add <names> -d src -y`. Do not install Pro items.
- shadcn (`src/components/ui`) holds DotMatrix only.
- Hairline (`@lucasmarkes/hairline`) draws the empty-state, error and sign-in figures in `src/components/figure.tsx`.
  Figures are `aria-hidden` and rest under `prefers-reduced-motion`.

### DotMatrix

The `DotMatrix` component (`src/components/ui/dot-matrix/`) is the one signature element.
Use the `Dots` wrapper in `src/components/dots.tsx`. The wrapper:

- stops the animation when the user prefers reduced motion (`prefers-reduced-motion`);
- shows a static CSS grid when no canvas is available or the renderer fails;
- sets the box height with `size`. The pitch is `size / rows`.

Places that use it: the brand mark and workspace mark (orbit), the sync status (heartbeat),
the overview activity strip (wave), the sign-in art (wave) and empty states (sparkle, paused).

## Security

This area is High risk: it handles API keys, roles and tenant context.

- The API key is kept in `sessionStorage` only. It ends when the tab closes. The code never logs it
  and never puts it in a URL. It goes in the `X-API-Key` header. Requests use `credentials: 'omit'`
  and `referrerPolicy: 'no-referrer'`.
- Photos load as a blob with the header. No URL holds the key.
- The API address must use `https://`. `http://` is allowed for localhost only. A URL with a user name
  or password is refused.
- A `401` answer signs the user out. Sign-out clears all cached data.
- The UI hides actions that the role cannot do. The server is the authority and its refusal is shown.
- Server text and fixture text are rendered as text. The code does not use `dangerouslySetInnerHTML`.
  Report Markdown goes through `react-markdown` with raw HTML dropped, images not loaded and only
  `https:`, `http:`, `mailto:` and `#` links.
- The console reads farmers from `/v1/farmers/codes`. That path sends codes only, with no name and no phone number.
- Experiment files are read in the browser. Limits: 5 MB and 50,000 rows. The CSV reader uses
  objects without a prototype.

### Content Security Policy

The policy and the other security headers come from `public/_headers`. See `deploy/README.md` for the rules,
the reasons and the way to send them from your web server.

- `style-src 'unsafe-inline'` stays because `theme-toggle.tsx` injects a `<style>` element.
- A production build allows only the page origin (`'self'`), the API origin that was set at build time (`VITE_API_BASE_URL`) and the origins
  in `VITE_CSP_CONNECT_EXTRA` in `connect-src`. If you do not set `VITE_API_BASE_URL`, the API origin is missing from `connect-src`
  and the browser blocks live requests. An API address that a person types on the sign-in screen works only if its origin is the same one.

## Tests

`npm test` runs vitest with Testing Library in jsdom. The tests cover:

- the API client: header, error mapping, no key in the URL, address rules;
- inbox keyboard navigation (`j`, `k`, `Enter`, `Esc`, typing in the search field);
- the alert action flow: confirm dialog, server call, cancel, resolution rule, server refusal;
- role gating for each role;
- the **Sample data** label;
- the view codec, hotkeys, CSV and experiment parsers, and safe Markdown.

jsdom has no canvas, so these tests also cover the static dots fallback.

## Screenshots

`docs/screenshots/` holds screenshots in sample-data mode (dark and light, 1440x900, and the inbox at 820x1180).
To make them again:

```bash
npm run build && npm run preview -- --port 4173 &
python3 scripts/screenshots.py http://localhost:4173 docs/screenshots
```

The script needs the Python package `playwright` and a Chromium build.

## Known gaps

- The side peek is a docked panel, not the BoardUI drawer, because it must not block the list.
- The BoardUI theme toggle is not used. It keeps its own storage key and has no system mode.
- The BoardUI file upload shows a simulated progress bar. The file is read locally.
- The chain-of-custody view has two steps only (taken and reported). The API has no more events.
- There is no priority override. The API does not support it.
- The Experiments screen reads files in the browser. The API has no endpoint for experiment output.
- Hindi and Gujarati strings are drafts. A native speaker has not reviewed them.
