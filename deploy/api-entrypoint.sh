#!/bin/sh
# Start the API on a hosted platform.
# - Uses DCS_DATABASE_URL, or else DATABASE_URL (Render, Fly and Supabase give "postgres://..." URLs).
# - Changes postgres:// and postgresql:// to postgresql+psycopg://, the driver that requirements.txt installs.
# - Listens on $PORT (Render and Fly set it), default 8000.
# - Runs ONE worker. The screening-run lock and the restart recovery are per process (see apps/README.md).
set -eu

url="${DCS_DATABASE_URL:-${DATABASE_URL:-}}"
if [ -z "$url" ]; then
  echo "api-entrypoint: set DCS_DATABASE_URL or DATABASE_URL to a Postgres URL" >&2
  exit 1
fi
case "$url" in
  postgres://*)   url="postgresql+psycopg://${url#postgres://}" ;;
  postgresql://*) url="postgresql+psycopg://${url#postgresql://}" ;;
esac
export DCS_DATABASE_URL="$url"

exec uvicorn dcs_api.main:app_factory --factory \
  --host 0.0.0.0 --port "${PORT:-8000}" \
  --workers 1 --proxy-headers --forwarded-allow-ips='*'
