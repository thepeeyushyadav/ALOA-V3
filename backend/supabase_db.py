"""
ALOA V3 — Centralized Supabase PostgreSQL & Private Storage Access Layer

Uses the authenticated user's verified Supabase JWT (`Authorization: Bearer <token>`)
and the public project publishable key so PostgreSQL Row Level Security (RLS) is
enforced natively at the database engine layer on every query.

Never uses privileged service-role keys. Never silently ignores persistence failures.
"""

from __future__ import annotations

import os
import re
import uuid
import json
from typing import Any, Dict, List, Optional
from urllib.parse import quote

import requests
from fastapi import HTTPException

from backend.auth import (
    AuthenticatedUser,
    get_supabase_publishable_key,
    get_supabase_url,
    safe_user_namespace,
)

PRIVATE_STORAGE_BUCKET = "aloa-private"
MAX_PRIVATE_OBJECT_BYTES = 5 * 1024 * 1024  # 5 MiB aligned with bucket policy

_UUID_RE = re.compile(
    r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$",
    re.IGNORECASE,
)

_SECRET_PATTERNS = [
    re.compile(r"gh[pousr]_[A-Za-z0-9_]{12,}", re.IGNORECASE),
    re.compile(r"github_pat_[A-Za-z0-9_]{16,}", re.IGNORECASE),
    re.compile(r"glpat-[A-Za-z0-9_\-]{12,}", re.IGNORECASE),
    re.compile(r"rnd_[A-Za-z0-9_]{12,}", re.IGNORECASE),
    re.compile(r"xkeysib-[A-Za-z0-9\-]{16,}", re.IGNORECASE),
    re.compile(r"xsmtpsib-[A-Za-z0-9\-]{16,}", re.IGNORECASE),
    re.compile(r"gsk_[A-Za-z0-9]{16,}", re.IGNORECASE),
    re.compile(r"AIza[0-9A-Za-z\-_]{20,}"),
    re.compile(r"sb_(?:secret|publishable)_[A-Za-z0-9_\-]{12,}", re.IGNORECASE),
    re.compile(r"sk-(?:or-v1-|proj-)?[A-Za-z0-9_\-]{16,}", re.IGNORECASE),
    re.compile(r"(Bearer\s+)[A-Za-z0-9\-._~+/]+=*", re.IGNORECASE),
    re.compile(r"(https?://)[^:@\s/]+:[^@\s/]+@", re.IGNORECASE),
    re.compile(r"(https?://)[^@\s/]+@(github\.com)", re.IGNORECASE),
]

_WIN_PATH_RE = re.compile(r"(?:[A-Za-z]:\\[^\s\"'`<>|]+)")
_POSIX_HOME_RE = re.compile(r"/(?:Users|home|tmp|var|app|srv|opt)/[^\s\"'`<>|]+")
_ENV_ASSIGN_RE = re.compile(
    r"(?im)^([A-Z0-9_]*(?:KEY|TOKEN|SECRET|PASSWORD|PASS|AUTH|JWT|DSN|DATABASE_URL|SMTP)[A-Z0-9_]*)\s*=\s*.+$"
)


class SupabaseDBError(Exception):
    """Raised when a Supabase PostgREST or Storage operation fails."""

    def __init__(self, detail: str, status_code: int = 502, code: Optional[str] = None):
        super().__init__(detail)
        self.detail = detail
        self.status_code = status_code
        self.code = code


def db_error_to_http(err: SupabaseDBError) -> HTTPException:
    """Convert a SupabaseDBError cleanly into a FastAPI HTTPException."""
    return HTTPException(status_code=err.status_code, detail=err.detail)


def is_uuid(value: str) -> bool:
    """Return True if value matches canonical UUID v4 string format."""
    return bool(_UUID_RE.match((value or "").strip()))


def redact_secrets(text: str) -> str:
    """Strip common API keys, PATs, embedded URL credentials, and env secrets."""
    out = str(text or "")
    out = _ENV_ASSIGN_RE.sub(r"\1=[REDACTED]", out)
    for pat in _SECRET_PATTERNS:
        if "Bearer" in pat.pattern:
            out = pat.sub(r"\1[REDACTED]", out)
        elif "(https?://)[^:@\\s/]+:" in pat.pattern:
            out = pat.sub(r"\1[REDACTED]@", out)
        elif "github\\.com" in pat.pattern:
            out = pat.sub(r"\1\2", out)
        else:
            out = pat.sub("[REDACTED]", out)
    return out


def sanitize_local_paths(text: str) -> str:
    """Replace local Windows/POSIX filesystem paths with safe leaf filenames."""
    def _leaf_win(match: re.Match) -> str:
        raw = match.group(0).rstrip("\\.,;:")
        parts = [p for p in raw.split("\\") if p]
        return f"<local>/{parts[-1]}" if parts else "<local>"

    def _leaf_posix(match: re.Match) -> str:
        raw = match.group(0).rstrip("/.,;:")
        parts = [p for p in raw.split("/") if p]
        return f"<local>/{parts[-1]}" if parts else "<local>"

    cleaned = _WIN_PATH_RE.sub(_leaf_win, str(text or ""))
    return _POSIX_HOME_RE.sub(_leaf_posix, cleaned)


def sanitize_history_text(text: str, max_len: int = 4000, strip_paths: bool = True) -> str:
    """Redact credentials, normalize optional local paths, and bound string length."""
    cleaned = redact_secrets(text or "")
    if strip_paths:
        cleaned = sanitize_local_paths(cleaned)
    cleaned = cleaned.strip()
    if len(cleaned) > max_len:
        return cleaned[: max_len - 3] + "..."
    return cleaned


def sanitize_repo_url(url: str) -> Optional[str]:
    """Return clean https://github.com/owner/repo URL stripped of any embedded PAT."""
    raw = (url or "").strip()
    if not raw:
        return None
    m = re.match(
        r"^https?://(?:[^@/]+@)?github\.com/([a-zA-Z0-9_.\-]+/[a-zA-Z0-9_.\-]+?)(?:\.git)?/?$",
        raw,
    )
    if m:
        return f"https://github.com/{m.group(1)}"
    clean = redact_secrets(raw)
    if "@" in clean:
        return None
    return clean[:500]


def extract_repo_identifier(repo_url: str) -> str:
    """Extract strict `owner/repo` identifier from a GitHub URL."""
    raw = (repo_url or "").strip()
    m = re.match(
        r"^https?://(?:[^@/]+@)?github\.com/([a-zA-Z0-9_.\-]+/[a-zA-Z0-9_.\-]+?)(?:\.git)?/?$",
        raw,
    )
    if not m:
        raise ValueError("Invalid repository URL; expected https://github.com/owner/repo")
    return m.group(1)


def sanitize_project_name(raw_folder_or_name: str, fallback: str = "project") -> str:
    """Return a safe display/project basename without local directory ancestry."""
    val = str(raw_folder_or_name or "").strip().rstrip("/\\")
    if val:
        leaf = re.split(r"[\\/]", val)[-1].strip()
        clean = re.sub(r"[^a-zA-Z0-9_.\- ]", "", leaf).strip()
        if clean:
            return clean[:200]
    return fallback


def normalize_resume_slug(profile: Dict[str, Any], filename: Optional[str] = None) -> tuple[str, str]:
    """
    Compute canonical `(slug, title)` for a resume record without path traversal.
    Keeps `.json` slug suffix compatibility for existing callers/tests.
    """
    personal = (profile or {}).get("personal") or {}
    full_name = str(personal.get("full_name") or "").strip()
    target_title = str(personal.get("title") or "").strip()

    if filename:
        if ".." in filename or "/" in filename or "\\" in filename:
            raise ValueError("Invalid filename: Path traversal detected")
        leaf = os.path.basename(filename.strip())
        clean = re.sub(r"[^a-zA-Z0-9_\-\.]", "", leaf)
        if not clean:
            clean = "untitled_resume"
        slug = clean if clean.endswith(".json") else f"{clean}.json"
        base_title = clean[:-5] if clean.endswith(".json") else clean
        title = full_name or base_title.replace("_", " ").strip() or "Untitled Resume"
    else:
        safe_base = re.sub(r"[^a-zA-Z0-9_\- ]", "", full_name or "untitled").replace(" ", "_").lower()
        safe_base = safe_base or "untitled"
        slug = f"{safe_base}_resume.json"
        title = full_name or "Untitled Resume"

    if target_title and full_name and target_title.lower() not in title.lower():
        title_display = f"{full_name} — {target_title}"
    else:
        title_display = title
    return slug[:150], title_display[:200]


def build_minimal_resume_context(resume_row: Dict[str, Any]) -> Dict[str, Any]:
    """
    Extract minimal career signals from a saved Resume Engine row for ALOA Radar
    personalization without copying complete resume blobs or private contact data.
    """
    content = resume_row.get("content") or {}
    personal = content.get("personal") or {}
    full_name = str(personal.get("full_name") or resume_row.get("full_name") or "").strip()
    role = str(personal.get("title") or resume_row.get("target_title") or "").strip()
    summary = str(content.get("summary") or "").strip()[:500]

    skills_raw = content.get("skills") or []
    skills = []
    for item in skills_raw:
        name = item.get("name", "") if isinstance(item, dict) else str(item)
        clean = str(name or "").strip()
        if clean and clean not in skills:
            skills.append(clean)
        if len(skills) >= 25:
            break

    lines: List[str] = []
    if full_name or role:
        lines.append(f"{full_name} — {role}".strip(" —"))
    if summary:
        lines.append(f"SUMMARY: {summary}")
    if skills:
        lines.append(f"SKILLS: {', '.join(skills)}")
    for exp in (content.get("experience") or [])[:4]:
        if isinstance(exp, dict) and (exp.get("title") or exp.get("company")):
            lines.append(f"EXPERIENCE: {exp.get('title', '')} at {exp.get('company', '')}".strip())
    for intern in (content.get("internships") or [])[:3]:
        if isinstance(intern, dict) and (intern.get("title") or intern.get("company")):
            lines.append(f"INTERNSHIP: {intern.get('title', '')} at {intern.get('company', '')}".strip())
    for proj in (content.get("projects") or [])[:3]:
        if isinstance(proj, dict) and proj.get("name"):
            techs = ", ".join(str(t) for t in (proj.get("technologies") or [])[:6])
            lines.append(f"PROJECT: {proj.get('name', '')} [{techs}]")

    excerpt = "\n".join(lines).strip()[:2800]
    return {
        "user_name": full_name,
        "current_role": role,
        "skills": skills,
        "excerpt": excerpt,
    }


class SupabaseDB:
    """RLS-enforced PostgREST and Storage client using the caller's Supabase JWT."""

    def __init__(self, timeout_sec: float = 12.0):
        self.timeout_sec = timeout_sec
        self._http = requests.Session()

    def _config(self) -> tuple[str, str]:
        url = get_supabase_url()
        key = get_supabase_publishable_key()
        if not url or not key:
            raise SupabaseDBError(
                "Supabase URL and publishable key must be configured on the backend.",
                status_code=503,
            )
        return url, key

    def _headers(self, user: AuthenticatedUser, extra: Optional[Dict[str, str]] = None) -> Dict[str, str]:
        if not user.access_token:
            raise SupabaseDBError(
                "Authenticated Supabase access token is required for persistent operations.",
                status_code=401,
            )
        _, key = self._config()
        headers = {
            "apikey": key,
            "Authorization": f"Bearer {user.access_token}",
            "Content-Type": "application/json",
            "Accept": "application/json",
        }
        if extra:
            headers.update(extra)
        return headers

    def _request_rest(
        self,
        method: str,
        user: AuthenticatedUser,
        table: str,
        params: Optional[Dict[str, Any]] = None,
        json_body: Optional[Any] = None,
        prefer: Optional[str] = None,
    ) -> Any:
        base_url, _ = self._config()
        extra = {"Prefer": prefer} if prefer else None
        headers = self._headers(user, extra=extra)
        url = f"{base_url}/rest/v1/{table}"

        try:
            resp = self._http.request(
                method=method,
                url=url,
                headers=headers,
                params=params,
                json=json_body,
                timeout=self.timeout_sec,
            )
        except requests.RequestException as exc:
            raise SupabaseDBError(f"Database connection failed: {exc}", status_code=503) from exc

        if resp.status_code >= 400:
            code = None
            msg = f"Database request failed ({resp.status_code})"
            try:
                err_json = resp.json()
                code = err_json.get("code")
                msg = err_json.get("message") or err_json.get("hint") or msg
            except Exception:
                pass
            http_status = 502
            if resp.status_code == 401:
                http_status = 401
            elif resp.status_code == 403 or code == "42501":
                http_status = 403
            elif code == "23505" or resp.status_code == 409:
                http_status = 409
            elif resp.status_code == 404 or code == "PGRST116":
                http_status = 404
            elif resp.status_code == 400 or (code and code.startswith("23")):
                http_status = 400
            raise SupabaseDBError(msg, status_code=http_status, code=code)

        if not resp.text or resp.status_code == 204:
            return None
        try:
            return resp.json()
        except ValueError:
            return None

    # ── Private Storage Helpers ──────────────────────────────────────────────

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
        base_url, key = self._config()
        if not user.access_token:
            raise SupabaseDBError("Access token required for storage upload.", status_code=401)
        encoded_path = "/".join(quote(seg, safe="") for seg in clean_path.split("/"))
        url = f"{base_url}/storage/v1/object/{PRIVATE_STORAGE_BUCKET}/{encoded_path}"
        headers = {
            "apikey": key,
            "Authorization": f"Bearer {user.access_token}",
            "Content-Type": "application/pdf",
            "x-upsert": "true",
            "cache-control": "0",
        }
        try:
            resp = self._http.post(url, headers=headers, data=pdf_bytes, timeout=self.timeout_sec)
        except requests.RequestException as exc:
            raise SupabaseDBError(f"Storage upload failed: {exc}", status_code=503) from exc
        if resp.status_code in (401, 403):
            raise SupabaseDBError("Unauthorized storage upload.", status_code=resp.status_code)
        if resp.status_code in (400, 413, 415):
            raise SupabaseDBError(f"Storage upload rejected ({resp.status_code}).", status_code=resp.status_code)
        if resp.status_code >= 400:
            raise SupabaseDBError(f"Storage upload rejected ({resp.status_code}).", status_code=502)
        return clean_path

    def download_private_pdf(self, user: AuthenticatedUser, object_path: str) -> Optional[bytes]:
        clean_path = self._validate_user_storage_path(user, object_path)
        base_url, key = self._config()
        if not user.access_token:
            raise SupabaseDBError("Access token required for storage download.", status_code=401)
        encoded_path = "/".join(quote(seg, safe="") for seg in clean_path.split("/"))
        url = f"{base_url}/storage/v1/object/authenticated/{PRIVATE_STORAGE_BUCKET}/{encoded_path}"
        headers = {
            "apikey": key,
            "Authorization": f"Bearer {user.access_token}",
            "Cache-Control": "no-cache",
        }
        try:
            resp = self._http.get(
                url,
                params={"t": uuid.uuid4().hex[:8]},
                headers=headers,
                timeout=self.timeout_sec,
            )
        except requests.RequestException as exc:
            raise SupabaseDBError(f"Storage download failed: {exc}", status_code=503) from exc
        if resp.status_code == 404 or resp.status_code == 400:
            return None
        if resp.status_code in (401, 403):
            raise SupabaseDBError("Unauthorized storage access.", status_code=resp.status_code)
        if resp.status_code >= 400:
            raise SupabaseDBError(f"Storage download error ({resp.status_code}).", status_code=502)
        return resp.content

    def delete_private_object(self, user: AuthenticatedUser, object_path: str) -> bool:
        clean_path = self._validate_user_storage_path(user, object_path)
        base_url, key = self._config()
        if not user.access_token:
            return False
        url = f"{base_url}/storage/v1/object/{PRIVATE_STORAGE_BUCKET}"
        headers = {
            "apikey": key,
            "Authorization": f"Bearer {user.access_token}",
            "Content-Type": "application/json",
        }
        try:
            resp = self._http.delete(url, headers=headers, json={"prefixes": [clean_path]}, timeout=self.timeout_sec)
            return resp.status_code < 400
        except requests.RequestException:
            return False

    # ── Feature 4: YouTube Notes ─────────────────────────────────────────────

    def list_youtube_notes(self, user: AuthenticatedUser, limit: int = 20, offset: int = 0) -> List[Dict[str, Any]]:
        rows = self._request_rest(
            "GET",
            user,
            "youtube_notes",
            params={
                "select": "id,video_id,video_url,title,preferences,word_count,pdf_filename,storage_path,created_at,updated_at",
                "user_id": f"eq.{user.user_id}",
                "order": "created_at.desc",
                "limit": str(max(1, min(limit, 50))),
                "offset": str(max(0, offset)),
            },
        )
        return list(rows or [])

    def get_youtube_note(self, user: AuthenticatedUser, identifier: str) -> Optional[Dict[str, Any]]:
        ident = (identifier or "").strip()
        if not ident:
            return None
        params: Dict[str, Any] = {
            "select": "id,user_id,video_id,video_url,title,notes_markdown,preferences,word_count,pdf_filename,storage_path,created_at,updated_at",
            "user_id": f"eq.{user.user_id}",
            "limit": "1",
        }
        if is_uuid(ident):
            params["id"] = f"eq.{ident}"
        else:
            params["pdf_filename"] = f"eq.{os.path.basename(ident)}"
        rows = self._request_rest("GET", user, "youtube_notes", params=params) or []
        return rows[0] if rows else None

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
        payload: Dict[str, Any] = {
            "user_id": user.user_id,
            "video_id": str(video_id)[:64],
            "video_url": str(video_url)[:500],
            "title": str(title)[:300] or "Lecture Notes",
            "notes_markdown": str(notes_markdown)[:250000],
            "preferences": preferences or {},
            "word_count": max(0, int(word_count or 0)),
            "pdf_filename": str(pdf_filename)[:180],
            "storage_path": storage_path,
        }
        if note_id and is_uuid(note_id):
            payload["id"] = note_id
        rows = self._request_rest(
            "POST",
            user,
            "youtube_notes",
            json_body=payload,
            prefer="return=representation",
        ) or []
        if not rows:
            raise SupabaseDBError("Failed to persist YouTube note.", status_code=502)
        return rows[0]

    def update_youtube_note_storage(self, user: AuthenticatedUser, note_id: str, storage_path: str) -> None:
        self._request_rest(
            "PATCH",
            user,
            "youtube_notes",
            params={"id": f"eq.{note_id}", "user_id": f"eq.{user.user_id}"},
            json_body={"storage_path": storage_path},
        )

    def delete_youtube_note(self, user: AuthenticatedUser, note_id: str) -> Optional[Dict[str, Any]]:
        rows = self._request_rest(
            "DELETE",
            user,
            "youtube_notes",
            params={"id": f"eq.{note_id}", "user_id": f"eq.{user.user_id}"},
            prefer="return=representation",
        ) or []
        if not rows:
            return None
        deleted = rows[0]
        if deleted.get("storage_path"):
            self.delete_private_object(user, deleted["storage_path"])
        return deleted

    # ── Feature 6: Code Healer History ───────────────────────────────────────

    def list_code_healer_history(self, user: AuthenticatedUser, limit: int = 20, offset: int = 0) -> List[Dict[str, Any]]:
        rows = self._request_rest(
            "GET",
            user,
            "code_healer_history",
            params={
                "select": "id,session_id,project_name,project_type,error_summary,diagnosis_summary,fix_summary,status,created_at,updated_at",
                "user_id": f"eq.{user.user_id}",
                "order": "updated_at.desc",
                "limit": str(max(1, min(limit, 50))),
                "offset": str(max(0, offset)),
            },
        )
        return list(rows or [])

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
        payload = {
            "user_id": user.user_id,
            "session_id": str(session_id)[:128],
            "project_name": sanitize_project_name(project_name),
            "project_type": str(project_type or "unknown")[:64],
            "error_summary": sanitize_history_text(error_summary, 4000, strip_paths=True),
            "diagnosis_summary": sanitize_history_text(diagnosis_summary, 4000, strip_paths=True),
            "fix_summary": sanitize_history_text(fix_summary, 4000, strip_paths=True),
            "status": status if status in ("scanned", "diagnosed", "applied", "failed", "no_fix") else "scanned",
        }
        rows = self._request_rest(
            "POST",
            user,
            "code_healer_history",
            params={"on_conflict": "user_id,session_id"},
            json_body=payload,
            prefer="resolution=merge-duplicates,return=representation",
        ) or []
        return rows[0] if rows else payload

    def delete_code_healer_history(self, user: AuthenticatedUser, record_id: str) -> bool:
        rows = self._request_rest(
            "DELETE",
            user,
            "code_healer_history",
            params={"id": f"eq.{record_id}", "user_id": f"eq.{user.user_id}"},
            prefer="return=representation",
        ) or []
        return bool(rows)

    # ── Feature 7: Cloud Healer History ──────────────────────────────────────

    def list_cloud_healer_history(self, user: AuthenticatedUser, limit: int = 20, offset: int = 0) -> List[Dict[str, Any]]:
        rows = self._request_rest(
            "GET",
            user,
            "cloud_healer_history",
            params={
                "select": "id,session_id,repo_identifier,branch,platform,error_category,diagnosis_summary,fix_summary,pr_reference,status,created_at,updated_at",
                "user_id": f"eq.{user.user_id}",
                "order": "updated_at.desc",
                "limit": str(max(1, min(limit, 50))),
                "offset": str(max(0, offset)),
            },
        )
        return list(rows or [])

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
        clean_pr = sanitize_repo_url(pr_reference or "") if pr_reference else None
        payload = {
            "user_id": user.user_id,
            "session_id": str(session_id)[:128],
            "repo_identifier": repo_identifier[:200],
            "branch": str(branch or "main")[:128],
            "platform": str(platform or "github")[:32],
            "error_category": sanitize_history_text(error_category, 120, strip_paths=True),
            "diagnosis_summary": sanitize_history_text(diagnosis_summary, 4000, strip_paths=True),
            "fix_summary": sanitize_history_text(fix_summary, 4000, strip_paths=True),
            "pr_reference": clean_pr,
            "status": status if status in ("connected", "diagnosed", "applied", "pushed", "failed") else "connected",
        }
        rows = self._request_rest(
            "POST",
            user,
            "cloud_healer_history",
            params={"on_conflict": "user_id,session_id"},
            json_body=payload,
            prefer="resolution=merge-duplicates,return=representation",
        ) or []
        return rows[0] if rows else payload

    def delete_cloud_healer_history(self, user: AuthenticatedUser, record_id: str) -> bool:
        rows = self._request_rest(
            "DELETE",
            user,
            "cloud_healer_history",
            params={"id": f"eq.{record_id}", "user_id": f"eq.{user.user_id}"},
            prefer="return=representation",
        ) or []
        return bool(rows)

    # ── Feature 8: Auto-Deployer History ─────────────────────────────────────

    def list_deployment_history(self, user: AuthenticatedUser, limit: int = 20, offset: int = 0) -> List[Dict[str, Any]]:
        rows = self._request_rest(
            "GET",
            user,
            "deployment_history",
            params={
                "select": "id,project_name,framework,deployment_platform,deployment_status,deployment_url,backend_url,github_url,metadata,error_summary,created_at,updated_at",
                "user_id": f"eq.{user.user_id}",
                "order": "created_at.desc",
                "limit": str(max(1, min(limit, 50))),
                "offset": str(max(0, offset)),
            },
        )
        return list(rows or [])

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
        safe_meta = _sanitize_deployment_metadata(metadata or {})
        payload = {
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
            "metadata": safe_meta,
            "error_summary": sanitize_history_text(error_summary, 4000, strip_paths=True),
        }
        rows = self._request_rest(
            "POST",
            user,
            "deployment_history",
            json_body=payload,
            prefer="return=representation",
        ) or []
        return rows[0] if rows else payload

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
        patch_body: Dict[str, Any] = {
            "deployment_status": (
                deployment_status
                if deployment_status in ("pending", "success", "failed")
                else "failed"
            ),
            "error_summary": sanitize_history_text(error_summary, 4000, strip_paths=True),
        }
        if deployment_url is not None:
            patch_body["deployment_url"] = str(deployment_url)[:500] or None
        if backend_url is not None:
            patch_body["backend_url"] = str(backend_url)[:500] or None
        if github_url is not None:
            patch_body["github_url"] = sanitize_repo_url(github_url)
        if metadata is not None:
            patch_body["metadata"] = _sanitize_deployment_metadata(metadata)
        rows = self._request_rest(
            "PATCH",
            user,
            "deployment_history",
            params={"id": f"eq.{record_id}", "user_id": f"eq.{user.user_id}"},
            json_body=patch_body,
            prefer="return=representation",
        ) or []
        return rows[0] if rows else None

    def delete_deployment_history(self, user: AuthenticatedUser, record_id: str) -> bool:
        rows = self._request_rest(
            "DELETE",
            user,
            "deployment_history",
            params={"id": f"eq.{record_id}", "user_id": f"eq.{user.user_id}"},
            prefer="return=representation",
        ) or []
        return bool(rows)

    # ── Feature 9: Resumes ───────────────────────────────────────────────────

    def list_resumes(self, user: AuthenticatedUser, limit: int = 50, offset: int = 0) -> List[Dict[str, Any]]:
        rows = self._request_rest(
            "GET",
            user,
            "resumes",
            params={
                "select": "id,title,slug,full_name,target_title,template_name,preferences,created_at,updated_at",
                "user_id": f"eq.{user.user_id}",
                "order": "updated_at.desc",
                "limit": str(max(1, min(limit, 100))),
                "offset": str(max(0, offset)),
            },
        )
        return list(rows or [])

    def get_resume(self, user: AuthenticatedUser, identifier: str) -> Optional[Dict[str, Any]]:
        ident = (identifier or "").strip()
        if not ident:
            return None
        params: Dict[str, Any] = {
            "select": "id,user_id,title,slug,full_name,target_title,template_name,preferences,content,created_at,updated_at",
            "user_id": f"eq.{user.user_id}",
            "limit": "1",
        }
        if is_uuid(ident):
            params["id"] = f"eq.{ident}"
            rows = self._request_rest("GET", user, "resumes", params=params) or []
            return rows[0] if rows else None

        slug_candidates = [ident]
        if not ident.endswith(".json"):
            slug_candidates.append(f"{ident}.json")
        for slug_val in slug_candidates:
            p = {**params, "slug": f"eq.{slug_val}"}
            rows = self._request_rest("GET", user, "resumes", params=p) or []
            if rows:
                return rows[0]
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
        payload: Dict[str, Any] = {
            "user_id": user.user_id,
            "title": final_title,
            "slug": slug,
            "full_name": str(personal.get("full_name") or "")[:200],
            "target_title": str(personal.get("title") or "")[:200],
            "template_name": clean_tpl,
            "preferences": preferences or {},
            "content": profile,
        }
        if resume_id and is_uuid(resume_id):
            rows = self._request_rest(
                "PATCH",
                user,
                "resumes",
                params={"id": f"eq.{resume_id}", "user_id": f"eq.{user.user_id}"},
                json_body=payload,
                prefer="return=representation",
            ) or []
            if not rows:
                raise SupabaseDBError("Resume not found or access denied.", status_code=404)
            return rows[0]

        rows = self._request_rest(
            "POST",
            user,
            "resumes",
            params={"on_conflict": "user_id,slug"},
            json_body=payload,
            prefer="resolution=merge-duplicates,return=representation",
        ) or []
        if not rows:
            raise SupabaseDBError("Failed to save resume profile.", status_code=502)
        return rows[0]

    def delete_resume(self, user: AuthenticatedUser, identifier: str) -> bool:
        existing = self.get_resume(user, identifier)
        if not existing:
            return False
        rows = self._request_rest(
            "DELETE",
            user,
            "resumes",
            params={"id": f"eq.{existing['id']}", "user_id": f"eq.{user.user_id}"},
            prefer="return=representation",
        ) or []
        return bool(rows)

    # ── Feature 10: ALOA Radar Preferences & Daily Brief Cache ───────────────

    def get_radar_preferences(self, user: AuthenticatedUser) -> Optional[Dict[str, Any]]:
        rows = self._request_rest(
            "GET",
            user,
            "radar_preferences",
            params={
                "select": "id,user_id,selected_resume_id,user_name,target_role,career_interests,target_companies,tech_stack,keywords,subreddits,packages,npm_packages,search_preferences,resume_excerpt,cached_brief_date,cached_watchlist_hash,cached_brief,cached_at,created_at,updated_at",
                "user_id": f"eq.{user.user_id}",
                "limit": "1",
            },
        ) or []
        return rows[0] if rows else None

    def upsert_radar_preferences(self, user: AuthenticatedUser, data: Dict[str, Any]) -> Dict[str, Any]:
        selected_resume_id = data.get("selected_resume_id")
        if selected_resume_id is not None:
            selected_resume_id = str(selected_resume_id).strip() or None
            if selected_resume_id and not is_uuid(selected_resume_id):
                raise SupabaseDBError("selected_resume_id must be a valid resume UUID.", status_code=400)

        payload: Dict[str, Any] = {
            "user_id": user.user_id,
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
            "search_preferences": dict(data.get("search_preferences") or {}),
            # Never duplicate full resume text in DB when linked to a saved resume
            "resume_excerpt": "" if selected_resume_id else str(data.get("resume_text") or data.get("resume_excerpt") or "")[:6000],
        }
        rows = self._request_rest(
            "POST",
            user,
            "radar_preferences",
            params={"on_conflict": "user_id"},
            json_body=payload,
            prefer="resolution=merge-duplicates,return=representation",
        ) or []
        if not rows:
            raise SupabaseDBError("Failed to save ALOA Radar preferences.", status_code=502)
        return rows[0]

    def update_radar_brief_cache(
        self,
        user: AuthenticatedUser,
        brief_date: str,
        watchlist_hash: str,
        brief: Dict[str, Any],
        cached_at: str,
    ) -> None:
        # Ensure preferences row exists first, then store today's single cached digest
        existing = self.get_radar_preferences(user)
        if not existing:
            self.upsert_radar_preferences(user, {})
        self._request_rest(
            "PATCH",
            user,
            "radar_preferences",
            params={"user_id": f"eq.{user.user_id}"},
            json_body={
                "cached_brief_date": brief_date,
                "cached_watchlist_hash": watchlist_hash,
                "cached_brief": brief,
                "cached_at": cached_at,
            },
        )


def _sanitize_deployment_metadata(raw: Dict[str, Any]) -> Dict[str, Any]:
    """Keep only non-secret Auto-Deployer metadata (commands & env key names only)."""
    allowed = {}
    for k in ("build_command", "start_command", "deploy_target", "source_kind", "source_file_count"):
        if k in raw:
            allowed[k] = raw[k]
    if "is_fullstack" in raw:
        allowed["is_fullstack"] = bool(raw["is_fullstack"])
    if "env_var_keys" in raw and isinstance(raw["env_var_keys"], list):
        allowed["env_var_keys"] = [str(x)[:80] for x in raw["env_var_keys"][:30]]
    return allowed


_DB_INSTANCE: Optional[Any] = None


def get_supabase_db() -> Any:
    """Return the active Supabase DB access object (real SupabaseDB in production)."""
    global _DB_INSTANCE
    if _DB_INSTANCE is None:
        _DB_INSTANCE = SupabaseDB()
    return _DB_INSTANCE


def set_supabase_db(instance: Optional[Any]) -> None:
    """Override the DB client cleanly (used in offline regression tests)."""
    global _DB_INSTANCE
    _DB_INSTANCE = instance
