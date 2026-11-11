# docsplit web

Admin UI for docsplit (Next.js + Supabase). Access is limited to super-admins (emails in `admins`).

## Supabase (local)

```bash
cd web
cp .env.example .env     # GitHub OAuth app creds (optional locally)
export $(grep -v '^#' .env | xargs)   # or set SUPABASE_AUTH_EXTERNAL_GITHUB_* in your shell
npx supabase start -x studio,imgproxy,edge-runtime,logflare,vector,mailpit
npx supabase db reset    # applies migrations + seed
docker exec -i supabase_db_docsplit-web psql -U postgres -v ON_ERROR_STOP=1 < supabase/tests/rls.sql
```

Seed admin is `admin@example.com`; add yours: `insert into admins values ('you@x.com');`.
