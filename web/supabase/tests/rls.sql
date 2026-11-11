-- Run: docker exec -i supabase_db_docsplit-web psql -U postgres -v ON_ERROR_STOP=1 < supabase/tests/rls.sql
begin;
insert into auth.users (id, email, aud, role) values
  ('00000000-0000-0000-0000-0000000000a1', 'admin@example.com', 'authenticated', 'authenticated'),
  ('00000000-0000-0000-0000-0000000000b2', 'rando@example.com', 'authenticated', 'authenticated');
insert into packets (owner, storage_path, filename) values
  ('00000000-0000-0000-0000-0000000000a1', 'a1/p.pdf', 'p.pdf');
insert into provider_credentials (owner, provider, label, secret_enc) values
  ('00000000-0000-0000-0000-0000000000a1', 'openrouter', 'k', 'SECRET');

-- admin sees data, cannot read secret_enc, cannot write runs
set local role authenticated;
select set_config('request.jwt.claims', '{"sub":"00000000-0000-0000-0000-0000000000a1","email":"admin@example.com","role":"authenticated"}', true);
do $$ begin
  assert (select count(*) from packets) = 1, 'admin should see packets';
  assert (select count(*) from provider_credentials) = 1, 'admin should list credentials';
  begin perform secret_enc from provider_credentials; assert false, 'secret_enc readable';
  exception when insufficient_privilege then null; end;
  begin insert into runs (owner, packet_id, checklist, pipeline) values (auth.uid(), (select id from packets limit 1), '[]', 'x'); assert false, 'admin wrote runs';
  exception when insufficient_privilege then null; end;
end $$;

-- non-admin sees nothing
select set_config('request.jwt.claims', '{"sub":"00000000-0000-0000-0000-0000000000b2","email":"rando@example.com","role":"authenticated"}', true);
do $$ begin
  assert (select count(*) from packets) = 0, 'non-admin sees packets';
  assert (select count(*) from provider_credentials) = 0, 'non-admin sees credentials';
  assert (select count(*) from settings) = 0, 'non-admin sees settings';
end $$;
rollback;
select 'RLS OK';
