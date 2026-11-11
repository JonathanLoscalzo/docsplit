# Web client: run locally and deploy (cheap)

```text
Browser ─▶ Next.js (Vercel) ──▶ Supabase (Auth/GitHub OAuth, Postgres, Storage, Realtime)
   server action ─▶ docsplit product API (Cloud Run) ──▶ Supabase (service key)
```

## Local

Ver [`products/web/README.md`](../products/web/README.md): `cd products/web && pnpm install && pnpm dev:all`.

## Production

1. **Supabase** (free): create a project, then `npx supabase link --project-ref <ref> && npx supabase db push`.
   Add yourself: `insert into admins values ('you@example.com');` (SQL editor). Only listed emails get in.
   - Auth → Providers → GitHub: create an OAuth app at github.com/settings/developers with callback
     `https://<ref>.supabase.co/auth/v1/callback`, paste the client id/secret.
   - Auth → URL configuration: Site URL = your Vercel URL.
   - Set the default pipeline: `update settings set value = '"web_default"' where key = 'default_pipeline';`
2. **Product API** (Google Cloud Run, free tier). The image is `products/api/Dockerfile` (the root `Dockerfile` is the core only):
   ```bash
   IMG=us-central1-docker.pkg.dev/<project>/docsplit/api
   docker build -f products/api/Dockerfile -t $IMG . && docker push $IMG
   gcloud run deploy docsplit-api --image $IMG --region us-central1 --allow-unauthenticated \
     --no-cpu-throttling --memory 1Gi --timeout 3600 \
     --set-env-vars SUPABASE_URL=https://<ref>.supabase.co \
     --set-secrets SUPABASE_SERVICE_KEY=supabase-service-key:latest,CREDENTIALS_KEY=credentials-key:latest
   ```
   `--allow-unauthenticated` is fine: `/v1/runs` checks the Supabase token and the `admins` table itself.
   `--no-cpu-throttling` matters: the split keeps running after the 202 response and Cloud Run would
   otherwise starve it. If the instance is recycled mid-run, the API marks that run `failed` ("Interrupted…") on shutdown, and a background
   reaper fails any run still `queued`/`running` after `RUN_MAX_MINUTES` (default 90; checked every `RUN_REAP_INTERVAL_S`,
   default 300). Move to a queue + worker when you need runs to survive restarts instead of being retried by hand.
3. **Web** (Vercel Hobby, or Cloudflare Pages): root directory `web`, env: `NEXT_PUBLIC_SUPABASE_URL`,
   `NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY`, `NEXT_PUBLIC_SITE_URL`, `SUPABASE_SERVICE_KEY`,
   `CREDENTIALS_KEY` (same as the engine), `ENGINE_URL` (the Cloud Run URL).
   Vercel Hobby is non-commercial only.

## Things to know
- Free Supabase projects pause after a week without activity (resume from the dashboard).
- `web_default` reads the PDF text layer only. Scanned packets need OCR: build the API image with the
  `docsplit-strands[ocr]` plugin and use a pipeline like `plugins/docsplit-strands/pipelines/strands_ocr_llm.yaml`
  (that plugin takes credentials from env/AWS profile, not from the Credenciales screen yet).
- The service key and `CREDENTIALS_KEY` live only on the server side (Vercel env, Cloud Run secrets); the
  browser can list credentials but never read a secret back.
