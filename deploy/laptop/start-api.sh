#!/bin/bash
# Run the API on this computer and publish it with a Cloudflare quick tunnel.
#   bash deploy/laptop/start-api.sh
# Data, keys and logs go to ~/Projects/milk-run (outside the repository).
# Stop: press Ctrl-C in this window. The tunnel URL changes each time the tunnel starts; this script then points the
# console's /api forwarder (apps/console/worker/index.js) at the new URL, so the console address stays the same.
set -euo pipefail

REPO="$(cd "$(dirname "$0")/../.." && pwd)"
RUN="${MILK_RUN_DIR:-$HOME/Projects/milk-run}"
PORT="${MILK_API_PORT:-8000}"
CONSOLE_ORIGIN="${MILK_CONSOLE_ORIGIN:-https://milk-console.hawthorn-labs.workers.dev}"
export PATH="/opt/homebrew/bin:$PATH"
mkdir -p "$RUN/media"

export DCS_DATABASE_URL="sqlite:///$RUN/dcs.db"
export DCS_MEDIA_DIR="$RUN/media"
export DCS_CORS_ORIGINS="$CONSOLE_ORIGIN,http://localhost:5173"
export DCS_REPORT_PROVIDERS="template"

cd "$REPO/apps/api"
if [ ! -f "$RUN/dcs.db" ]; then
  echo "Seeding a demo database (synthetic data). The API keys go to $RUN/keys.txt"
  umask 077
  "$REPO/.venv/bin/python" seed.py --db "$DCS_DATABASE_URL" > "$RUN/keys.txt"
fi

cleanup() { kill "${API_PID:-}" "${TUN_PID:-}" 2>/dev/null || true; }
trap cleanup EXIT INT TERM

"$REPO/.venv/bin/python" -m uvicorn dcs_api.main:app_factory --factory \
  --host 127.0.0.1 --port "$PORT" --workers 1 --proxy-headers > "$RUN/api.log" 2>&1 &
API_PID=$!

for _ in $(seq 1 60); do curl -fsS "http://127.0.0.1:$PORT/healthz" >/dev/null 2>&1 && break; sleep 1; done
curl -fsS "http://127.0.0.1:$PORT/healthz" >/dev/null || { echo "The API did not start. See $RUN/api.log"; exit 1; }
echo "API is up on http://127.0.0.1:$PORT"

: > "$RUN/tunnel.log"
cloudflared tunnel --no-autoupdate --url "http://127.0.0.1:$PORT" > "$RUN/tunnel.log" 2>&1 &
TUN_PID=$!
URL=""
for _ in $(seq 1 60); do
  URL="$(grep -Eo 'https://[a-z0-9-]+\.trycloudflare\.com' "$RUN/tunnel.log" | head -1 || true)"
  [ -n "$URL" ] && break; sleep 1
done
[ -n "$URL" ] || { echo "The tunnel did not start. See $RUN/tunnel.log"; exit 1; }
echo "$URL" > "$RUN/tunnel-url.txt"
echo "Public API URL: $URL"

# Point the console's /api forwarder at the new tunnel. This reuses the last console build, so it takes seconds.
if [ -d "$REPO/apps/console/dist" ] && [ -d "$REPO/apps/console/node_modules" ]; then
  echo "Connecting the console at $CONSOLE_ORIGIN to this API"
  (cd "$REPO/apps/console" && npx wrangler deploy --var "API_ORIGIN:$URL" > "$RUN/connect.log" 2>&1) \
    && echo "Console connected." \
    || echo "Could not update the console (see $RUN/connect.log). Run deploy/laptop/deploy-console.sh."
else
  echo "Run deploy/laptop/deploy-console.sh once to build and deploy the console."
fi
echo "Keep this window open. Logs: $RUN/api.log and $RUN/tunnel.log"
wait "$API_PID"
