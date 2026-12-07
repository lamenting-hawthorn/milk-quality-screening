#!/usr/bin/env bash
# Smoke test: the demo-mode console (VITE_DEMO_MODE=1, vite preview) on every route at 390 and 1440 wide.
set -euo pipefail
source "$(dirname "${BASH_SOURCE[0]}")/lib.sh"

START=$SECONDS
TMP_ROOT="$(mktemp -d "${TMPDIR:-/tmp}/console-smoke.XXXXXX")"
trap cleanup EXIT INT TERM
clean_env
mkdir -p "$ARTIFACTS_DIR"
WEB_PORT="$(free_port)"

ensure_console_deps
log "build console (demo mode)"
build_console "$TMP_ROOT/dist" "VITE_DEMO_MODE=1"
serve_console "$TMP_ROOT/dist" "$WEB_PORT"

set +e
E2E_WEB_URL="http://127.0.0.1:$WEB_PORT" E2E_ARTIFACTS="$ARTIFACTS_DIR" "$TEST_PY" "$E2E_DIR/smoke.py" "$@"
RC=$?
set -e
log "done in $((SECONDS - START)) s, exit code $RC"
exit $RC
