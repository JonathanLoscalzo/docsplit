#!/usr/bin/env bash
# Usage: pnpm admin:add you@example.com   (local Supabase; in production use the SQL editor)
set -euo pipefail
email="${1:?usage: pnpm admin:add <email>}"
echo "insert into admins values (:'e') on conflict do nothing; select email from admins;" |
  docker exec -i supabase_db_docsplit-web psql -U postgres -v ON_ERROR_STOP=1 -v e="$email"
