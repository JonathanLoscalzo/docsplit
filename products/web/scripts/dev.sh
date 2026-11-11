#!/usr/bin/env bash
# One command for local dev: Supabase (Docker) + product API :8000 + Next :3000.
# First run also creates .env.local (random CREDENTIALS_KEY, local Supabase service key).
set -euo pipefail
cd "$(dirname "$0")/.."

# GitHub OAuth id/secret for the local Auth live in supabase/.env (gitignored); export them or Auth gets "env(...)" literally.
if [ -f ../supabase/.env ]; then set -a; . ../supabase/.env; set +a; fi

SB="npx --yes supabase@latest --workdir .."
$SB start -x studio,imgproxy,edge-runtime,logflare,vector,mailpit >/dev/null

if [ ! -f .env.local ]; then
  cp .env.example .env.local
  svc=$($SB status -o env | sed -n 's/^SERVICE_ROLE_KEY="\(.*\)"/\1/p')
  sed -i.bak "s|^SUPABASE_SERVICE_KEY=.*|SUPABASE_SERVICE_KEY=$svc|; s|^CREDENTIALS_KEY=.*|CREDENTIALS_KEY=$(openssl rand -base64 32)|" .env.local
  rm -f .env.local.bak
  echo "created web/.env.local"
fi

set -a; . ./.env.local; set +a
export SUPABASE_URL="$NEXT_PUBLIC_SUPABASE_URL"

trap 'kill 0' EXIT   # Ctrl+C stops the engine and Next (Supabase keeps running: pnpm db:stop)
(cd ../.. && uv run docsplit-api --pipelines "${PIPELINES_DIR:-products/api/pipelines}" --port 8000) &
pnpm dev -H 127.0.0.1 -p 3000
