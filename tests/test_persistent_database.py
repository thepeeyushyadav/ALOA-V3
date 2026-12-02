"""
ALOA V3 — Persistent Database Integration & Multi-User Isolation Suite (Mocked / Offline)

IMPORTANT TEST SCOPE NOTICE:
  All tests in this file run offline against `InMemorySupabaseDB` (via conftest)
  or mocked `requests.Session` HTTP responses on the real `SupabaseDB` class.
  They verify API/repository logic, PostgreSQL error handling, sanitization,
  cross-user isolation, and security guards deterministically without touching
  the hosted Supabase project.

  Live hosted PostgreSQL/RLS/Storage verification runs separately in
  `tests/test_live_supabase_integration.py` AFTER manual SQL migrations.
"""

from __future__ import annotations

import os
import sys
import subprocess
from unittest.mock import MagicMock, patch

import pytest
import requests
from fastapi.testclient import TestClient

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, PROJECT_ROOT)

from backend.auth import AuthenticatedUser, get_current_user, safe_user_namespace
from backend.server import app
from backend.supabase_db import (
    SupabaseDB,
    SupabaseDBError,
    build_minimal_resume_context,
    extract_repo_identifier,
    get_supabase_db,
    redact_secrets,
    sanitize_history_text,
    sanitize_project_name,
    sanitize_repo_url,
    set_supabase_db,
)
from features.feature_7 import core as f7_core
from features.feature_9.core import generate_resume_html

client = TestClient(app)

USER_A = AuthenticatedUser(
    user_id="aaaaaaaa-1111-4111-8111-111111111111",
    email="alice@aloav3.test",
    access_token="jwt_alice",
)
USER_B = AuthenticatedUser(
    user_id="bbbbbbbb-2222-4222-8222-222222222222",
    email="bob@aloav3.test",
    access_token="jwt_bob",
)


def _as_user(holder: dict):
    app.dependency_overrides[get_current_user] = lambda: holder["user"]


def test_feature_3_module_under_maintenance_blocked():
    """Module 03 endpoints must return HTTP 503 while placed under maintenance."""
    for method in ("GET", "POST", "PUT", "PATCH", "DELETE"):
        res = client.request(method, "/api/module-03")
        assert res.status_code == 503
        assert "maintenance" in res.json()["detail"].lower()
        res_sub = client.request(method, "/api/module-03/status")
        assert res_sub.status_code == 503


def test_secret_and_path_sanitization():
    """Never persist PATs, API keys, Bearer headers, or local absolute filesystem paths."""
    raw = (
        r"Error in C:\Users\peeyush\SecretRepo\app.py using "
        "https://ghp_SuperSecretPatToken123456@github.com/octo/repo.git "
        "Authorization: Bearer eyJhbGciOiJFZERTQSJ9.payload.sig "
        "GROQ_API_KEY=gsk_1234567890abcdefghijklmnop"
    )
    cleaned = sanitize_history_text(raw)
    assert "ghp_SuperSecretPatToken123456" not in cleaned
    assert "gsk_1234567890" not in cleaned
    assert "eyJhbGci" not in cleaned
    assert r"C:\Users\peeyush" not in cleaned
    assert "<local>/app.py" in cleaned
    assert extract_repo_identifier("https://ghp_secret123@github.com/owner/my-repo.git") == "owner/my-repo"
    assert sanitize_repo_url("https://ghp_secret123@github.com/owner/my-repo.git") == "https://github.com/owner/my-repo"
    assert sanitize_project_name(r"C:\Users\alice\projects\demo-app") == "demo-app"
    assert "sk-proj-secret" not in redact_secrets("sk-proj-secret1234567890123456")


def test_cloud_healer_scrubs_pat_on_clone_and_push(tmp_path):
    """Feature 7 must scrub PATs from git origin config and error outputs."""
    calls = []

    def fake_run(cmd, **kwargs):
        calls.append(cmd)
        res = MagicMock()
        res.returncode = 0
        res.stdout = ""
        res.stderr = ""
        return res

    with patch.object(f7_core.subprocess, "run", side_effect=fake_run):
        ok, _ = f7_core.setup_cloud_workspace(
            "https://github.com/aloa/demo.git",
            "ghp_TopSecretPatValue1234567890",
            str(tmp_path / "repo"),
        )
        assert ok is True
        # Second git call must reset origin remote back to clean URL without PAT
        assert calls[1] == ["git", "remote", "set-url", "origin", "https://github.com/aloa/demo.git"]

    # Failed clone must redact PAT from stderr
    def fake_fail(cmd, **kwargs):
        res = MagicMock()
        res.returncode = 128
        res.stderr = "fatal: repository 'https://ghp_TopSecretPatValue1234567890@github.com/a/b' not found"
        return res

    with patch.object(f7_core.subprocess, "run", side_effect=fake_fail):
        ok, err = f7_core.setup_cloud_workspace(
            "https://github.com/a/b",
            "ghp_TopSecretPatValue1234567890",
            str(tmp_path / "repo2"),
        )
        assert ok is False
        assert "ghp_TopSecretPatValue1234567890" not in err


def test_youtube_notes_crud_storage_and_isolation(monkeypatch):
    """Test YouTube Notes persistence, on-demand PDF regeneration, deletion, and User A vs User B isolation."""
    monkeypatch.setattr("backend.server.fetch_transcript", lambda vid: "Neural networks learn representations cleanly.")
    monkeypatch.setattr(
        "backend.server.generate_structured_notes",
        lambda tr: "# Neural Nets 101\n\n### Core Concept\nGradient descent optimization.",
    )

    holder = {"user": USER_A}
    _as_user(holder)

    gen_res = client.post("/api/youtube-notes/generate", json={"url": "https://youtu.be/dQw4w9WgXcQ"})
    assert gen_res.status_code == 200
    assert '"type": "done"' in gen_res.text

    hist_a = client.get("/api/youtube-notes/history?limit=10&offset=0").json()
    assert len(hist_a["items"]) == 1
    note = hist_a["items"][0]
    note_id = note["id"]
    assert note["title"] == "Neural Nets 101"

    # Reopen full saved note
    opened = client.get(f"/api/youtube-notes/{note_id}")
    assert opened.status_code == 200
    assert "Gradient descent optimization" in opened.json()["markdown"]

    # Download via private storage -> succeeds
    dl1 = client.get(f"/api/youtube-notes/download/{note_id}")
    assert dl1.status_code == 200 and dl1.content.startswith(b"%PDF-")

    # Simulate private storage object absent -> regenerates PDF cleanly on demand from notes_markdown
    db = get_supabase_db()
    if note.get("has_storage_pdf"):
        ns_a = safe_user_namespace(USER_A.user_id)
        db.delete_private_object(USER_A, f"{ns_a}/youtube-notes/{note_id}.pdf")
    dl2 = client.get(f"/api/youtube-notes/download/{note_id}")
    assert dl2.status_code == 200 and dl2.content.startswith(b"%PDF-")

    # User B cannot view, download, or delete User A's note
    holder["user"] = USER_B
    assert client.get("/api/youtube-notes/history").json()["items"] == []
    assert client.get(f"/api/youtube-notes/{note_id}").status_code == 404
    assert client.get(f"/api/youtube-notes/download/{note_id}").status_code == 404
    assert client.delete(f"/api/youtube-notes/{note_id}").status_code == 404

    # Private storage folder isolation check
    with pytest.raises(SupabaseDBError) as exc:
        db.download_private_pdf(USER_B, f"{safe_user_namespace(USER_A.user_id)}/youtube-notes/{note_id}.pdf")
    assert exc.value.status_code == 403

    # User A deletes cleanly
    holder["user"] = USER_A
    assert client.delete(f"/api/youtube-notes/{note_id}").status_code == 200
    assert client.get(f"/api/youtube-notes/{note_id}").status_code == 404


def test_resumes_crud_internships_and_radar_ownership_cascade():
    """Test Feature 9 multiple resumes + internships, Feature 10 link/update sync, cross-user FK rejection, and delete cascade."""
    holder = {"user": USER_A}
    _as_user(holder)

    profile_a = {
        "personal": {"full_name": "Alice Cooper", "title": "Distributed Systems Engineer", "email": "alice@test.dev"},
        "summary": "Building low-latency Python and Rust services.",
        "skills": [{"name": "Rust", "category": "Languages", "proficiency": 90}],
        "experience": [],
        "internships": [
            {
                "title": "Systems Intern",
                "company": "CoreLabs",
                "location": "Remote",
                "start_date": "May 2024",
                "end_date": "Aug 2024",
                "bullets": ["Reduced RPC tail latency by 35%"],
            }
        ],
        "education": [],
        "projects": [],
        "certifications": [],
        "achievements": [],
        "strengths": [],
        "courses": [],
        "volunteer": [],
    }
    html = generate_resume_html(profile_a, "ats_classic")
    assert "Internships" in html and "CoreLabs" in html

    s1 = client.post(
        "/api/resume/save",
        json={"profile": profile_a, "title": "Systems Resume", "template_name": "modern_professional"},
    )
    assert s1.status_code == 200
    resume_id = s1.json()["id"]
    assert s1.json()["template_name"] == "modern_professional"

    # Link Alice's resume to Alice's ALOA Radar
    link_res = client.post("/api/radar/select-resume", json={"resume_id": resume_id})
    assert link_res.status_code == 200
    wl_res = client.get("/api/radar/watchlist").json()
    assert wl_res["selected_resume"]["id"] == resume_id
    assert "Rust" in wl_res["watchlist"]["resume_text"]

    # Updating Alice's resume automatically reflects in Radar context without duplicating resume JSON
    profile_a["skills"].append({"name": "Kubernetes", "category": "Infra", "proficiency": 85})
    client.post(
        "/api/resume/save",
        json={"resume_id": resume_id, "profile": profile_a, "template_name": "modern_professional"},
    )
    wl_after_edit = client.get("/api/radar/watchlist").json()
    assert "Kubernetes" in wl_after_edit["watchlist"]["resume_text"]
    assert build_minimal_resume_context({"content": profile_a})["user_name"] == "Alice Cooper"

    # User B MUST NOT link Alice's resume UUID via API OR direct DB layer
    holder["user"] = USER_B
    assert client.post("/api/radar/select-resume", json={"resume_id": resume_id}).status_code == 404
    assert client.put("/api/radar/watchlist", json={"selected_resume_id": resume_id}).status_code == 404
    assert client.get(f"/api/resume/record/{resume_id}").status_code == 404
    assert client.delete(f"/api/resume/profile/{resume_id}").status_code == 404
    with pytest.raises(SupabaseDBError) as db_fk_err:
        get_supabase_db().upsert_radar_preferences(USER_B, {"selected_resume_id": resume_id})
    assert db_fk_err.value.status_code == 403

    # Alice deletes her resume -> FK ON DELETE SET NULL preserves Radar watchlist cleanly
    holder["user"] = USER_A
    assert client.delete(f"/api/resume/profile/{resume_id}").status_code == 200
    wl_after_del = client.get("/api/radar/watchlist").json()
    assert wl_after_del["selected_resume"] is None
    assert wl_after_del["watchlist"]["selected_resume_id"] is None


def test_history_apis_isolation_code_cloud_deploy():
    """Verify Features 6, 7, 8 persisted history CRUD, pagination, sanitization, and User A vs User B isolation."""
    db = get_supabase_db()
    holder = {"user": USER_A}
    _as_user(holder)

    rec_ch = db.upsert_code_healer_history(
        USER_A,
        session_id="ch_sess_1",
        project_name=r"C:\Users\alice\dev\secret-proj",
        project_type="python",
        error_summary="ZeroDivisionError with OPENAI_API_KEY=sk-1234567890abcdef123456",
        diagnosis_summary="Check denominator",
        fix_summary="app.py (+2/-1 lines)",
        status="applied",
    )
    rec_cloud = db.upsert_cloud_healer_history(
        USER_A,
        session_id="cloud_sess_1",
        repo_identifier="alice/web-api",
        branch="main",
        fix_summary="server.py (+3/-2 lines)",
        pr_reference="https://ghp_SecretToken99999999@github.com/alice/web-api",
        status="pushed",
    )
    rec_dep = db.create_deployment_history(
        USER_A,
        project_name="alice-portal",
        framework="Next.js",
        deployment_platform="vercel",
        deployment_status="success",
        deployment_url="https://alice-portal.vercel.app",
        github_url="https://github.com/alice/portal",
        metadata={"build_command": "npm run build", "env_var_keys": ["NEXT_PUBLIC_API_URL"]},
        error_summary="",
    )

    ch_items = client.get("/api/code-healer/history").json()["items"]
    assert len(ch_items) == 1
    assert ch_items[0]["project_name"] == "secret-proj"
    assert "sk-1234567890" not in ch_items[0]["error_summary"]

    cloud_items = client.get("/api/cloud-healer/history").json()["items"]
    assert len(cloud_items) == 1
    assert "ghp_SecretToken" not in (cloud_items[0]["pr_reference"] or "")

    dep_items = client.get("/api/auto-deployer/history").json()["items"]
    assert len(dep_items) == 1
    assert dep_items[0]["deployment_url"] == "https://alice-portal.vercel.app"

    # Cross-user isolation on list & delete
    holder["user"] = USER_B
    assert client.get("/api/code-healer/history").json()["items"] == []
    assert client.get("/api/cloud-healer/history").json()["items"] == []
    assert client.get("/api/auto-deployer/history").json()["items"] == []
    assert client.delete(f"/api/code-healer/history/{rec_ch['id']}").status_code == 404
    assert client.delete(f"/api/cloud-healer/history/{rec_cloud['id']}").status_code == 404
    assert client.delete(f"/api/auto-deployer/history/{rec_dep['id']}").status_code == 404

    # Owner deletes cleanly
    holder["user"] = USER_A
    assert client.delete(f"/api/code-healer/history/{rec_ch['id']}").status_code == 200
    assert client.delete(f"/api/cloud-healer/history/{rec_cloud['id']}").status_code == 200
    assert client.delete(f"/api/auto-deployer/history/{rec_dep['id']}").status_code == 200


def test_real_supabase_db_error_handling_and_jwt_forwarding(monkeypatch):
    """Verify real SupabaseDB forwards verified user JWT, handles RLS/network errors loudly, and never fakes save success."""
    real_db = SupabaseDB(timeout_sec=2.0)
    monkeypatch.setenv("SUPABASE_URL", "https://iobsxciefoghurlzrvmp.supabase.co")
    monkeypatch.setenv("SUPABASE_PUBLISHABLE_KEY", "sb_publishable_demo_key")
    set_supabase_db(real_db)

    holder = {"user": USER_A}
    _as_user(holder)

    # 1. Network interruption must fail loudly (HTTP 503), NEVER report save success
    with patch.object(real_db._http, "request", side_effect=requests.ConnectTimeout("timed out")):
        res = client.post("/api/resume/save", json={"profile": {"personal": {"full_name": "Alice"}}})
        assert res.status_code == 503

    # 2. PostgreSQL RLS 42501 / 403 maps cleanly to 403 and sends caller Bearer JWT
    fake_403 = MagicMock()
    fake_403.status_code = 403
    fake_403.json.return_value = {"code": "42501", "message": "new row violates row-level security policy"}
    with patch.object(real_db._http, "request", return_value=fake_403) as mock_req:
        res_wl = client.put("/api/radar/watchlist", json={"user_name": "Alice"})
        assert res_wl.status_code == 403
        sent_headers = mock_req.call_args.kwargs["headers"]
        assert sent_headers["Authorization"] == "Bearer jwt_alice"
        assert sent_headers["apikey"] == "sb_publishable_demo_key"

    # 3. Missing access_token raises 401 before touching PostgREST
    anon_like = AuthenticatedUser(user_id=USER_A.user_id, email="no-token@test.dev", access_token="")
    with pytest.raises(SupabaseDBError) as tok_err:
        real_db.list_resumes(anon_like)
    assert tok_err.value.status_code == 401


def test_resume_import_pdf_error_handling_and_cors():
    """Verify Feature 9 PDF import validates input and wraps unexpected errors with JSON 500 + CORS headers."""
    import base64
    import backend.server as server_mod

    holder = {"user": USER_A}
    _as_user(holder)

    # 1. Invalid non-PDF payload returns 400
    bad = client.post(
        "/api/resume/import-pdf",
        headers={"Origin": "http://localhost:3000"},
        json={"filename": "fake.pdf", "content_b64": base64.b64encode(b"not a pdf").decode()},
    )
    assert bad.status_code == 400
    assert bad.headers.get("access-control-allow-origin") == "http://localhost:3000"

    # 2. Unexpected parser failure returns structured JSON 500 WITH CORS header (never Starlette raw 500)
    with patch.object(server_mod, "extract_text_from_pdf", side_effect=RuntimeError("corrupt xref")):
        err = client.post(
            "/api/resume/import-pdf",
            headers={"Origin": "http://localhost:3000"},
            json={"filename": "broken.pdf", "content_b64": base64.b64encode(b"%PDF-1.4\nbroken").decode()},
        )
    assert err.status_code == 500
    assert "PDF import failed" in err.json()["detail"]
    assert err.headers.get("access-control-allow-origin") == "http://localhost:3000"
