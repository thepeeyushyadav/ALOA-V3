-- ============================================================================
-- ALOA V3 — Migration 001: Persistent Multi-User Schema & Row Level Security
-- Target: Supabase PostgreSQL (Public Schema)
-- Safety: Non-destructive, idempotent, preserves auth.users & public.profiles
-- Execution: Run manually in Supabase SQL Editor BEFORE deploying updated code.
-- ============================================================================

-- Ensure pgcrypto/gen_random_uuid availability (enabled by default on Supabase)
CREATE EXTENSION IF NOT EXISTS pgcrypto;

-- ----------------------------------------------------------------------------
-- Shared Trigger Functions
-- ----------------------------------------------------------------------------

CREATE OR REPLACE FUNCTION public.set_row_updated_at()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
BEGIN
  NEW.updated_at = timezone('utc', now());
  RETURN NEW;
END;
$$;

-- Enforces cross-table ownership so a user's radar_preferences row can never
-- link to another user's resume UUID, even if targeted directly over SQL/API.
CREATE OR REPLACE FUNCTION public.enforce_radar_resume_ownership()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
BEGIN
  IF NEW.selected_resume_id IS NOT NULL THEN
    IF NOT EXISTS (
      SELECT 1
      FROM public.resumes r
      WHERE r.id = NEW.selected_resume_id
        AND r.user_id = NEW.user_id
    ) THEN
      RAISE EXCEPTION 'selected_resume_id must reference a resume owned by the same user'
        USING ERRCODE = '42501';
    END IF;
  END IF;
  RETURN NEW;
END;
$$;

-- ----------------------------------------------------------------------------
-- 1. Feature 4: YouTube Smart Notes (public.youtube_notes)
-- ----------------------------------------------------------------------------

CREATE TABLE IF NOT EXISTS public.youtube_notes (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id UUID NOT NULL REFERENCES auth.users(id) ON DELETE CASCADE,
  video_id TEXT NOT NULL CHECK (char_length(video_id) BETWEEN 3 AND 64),
  video_url TEXT NOT NULL CHECK (char_length(video_url) BETWEEN 8 AND 500),
  title TEXT NOT NULL CHECK (char_length(title) BETWEEN 1 AND 300),
  notes_markdown TEXT NOT NULL CHECK (char_length(notes_markdown) <= 250000),
  preferences JSONB NOT NULL DEFAULT '{}'::jsonb CHECK (jsonb_typeof(preferences) = 'object'),
  word_count INTEGER NOT NULL DEFAULT 0 CHECK (word_count >= 0),
  pdf_filename TEXT NOT NULL CHECK (char_length(pdf_filename) BETWEEN 1 AND 180),
  storage_path TEXT NULL,
  created_at TIMESTAMPTZ NOT NULL DEFAULT timezone('utc', now()),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT timezone('utc', now())
);

CREATE INDEX IF NOT EXISTS idx_youtube_notes_user_created
  ON public.youtube_notes (user_id, created_at DESC);

CREATE INDEX IF NOT EXISTS idx_youtube_notes_user_video
  ON public.youtube_notes (user_id, video_id);

DROP TRIGGER IF EXISTS trg_youtube_notes_updated_at ON public.youtube_notes;
CREATE TRIGGER trg_youtube_notes_updated_at
  BEFORE UPDATE ON public.youtube_notes
  FOR EACH ROW
  EXECUTE FUNCTION public.set_row_updated_at();

ALTER TABLE public.youtube_notes ENABLE ROW LEVEL SECURITY;

REVOKE ALL ON TABLE public.youtube_notes FROM anon;
GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE public.youtube_notes TO authenticated;

DROP POLICY IF EXISTS "youtube_notes_select_own" ON public.youtube_notes;
CREATE POLICY "youtube_notes_select_own"
  ON public.youtube_notes FOR SELECT TO authenticated
  USING (auth.uid() = user_id);

DROP POLICY IF EXISTS "youtube_notes_insert_own" ON public.youtube_notes;
CREATE POLICY "youtube_notes_insert_own"
  ON public.youtube_notes FOR INSERT TO authenticated
  WITH CHECK (auth.uid() = user_id);

DROP POLICY IF EXISTS "youtube_notes_update_own" ON public.youtube_notes;
CREATE POLICY "youtube_notes_update_own"
  ON public.youtube_notes FOR UPDATE TO authenticated
  USING (auth.uid() = user_id)
  WITH CHECK (auth.uid() = user_id);

DROP POLICY IF EXISTS "youtube_notes_delete_own" ON public.youtube_notes;
CREATE POLICY "youtube_notes_delete_own"
  ON public.youtube_notes FOR DELETE TO authenticated
  USING (auth.uid() = user_id);

-- ----------------------------------------------------------------------------
-- 2. Feature 6: Code Healer Lightweight Fix History (public.code_healer_history)
-- ----------------------------------------------------------------------------

CREATE TABLE IF NOT EXISTS public.code_healer_history (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id UUID NOT NULL REFERENCES auth.users(id) ON DELETE CASCADE,
  session_id TEXT NOT NULL CHECK (char_length(session_id) BETWEEN 4 AND 128),
  project_name TEXT NOT NULL CHECK (char_length(project_name) BETWEEN 1 AND 200),
  project_type TEXT NOT NULL DEFAULT 'unknown' CHECK (char_length(project_type) <= 64),
  error_summary TEXT NOT NULL DEFAULT '' CHECK (char_length(error_summary) <= 8000),
  diagnosis_summary TEXT NOT NULL DEFAULT '' CHECK (char_length(diagnosis_summary) <= 8000),
  fix_summary TEXT NOT NULL DEFAULT '' CHECK (char_length(fix_summary) <= 8000),
  status TEXT NOT NULL DEFAULT 'scanned'
    CHECK (status IN ('scanned', 'diagnosed', 'applied', 'failed', 'no_fix')),
  created_at TIMESTAMPTZ NOT NULL DEFAULT timezone('utc', now()),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT timezone('utc', now()),
  CONSTRAINT uq_code_healer_user_session UNIQUE (user_id, session_id)
);

CREATE INDEX IF NOT EXISTS idx_code_healer_history_user_updated
  ON public.code_healer_history (user_id, updated_at DESC);

DROP TRIGGER IF EXISTS trg_code_healer_history_updated_at ON public.code_healer_history;
CREATE TRIGGER trg_code_healer_history_updated_at
  BEFORE UPDATE ON public.code_healer_history
  FOR EACH ROW
  EXECUTE FUNCTION public.set_row_updated_at();

ALTER TABLE public.code_healer_history ENABLE ROW LEVEL SECURITY;

REVOKE ALL ON TABLE public.code_healer_history FROM anon;
GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE public.code_healer_history TO authenticated;

DROP POLICY IF EXISTS "code_healer_history_select_own" ON public.code_healer_history;
CREATE POLICY "code_healer_history_select_own"
  ON public.code_healer_history FOR SELECT TO authenticated
  USING (auth.uid() = user_id);

DROP POLICY IF EXISTS "code_healer_history_insert_own" ON public.code_healer_history;
CREATE POLICY "code_healer_history_insert_own"
  ON public.code_healer_history FOR INSERT TO authenticated
  WITH CHECK (auth.uid() = user_id);

DROP POLICY IF EXISTS "code_healer_history_update_own" ON public.code_healer_history;
CREATE POLICY "code_healer_history_update_own"
  ON public.code_healer_history FOR UPDATE TO authenticated
  USING (auth.uid() = user_id)
  WITH CHECK (auth.uid() = user_id);

DROP POLICY IF EXISTS "code_healer_history_delete_own" ON public.code_healer_history;
CREATE POLICY "code_healer_history_delete_own"
  ON public.code_healer_history FOR DELETE TO authenticated
  USING (auth.uid() = user_id);

-- ----------------------------------------------------------------------------
-- 3. Feature 7: Cloud Healer Repo & Fix History (public.cloud_healer_history)
-- ----------------------------------------------------------------------------

CREATE TABLE IF NOT EXISTS public.cloud_healer_history (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id UUID NOT NULL REFERENCES auth.users(id) ON DELETE CASCADE,
  session_id TEXT NOT NULL CHECK (char_length(session_id) BETWEEN 4 AND 128),
  repo_identifier TEXT NOT NULL
    CHECK (repo_identifier ~ '^[a-zA-Z0-9_.\-]+/[a-zA-Z0-9_.\-]+$'),
  branch TEXT NOT NULL DEFAULT 'main' CHECK (char_length(branch) BETWEEN 1 AND 128),
  platform TEXT NOT NULL DEFAULT 'github' CHECK (char_length(platform) <= 32),
  error_category TEXT NOT NULL DEFAULT '' CHECK (char_length(error_category) <= 120),
  diagnosis_summary TEXT NOT NULL DEFAULT '' CHECK (char_length(diagnosis_summary) <= 8000),
  fix_summary TEXT NOT NULL DEFAULT '' CHECK (char_length(fix_summary) <= 8000),
  pr_reference TEXT NULL CHECK (pr_reference IS NULL OR position('@' IN pr_reference) = 0),
  status TEXT NOT NULL DEFAULT 'connected'
    CHECK (status IN ('connected', 'diagnosed', 'applied', 'pushed', 'failed')),
  created_at TIMESTAMPTZ NOT NULL DEFAULT timezone('utc', now()),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT timezone('utc', now()),
  CONSTRAINT uq_cloud_healer_user_session UNIQUE (user_id, session_id)
);

CREATE INDEX IF NOT EXISTS idx_cloud_healer_history_user_updated
  ON public.cloud_healer_history (user_id, updated_at DESC);

DROP TRIGGER IF EXISTS trg_cloud_healer_history_updated_at ON public.cloud_healer_history;
CREATE TRIGGER trg_cloud_healer_history_updated_at
  BEFORE UPDATE ON public.cloud_healer_history
  FOR EACH ROW
  EXECUTE FUNCTION public.set_row_updated_at();

ALTER TABLE public.cloud_healer_history ENABLE ROW LEVEL SECURITY;

REVOKE ALL ON TABLE public.cloud_healer_history FROM anon;
GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE public.cloud_healer_history TO authenticated;

DROP POLICY IF EXISTS "cloud_healer_history_select_own" ON public.cloud_healer_history;
CREATE POLICY "cloud_healer_history_select_own"
  ON public.cloud_healer_history FOR SELECT TO authenticated
  USING (auth.uid() = user_id);

DROP POLICY IF EXISTS "cloud_healer_history_insert_own" ON public.cloud_healer_history;
CREATE POLICY "cloud_healer_history_insert_own"
  ON public.cloud_healer_history FOR INSERT TO authenticated
  WITH CHECK (auth.uid() = user_id);

DROP POLICY IF EXISTS "cloud_healer_history_update_own" ON public.cloud_healer_history;
CREATE POLICY "cloud_healer_history_update_own"
  ON public.cloud_healer_history FOR UPDATE TO authenticated
  USING (auth.uid() = user_id)
  WITH CHECK (auth.uid() = user_id);

DROP POLICY IF EXISTS "cloud_healer_history_delete_own" ON public.cloud_healer_history;
CREATE POLICY "cloud_healer_history_delete_own"
  ON public.cloud_healer_history FOR DELETE TO authenticated
  USING (auth.uid() = user_id);

-- ----------------------------------------------------------------------------
-- 4. Feature 8: Auto-Deployer Deployment History (public.deployment_history)
-- ----------------------------------------------------------------------------

CREATE TABLE IF NOT EXISTS public.deployment_history (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id UUID NOT NULL REFERENCES auth.users(id) ON DELETE CASCADE,
  project_name TEXT NOT NULL CHECK (char_length(project_name) BETWEEN 1 AND 200),
  framework TEXT NOT NULL DEFAULT '' CHECK (char_length(framework) <= 120),
  deployment_platform TEXT NOT NULL
    CHECK (deployment_platform IN ('vercel', 'render', 'github', 'fullstack')),
  deployment_status TEXT NOT NULL DEFAULT 'pending'
    CHECK (deployment_status IN ('pending', 'success', 'failed')),
  deployment_url TEXT NULL CHECK (deployment_url IS NULL OR char_length(deployment_url) <= 500),
  backend_url TEXT NULL CHECK (backend_url IS NULL OR char_length(backend_url) <= 500),
  github_url TEXT NULL CHECK (github_url IS NULL OR (position('@' IN github_url) = 0 AND char_length(github_url) <= 500)),
  metadata JSONB NOT NULL DEFAULT '{}'::jsonb CHECK (jsonb_typeof(metadata) = 'object'),
  error_summary TEXT NOT NULL DEFAULT '' CHECK (char_length(error_summary) <= 8000),
  created_at TIMESTAMPTZ NOT NULL DEFAULT timezone('utc', now()),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT timezone('utc', now())
);

CREATE INDEX IF NOT EXISTS idx_deployment_history_user_created
  ON public.deployment_history (user_id, created_at DESC);

DROP TRIGGER IF EXISTS trg_deployment_history_updated_at ON public.deployment_history;
CREATE TRIGGER trg_deployment_history_updated_at
  BEFORE UPDATE ON public.deployment_history
  FOR EACH ROW
  EXECUTE FUNCTION public.set_row_updated_at();

ALTER TABLE public.deployment_history ENABLE ROW LEVEL SECURITY;

REVOKE ALL ON TABLE public.deployment_history FROM anon;
GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE public.deployment_history TO authenticated;

DROP POLICY IF EXISTS "deployment_history_select_own" ON public.deployment_history;
CREATE POLICY "deployment_history_select_own"
  ON public.deployment_history FOR SELECT TO authenticated
  USING (auth.uid() = user_id);

DROP POLICY IF EXISTS "deployment_history_insert_own" ON public.deployment_history;
CREATE POLICY "deployment_history_insert_own"
  ON public.deployment_history FOR INSERT TO authenticated
  WITH CHECK (auth.uid() = user_id);

DROP POLICY IF EXISTS "deployment_history_update_own" ON public.deployment_history;
CREATE POLICY "deployment_history_update_own"
  ON public.deployment_history FOR UPDATE TO authenticated
  USING (auth.uid() = user_id)
  WITH CHECK (auth.uid() = user_id);

DROP POLICY IF EXISTS "deployment_history_delete_own" ON public.deployment_history;
CREATE POLICY "deployment_history_delete_own"
  ON public.deployment_history FOR DELETE TO authenticated
  USING (auth.uid() = user_id);

-- ----------------------------------------------------------------------------
-- 5. Feature 9: Resume Engine Saved Resumes (public.resumes)
-- ----------------------------------------------------------------------------

CREATE TABLE IF NOT EXISTS public.resumes (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id UUID NOT NULL REFERENCES auth.users(id) ON DELETE CASCADE,
  title TEXT NOT NULL CHECK (char_length(title) BETWEEN 1 AND 200),
  slug TEXT NOT NULL CHECK (slug ~ '^[a-zA-Z0-9_\-\.]+$' AND char_length(slug) BETWEEN 1 AND 150),
  full_name TEXT NOT NULL DEFAULT '' CHECK (char_length(full_name) <= 200),
  target_title TEXT NOT NULL DEFAULT '' CHECK (char_length(target_title) <= 200),
  template_name TEXT NOT NULL DEFAULT 'ats_classic'
    CHECK (template_name IN ('ats_classic', 'modern_professional', 'creative_twocolumn')),
  preferences JSONB NOT NULL DEFAULT '{}'::jsonb CHECK (jsonb_typeof(preferences) = 'object'),
  content JSONB NOT NULL CHECK (jsonb_typeof(content) = 'object'),
  created_at TIMESTAMPTZ NOT NULL DEFAULT timezone('utc', now()),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT timezone('utc', now()),
  CONSTRAINT uq_resumes_user_slug UNIQUE (user_id, slug),
  CONSTRAINT uq_resumes_id_user UNIQUE (id, user_id)
);

CREATE INDEX IF NOT EXISTS idx_resumes_user_updated
  ON public.resumes (user_id, updated_at DESC);

DROP TRIGGER IF EXISTS trg_resumes_updated_at ON public.resumes;
CREATE TRIGGER trg_resumes_updated_at
  BEFORE UPDATE ON public.resumes
  FOR EACH ROW
  EXECUTE FUNCTION public.set_row_updated_at();

ALTER TABLE public.resumes ENABLE ROW LEVEL SECURITY;

REVOKE ALL ON TABLE public.resumes FROM anon;
GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE public.resumes TO authenticated;

DROP POLICY IF EXISTS "resumes_select_own" ON public.resumes;
CREATE POLICY "resumes_select_own"
  ON public.resumes FOR SELECT TO authenticated
  USING (auth.uid() = user_id);

DROP POLICY IF EXISTS "resumes_insert_own" ON public.resumes;
CREATE POLICY "resumes_insert_own"
  ON public.resumes FOR INSERT TO authenticated
  WITH CHECK (auth.uid() = user_id);

DROP POLICY IF EXISTS "resumes_update_own" ON public.resumes;
CREATE POLICY "resumes_update_own"
  ON public.resumes FOR UPDATE TO authenticated
  USING (auth.uid() = user_id)
  WITH CHECK (auth.uid() = user_id);

DROP POLICY IF EXISTS "resumes_delete_own" ON public.resumes;
CREATE POLICY "resumes_delete_own"
  ON public.resumes FOR DELETE TO authenticated
  USING (auth.uid() = user_id);

-- ----------------------------------------------------------------------------
-- 6. Feature 10: ALOA Radar Preferences & Watchlists (public.radar_preferences)
-- ----------------------------------------------------------------------------

CREATE TABLE IF NOT EXISTS public.radar_preferences (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id UUID NOT NULL UNIQUE REFERENCES auth.users(id) ON DELETE CASCADE,
  selected_resume_id UUID NULL REFERENCES public.resumes(id) ON DELETE SET NULL,
  user_name TEXT NOT NULL DEFAULT '' CHECK (char_length(user_name) <= 200),
  target_role TEXT NOT NULL DEFAULT '' CHECK (char_length(target_role) <= 200),
  career_interests TEXT[] NOT NULL DEFAULT '{}'::TEXT[],
  target_companies TEXT[] NOT NULL DEFAULT '{}'::TEXT[],
  tech_stack TEXT[] NOT NULL DEFAULT ARRAY['Python', 'JavaScript']::TEXT[],
  keywords TEXT[] NOT NULL DEFAULT '{}'::TEXT[],
  subreddits TEXT[] NOT NULL DEFAULT ARRAY['programming', 'Python', 'webdev']::TEXT[],
  packages TEXT[] NOT NULL DEFAULT '{}'::TEXT[],
  npm_packages TEXT[] NOT NULL DEFAULT '{}'::TEXT[],
  search_preferences JSONB NOT NULL DEFAULT '{}'::jsonb CHECK (jsonb_typeof(search_preferences) = 'object'),
  resume_excerpt TEXT NOT NULL DEFAULT '' CHECK (char_length(resume_excerpt) <= 6000),
  cached_brief_date DATE NULL,
  cached_watchlist_hash TEXT NULL,
  cached_brief JSONB NULL,
  cached_at TIMESTAMPTZ NULL,
  created_at TIMESTAMPTZ NOT NULL DEFAULT timezone('utc', now()),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT timezone('utc', now())
);

CREATE INDEX IF NOT EXISTS idx_radar_preferences_selected_resume
  ON public.radar_preferences (selected_resume_id)
  WHERE selected_resume_id IS NOT NULL;

DROP TRIGGER IF EXISTS trg_radar_preferences_updated_at ON public.radar_preferences;
CREATE TRIGGER trg_radar_preferences_updated_at
  BEFORE UPDATE ON public.radar_preferences
  FOR EACH ROW
  EXECUTE FUNCTION public.set_row_updated_at();

DROP TRIGGER IF EXISTS trg_radar_resume_ownership ON public.radar_preferences;
CREATE TRIGGER trg_radar_resume_ownership
  BEFORE INSERT OR UPDATE OF selected_resume_id, user_id ON public.radar_preferences
  FOR EACH ROW
  EXECUTE FUNCTION public.enforce_radar_resume_ownership();

ALTER TABLE public.radar_preferences ENABLE ROW LEVEL SECURITY;

REVOKE ALL ON TABLE public.radar_preferences FROM anon;
GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE public.radar_preferences TO authenticated;

DROP POLICY IF EXISTS "radar_preferences_select_own" ON public.radar_preferences;
CREATE POLICY "radar_preferences_select_own"
  ON public.radar_preferences FOR SELECT TO authenticated
  USING (auth.uid() = user_id);

DROP POLICY IF EXISTS "radar_preferences_insert_own" ON public.radar_preferences;
CREATE POLICY "radar_preferences_insert_own"
  ON public.radar_preferences FOR INSERT TO authenticated
  WITH CHECK (
    auth.uid() = user_id
    AND (
      selected_resume_id IS NULL
      OR EXISTS (
        SELECT 1 FROM public.resumes r
        WHERE r.id = selected_resume_id AND r.user_id = auth.uid()
      )
    )
  );

DROP POLICY IF EXISTS "radar_preferences_update_own" ON public.radar_preferences;
CREATE POLICY "radar_preferences_update_own"
  ON public.radar_preferences FOR UPDATE TO authenticated
  USING (auth.uid() = user_id)
  WITH CHECK (
    auth.uid() = user_id
    AND (
      selected_resume_id IS NULL
      OR EXISTS (
        SELECT 1 FROM public.resumes r
        WHERE r.id = selected_resume_id AND r.user_id = auth.uid()
      )
    )
  );

DROP POLICY IF EXISTS "radar_preferences_delete_own" ON public.radar_preferences;
CREATE POLICY "radar_preferences_delete_own"
  ON public.radar_preferences FOR DELETE TO authenticated
  USING (auth.uid() = user_id);
