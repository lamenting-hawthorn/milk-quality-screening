#!/usr/bin/env bash
# Live end-to-end run: real API + real console build + Playwright.
#
#   apps/console/e2e/run.sh            # all steps
#   E2E_API_PYTHON=/path/to/python E2E_PYTHON=python3 apps/console/e2e/run.sh
#
# Needs: Node 22, curl, a Python with the API requirements and the vision extra (E2E_API_PYTHON, default
# <repo>/.venv/bin/python or python3), a Python with playwright and Chromium (E2E_PYTHON, default python3).
set -euo pipefail
source "$(dirname "${BASH_SOURCE[0]}")/lib.sh"

START=$SECONDS
TMP_ROOT="$(mktemp -d "${TMPDIR:-/tmp}/console-e2e.XXXXXX")"
trap cleanup EXIT INT TERM
clean_env
mkdir -p "$ARTIFACTS_DIR"

API_PORT="$(free_port)"
WEB_PORT="$(free_port)"
while [[ "$WEB_PORT" == "$API_PORT" ]]; do WEB_PORT="$(free_port)"; done
API_URL="http://127.0.0.1:$API_PORT"
WEB_URL="http://127.0.0.1:$WEB_PORT"
KEYS_FILE="$TMP_ROOT/keys.json"
FIX_DIR="$TMP_ROOT/fixtures"
DB_URL="${E2E_DB_URL:-sqlite:///$TMP_ROOT/e2e.db}"  # set E2E_DB_URL to run on Postgres (an empty database)

export PYTHONPATH="$REPO_ROOT${PYTHONPATH:+:$PYTHONPATH}"

log "seed: 3 months of history, plus a second union"
"$API_PY" "$REPO_ROOT/apps/api/scripts/e2e_seed.py" --db "$DB_URL" --keys-out "$KEYS_FILE"

log "start API on $API_URL (RapidOCR vision, template reports, CORS for $WEB_URL)"
start_bg "$TMP_ROOT/api.log" "$REPO_ROOT/apps/api" env \
  DCS_DATABASE_URL="$DB_URL" DCS_MEDIA_DIR="$TMP_ROOT/media" DCS_CORS_ORIGINS="$WEB_URL" \
  DCS_VISION=1 DCS_VISION_BACKEND=rapidocr DCS_REPORT_PROVIDERS=template DCS_DECISION_BACKEND=rule \
  "$API_PY" -m uvicorn dcs_api.main:app_factory --factory --host 127.0.0.1 --port "$API_PORT" --log-level warning
wait_http "$API_URL/healthz" 40 "API" || { tail -30 "$TMP_ROOT/api.log"; exit 1; }

log "fixtures: workbook and lab printout"
"$API_PY" "$REPO_ROOT/apps/api/scripts/e2e_fixtures.py" --base-url "$API_URL" --keys "$KEYS_FILE" --out "$FIX_DIR"

ensure_console_deps
log "build console (live mode, API $API_URL)"
build_console "$TMP_ROOT/dist" "VITE_API_BASE_URL=$API_URL"
serve_console "$TMP_ROOT/dist" "$WEB_PORT"

log "run Playwright steps"
set +e
E2E_API_URL="$API_URL" E2E_WEB_URL="$WEB_URL" E2E_KEYS_FILE="$KEYS_FILE" E2E_FIXTURES="$FIX_DIR/fixtures.json" \
  E2E_ARTIFACTS="$ARTIFACTS_DIR" "$TEST_PY" "$E2E_DIR/live_test.py" "$@"
RC=$?
set -e
if [[ $RC -ne 0 ]]; then
  mkdir -p "$ARTIFACTS_DIR/logs"
  cp "$TMP_ROOT"/api.log "$TMP_ROOT"/preview.log "$ARTIFACTS_DIR/logs/" 2>/dev/null || true
fi
log "done in $((SECONDS - START)) s, exit code $RC"
exit $RC
