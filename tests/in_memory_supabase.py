"""
ALOA V3 — In-Memory RLS-Enforcing Supabase Test Store

Used strictly by offline pytest suites to validate FastAPI endpoints, CRUD flows,
User A vs User B row isolation, FK `ON DELETE SET NULL` cascading, private storage
ownership, and cross-table Radar->Resume ownership constraints without hitting
hosted Supabase during offline test runs.

Real hosted database behavior is verified separately in `test_live_supabase_integration.py`.
"""

from __future__ import annotations

import copy
import os
import re
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from backend.auth import AuthenticatedUser, safe_user_namespace
from backend.supabase_db import (
    MAX_PRIVATE_OBJECT_BYTES,
    SupabaseDBError,
    _sanitize_deployment_metadata,
    is_uuid,
    normalize_resume_slug,
    sanitize_history_text,
    sanitize_project_name,
    sanitize_repo_url,
)


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class InMemorySupabaseDB:
    """Faithful in-memory simulation of Supabase PostgreSQL tables, FKs, and private storage RLS."""

    def __init__(self) -> None:
        self.youtube_notes: List[Dict[str, Any]] = []
        self.code_healer_history: List[Dict[str, Any]] = []
        self.cloud_healer_history: List[Dict[str, Any]] = []
        self.deployment_history: List[Dict[str, Any]] = []
        self.resumes: List[Dict[str, Any]] = []
        self.radar_preferences: List[Dict[str, Any]] = []
        self.storage_objects: Dict[str, bytes] = {}

    def _validate_user_storage_path(self, user: AuthenticatedUser, object_path: str) -> str:
        ns = safe_user_namespace(user.user_id)
        clean = (object_path or "").strip().lstrip("/")
        if ".." in clean or "\\" in clean or not clean.startswith(f"{ns}/"):
            raise SupabaseDBError("Invalid or unauthorized storage object path.", status_code=403)
        return clean

    def upload_private_pdf(self, user: AuthenticatedUser, object_path: str, pdf_bytes: bytes) -> str:
        clean_path = self._validate_user_storage_path(user, object_path)
        if not pdf_bytes or len(pdf_bytes) > MAX_PRIVATE_OBJECT_BYTES:
            raise SupabaseDBError("PDF exceeds private storage size limits.", status_code=400)
        self.storage_objects[clean_path] = bytes(pdf_bytes)
        return clean_path

    def download_private_pdf(self, user: AuthenticatedUser, object_path: str) -> Optional[bytes]:
        clean_path = self._validate_user_storage_path(user, object_path)
        return self.storage_objects.get(clean_path)

    def delete_private_object(self, user: AuthenticatedUser, object_path: str) -> bool:
        try:
            clean_path = self._validate_user_storage_path(user, object_path)
        except SupabaseDBError:
            return False
        return self.storage_objects.pop(clean_path, None) is not None

    # ── YouTube Notes ────────────────────────────────────────────────────────

    def list_youtube_notes(self, user: AuthenticatedUser, limit: int = 20, offset: int = 0) -> List[Dict[str, Any]]:
        rows = [copy.deepcopy(r) for r in self.youtube_notes if r["user_id"] == user.user_id]
        rows.sort(key=lambda x: x["created_at"], reverse=True)
        return rows[offset : offset + max(1, min(limit, 50))]

    def get_youtube_note(self, user: AuthenticatedUser, identifier: str) -> Optional[Dict[str, Any]]:
        ident = (identifier or "").strip()
        if not ident:
            return None
        for r in self.youtube_notes:
            if r["user_id"] != user.user_id:
                continue
            if is_uuid(ident) and r["id"] == ident:
                return copy.deepcopy(r)
            if not is_uuid(ident) and r["pdf_filename"] == os.path.basename(ident):
                return copy.deepcopy(r)
        return None

    def create_youtube_note(
        self,
        user: AuthenticatedUser,
        video_id: str,
        video_url: str,
        title: str,
        notes_markdown: str,
        preferences: Optional[Dict[str, Any]],
        word_count: int,
        pdf_filename: str,
        storage_path: Optional[str] = None,
        note_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        now = _utc_now_iso()
        rec_id = note_id if (note_id and is_uuid(note_id)) else str(uuid.uuid4())
        row = {
            "id": rec_id,
            "user_id": user.user_id,
            "video_id": str(video_id)[:64],
            "video_url": str(video_url)[:500],
            "title": str(title)[:300] or "Lecture Notes",
            "notes_markdown": str(notes_markdown)[:250000],
            "preferences": copy.deepcopy(preferences or {}),
            "word_count": max(0, int(word_count or 0)),
            "pdf_filename": str(pdf_filename)[:180],
            "storage_path": storage_path,
            "created_at": now,
            "updated_at": now,
        }
        self.youtube_notes.append(row)
        return copy.deepcopy(row)

    def update_youtube_note_storage(self, user: AuthenticatedUser, note_id: str, storage_path: str) -> None:
        for r in self.youtube_notes:
            if r["id"] == note_id and r["user_id"] == user.user_id:
                r["storage_path"] = storage_path
                r["updated_at"] = _utc_now_iso()

    def delete_youtube_note(self, user: AuthenticatedUser, note_id: str) -> Optional[Dict[str, Any]]:
        for idx, r in enumerate(self.youtube_notes):
            if r["id"] == note_id and r["user_id"] == user.user_id:
                removed = self.youtube_notes.pop(idx)
                if removed.get("storage_path"):
                    self.delete_private_object(user, removed["storage_path"])
                return copy.deepcopy(removed)
        return None

    # ── Code Healer ──────────────────────────────────────────────────────────

    def list_code_healer_history(self, user: AuthenticatedUser, limit: int = 20, offset: int = 0) -> List[Dict[str, Any]]:
        rows = [copy.deepcopy(r) for r in self.code_healer_history if r["user_id"] == user.user_id]
        rows.sort(key=lambda x: x["updated_at"], reverse=True)
        return rows[offset : offset + max(1, min(limit, 50))]

    def upsert_code_healer_history(
        self,
        user: AuthenticatedUser,
        session_id: str,
        project_name: str,
        project_type: str = "unknown",
        error_summary: str = "",
        diagnosis_summary: str = "",
        fix_summary: str = "",
        status: str = "scanned",
    ) -> Dict[str, Any]:
        now = _utc_now_iso()
        clean_status = status if status in ("scanned", "diagnosed", "applied", "failed", "no_fix") else "scanned"
        for r in self.code_healer_history:
            if r["user_id"] == user.user_id and r["session_id"] == session_id:
                r["project_name"] = sanitize_project_name(project_name)
                r["project_type"] = str(project_type or "unknown")[:64]
                if error_summary:
                    r["error_summary"] = sanitize_history_text(error_summary, 4000, strip_paths=True)
                if diagnosis_summary:
                    r["diagnosis_summary"] = sanitize_history_text(diagnosis_summary, 4000, strip_paths=True)
                if fix_summary:
                    r["fix_summary"] = sanitize_history_text(fix_summary, 4000, strip_paths=True)
                r["status"] = clean_status
                r["updated_at"] = now
                return copy.deepcopy(r)

        row = {
            "id": str(uuid.uuid4()),
            "user_id": user.user_id,
            "session_id": str(session_id)[:128],
            "project_name": sanitize_project_name(project_name),
            "project_type": str(project_type or "unknown")[:64],
            "error_summary": sanitize_history_text(error_summary, 4000, strip_paths=True),
            "diagnosis_summary": sanitize_history_text(diagnosis_summary, 4000, strip_paths=True),
            "fix_summary": sanitize_history_text(fix_summary, 4000, strip_paths=True),
            "status": clean_status,
            "created_at": now,
            "updated_at": now,
        }
        self.code_healer_history.append(row)
        return copy.deepcopy(row)

    def delete_code_healer_history(self, user: AuthenticatedUser, record_id: str) -> bool:
        for idx, r in enumerate(self.code_healer_history):
            if r["id"] == record_id and r["user_id"] == user.user_id:
                self.code_healer_history.pop(idx)
                return True
        return False

    # ── Cloud Healer ─────────────────────────────────────────────────────────

    def list_cloud_healer_history(self, user: AuthenticatedUser, limit: int = 20, offset: int = 0) -> List[Dict[str, Any]]:
        rows = [copy.deepcopy(r) for r in self.cloud_healer_history if r["user_id"] == user.user_id]
        rows.sort(key=lambda x: x["updated_at"], reverse=True)
        return rows[offset : offset + max(1, min(limit, 50))]

    def upsert_cloud_healer_history(
        self,
        user: AuthenticatedUser,
        session_id: str,
        repo_identifier: str,
        branch: str = "main",
        platform: str = "github",
        error_category: str = "",
        diagnosis_summary: str = "",
        fix_summary: str = "",
        pr_reference: Optional[str] = None,
        status: str = "connected",
    ) -> Dict[str, Any]:
        if not re.match(r"^[a-zA-Z0-9_.\-]+/[a-zA-Z0-9_.\-]+$", repo_identifier):
            raise SupabaseDBError("repo_identifier constraint violation", status_code=400)
        now = _utc_now_iso()
        clean_pr = sanitize_repo_url(pr_reference or "") if pr_reference else None
        clean_status = status if status in ("connected", "diagnosed", "applied", "pushed", "failed") else "connected"
        for r in self.cloud_healer_history:
            if r["user_id"] == user.user_id and r["session_id"] == session_id:
                r["branch"] = str(branch or "main")[:128]
                r["error_category"] = sanitize_history_text(error_category, 120, strip_paths=True)
                if diagnosis_summary:
                    r["diagnosis_summary"] = sanitize_history_text(diagnosis_summary, 4000, strip_paths=True)
                if fix_summary:
                    r["fix_summary"] = sanitize_history_text(fix_summary, 4000, strip_paths=True)
                if clean_pr:
                    r["pr_reference"] = clean_pr
                r["status"] = clean_status
                r["updated_at"] = now
                return copy.deepcopy(r)

        row = {
            "id": str(uuid.uuid4()),
            "user_id": user.user_id,
            "session_id": str(session_id)[:128],
            "repo_identifier": repo_identifier[:200],
            "branch": str(branch or "main")[:128],
            "platform": str(platform or "github")[:32],
            "error_category": sanitize_history_text(error_category, 120, strip_paths=True),
            "diagnosis_summary": sanitize_history_text(diagnosis_summary, 4000, strip_paths=True),
            "fix_summary": sanitize_history_text(fix_summary, 4000, strip_paths=True),
            "pr_reference": clean_pr,
            "status": clean_status,
            "created_at": now,
            "updated_at": now,
        }
        self.cloud_healer_history.append(row)
        return copy.deepcopy(row)

    def delete_cloud_healer_history(self, user: AuthenticatedUser, record_id: str) -> bool:
        for idx, r in enumerate(self.cloud_healer_history):
            if r["id"] == record_id and r["user_id"] == user.user_id:
                self.cloud_healer_history.pop(idx)
                return True
        return False

    # ── Auto-Deployer ────────────────────────────────────────────────────────

    def list_deployment_history(self, user: AuthenticatedUser, limit: int = 20, offset: int = 0) -> List[Dict[str, Any]]:
        rows = [copy.deepcopy(r) for r in self.deployment_history if r["user_id"] == user.user_id]
        rows.sort(key=lambda x: x["created_at"], reverse=True)
        return rows[offset : offset + max(1, min(limit, 50))]

    def create_deployment_history(
        self,
        user: AuthenticatedUser,
        project_name: str,
        framework: str,
        deployment_platform: str,
        deployment_status: str = "pending",
        deployment_url: Optional[str] = None,
        backend_url: Optional[str] = None,
        github_url: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None,
        error_summary: str = "",
    ) -> Dict[str, Any]:
        now = _utc_now_iso()
        row = {
            "id": str(uuid.uuid4()),
            "user_id": user.user_id,
            "project_name": sanitize_project_name(project_name),
            "framework": str(framework or "")[:120],
            "deployment_platform": (
                deployment_platform
                if deployment_platform in ("vercel", "render", "github", "fullstack")
                else "vercel"
            ),
            "deployment_status": (
                deployment_status
                if deployment_status in ("pending", "success", "failed")
                else "pending"
            ),
            "deployment_url": str(deployment_url)[:500] if deployment_url else None,
            "backend_url": str(backend_url)[:500] if backend_url else None,
            "github_url": sanitize_repo_url(github_url or "") if github_url else None,
            "metadata": _sanitize_deployment_metadata(metadata or {}),
            "error_summary": sanitize_history_text(error_summary, 4000, strip_paths=True),
            "created_at": now,
            "updated_at": now,
        }
        self.deployment_history.append(row)
        return copy.deepcopy(row)

    def update_deployment_history(
        self,
        user: AuthenticatedUser,
        record_id: str,
        deployment_status: str,
        deployment_url: Optional[str] = None,
        backend_url: Optional[str] = None,
        github_url: Optional[str] = None,
        error_summary: str = "",
        metadata: Optional[Dict[str, Any]] = None,
    ) -> Optional[Dict[str, Any]]:
        for r in self.deployment_history:
            if r["id"] == record_id and r["user_id"] == user.user_id:
                r["deployment_status"] = (
                    deployment_status
                    if deployment_status in ("pending", "success", "failed")
                    else "failed"
                )
                r["error_summary"] = sanitize_history_text(error_summary, 4000, strip_paths=True)
                if deployment_url is not None:
                    r["deployment_url"] = str(deployment_url)[:500] or None
                if backend_url is not None:
                    r["backend_url"] = str(backend_url)[:500] or None
                if github_url is not None:
                    r["github_url"] = sanitize_repo_url(github_url)
                if metadata is not None:
                    r["metadata"] = _sanitize_deployment_metadata(metadata)
                r["updated_at"] = _utc_now_iso()
                return copy.deepcopy(r)
        return None

    def delete_deployment_history(self, user: AuthenticatedUser, record_id: str) -> bool:
        for idx, r in enumerate(self.deployment_history):
            if r["id"] == record_id and r["user_id"] == user.user_id:
                self.deployment_history.pop(idx)
                return True
        return False

    # ── Resumes ──────────────────────────────────────────────────────────────

    def list_resumes(self, user: AuthenticatedUser, limit: int = 50, offset: int = 0) -> List[Dict[str, Any]]:
        rows = [
            {
                k: copy.deepcopy(r[k])
                for k in ("id", "title", "slug", "full_name", "target_title", "template_name", "preferences", "created_at", "updated_at")
            }
            for r in self.resumes
            if r["user_id"] == user.user_id
        ]
        rows.sort(key=lambda x: x["updated_at"], reverse=True)
        return rows[offset : offset + max(1, min(limit, 100))]

    def get_resume(self, user: AuthenticatedUser, identifier: str) -> Optional[Dict[str, Any]]:
        ident = (identifier or "").strip()
        if not ident:
            return None
        for r in self.resumes:
            if r["user_id"] != user.user_id:
                continue
            if is_uuid(ident) and r["id"] == ident:
                return copy.deepcopy(r)
            if r["slug"] == ident or r["slug"] == f"{ident}.json":
                return copy.deepcopy(r)
        return None

    def upsert_resume(
        self,
        user: AuthenticatedUser,
        profile: Dict[str, Any],
        filename: Optional[str] = None,
        resume_id: Optional[str] = None,
        title: Optional[str] = None,
        template_name: str = "ats_classic",
        preferences: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        slug, auto_title = normalize_resume_slug(profile, filename)
        final_title = (title or "").strip()[:200] or auto_title
        personal = (profile or {}).get("personal") or {}
        clean_tpl = (
            template_name
            if template_name in ("ats_classic", "modern_professional", "creative_twocolumn")
            else "ats_classic"
        )
        now = _utc_now_iso()

        if resume_id and is_uuid(resume_id):
            for r in self.resumes:
                if r["id"] == resume_id and r["user_id"] == user.user_id:
                    r.update({
                        "title": final_title,
                        "slug": slug,
                        "full_name": str(personal.get("full_name") or "")[:200],
                        "target_title": str(personal.get("title") or "")[:200],
                        "template_name": clean_tpl,
                        "preferences": copy.deepcopy(preferences or {}),
                        "content": copy.deepcopy(profile),
                        "updated_at": now,
                    })
                    return copy.deepcopy(r)
            raise SupabaseDBError("Resume not found or access denied.", status_code=404)

        for r in self.resumes:
            if r["user_id"] == user.user_id and r["slug"] == slug:
                r.update({
                    "title": final_title,
                    "full_name": str(personal.get("full_name") or "")[:200],
                    "target_title": str(personal.get("title") or "")[:200],
                    "template_name": clean_tpl,
                    "preferences": copy.deepcopy(preferences or {}),
                    "content": copy.deepcopy(profile),
                    "updated_at": now,
                })
                return copy.deepcopy(r)

        row = {
            "id": str(uuid.uuid4()),
            "user_id": user.user_id,
            "title": final_title,
            "slug": slug,
            "full_name": str(personal.get("full_name") or "")[:200],
            "target_title": str(personal.get("title") or "")[:200],
            "template_name": clean_tpl,
            "preferences": copy.deepcopy(preferences or {}),
            "content": copy.deepcopy(profile),
            "created_at": now,
            "updated_at": now,
        }
        self.resumes.append(row)
        return copy.deepcopy(row)

    def delete_resume(self, user: AuthenticatedUser, identifier: str) -> bool:
        existing = self.get_resume(user, identifier)
        if not existing:
            return False
        target_id = existing["id"]
        self.resumes = [r for r in self.resumes if not (r["id"] == target_id and r["user_id"] == user.user_id)]
        # Simulate FK ON DELETE SET NULL on radar_preferences
        for pref in self.radar_preferences:
            if pref.get("selected_resume_id") == target_id:
                pref["selected_resume_id"] = None
        return True

    # ── ALOA Radar ───────────────────────────────────────────────────────────

    def get_radar_preferences(self, user: AuthenticatedUser) -> Optional[Dict[str, Any]]:
        for r in self.radar_preferences:
            if r["user_id"] == user.user_id:
                return copy.deepcopy(r)
        return None

    def upsert_radar_preferences(self, user: AuthenticatedUser, data: Dict[str, Any]) -> Dict[str, Any]:
        selected_resume_id = data.get("selected_resume_id")
        if selected_resume_id is not None:
            selected_resume_id = str(selected_resume_id).strip() or None
            if selected_resume_id:
                if not is_uuid(selected_resume_id):
                    raise SupabaseDBError("selected_resume_id must be a valid resume UUID.", status_code=400)
                owned = any(
                    r["id"] == selected_resume_id and r["user_id"] == user.user_id
                    for r in self.resumes
                )
                if not owned:
                    raise SupabaseDBError(
                        "selected_resume_id must reference a resume owned by the same user",
                        status_code=403,
                        code="42501",
                    )

        now = _utc_now_iso()
        fields = {
            "selected_resume_id": selected_resume_id,
            "user_name": str(data.get("user_name") or "")[:200],
            "target_role": str(data.get("current_role") or data.get("target_role") or "")[:200],
            "career_interests": list(data.get("career_interests") or []),
            "target_companies": list(data.get("target_companies") or []),
            "tech_stack": list(data.get("tech_stack") or ["Python", "JavaScript"]),
            "keywords": list(data.get("keywords") or []),
            "subreddits": list(data.get("subreddits") or ["programming", "Python", "webdev"]),
            "packages": list(data.get("packages") or []),
            "npm_packages": list(data.get("npm_packages") or []),
            "search_preferences": copy.deepcopy(dict(data.get("search_preferences") or {})),
            "resume_excerpt": "" if selected_resume_id else str(data.get("resume_text") or data.get("resume_excerpt") or "")[:6000],
            "updated_at": now,
        }
        for r in self.radar_preferences:
            if r["user_id"] == user.user_id:
                r.update(fields)
                return copy.deepcopy(r)

        row = {
            "id": str(uuid.uuid4()),
            "user_id": user.user_id,
            **fields,
            "cached_brief_date": None,
            "cached_watchlist_hash": None,
            "cached_brief": None,
            "cached_at": None,
            "created_at": now,
        }
        self.radar_preferences.append(row)
        return copy.deepcopy(row)

    def update_radar_brief_cache(
        self,
        user: AuthenticatedUser,
        brief_date: str,
        watchlist_hash: str,
        brief: Dict[str, Any],
        cached_at: str,
    ) -> None:
        existing = self.get_radar_preferences(user)
        if not existing:
            self.upsert_radar_preferences(user, {})
        for r in self.radar_preferences:
            if r["user_id"] == user.user_id:
                r["cached_brief_date"] = brief_date
                r["cached_watchlist_hash"] = watchlist_hash
                r["cached_brief"] = copy.deepcopy(brief)
                r["cached_at"] = cached_at
                r["updated_at"] = _utc_now_iso()
