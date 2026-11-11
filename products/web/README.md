# docsplit web

Admin interno para docsplit (Next.js + Supabase). Solo entran super-admins (emails en la tabla `admins`).

## Cómo funciona

```text
Navegador ──(supabase-js)──▶ Supabase: login, subir PDF, leer tablas, Realtime
    │
    └─ "Ejecutar" ─▶ server action de Next ──▶ API del producto :8000  POST /v1/runs + tu token
```

- El navegador habla **directo con Supabase** (auth, Storage, tablas). La seguridad son las reglas RLS de `../supabase/migrations`, no Next.
- Para ejecutar, una *server action* (`src/app/(admin)/new/actions.ts`) llama al motor desde el servidor de Next con el token de la sesión. Así no hace falta CORS ni exponer el motor.
- El motor (`products/api/src/docsplit_api/runs.py`) valida el token contra Supabase y el email contra `admins`, responde `202` y procesa en background. Actualiza la fila de `runs`, y la pantalla la sigue por Realtime.
- Las credenciales de modelo (OpenRouter, Gemini, Bedrock...) se cifran en el servidor de Next con `CREDENTIALS_KEY` y el motor las descifra solo durante la corrida. El navegador nunca las puede leer.

## Desarrollo local

Requisitos: Docker, Node 24 + pnpm, `uv`.

```bash
cd products/web
pnpm install
pnpm dev:all                        # Supabase + API del producto (:8000) + Next (:3000)
pnpm admin:add vos@ejemplo.com      # en otra terminal: tu email de GitHub
```

Abrí **http://127.0.0.1:3000** (con `127.0.0.1`, no `localhost`: el redirect de OAuth está registrado con esa IP).

La primera vez `dev:all` crea `products/web/.env.local` solo (genera `CREDENTIALS_KEY` y toma la service key del Supabase local). Con Ctrl+C se paran el motor y Next; Supabase sigue corriendo hasta `pnpm db:stop`.

### Scripts

| Script | Qué hace |
|---|---|
| `pnpm dev:all` | Levanta todo (ver arriba). |
| `pnpm dev` | Solo Next, si ya tenés Supabase y el motor corriendo. |
| `pnpm db:start` / `db:stop` | Supabase local en Docker. |
| `pnpm db:reset` | Recrea la base: aplica migraciones y `seed.sql`. |
| `pnpm db:new <nombre>` | Crea una migración vacía en `products/supabase/migrations/`. |
| `pnpm db:push` | Aplica las migraciones a producción (antes: `npx supabase link --project-ref <ref>`). |
| `pnpm db:test` | Prueba las reglas RLS (corre en una transacción que se descarta). |
| `pnpm admin:add <email>` | Agrega un super-admin a la base local. |
| `pnpm lint` / `pnpm build` | Lo mismo que corre el CI. |

### Login con GitHub

1. Creá una OAuth app en <https://github.com/settings/developers>:
   Homepage `http://127.0.0.1:3000`, callback `http://127.0.0.1:54321/auth/v1/callback`.
2. Guardá el client id y el secret en `products/supabase/.env` (git lo ignora; ver `.env.example`):
   ```
   SUPABASE_AUTH_EXTERNAL_GITHUB_CLIENT_ID=...
   SUPABASE_AUTH_EXTERNAL_GITHUB_SECRET=...
   ```
3. Reiniciá Supabase (`pnpm db:stop && pnpm dev:all`).

En desarrollo la pantalla de login también tiene un formulario email/password, para entrar sin GitHub (el email tiene que estar en `admins`; el seed trae `admin@example.com`).

### Probar una división

1. **Nueva división**: subí `../examples/packet/packet.pdf` y pegá `../examples/packet/checklist.json`.
2. Con el pipeline de ejemplo (simulado) la corrida termina `succeeded` pero sin documentos.
3. Para clasificar de verdad: en **Credenciales** cargá tu key y un modelo LiteLLM (p. ej. `openrouter/anthropic/claude-sonnet-4`), poné `web_default` como pipeline y arrancá el motor con `PIPELINES_DIR=products/api/pipelines pnpm dev:all`:
   ```bash
   docker exec -i supabase_db_docsplit-web psql -U postgres \
     -c "update settings set value='\"web_default\"' where key='default_pipeline'"
   ```

### Idiomas

La UI está en español (por defecto) e inglés, con [`next-intl`](https://next-intl.dev) y **sin prefijo en la URL**: el idioma se guarda en la cookie `locale` y se cambia con el selector `ES/EN` del header (y del login).

- Los textos están en `messages/es.json` y `messages/en.json`. En el código se usan con `useTranslations("namespace")` (componentes de cliente) o `await getTranslations("namespace")` (servidor y server actions). No dejes texto suelto en los componentes.
- `pnpm i18n:check` falla si los dos archivos no tienen exactamente las mismas claves (también corre en el CI).
- Fechas y números salen con el formato del idioma (`useFormatter` / `getFormatter`).
- Para sumar un idioma: agregá `messages/<xx>.json` y el código en `src/i18n/locales.ts`.
- Alcance: solo la interfaz. Los mensajes de error que vienen del motor Python y los nombres que carga el usuario (checklists, items) no se traducen.

### Problemas comunes

- **Un botón de un formulario no hace nada**: el `Button` de shadcn es `type="button"` por defecto; dentro de un `<form>` hay que poner `type="submit"`.
- **Después de loguearte caés en `/login` o dice "no es super-admin"**: tu email no está en `admins` (`pnpm admin:add`).
- **El motor responde 401/403**: el token expiró (recargá) o el email no es admin.

Arquitectura (con diagramas): [`../docs/web-architecture.md`](../docs/web-architecture.md).

Despliegue: ver [`../docs/web-deploy.md`](../docs/web-deploy.md).
