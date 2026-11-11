-- Admins can delete the PDFs they manage (needed to remove a file and its packet together).
create policy "admin delete packets" on storage.objects for delete to authenticated
  using (bucket_id = 'packets' and is_admin());
