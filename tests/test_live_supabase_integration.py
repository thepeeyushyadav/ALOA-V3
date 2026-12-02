"""
ALOA V3 — Live Hosted Supabase PostgreSQL, RLS & Storage Integration Suite

IMPORTANT:
  This suite targets the LIVE hosted Supabase project AFTER manual execution of:
    - supabase/migrations/001_persistent_multiuser_schema.sql
    - supabase/migrations/002_private_storage_bucket.sql

  Skipped automatically during normal offline test runs.
  To run against hosted Supabase with two real verified accounts:
    Put ALOA_TEST_USER_A_EMAIL / ALOA_TEST_USER_A_PASSWORD and
    ALOA_TEST_USER_B_EMAIL / ALOA_TEST_USER_B_PASSWORD in a gitignored `.env.test`
    (or environment variables) and set:
      ALOA_RUN_LIVE_DB_TESTS=1
    Then run:
      python -m pytest tests/test_live_supabase_integration.py -v
"""

from __future__ import annotations

import os
import sys
import uuid
from typing import Any, Dict, Optional

import pytest
import requests
from dotenv import load_dotenv
from fastapi.testclient import TestClient

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, PROJECT_ROOT)

load_dotenv(os.path.join(PROJECT_ROOT, ".env"), override=False)
load_dotenv(os.path.join(PROJECT_ROOT, ".env.test"), override=False)

from backend.auth import AuthenticatedUser, get_supabase_publishable_key, get_supabase_url, safe_user_namespace
from backend.supabase_db import PRIVATE_STORAGE_BUCKET, SupabaseDB, SupabaseDBError, set_supabase_db
import backend.server as server_mod


def _live_enabled() -> bool:
    return os.environ.get("ALOA_RUN_LIVE_DB_TESTS", "").strip() == "1"


def _sign_in_password(email: str, password: str) -> AuthenticatedUser:
    url = get_supabase_url()
    key = get_supabase_publishable_key()
    resp = requests.post(
        f"{url}/auth/v1/token?grant_type=password",
        headers={"apikey": key, "Content-Type": "application/json"},
        json={"email": email, "password": password},
        timeout=15,
    )
    resp.raise_for_status()
    data = resp.json()
    u = data["user"]
    meta = u.get("user_metadata") or {}
    return AuthenticatedUser(
        user_id=str(u["id"]),
        email=str(u.get("email") or email),
        first_name=str(meta.get("first_name") or meta.get("given_name") or ""),
        last_name=str(meta.get("last_name") or meta.get("family_name") or ""),
        access_token=str(data["access_token"]),
    )


def _auth_hdr(user: AuthenticatedUser) -> Dict[str, str]:
    return {"Authorization": f"Bearer {user.access_token}"}


@pytest.mark.skipif(
    not _live_enabled(),
    reason="Set ALOA_RUN_LIVE_DB_TESTS=1 with two authorized test accounts after running SQL migrations.",
)
def test_live_supabase_rls_fks_api_and_private_storage():
    missing = [
        k
        for k in (
            "ALOA_TEST_USER_A_EMAIL",
            "ALOA_TEST_USER_A_PASSWORD",
            "ALOA_TEST_USER_B_EMAIL",
            "ALOA_TEST_USER_B_PASSWORD",
        )
        if not (os.environ.get(k) or "").strip()
    ]
    if missing:
        pytest.fail(f"Missing live test account variables: {', '.join(missing)}")

    email_a = os.environ["ALOA_TEST_USER_A_EMAIL"].strip()
    pass_a = os.environ["ALOA_TEST_USER_A_PASSWORD"]
    email_b = os.environ["ALOA_TEST_USER_B_EMAIL"].strip()
    pass_b = os.environ["ALOA_TEST_USER_B_PASSWORD"]

    user_a = _sign_in_password(email_a, pass_a)
    user_b = _sign_in_password(email_b, pass_b)
    assert user_a.user_id != user_b.user_id, "Two distinct user accounts are required for isolation tests."

    db = SupabaseDB()
    # Ensure TestClient uses the real hosted SupabaseDB instead of any offline mock override
    set_supabase_db(db)
    client = TestClient(server_mod.app)

    sb_url = get_supabase_url()
    sb_key = get_supabase_publishable_key()

    # Preserve any pre-existing radar_preferences for User A cleanly
    orig_pref_a: Optional[Dict[str, Any]] = db.get_radar_preferences(user_a)

    created_resume_ids: list[str] = []
    created_note_ids: list[str] = []
    created_storage_paths: list[str] = []
    ch_id: Optional[str] = None
    cloud_id: Optional[str] = None
    deploy_id: Optional[str] = None

    try:
        # ── 1. Anonymous & Unauthenticated Checks across all 7 tables + Storage ──
        for tbl in (
            "profiles",
            "youtube_notes",
            "code_healer_history",
            "cloud_healer_history",
            "deployment_history",
            "resumes",
            "radar_preferences",
        ):
            anon_res = requests.get(
                f"{sb_url}/rest/v1/{tbl}?select=id&limit=1",
                headers={"apikey": sb_key},
                timeout=10,
            )
            assert anon_res.status_code in (401, 403), f"Expected anon rejection for {tbl}, got {anon_res.status_code}"

        # Also confirm User A can inspect their own profiles row (existing component preserved)
        prof_rows = db._request_rest(
            "GET",
            user_a,
            "profiles",
            params={"select": "id,first_name,last_name", "id": f"eq.{user_a.user_id}"},
        )
        assert isinstance(prof_rows, list) and len(prof_rows) == 1

        # Feature 3 Maintenance + Stateless Feature Checks (1, 2, 5)
        mod3_res = client.get("/api/module-03", headers=_auth_hdr(user_a))
        assert mod3_res.status_code == 503
        mod3_post = client.post("/api/module-03/status", headers=_auth_hdr(user_a), json={})
        assert mod3_post.status_code == 503
        assert client.get("/api/module-03").status_code == 401

        exam_stat = client.get("/api/exam-pilot/status", headers=_auth_hdr(user_a))
        assert exam_stat.status_code == 200
        doc_scan = client.get("/api/system-doctor/scan", headers=_auth_hdr(user_a))
        assert doc_scan.status_code == 200
        assert client.get("/api/health").status_code == 200

        # ── 2. Private Storage MIME/Size/Cross-User Folder RLS + YouTube Notes (Feature 4) ──
        ns_a = safe_user_namespace(user_a.user_id)
        note_uuid_1 = str(uuid.uuid4())
        pdf_path = f"{ns_a}/youtube-notes/{note_uuid_1}.pdf"
        sample_pdf = b"%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF\n"
        uploaded_path = db.upload_private_pdf(user_a, pdf_path, sample_pdf)
        created_storage_paths.append(uploaded_path)

        # Reject non-PDF MIME via raw Storage API
        bad_mime = requests.post(
            f"{sb_url}/storage/v1/object/{PRIVATE_STORAGE_BUCKET}/{ns_a}/youtube-notes/bad.txt",
            headers={
                "apikey": sb_key,
                "Authorization": f"Bearer {user_a.access_token}",
                "Content-Type": "text/plain",
            },
            data=b"not a pdf",
            timeout=10,
        )
        assert bad_mime.status_code >= 400

        # Reject >5 MB PDF via raw Storage API (aligned with 5242880 byte bucket limit)
        oversize_pdf = b"%PDF-1.4\n" + (b"0" * (5 * 1024 * 1024 + 2048))
        too_large = requests.post(
            f"{sb_url}/storage/v1/object/{PRIVATE_STORAGE_BUCKET}/{ns_a}/youtube-notes/too_large.pdf",
            headers={
                "apikey": sb_key,
                "Authorization": f"Bearer {user_a.access_token}",
                "Content-Type": "application/pdf",
            },
            data=oversize_pdf,
            timeout=20,
        )
        assert too_large.status_code in (400, 413)

        # Reject User B direct Storage read, upload, or delete into User A's folder
        user_b_dl = requests.get(
            f"{sb_url}/storage/v1/object/authenticated/{PRIVATE_STORAGE_BUCKET}/{uploaded_path}",
            headers={"apikey": sb_key, "Authorization": f"Bearer {user_b.access_token}"},
            timeout=10,
        )
        assert user_b_dl.status_code in (400, 403, 404)

        user_b_up = requests.post(
            f"{sb_url}/storage/v1/object/{PRIVATE_STORAGE_BUCKET}/{ns_a}/youtube-notes/hijack.pdf",
            headers={
                "apikey": sb_key,
                "Authorization": f"Bearer {user_b.access_token}",
                "Content-Type": "application/pdf",
            },
            data=sample_pdf,
            timeout=10,
        )
        assert user_b_up.status_code in (400, 401, 403)

        note_1 = db.create_youtube_note(
            user_a,
            video_id="dQw4w9WgXcQ",
            video_url="https://youtu.be/dQw4w9WgXcQ",
            title="Live Note Storage Test",
            notes_markdown="# Live Note Storage Test\n- Verified RLS and private PDF download.",
            preferences={"depth": "standard", "tone": "academic"},
            word_count=9,
            pdf_filename=f"live_storage_{note_uuid_1[:8]}.pdf",
            storage_path=uploaded_path,
            note_id=note_uuid_1,
        )
        created_note_ids.append(note_1["id"])

        # Fallback on-demand PDF regeneration note (no storage_path)
        note_uuid_2 = str(uuid.uuid4())
        note_2 = db.create_youtube_note(
            user_a,
            video_id="M7lc1UVf-VE",
            video_url="https://youtu.be/M7lc1UVf-VE",
            title="Live Note Fallback PDF",
            notes_markdown="# Fallback PDF\nRegenerated directly from PostgreSQL Markdown.",
            preferences={"depth": "concise"},
            word_count=8,
            pdf_filename=f"live_fallback_{note_uuid_2[:8]}.pdf",
            storage_path=None,
            note_id=note_uuid_2,
        )
        created_note_ids.append(note_2["id"])

        # FastAPI endpoints for Feature 4
        hist_a = client.get("/api/youtube-notes/history?limit=10", headers=_auth_hdr(user_a))
        assert hist_a.status_code == 200
        ids_a = {item["id"] for item in hist_a.json()["items"]}
        assert note_1["id"] in ids_a and note_2["id"] in ids_a

        get_a = client.get(f"/api/youtube-notes/{note_1['id']}", headers=_auth_hdr(user_a))
        assert get_a.status_code == 200 and "Verified RLS" in get_a.json()["markdown"]

        dl_storage = client.get(f"/api/youtube-notes/download/{note_1['id']}", headers=_auth_hdr(user_a))
        assert dl_storage.status_code == 200 and dl_storage.content.startswith(b"%PDF")

        dl_regen = client.get(f"/api/youtube-notes/download/{note_2['id']}", headers=_auth_hdr(user_a))
        assert dl_regen.status_code == 200 and dl_regen.content.startswith(b"%PDF")

        # User B isolation across API + direct PostgREST modify/delete
        assert client.get(f"/api/youtube-notes/{note_1['id']}", headers=_auth_hdr(user_b)).status_code == 404
        assert client.get(f"/api/youtube-notes/download/{note_1['id']}", headers=_auth_hdr(user_b)).status_code == 404
        assert client.delete(f"/api/youtube-notes/{note_1['id']}", headers=_auth_hdr(user_b)).status_code == 404

        patch_b = requests.patch(
            f"{sb_url}/rest/v1/youtube_notes?id=eq.{note_1['id']}",
            headers={
                "apikey": sb_key,
                "Authorization": f"Bearer {user_b.access_token}",
                "Content-Type": "application/json",
                "Prefer": "return=representation",
            },
            json={"title": "Hijacked by User B"},
            timeout=10,
        )
        assert patch_b.status_code in (401, 403, 404) or patch_b.json() == []

        # Delete Note 1 via API and confirm both DB row & private PDF disappear
        del_n1 = client.delete(f"/api/youtube-notes/{note_1['id']}", headers=_auth_hdr(user_a))
        assert del_n1.status_code == 200
        created_note_ids.remove(note_1["id"])
        assert db.download_private_pdf(user_a, uploaded_path) is None
        created_storage_paths.remove(uploaded_path)

        # ── 3. Resume Engine (Feature 9) + ALOA Radar (Feature 10) Full Integration ──
        slug_tag = uuid.uuid4().hex[:8]
        save_res = client.post(
            "/api/resume/save",
            headers=_auth_hdr(user_a),
            json={
                "filename": f"live_qa_{slug_tag}.json",
                "title": f"Live QA Resume {slug_tag}",
                "template_name": "modern_professional",
                "preferences": {"density": "compact"},
                "profile": {
                    "personal": {"full_name": "Live Integration User A", "title": "Systems Engineer"},
                    "summary": "Building reliable distributed Python services.",
                    "skills": [{"name": "Python"}, {"name": "PostgreSQL"}],
                    "internships": [
                        {
                            "company": "ALOA Lab",
                            "title": "Backend Intern",
                            "duration": "Summer 2026",
                            "bullets": ["Implemented RLS multi-user isolation"],
                        }
                    ],
                },
            },
        )
        assert save_res.status_code == 200, save_res.text
        resume_id = save_res.json()["id"]
        created_resume_ids.append(resume_id)

        # User B cannot read, load record, overwrite, or delete User A's resume
        assert client.get(f"/api/resume/profile/{resume_id}", headers=_auth_hdr(user_b)).status_code == 404
        assert client.get(f"/api/resume/record/{resume_id}", headers=_auth_hdr(user_b)).status_code == 404
        assert client.delete(f"/api/resume/profile/{resume_id}", headers=_auth_hdr(user_b)).status_code == 404
        with pytest.raises(SupabaseDBError) as mod_exc:
            db.upsert_resume(
                user_b,
                profile={"personal": {"full_name": "Attacker B"}},
                resume_id=resume_id,
            )
        assert mod_exc.value.status_code in (403, 404)

        # User A links resume to ALOA Radar via API
        sel_res = client.post(
            "/api/radar/select-resume",
            headers=_auth_hdr(user_a),
            json={"resume_id": resume_id},
        )
        assert sel_res.status_code == 200
        sel_data = sel_res.json()
        assert sel_data["selected_resume"]["id"] == resume_id
        assert "Systems Engineer" in sel_data["watchlist"]["resume_text"]

        # Verify DB did not duplicate resume_excerpt when selected_resume_id is set
        raw_pref_row = db.get_radar_preferences(user_a)
        assert raw_pref_row is not None
        assert raw_pref_row["selected_resume_id"] == resume_id
        assert (raw_pref_row.get("resume_excerpt") or "") == ""

        # Update resume in Feature 9 and confirm live Radar reflects the updated fields
        upd_res = client.post(
            "/api/resume/save",
            headers=_auth_hdr(user_a),
            json={
                "resume_id": resume_id,
                "filename": f"live_qa_{slug_tag}.json",
                "title": f"Live QA Principal {slug_tag}",
                "template_name": "creative_twocolumn",
                "profile": {
                    "personal": {"full_name": "Live Integration User A", "title": "Principal Architect"},
                    "summary": "Updated summary with Rust and FastAPI.",
                    "skills": [{"name": "Rust"}, {"name": "FastAPI"}],
                    "internships": [],
                },
            },
        )
        assert upd_res.status_code == 200

        wl_after_update = client.get("/api/radar/watchlist", headers=_auth_hdr(user_a))
        assert wl_after_update.status_code == 200
        wl_json = wl_after_update.json()
        assert wl_json["selected_resume"]["title"] == f"Live QA Principal {slug_tag}"
        assert "Principal Architect" in wl_json["watchlist"]["resume_text"]
        assert "Rust" in wl_json["watchlist"]["resume_text"]

        # Cross-user Radar -> Resume FK attack rejected at BOTH API & native Supabase DB trigger/RLS
        assert (
            client.post("/api/radar/select-resume", headers=_auth_hdr(user_b), json={"resume_id": resume_id}).status_code
            == 404
        )
        with pytest.raises(SupabaseDBError) as fk_exc:
            db.upsert_radar_preferences(user_b, {"selected_resume_id": resume_id})
        assert fk_exc.value.status_code in (400, 403)

        # Unlink resume -> re-link -> delete resume -> confirm ON DELETE SET NULL
        unlinked = client.post("/api/radar/select-resume", headers=_auth_hdr(user_a), json={"resume_id": None})
        assert unlinked.status_code == 200 and unlinked.json()["selected_resume"] is None

        relinked = client.post("/api/radar/select-resume", headers=_auth_hdr(user_a), json={"resume_id": resume_id})
        assert relinked.status_code == 200 and relinked.json()["selected_resume"]["id"] == resume_id

        del_resume = client.delete(f"/api/resume/profile/{resume_id}", headers=_auth_hdr(user_a))
        assert del_resume.status_code == 200
        created_resume_ids.remove(resume_id)

        pref_after_del = db.get_radar_preferences(user_a)
        assert pref_after_del is not None and pref_after_del.get("selected_resume_id") is None

        # ── 4. History Tables CRUD, Constraint Checks & Isolation (Features 6, 7, 8) ──
        ch = db.upsert_code_healer_history(
            user_a,
            f"live_ch_{uuid.uuid4().hex[:6]}",
            "live-ch-demo",
            error_summary=r"C:\Users\secretuser\proj\app.py KeyError token=ghp_1234567890abcdef1234",
            status="applied",
        )
        ch_id = ch["id"]
        assert "ghp_" not in ch["error_summary"] and "C:\\Users" not in ch["error_summary"]
        assert client.delete(f"/api/code-healer/history/{ch_id}", headers=_auth_hdr(user_b)).status_code == 404
        ch_list = client.get("/api/code-healer/history", headers=_auth_hdr(user_a))
        assert ch_list.status_code == 200 and any(x["id"] == ch_id for x in ch_list.json()["items"])

        cloud = db.upsert_cloud_healer_history(
            user_a,
            f"live_cl_{uuid.uuid4().hex[:6]}",
            "octo-org/live-repo",
            pr_reference="https://secretuser:ghp_1234567890abcdef@github.com/octo-org/live-repo",
            status="connected",
        )
        cloud_id = cloud["id"]
        assert "@" not in (cloud.get("pr_reference") or "")
        assert client.delete(f"/api/cloud-healer/history/{cloud_id}", headers=_auth_hdr(user_b)).status_code == 404

        # Check DB regex constraint blocks malformed repo_identifier directly
        with pytest.raises(SupabaseDBError) as regex_exc:
            db.upsert_cloud_healer_history(user_a, f"bad_{uuid.uuid4().hex[:6]}", "invalid repo with spaces")
        assert regex_exc.value.status_code in (400, 403)

        dep = db.create_deployment_history(
            user_a,
            "live-deploy-app",
            "Next.js",
            "vercel",
            "success",
            github_url="https://user:ghp_secret1234567890@github.com/octo-org/live-repo",
            metadata={"source_kind": "upload", "vercel_token": "MUST_DROP"},
        )
        deploy_id = dep["id"]
        assert "@" not in (dep.get("github_url") or "")
        assert "vercel_token" not in (dep.get("metadata") or {})
        assert client.delete(f"/api/auto-deployer/history/{deploy_id}", headers=_auth_hdr(user_b)).status_code == 404
        dep_list = client.get("/api/auto-deployer/history", headers=_auth_hdr(user_a))
        assert dep_list.status_code == 200 and any(x["id"] == deploy_id for x in dep_list.json()["items"])
    finally:
        for nid in list(created_note_ids):
            try:
                db.delete_youtube_note(user_a, nid)
            except Exception:
                pass
        for sp in list(created_storage_paths):
            try:
                db.delete_private_object(user_a, sp)
            except Exception:
                pass
        for rid in list(created_resume_ids):
            try:
                db.delete_resume(user_a, rid)
            except Exception:
                pass
        if ch_id:
            try:
                db.delete_code_healer_history(user_a, ch_id)
            except Exception:
                pass
        if cloud_id:
            try:
                db.delete_cloud_healer_history(user_a, cloud_id)
            except Exception:
                pass
        if deploy_id:
            try:
                db.delete_deployment_history(user_a, deploy_id)
            except Exception:
                pass
        # Restore or remove ONLY User A's test radar_preferences row cleanly
        try:
            if orig_pref_a is not None:
                db.upsert_radar_preferences(user_a, orig_pref_a)
            else:
                db._request_rest(
                    "DELETE",
                    user_a,
                    "radar_preferences",
                    params={"user_id": f"eq.{user_a.user_id}"},
                )
        except Exception:
            pass
        set_supabase_db(None)
