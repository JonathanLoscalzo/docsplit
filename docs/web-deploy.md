# Web client: run locally and deploy (cheap)

```text
Browser ─▶ Next.js (Vercel) ──▶ Supabase (Auth/GitHub OAuth, Postgres, Storage, Realtime)
   server action ─▶ docsplit engine (Cloud Run) ──▶ Supabase (service key)
```

## Local

```bash
cd web && cp .env.example .env.local          # fill CREDENTIALS_KEY (openssl rand -base64 32), SUPABASE_SERVICE_KEY
npx supabase start -x studio,imgproxy,edge-runtime,logflare,vector,mailpit && npx supabase db reset
pnpm install && pnpm dev                       # http://127.0.0.1:3000 (dev-only email/password login)
# engine, from the repo root:
SUPABASE_URL=http://127.0.0.1:54321 SUPABASE_SERVICE_KEY=<service_role key> CREDENTIALS_KEY=<same key> \
  uv run docsplit serve --pipelines deploy/pipelines --port 8000 --no-save
```

`npx supabase status` prints the local keys. The local seed admin is `admin@example.com`.

## Production

1. **Supabase** (free): create a project, then `npx supabase link --project-ref <ref> && npx supabase db push`.
   Add yourself: `insert into admins values ('you@example.com');` (SQL editor). Only listed emails get in.
   - Auth → Providers → GitHub: create an OAuth app at github.com/settings/developers with callback
     `https://<ref>.supabase.co/auth/v1/callback`, paste the client id/secret.
   - Auth → URL configuration: Site URL = your Vercel URL.
   - Set the default pipeline: `update settings set value = '"web_default"' where key = 'default_pipeline';`
2. **Engine** (Google Cloud Run, free tier):
   ```bash
   gcloud run deploy docsplit-engine --source . --region us-central1 --allow-unauthenticated \
     --no-cpu-throttling --memory 1Gi --timeout 3600 \
     --set-env-vars SUPABASE_URL=https://<ref>.supabase.co \
     --set-secrets SUPABASE_SERVICE_KEY=supabase-service-key:latest,CREDENTIALS_KEY=credentials-key:latest
   ```
   `--allow-unauthenticated` is fine: `/v1/runs` checks the Supabase token and the `admins` table itself.
   `--no-cpu-throttling` matters: the split keeps running after the 202 response and Cloud Run would
   otherwise starve it. Known ceiling: if the instance is recycled mid-run the row stays `running`; move
   to a queue / Cloud Run Jobs when that hurts.
3. **Web** (Vercel Hobby, or Cloudflare Pages): root directory `web`, env: `NEXT_PUBLIC_SUPABASE_URL`,
   `NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY`, `NEXT_PUBLIC_SITE_URL`, `SUPABASE_SERVICE_KEY`,
   `CREDENTIALS_KEY` (same as the engine), `ENGINE_URL` (the Cloud Run URL).
   Vercel Hobby is non-commercial only.

## Things to know
- Free Supabase projects pause after a week without activity (resume from the dashboard).
- `web_default` reads the PDF text layer only. Scanned packets need OCR: build the engine image with the
  `docsplit-strands[ocr]` plugin and use a pipeline like `plugins/docsplit-strands/pipelines/strands_ocr_llm.yaml`
  (that plugin takes credentials from env/AWS profile, not from the Credenciales screen yet).
- The service key and `CREDENTIALS_KEY` live only on the server side (Vercel env, Cloud Run secrets); the
  browser can list credentials but never read a secret back.
