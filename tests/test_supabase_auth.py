"""
ALOA V3 — Supabase JWT Verification, Route Protection & Multi-User Isolation Suite
Tests:
  1. Unauthenticated access rejected with 401 across all protected backend routes (health stays 200)
  2. Cryptographic ES256 P-256 JWKS signature validation, expiry check, issuer check, and tamper rejection
  3. Cross-user data isolation for Resume Engine profiles (User A vs User B)
  4. Cross-user data isolation for ALOA Radar watchlists & caches
  5. Cross-user data isolation for YouTube Notes history & PDF downloads
  6. Cross-user device pairing isolation (User B cannot query or dispatch to User A's laptop)
  7. Cross-user Cloud Healer & Auto-Deployer workspace isolation (403 Forbidden)
"""

import os
import sys
import json
import time
import base64
import asyncio
import shutil
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.asymmetric.utils import decode_dss_signature

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, PROJECT_ROOT)

from backend import auth as backend_auth
from backend.auth import AuthenticatedUser, get_current_user, safe_user_namespace, verify_supabase_token
from backend.device_manager import DeviceManager
from backend.server import app, NOTES_DIR, _cloud_agents, _cloud_meta, _cloud_owners, _deploy_ws_owners
from features.feature_6.core import ALOAAgent
from features.feature_9.core import PROFILES_DIR as RESUME_PROFILES_DIR
from features.feature_10.core import CACHE_DIR as RADAR_CACHE_DIR


client = TestClient(app)


def _b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _sign_es256(private_key: ec.EllipticCurvePrivateKey, header: dict, payload: dict) -> str:
    h_b64 = _b64url(json.dumps(header, separators=(",", ":")).encode("utf-8"))
    p_b64 = _b64url(json.dumps(payload, separators=(",", ":")).encode("utf-8"))
    signing_input = f"{h_b64}.{p_b64}".encode("ascii")
    der_sig = private_key.sign(signing_input, ec.ECDSA(hashes.SHA256()))
    r_int, s_int = decode_dss_signature(der_sig)
    raw_sig = r_int.to_bytes(32, "big") + s_int.to_bytes(32, "big")
    return f"{h_b64}.{p_b64}.{_b64url(raw_sig)}"


def _ec_public_jwk(private_key: ec.EllipticCurvePrivateKey, kid: str) -> dict:
    nums = private_key.public_key().public_numbers()
    return {
        "alg": "ES256",
        "crv": "P-256",
        "kty": "EC",
        "use": "sig",
        "kid": kid,
        "x": _b64url(nums.x.to_bytes(32, "big")),
        "y": _b64url(nums.y.to_bytes(32, "big")),
    }


def test_unauthenticated_requests_rejected_401():
    app.dependency_overrides.clear()

    health = client.get("/api/health")
    assert health.status_code == 200
    assert health.json()["status"] == "online"

    protected_gets = [
        "/api/device/status?session_id=abc",
        "/api/system-doctor/scan",
        "/api/youtube-notes/history",
        "/api/youtube-notes/download/sample.pdf",
        "/api/resume/profiles",
        "/api/resume/profile/sample.json",
        "/api/radar/watchlist",
        "/api/radar/brief",
        "/api/exam-pilot/status",
    ]
    for path in protected_gets:
        res = client.get(path)
        assert res.status_code == 401, f"Expected 401 for unauthenticated GET {path}, got {res.status_code}"

    protected_posts = [
        ("/api/device/pair", {"session_id": "abc", "code": "123456"}),
        ("/api/app-manager/generate", {"input": "install spotify"}),
        ("/api/resume/save", {"profile": {"personal": {"full_name": "Test"}}, "filename": "x.json"}),
        ("/api/radar/watchlist", {"tech_stack": ["Python"]}),
        ("/api/auto-deployer/validate-tokens", {}),
    ]
    for path, body in protected_posts:
        res = client.post(path, json=body)
        assert res.status_code == 401, f"Expected 401 for unauthenticated POST {path}, got {res.status_code}"


def test_es256_jwt_verification_and_rejection(monkeypatch):
    priv = ec.generate_private_key(ec.SECP256R1())
    other_priv = ec.generate_private_key(ec.SECP256R1())
    kid = "test-kid-es256"
    supa_url = "https://example.supabase.co"
    jwk_map = {kid: _ec_public_jwk(priv, kid)}

    monkeypatch.setenv("SUPABASE_URL", supa_url)
    monkeypatch.setattr(backend_auth, "_fetch_jwks", lambda url, force_refresh=False: jwk_map)

    now = int(time.time())
    valid_token = _sign_es256(
        priv,
        {"alg": "ES256", "kid": kid, "typ": "JWT"},
        {
            "sub": "11111111-1111-1111-1111-111111111111",
            "email": "alice@aloav3.com",
            "role": "authenticated",
            "iss": f"{supa_url}/auth/v1",
            "exp": now + 300,
            "user_metadata": {"first_name": "Alice", "last_name": "Dev"},
        },
    )

    user = verify_supabase_token(valid_token)
    assert user.user_id == "11111111-1111-1111-1111-111111111111"
    assert user.email == "alice@aloav3.com"
    assert user.first_name == "Alice"

    # Expired token fails
    expired = _sign_es256(
        priv,
        {"alg": "ES256", "kid": kid, "typ": "JWT"},
        {
            "sub": "11111111-1111-1111-1111-111111111111",
            "iss": f"{supa_url}/auth/v1",
            "exp": now - 120,
        },
    )
    with pytest.raises(Exception):
        verify_supabase_token(expired)

    # Wrong signature fails
    tampered = _sign_es256(
        other_priv,
        {"alg": "ES256", "kid": kid, "typ": "JWT"},
        {
            "sub": "11111111-1111-1111-1111-111111111111",
            "iss": f"{supa_url}/auth/v1",
            "exp": now + 300,
        },
    )
    with pytest.raises(Exception):
        verify_supabase_token(tampered)

    # Wrong issuer fails
    wrong_iss = _sign_es256(
        priv,
        {"alg": "ES256", "kid": kid, "typ": "JWT"},
        {
            "sub": "11111111-1111-1111-1111-111111111111",
            "iss": "https://attacker.supabase.co/auth/v1",
            "exp": now + 300,
        },
    )
    with pytest.raises(Exception):
        verify_supabase_token(wrong_iss)


def test_cross_user_data_isolation():
    uid_a = "aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa"
    uid_b = "bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb"
    user_a = AuthenticatedUser(user_id=uid_a, email="alice@example.com")
    user_b = AuthenticatedUser(user_id=uid_b, email="bob@example.com")

    active_user = {"current": user_a}
    app.dependency_overrides[get_current_user] = lambda: active_user["current"]

    try:
        # 1. Resume Engine profile isolation
        res_save = client.post(
            "/api/resume/save",
            json={"profile": {"personal": {"full_name": "Alice"}}, "filename": "alice_cv.json"},
        )
        assert res_save.status_code == 200

        assert "alice_cv.json" in client.get("/api/resume/profiles").json()["profiles"]

        active_user["current"] = user_b
        assert "alice_cv.json" not in client.get("/api/resume/profiles").json()["profiles"]
        assert client.get("/api/resume/profile/alice_cv.json").status_code == 404

        # 2. ALOA Radar watchlist isolation
        active_user["current"] = user_a
        wl_res = client.put(
            "/api/radar/watchlist",
            json={"user_name": "AliceSecret", "tech_stack": ["Rust", "Zig"]},
        )
        assert wl_res.status_code == 200
        assert client.get("/api/radar/watchlist").json()["watchlist"]["user_name"] == "AliceSecret"

        active_user["current"] = user_b
        assert client.get("/api/radar/watchlist").json()["watchlist"]["user_name"] != "AliceSecret"

        # 3. YouTube Notes download & history isolation (via Supabase DB & Private Storage layer)
        from backend.supabase_db import get_supabase_db
        active_user["current"] = user_a
        ns_a = safe_user_namespace(uid_a)
        storage_a = get_supabase_db().upload_private_pdf(
            user_a, f"{ns_a}/youtube-notes/alice.pdf", b"%PDF-1.4\nalice-only"
        )
        note_a = get_supabase_db().create_youtube_note(
            user_a,
            video_id="dQw4w9WgXcQ",
            video_url="https://youtu.be/dQw4w9WgXcQ",
            title="Alice Private Note",
            notes_markdown="# Alice Private Note",
            preferences={"source": "transcript"},
            word_count=3,
            pdf_filename="alice_secret_note.pdf",
            storage_path=storage_a,
        )
        assert client.get(f"/api/youtube-notes/download/{note_a['id']}").status_code == 200
        assert client.get("/api/youtube-notes/download/alice_secret_note.pdf").status_code == 200

        active_user["current"] = user_b
        assert client.get(f"/api/youtube-notes/download/{note_a['id']}").status_code == 404
        assert client.get("/api/youtube-notes/download/alice_secret_note.pdf").status_code == 404
        assert client.delete(f"/api/youtube-notes/{note_a['id']}").status_code == 404

        # 4. Auto-Deployer workspace ownership isolation
        alice_ws = "a" * 32
        _deploy_ws_owners[alice_ws] = uid_a
        assert client.delete(f"/api/auto-deployer/workspace/{alice_ws}").status_code == 403
        active_user["current"] = user_a
        assert client.delete(f"/api/auto-deployer/workspace/{alice_ws}").status_code == 200

        # 5. Cloud Healer session ownership isolation
        _cloud_agents["ch_alice_test"] = object()  # type: ignore[assignment]
        _cloud_meta["ch_alice_test"] = {"folder": "."}
        _cloud_owners["ch_alice_test"] = uid_a

        active_user["current"] = user_b
        assert client.post(
            "/api/cloud-healer/chat",
            json={"session_id": "ch_alice_test", "message": "hi"},
        ).status_code == 403
        assert client.delete("/api/cloud-healer/session/ch_alice_test").status_code == 403

    finally:
        app.dependency_overrides.clear()
        _cloud_agents.pop("ch_alice_test", None)
        _cloud_meta.pop("ch_alice_test", None)
        _cloud_owners.pop("ch_alice_test", None)
        _deploy_ws_owners.pop("a" * 32, None)
        for root in (
            os.path.join(RESUME_PROFILES_DIR, safe_user_namespace(uid_a)),
            os.path.join(RESUME_PROFILES_DIR, safe_user_namespace(uid_b)),
            os.path.join(RADAR_CACHE_DIR, "users", safe_user_namespace(uid_a)),
            os.path.join(RADAR_CACHE_DIR, "users", safe_user_namespace(uid_b)),
            os.path.join(NOTES_DIR, safe_user_namespace(uid_a)),
            os.path.join(NOTES_DIR, safe_user_namespace(uid_b)),
        ):
            shutil.rmtree(root, ignore_errors=True)


def test_device_manager_cross_user_isolation():
    class DummyWS:
        def __init__(self):
            self.sent = []

        async def send_json(self, data):
            self.sent.append(data)

    async def _run():
        dm = DeviceManager()
        ws = DummyWS()
        agent_id, code = await dm.register_agent(ws, {"hostname": "Alice-Laptop"})

        res = await dm.pair_session("sess_shared_guess", code, user_id="user_a")
        assert res["success"] is True
        assert res["agent_id"] == agent_id

        # Owner can read & dispatch
        assert dm.get_agent_for_session("sess_shared_guess", user_id="user_a") is not None

        # Foreign user OR unauthenticated lookup is rejected
        assert dm.get_agent_for_session("sess_shared_guess", user_id="user_b") is None
        assert dm.get_agent_for_session("sess_shared_guess", user_id=None) is None

        denied = await dm.dispatch_action(
            "sess_shared_guess", "GET_SYSTEM_METRICS", {}, user_id="user_b"
        )
        assert denied["success"] is False
        assert "Forbidden" in denied["error"]

        # Another user cannot overwrite Alice's bound session_id even with a new pairing code
        _, code2 = await dm.register_agent(ws, {"hostname": "Bob-Laptop"})
        hijack = await dm.pair_session("sess_shared_guess", code2, user_id="user_b")
        assert hijack["success"] is False
        assert "Forbidden" in hijack["error"]

    asyncio.run(_run())
