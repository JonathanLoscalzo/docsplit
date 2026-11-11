# Web client: architecture

Internal admin UI for docsplit. Three pieces, each with one job:

| Piece | Tech | Runs | Job |
|---|---|---|---|
| **Web** (`products/web/`) | Next.js | Vercel (prod) / `pnpm dev` (local) | UI, login, calls the engine from the server |
| **Supabase** (`products/supabase/`) | Postgres, Auth, Storage, Realtime | supabase.com (prod) / Docker (local) | Users, data, PDFs, live run status, access rules (RLS) |
| **Product API** (`products/api/`) | Python, FastAPI, uses the core as a library | Cloud Run (prod) / `uv run docsplit-api` on :8000 (local) | Auth, runs, credentials; runs the split pipeline |

```mermaid
flowchart LR
    B[Browser]
    N[Next.js server<br/>server actions]
    S[(Supabase<br/>Auth · Postgres · Storage · Realtime)]
    E[docsplit engine<br/>FastAPI :8000]
    L[LLM provider<br/>OpenRouter · Gemini · Bedrock…<br/>via LiteLLM]

    B -- "login, upload PDF, read tables,<br/>Realtime (supabase-js)" --> S
    B -- "click Ejecutar" --> N
    N -- "POST /v1/runs<br/>Bearer user token" --> E
    E -- "verify token, is_admin?<br/>read packet, write run (service key)" --> S
    E -- "user's own API key<br/>(decrypted per run)" --> L
```

Next never talks to the engine from the browser: the call goes through a server action
(`products/web/src/app/(admin)/new/actions.ts`), so there is no CORS and the engine URL stays private.

## One run, step by step

```mermaid
sequenceDiagram
    actor U as Admin
    participant B as Browser
    participant N as Next (server action)
    participant S as Supabase
    participant E as Engine
    participant L as LLM

    U->>B: choose PDF + checklist, Ejecutar
    B->>S: upload PDF to Storage, insert packets row
    B->>N: startRun(packetId, checklist, credentialId?)
    N->>E: POST /v1/runs (Bearer token)
    E->>S: GET /auth/v1/user, admins table
    E->>S: insert runs row (queued)
    E-->>N: 202 {run_id}
    N-->>B: run_id → /runs/{id}
    B->>S: subscribe to runs row (Realtime)
    Note over E: background task
    E->>S: status = running
    E->>S: download PDF (service key)
    E->>L: detect documents (credential model + key)
    E->>S: status = succeeded, output, metrics
    S-->>B: Realtime update → screen refreshes
```

## What does the split?

1. The setting `settings.default_pipeline` (Postgres) names a pipeline. There is no selector in the UI.
2. The engine loads pipeline YAMLs from the directory passed to `docsplit-api --pipelines <dir>`.
   A pipeline is `optimize → extract → detect → validate` (see [pipelines.md](pipelines.md)).
3. The model and key come from the **credential** chosen for the run (screen *Credenciales*):
   `model` (a LiteLLM id such as `openrouter/anthropic/claude-sonnet-4`) plus the encrypted secret.

| Environment | `--pipelines` | `default_pipeline` | Model |
|---|---|---|---|
| Local (`pnpm dev:all`) | `examples/pipelines` | `ocr_llm` | **simulated** (`fake_text`): finishes `succeeded` but finds no documents |
| Production image | `products/api/pipelines` | `web_default` | real, from the user's credential (text layer only, no OCR) |

To split for real locally: `PIPELINES_DIR=products/api/pipelines pnpm dev:all`, set `default_pipeline` to
`web_default`, and add a credential. Details in [`products/web/README.md`](../products/web/README.md).

## Access model (today)

- **One role**: super-admin = an email in table `admins`. No email, no access (login works, the app shows "no es super-admin").
- **No tenants**: every admin sees every packet, checklist, run and credential. The tables already carry an
  `owner` column, which is what a tenant model would build on (tracked as a design task).
- Secrets: model API keys are encrypted (AES-256-GCM) by the Next server with `CREDENTIALS_KEY` and decrypted
  by the engine only during a run. The browser can list credentials but never read the secret (column privileges).

## Database migrations

Source of truth: `products/supabase/migrations/*.sql` (plain SQL, applied in filename order).

| Task | Command (from `products/web/`) |
|---|---|
| Create a migration | `pnpm db:new add_something` → edit the new file in `products/supabase/migrations/` |
| Apply locally (recreates the DB, runs seed) | `pnpm db:reset` |
| Check the access rules | `pnpm db:test` |
| Apply to production | `npx supabase link --project-ref <ref>` once, then `pnpm db:push` |

Never edit a migration that already reached production: add a new one.

## Deploy

Step by step in [web-deploy.md](web-deploy.md). In short: `db:push` to Supabase, `gcloud run deploy` for the
product API (image from `products/api/Dockerfile`), Vercel for `products/web/`. The web CI job and the Python jobs run on every PR.
