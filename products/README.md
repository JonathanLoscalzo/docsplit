# products

Distributable applications built **on top of** the docsplit core (`src/docsplit`, `plugins/`). The core is the
pipeline logic and keeps its own CLI/HTTP/MCP clients over local paths; it knows nothing about users or Supabase.
Everything that does lives here.

| Folder | What | Stack |
|---|---|---|
| [`web/`](web/README.md) | Admin UI | Next.js |
| `api/` | Product API: Supabase auth, runs, per-user model credentials. Calls the core as a library | FastAPI (`docsplit-api`) |
| `supabase/` | Database: migrations, RLS, seed, access tests. Shared by `web` and `api` | Postgres |

Planned (not built): `mcp/` (FastMCP) and `cli/` (argparse), both thin HTTP clients of `api/`; `worker/` to consume a queue.
Docs: [architecture](../docs/web-architecture.md), [deploy](../docs/web-deploy.md).

Images: `docker build -f products/api/Dockerfile .` (product API) and `docker build .` (core only).
