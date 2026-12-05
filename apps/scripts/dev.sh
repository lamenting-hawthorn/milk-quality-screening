#!/usr/bin/env bash
# Run API (:8000) and PWA (:5173) locally. Creates venv, installs deps, seeds demo data on first run.
set -euo pipefail
cd "$(dirname "$0")/.."
PY=${PYTHON:-python3}

[ -d .venv ] || "$PY" -m venv .venv
.venv/bin/pip install -q -r api/requirements.txt
[ -d dcs-pwa/node_modules ] || (cd dcs-pwa && npm install --no-audit --no-fund)

if [ ! -f api/dcs_dev.db ]; then
  echo ">> seeding demo data (synthetic)"
  (cd api && ../.venv/bin/python seed.py --write-env ../dcs-pwa/.env.local)
fi

trap 'kill 0' EXIT INT TERM
(cd api && ../.venv/bin/uvicorn dcs_api.main:app_factory --factory --reload --port 8000) &
(cd dcs-pwa && npm run dev) &
wait
