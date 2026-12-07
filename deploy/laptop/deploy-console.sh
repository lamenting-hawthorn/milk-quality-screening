#!/bin/bash
# Build the console and deploy it to Cloudflare Workers, connected to the API that start-api.sh runs.
#   bash deploy/laptop/deploy-console.sh            # uses the tunnel URL that start-api.sh wrote
#   bash deploy/laptop/deploy-console.sh https://x.trycloudflare.com
# The console calls its own origin at /api. The Worker (apps/console/worker/index.js) forwards that to API_ORIGIN.
# A new tunnel URL needs no rebuild: start-api.sh updates API_ORIGIN by itself.
# Needs a logged-in Wrangler (npx wrangler login).
set -euo pipefail

REPO="$(cd "$(dirname "$0")/../.." && pwd)"
RUN="${MILK_RUN_DIR:-$HOME/Projects/milk-run}"
CONSOLE_ORIGIN="${MILK_CONSOLE_ORIGIN:-https://milk-console.hawthorn-labs.workers.dev}"
export PATH="/opt/homebrew/bin:$PATH"
API_URL="${1:-$(cat "$RUN/tunnel-url.txt" 2>/dev/null || true)}"

cd "$REPO/apps/console"
[ -d node_modules ] || npm ci --no-audit --no-fund
VITE_API_BASE_URL="$CONSOLE_ORIGIN/api" npm run build
npm run test:build
if [ -n "$API_URL" ]; then
  npx wrangler deploy --var "API_ORIGIN:$API_URL"
else
  echo "No API URL yet: the console deploys, and /api answers 503 until start-api.sh runs."
  npx wrangler deploy
fi
