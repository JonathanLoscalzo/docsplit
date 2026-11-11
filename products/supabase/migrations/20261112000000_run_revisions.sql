-- A run is what the engine produced; a revision is what a person decided to keep.
-- Append-only: new rows only, never updated or deleted (they go when their run goes, by cascade).
create table run_revisions (
  id uuid primary key default gen_random_uuid(),
  run_id uuid not null references runs(id) on delete cascade,
  status text not null check (status in ('approved', 'edited')),
  documents jsonb not null,   -- [{item_id, page_start, page_end}]
  created_by uuid not null default auth.uid() references auth.users(id),
  created_at timestamptz not null default now()
);
create index run_revisions_run_idx on run_revisions (run_id, created_at desc);

alter table run_revisions enable row level security;
create policy "admin read" on run_revisions for select to authenticated using (is_admin());
create policy "admin insert" on run_revisions for insert to authenticated with check (is_admin());
revoke update, delete on run_revisions from authenticated;
