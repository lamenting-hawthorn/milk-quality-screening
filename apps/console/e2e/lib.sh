# Shared helpers for run.sh and smoke.sh. Source this file; do not run it.

E2E_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
CONSOLE_DIR="$(cd "$E2E_DIR/.." && pwd)"
REPO_ROOT="$(cd "$CONSOLE_DIR/../.." && pwd)"
ARTIFACTS_DIR="${E2E_ARTIFACTS:-$E2E_DIR/artifacts}"

# Python that runs the API and the seed (needs the API requirements and the vision extra).
if [[ -n "${E2E_API_PYTHON:-}" ]]; then API_PY="$E2E_API_PYTHON"
elif [[ -x "$REPO_ROOT/.venv/bin/python" ]]; then API_PY="$REPO_ROOT/.venv/bin/python"
else API_PY="python3"; fi
# Python that runs Playwright (needs the playwright package and a Chromium build).
TEST_PY="${E2E_PYTHON:-python3}"

PIDS=()
TMP_ROOT=""

log() { printf '[e2e %s] %s\n' "$(date +%H:%M:%S)" "$*"; }

free_port() { "$TEST_PY" -c 'import socket;s=socket.socket();s.bind(("127.0.0.1",0));print(s.getsockname()[1])'; }

wait_http() { # url, seconds, label
  local url="$1" secs="$2" label="$3" i
  for ((i = 0; i < secs * 10; i++)); do
    if curl -fsS -o /dev/null "$url" 2>/dev/null; then return 0; fi
    sleep 0.1
  done
  log "timeout: $label did not answer at $url"
  return 1
}

cleanup() {
  local code=$?
  trap - EXIT INT TERM
  local pid
  for pid in "${PIDS[@]:-}"; do
    [[ -n "$pid" ]] || continue
    kill "$pid" 2>/dev/null || true
  done
  for pid in "${PIDS[@]:-}"; do
    [[ -n "$pid" ]] || continue
    for _ in 1 2 3 4 5 6 7 8 9 10; do kill -0 "$pid" 2>/dev/null || break; sleep 0.2; done
    kill -9 "$pid" 2>/dev/null || true
  done
  if [[ -n "$TMP_ROOT" && -d "$TMP_ROOT" ]]; then rm -rf "$TMP_ROOT"; fi
  exit "$code"
}

start_bg() { # logfile cwd command... (the command replaces the subshell, so the pid is the real process)
  local out="$1" cwd="$2"; shift 2
  ( cd "$cwd" && exec "$@" ) >"$out" 2>&1 &
  PIDS+=("$!")
}

ensure_console_deps() {
  if [[ ! -d "$CONSOLE_DIR/node_modules" ]]; then
    log "installing console packages (npm ci)"
    (cd "$CONSOLE_DIR" && npm ci --no-audit --no-fund >"$TMP_ROOT/npm.log" 2>&1) || { tail -20 "$TMP_ROOT/npm.log"; return 1; }
  fi
}

# build_console OUTDIR [ENV=VALUE ...]  (vite build only; the type check belongs to the console CI job)
build_console() {
  local out="$1"; shift
  (cd "$CONSOLE_DIR" && env "$@" "$CONSOLE_DIR/node_modules/.bin/vite" build --outDir "$out" --emptyOutDir >"$TMP_ROOT/build.log" 2>&1) \
    || { tail -30 "$TMP_ROOT/build.log"; return 1; }
}

# serve_console OUTDIR PORT : vite preview on 127.0.0.1
serve_console() {
  local out="$1" port="$2"
  start_bg "$TMP_ROOT/preview.log" "$CONSOLE_DIR" "$CONSOLE_DIR/node_modules/.bin/vite" preview --outDir "$out" --host 127.0.0.1 --port "$port" --strictPort
  wait_http "http://127.0.0.1:$port/" 30 "console preview" || { tail -20 "$TMP_ROOT/preview.log"; return 1; }
}

# Drop ambient DCS_* and VITE_* settings so that the run does not depend on the caller's shell.
clean_env() { local v; for v in $(compgen -e | grep -E '^(DCS_|VITE_|DECISION_LAYER_)' || true); do unset "$v"; done; }
