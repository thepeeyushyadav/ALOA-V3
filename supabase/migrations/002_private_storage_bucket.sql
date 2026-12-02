-- ============================================================================
-- ALOA V3 — Migration 002: Private Storage Bucket & Owner-Scoped Policies
-- Target: Supabase Storage (`aloa-private`)
-- Safety: Strictly private (`public = false`), 5 MiB max object size, PDF only.
-- Execution: Run manually in Supabase SQL Editor AFTER 001_persistent_multiuser_schema.sql.
-- Note: If `storage.objects` policy creation reports an ownership error on your
--       project plan, create the `aloa-private` bucket and policies via Dashboard UI
--       using the folder prefix `(storage.foldername(name))[1] = auth.uid()::text`.
-- ============================================================================

INSERT INTO storage.buckets (id, name, public, file_size_limit, allowed_mime_types)
VALUES (
  'aloa-private',
  'aloa-private',
  false,
  5242880,
  ARRAY['application/pdf']
)
ON CONFLICT (id) DO UPDATE
SET
  public = false,
  file_size_limit = 5242880,
  allowed_mime_types = ARRAY['application/pdf'];

DROP POLICY IF EXISTS "aloa_private_select_own" ON storage.objects;
CREATE POLICY "aloa_private_select_own"
  ON storage.objects FOR SELECT TO authenticated
  USING (
    bucket_id = 'aloa-private'
    AND (storage.foldername(name))[1] = auth.uid()::text
  );

DROP POLICY IF EXISTS "aloa_private_insert_own" ON storage.objects;
CREATE POLICY "aloa_private_insert_own"
  ON storage.objects FOR INSERT TO authenticated
  WITH CHECK (
    bucket_id = 'aloa-private'
    AND (storage.foldername(name))[1] = auth.uid()::text
  );

DROP POLICY IF EXISTS "aloa_private_update_own" ON storage.objects;
CREATE POLICY "aloa_private_update_own"
  ON storage.objects FOR UPDATE TO authenticated
  USING (
    bucket_id = 'aloa-private'
    AND (storage.foldername(name))[1] = auth.uid()::text
  )
  WITH CHECK (
    bucket_id = 'aloa-private'
    AND (storage.foldername(name))[1] = auth.uid()::text
  );

DROP POLICY IF EXISTS "aloa_private_delete_own" ON storage.objects;
CREATE POLICY "aloa_private_delete_own"
  ON storage.objects FOR DELETE TO authenticated
  USING (
    bucket_id = 'aloa-private'
    AND (storage.foldername(name))[1] = auth.uid()::text
  );
