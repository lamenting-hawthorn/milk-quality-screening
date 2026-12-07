# Milk quality console

A web console for the QA staff of a dairy cooperative union. It shows screening signals
from village societies and lets a person act on them. A signal is not proof. A person
decides every action. Nothing here rejects milk or changes a payment.

The console talks to the API in `../api` (paths under `/v1`). It also has a sample-data mode
that needs no server.

## Run

You need Node 20.19 or later.

```bash
cd apps/console
npm ci
npm run dev        # development server on http://localhost:5173
npm test           # unit and component tests (vitest)
npm run lint       # oxlint
npm run build      # type check, then production build in dist/
npm run preview    # serve dist/ on http://localhost:4173
```

To use the console with a real API:

1. Start the API (`make dev` in `apps/`). It listens on `http://localhost:8000`.
   Add the console origin to `DCS_CORS_ORIGINS`. The default list has `http://localhost:5173` only, and the PWA uses that port.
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

## Screens

| Screen | Roles | Use |
|---|---|---|
| Sign in | all | API key sign-in, or sample data |
| Overview | union QA, secretary, device | Key numbers, cases per day, queue that needs attention, drift notices |
| Cases | union QA, secretary, device | Inbox with grouping, sorting, filters, saved views, bulk actions and a side peek |
| Case detail | same | Decision, measurements, linked tests and lab results, timeline, actions |
| Societies and routes | union QA | Cases per 1,000 readings for each society and route |
| Lab | union QA, lab, secretary, device | Samples, lab results and a result form for the lab role |
| Reports | union QA | Monthly and case reports. The report text is rendered as safe Markdown |
| Experiments | union QA | Read M1, M2, M4 and M7 result files from your computer and show pass or fail against the pass marks |
| Devices and integrity | union QA, secretary, device | Last sync and hash-chain verification |
| Settings | all | API address, theme, language and shortcuts |

The role rules in the UI only hide controls. The server decides what a role can read or do.
If the server refuses an action, the console shows the server reason as text.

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
- The API has no endpoints for societies, devices, routes, drift or the overview. In sample mode a
  `/demo/meta` path supplies them, and the screens mark them as **Sample**. In live mode the console
  derives what it can from alerts and records and hides the rest.

## Architecture

```
src/
  api/        typed client, TanStack Query hooks, session (key, role, tenant)
  demo/       sample-data world, fake server, example experiment files
  lib/        pure code: domain rules, view codec, hotkeys, CSV, experiments, stats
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
- Contrast, labels, focus order and touch targets follow WCAG 2.1 AA.
- The layout works on a tablet. On a phone the sidebar becomes a drawer.

### Component sources

- BoardUI (`src/components/base`, `application`, `foundations`) gives the dialog, command palette, toast,
  select, file upload, segmented control, chip, kbd and skeleton. The source is vendored. Lint skips it.
  Setup on Vite: run `npx boardui@latest init -d src -y`, then `add <names> -d src -y`. Import
  `src/styles/globals.css` from `src/index.css`. Set `--font-inter` to Geist. Do not install Pro items.
- shadcn (`src/components/ui`) stays where BoardUI has no part: button, popover pieces and DotMatrix.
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
- Names and phone numbers are removed from farmer rows in the client as soon as they arrive.
- Experiment files are read in the browser. Limits: 5 MB and 50,000 rows. The CSV reader uses
  objects without a prototype.

### Content Security Policy

`npm run build` adds a `<meta http-equiv="Content-Security-Policy">` tag. The rules are:

```
default-src 'none'; script-src 'self'; style-src 'self' 'unsafe-inline';
img-src 'self' data: blob:; font-src 'self';
connect-src 'self' <API origin> <VITE_CSP_CONNECT_EXTRA>;
worker-src 'self'; base-uri 'none'; form-action 'none'; object-src 'none'
```

- `worker-src 'self'` is for the DotMatrix bake worker.
- There are no inline scripts. The theme script is the file `public/theme-init.js`.
- `style-src` allows inline styles because the charts and the dots set style attributes.
- A meta tag cannot set `frame-ancestors`. Send that header from your web server:
  `Content-Security-Policy: frame-ancestors 'none'`. Also send `X-Content-Type-Options: nosniff`.
- Set `VITE_API_BASE_URL` at build time. If you do not, the API origin is missing from `connect-src`
  and the browser blocks live requests.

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

- Two token sets exist side by side: the BoardUI semantic tokens and the console tokens in `src/index.css`.
  Console screens still use the console tokens. Moving them to BoardUI tokens is open work.
- The side peek is a docked panel, not the BoardUI drawer, because it must not block the list.
- The BoardUI theme toggle is not used. It keeps its own storage key and has no system mode.
- The BoardUI file upload shows a simulated progress bar. The file is read locally.

- The API has no endpoints for societies, devices, routes, drift or an overview. Those screens use
  sample data, or values derived from alerts and records.
- The chain-of-custody view has two steps only (taken and reported). The API has no more events.
- There is no priority override. The API does not support it.
- The `/rapid-tests/{id}/photo` path returns 404 in sample mode.
- Hindi and Gujarati strings are stubs. They are marked `TODO(native review)`. Do not use them in a pilot
  before a native speaker reviews them.
- There is no end-to-end test against a real API. The tests use the sample-data server.
- The main bundle is about 200 kB gzip. The chart library loads on demand.
