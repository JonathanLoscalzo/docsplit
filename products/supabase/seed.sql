-- local dev admin: log in with GitHub using this email, or change it (or: insert into admins values ('you@x.com'))
insert into admins (email) values ('admin@example.com') on conflict do nothing;
