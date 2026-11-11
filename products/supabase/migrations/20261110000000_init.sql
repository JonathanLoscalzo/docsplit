-- docsplit web: schema. Access = super-admins only (email in `admins`).
-- Writes to runs/credentials/settings go through the engine/server with the service role.

create table admins (
  email text primary key,
  created_at timestamptz not null default now()
);

create function is_admin() returns boolean
language sql stable security definer set search_path = public as $$
  select exists (select 1 from admins where lower(email) = lower(auth.jwt() ->> 'email'));
$$;

create table packets (
  id uuid primary key default gen_random_uuid(),
  owner uuid not null default auth.uid() references auth.users(id),
  storage_path text not null unique,
  filename text not null,
  page_count int,
  size_bytes bigint,
  sha256 text,
  created_at timestamptz not null default now()
);

create table checklists (
  id uuid primary key default gen_random_uuid(),
  owner uuid not null default auth.uid() references auth.users(id),
  name text not null,
  items jsonb not null check (jsonb_typeof(items) = 'array'),
  created_at timestamptz not null default now()
);

create table runs (
  id uuid primary key default gen_random_uuid(),
  owner uuid not null references auth.users(id),
  packet_id uuid not null references packets(id) on delete cascade,
  checklist jsonb not null,               -- snapshot: later edits don't rewrite history
  pipeline text not null,
  spec_digest text,
  status text not null default 'queued' check (status in ('queued','running','succeeded','failed')),
  error text,
  metadata jsonb,                         -- per-stage metrics, spans (docsplit record)
  output jsonb,                           -- documents, unmatched, violations
  tokens bigint,
  cost numeric,
  duration_ms bigint,
  created_at timestamptz not null default now(),
  finished_at timestamptz
);
create index runs_created_idx on runs (created_at desc);

create table provider_credentials (
  id uuid primary key default gen_random_uuid(),
  owner uuid not null references auth.users(id),
  provider text not null,                 -- aws | openrouter | gemini | anthropic | xai | litellm
  label text not null,
  secret_enc text not null,               -- AES-GCM, key only in the server env
  config jsonb not null default '{}',     -- non-secret (region, base_url, model)
  created_at timestamptz not null default now()
);

create table settings (
  key text primary key,
  value jsonb not null
);
insert into settings values ('default_pipeline', '"ocr_llm"');

alter table admins enable row level security;
alter table packets enable row level security;
alter table checklists enable row level security;
alter table runs enable row level security;
alter table provider_credentials enable row level security;
alter table settings enable row level security;

create policy "admin all" on packets for all to authenticated using (is_admin()) with check (is_admin());
create policy "admin all" on checklists for all to authenticated using (is_admin()) with check (is_admin());
create policy "admin read" on runs for select to authenticated using (is_admin());
create policy "admin read" on provider_credentials for select to authenticated using (is_admin());
create policy "admin read" on settings for select to authenticated using (is_admin());
create policy "self" on admins for select to authenticated using (lower(email) = lower(auth.jwt() ->> 'email'));

-- the browser can list credentials but never read the secret back
revoke all on provider_credentials from authenticated;
grant select (id, owner, provider, label, config, created_at) on provider_credentials to authenticated;
-- runs/settings are written only by the service role
revoke insert, update, delete on runs, settings, admins from authenticated;

-- storage: private bucket, admins only
insert into storage.buckets (id, name, public, file_size_limit)
values ('packets', 'packets', false, 104857600);
create policy "admin read packets" on storage.objects for select to authenticated
  using (bucket_id = 'packets' and is_admin());
create policy "admin write packets" on storage.objects for insert to authenticated
  with check (bucket_id = 'packets' and is_admin());

-- live run status in the UI
alter publication supabase_realtime add table runs;
