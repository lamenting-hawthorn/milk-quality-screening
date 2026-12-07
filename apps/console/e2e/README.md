# Console end-to-end tests

Two Python Playwright suites for the web console.

| Command | What it does |
|---|---|
| `e2e/run.sh` | Live run. Real API, real console build, nine steps. About 1 minute. |
| `e2e/smoke.sh` | Demo-mode console. Every route at 390 and 1440 wide. About 40 seconds. |

## What `run.sh` does

1. Seeds a fresh SQLite database in a temp directory (`apps/api/scripts/e2e_seed.py`): the demo union with three months
   of history, plus a second union with its own society and QA key. Keys go to a file with mode 0600. No key is printed.
2. Starts the API on a free port. CORS allows only the console origin. Vision is on with the RapidOCR backend.
   Reports allow the `template` provider only.
3. Makes the inputs (`apps/api/scripts/e2e_fixtures.py`): the January to March workbooks run through the API as the
   baseline, the April workbook is kept for the console upload (it has one review case), and a synthetic lab printout
   (`vision.synth`) with a sample of the same id.
4. Builds the console with `VITE_API_BASE_URL` set to the API and serves it with `vite preview` (live mode,
   `VITE_DEMO_MODE` is not set). `vite build` is used, not `npm run build`: the type check belongs to `console.yml`.
5. Runs `live_test.py`. A `trap` stops every process and removes the temp directory on exit, also after a failure.

| Step | Checks |
|---|---|
| 1 | Sign in with the union QA key. The key is in sessionStorage only. |
| 2 | The overview numbers equal `GET /v1/overview`. |
| 3 | Open a case. Acknowledge, request a re-test, resolve with `cleared_on_retest`. The API status, resolution and events agree. |
| 4 | Upload the April workbook on Screening runs. Wait for `done`. The review cases on screen equal the API count. |
| 5 | Sign in as lab. Scan the printout, confirm each flagged field, save. The lab results in the API match the printout. |
| 6 | Verify a device chain. The screen agrees with `GET /v1/collections/verify-chain`. |
| 7 | Generate a case report with the template provider. The audit log has the entry and `data_leaves_host` is false. |
| 8 | Sign out. Sign in as the second union. No row, id or overview number of the first union shows. |
| 9 | Screenshots of the main screens at 1440 dark, 1440 light and 390, in `e2e/artifacts/` (not committed). |

A failed step does not stop the next one. The run ends with a table and exits 1 if any step failed.

## Selectors

All selectors are in `e2e_selectors.py`. Each has a `data-testid` and, where the screen allows it, a fallback by role,
label or attribute. A rename is a one-line change there. At the end of the run the test lists every name that matched only
through its fallback: those are the test ids that the screens still need.

## Needs

- Node 22 and `curl`.
- A Python for the API with the API requirements and the `vision` extra (`E2E_API_PYTHON`; default `<repo>/.venv/bin/python`, then `python3`).
  RapidOCR has no wheel for Python 3.13: use 3.11 or 3.12.
- A Python with `playwright` and Chromium (`E2E_PYTHON`, default `python3`): `python -m playwright install chromium`.

```bash
E2E_API_PYTHON=.venv/bin/python apps/console/e2e/run.sh
apps/console/e2e/smoke.sh
```

CI: `.github/workflows/console-e2e.yml` has the jobs `e2e-live` and `e2e-smoke`.
