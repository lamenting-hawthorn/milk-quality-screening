#!/bin/bash
# Build the console against the laptop API and deploy it to Cloudflare Workers.
#   bash deploy/laptop/deploy-console.sh            # uses the URL that start-api.sh wrote
#   bash deploy/laptop/deploy-console.sh https://x.trycloudflare.com
# Needs a logged-in Wrangler (npx wrangler login). Run it again after the tunnel URL changes,
# because the build puts the API origin into the Content Security Policy.
set -euo pipefail

REPO="$(cd "$(dirname "$0")/../.." && pwd)"
RUN="${MILK_RUN_DIR:-$HOME/Projects/milk-run}"
export PATH="/opt/homebrew/bin:$PATH"
API_URL="${1:-$(cat "$RUN/tunnel-url.txt" 2>/dev/null || true)}"
[ -n "$API_URL" ] || { echo "No API URL. Start deploy/laptop/start-api.sh first, or pass the URL."; exit 1; }

cd "$REPO/apps/console"
[ -d node_modules ] || npm ci --no-audit --no-fund
VITE_API_BASE_URL="$API_URL" npm run build
npm run test:build
npx wrangler deploy
