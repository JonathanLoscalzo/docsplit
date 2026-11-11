-- Run: pnpm db:test   (everything happens in a transaction that is rolled back)
begin;
insert into auth.users (id, email, aud, role) values
  ('00000000-0000-0000-0000-0000000000a1', 'rls-admin@test.local', 'authenticated', 'authenticated'),
  ('00000000-0000-0000-0000-0000000000b2', 'rls-rando@test.local', 'authenticated', 'authenticated');
insert into admins (email) values ('rls-admin@test.local');
insert into packets (owner, storage_path, filename) values
  ('00000000-0000-0000-0000-0000000000a1', 'a1/p.pdf', 'p.pdf');
insert into runs (id, owner, packet_id, checklist, pipeline) values
  ('00000000-0000-0000-0000-0000000000c1', '00000000-0000-0000-0000-0000000000a1', (select id from packets where storage_path = 'a1/p.pdf'), '[]', 'x');
insert into storage.objects (bucket_id, name, owner_id) values ('packets', 'a1/p.pdf', '00000000-0000-0000-0000-0000000000a1');
insert into provider_credentials (owner, provider, label, secret_enc) values
  ('00000000-0000-0000-0000-0000000000a1', 'openrouter', 'k', 'SECRET');

-- admin sees data, cannot read secret_enc, cannot write runs
set local role authenticated;
select set_config('request.jwt.claims', '{"sub":"00000000-0000-0000-0000-0000000000a1","email":"rls-admin@test.local","role":"authenticated"}', true);
do $$ begin
  assert (select count(*) from packets where storage_path = 'a1/p.pdf') = 1, 'admin should see packets';
  assert (select count(*) from provider_credentials where label = 'k') = 1, 'admin should list credentials';
  begin perform secret_enc from provider_credentials; assert false, 'secret_enc readable';
  exception when insufficient_privilege then null; end;
  begin insert into runs (owner, packet_id, checklist, pipeline) values (auth.uid(), (select id from packets limit 1), '[]', 'x'); assert false, 'admin wrote runs';
  exception when insufficient_privilege then null; end;
end $$;

-- non-admin sees nothing
select set_config('request.jwt.claims', '{"sub":"00000000-0000-0000-0000-0000000000b2","email":"rls-rando@test.local","role":"authenticated"}', true);
do $$ begin
  assert (select count(*) from packets) = 0, 'non-admin sees packets';
  assert (select count(*) from provider_credentials) = 0, 'non-admin sees credentials';
  assert (select count(*) from settings) = 0, 'non-admin sees settings';
end $$;
-- Storage refuses direct DELETE on its tables unless this flag is on (the Storage API turns it on itself)
select set_config('storage.allow_delete_query', 'true', true);

-- a non-admin cannot delete a PDF (RLS matches no rows) ...
do $$ declare n int; begin
  delete from storage.objects where bucket_id = 'packets' and name = 'a1/p.pdf';
  get diagnostics n = row_count;
  assert n = 0, 'non-admin deleted a PDF';
end $$;

-- ... and an admin can
select set_config('request.jwt.claims', '{"sub":"00000000-0000-0000-0000-0000000000a1","email":"rls-admin@test.local","role":"authenticated"}', true);
do $$ declare n int; begin
  delete from storage.objects where bucket_id = 'packets' and name = 'a1/p.pdf';
  get diagnostics n = row_count;
  assert n = 1, 'admin could not delete the PDF';
end $$;

-- revisions: admin appends and reads, cannot edit or delete; a non-admin cannot even insert
do $$ begin
  insert into run_revisions (run_id, status, documents) values ('00000000-0000-0000-0000-0000000000c1', 'edited', '[]');
  assert (select count(*) from run_revisions) = 1, 'admin should read its revision';
  begin update run_revisions set status = 'approved'; assert false, 'revision updated';
  exception when insufficient_privilege then null; end;
  begin delete from run_revisions; assert false, 'revision deleted';
  exception when insufficient_privilege then null; end;
end $$;
select set_config('request.jwt.claims', '{"sub":"00000000-0000-0000-0000-0000000000b2","email":"rls-rando@test.local","role":"authenticated"}', true);
do $$ begin
  assert (select count(*) from run_revisions) = 0, 'non-admin reads revisions';
  begin insert into run_revisions (run_id, status, documents) values ('00000000-0000-0000-0000-0000000000c1', 'edited', '[]'); assert false, 'non-admin inserted';
  exception when insufficient_privilege then null; end;
end $$;
rollback;
select 'RLS OK';
