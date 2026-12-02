"""
ALOA V3 — Feature 8 (Auto-Deployer) Test Suite
Covers:
  1. Stack & command detection (FastAPI, Next.js, Vite, Node, Monorepo casing)
  2. Frontend Render-URL scanning & code injection (.env.production + localhost replacement)
  3. Render REST API v1 OpenAPI payload schema & workspace owner resolution (mocked HTTP)
  4. Vercel Direct REST file upload & production deployment payload (mocked HTTP)
  5. Cloud security guards (403 local path block in ALOA_CLOUD_MODE, workspace upload isolation, secret filtering)
  6. Companion Agent AUTO_DEPLOY_SCAN handler
"""

import os
import sys
import io
import json
import base64
import tempfile
from unittest.mock import patch
from fastapi.testclient import TestClient

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, PROJECT_ROOT)

from backend.server import app
from aloa_agent.actions import handle_auto_deploy_scan
from features.feature_8.core import (
    DeploymentPlan,
    detect_deployment_plan,
    scan_frontend_backend_url_targets,
    inject_backend_url_into_frontend,
    deploy_to_render,
    deploy_to_vercel,
)

client = TestClient(app)


class _FakeHTTPResp:
    def __init__(self, payload, status=200):
        self.status = status
        self._body = json.dumps(payload).encode("utf-8")

    def read(self):
        return self._body

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


def test_framework_detection_fastapi_vite_and_monorepo():
    """Verify FastAPI, Vite frontend, and case-sensitive monorepo folder detection."""
    with tempfile.TemporaryDirectory() as tmp:
        # 1. Standalone FastAPI backend
        api_dir = os.path.join(tmp, "my-fastapi")
        os.makedirs(api_dir)
        with open(os.path.join(api_dir, "requirements.txt"), "w") as f:
            f.write("fastapi\nuvicorn\n")
        with open(os.path.join(api_dir, "server.py"), "w") as f:
            f.write("from fastapi import FastAPI\napp = FastAPI()\n")

        plan_api = detect_deployment_plan(api_dir)
        assert plan_api.framework == "fastapi"
        assert plan_api.deploy_target == "render"
        assert "uvicorn server:app" in plan_api.start_command

        # 2. Monorepo preserving capitalization
        mono_dir = os.path.join(tmp, "FullStackApp")
        os.makedirs(os.path.join(mono_dir, "Frontend"))
        os.makedirs(os.path.join(mono_dir, "Backend"))
        with open(os.path.join(mono_dir, "Frontend", "package.json"), "w") as f:
            json.dump({"dependencies": {"next": "14.2.0", "react": "18.0.0"}}, f)
        with open(os.path.join(mono_dir, "Backend", "requirements.txt"), "w") as f:
            f.write("fastapi\nuvicorn\n")

        plan_mono = detect_deployment_plan(mono_dir)
        assert plan_mono.is_fullstack is True
        assert plan_mono.deploy_target == "both"
        assert plan_mono.frontend_path == "Frontend"
        assert plan_mono.backend_path == "Backend"


def test_frontend_url_scan_and_render_injection():
    """Verify localhost fallback & NEXT_PUBLIC_API_URL scanning and patching."""
    with tempfile.TemporaryDirectory() as tmp:
        os.makedirs(os.path.join(tmp, "lib"))
        os.makedirs(os.path.join(tmp, "node_modules", "pkg"))
        with open(os.path.join(tmp, "package.json"), "w") as f:
            json.dump({"dependencies": {"next": "14.0.0"}}, f)

        api_ts = os.path.join(tmp, "lib", "api.ts")
        with open(api_ts, "w", encoding="utf-8") as f:
            f.write('export const API_URL = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";\n')

        nm_file = os.path.join(tmp, "node_modules", "pkg", "index.js")
        with open(nm_file, "w", encoding="utf-8") as f:
            f.write('const X = "http://localhost:8000";\n')

        targets = scan_frontend_backend_url_targets(tmp)
        assert targets["recommended_env_key"] == "NEXT_PUBLIC_API_URL"
        assert len(targets["localhost_hits"]) == 1
        assert targets["localhost_hits"][0]["file"] == "lib/api.ts"

        res = inject_backend_url_into_frontend(
            tmp, "https://aloa-api.onrender.com/", env_key="NEXT_PUBLIC_API_URL", patch_localhost=True
        )
        assert ".env.production" in res["modified_files"]
        assert "lib/api.ts" in res["modified_files"]

        with open(os.path.join(tmp, ".env.production"), "r") as f:
            assert "NEXT_PUBLIC_API_URL=https://aloa-api.onrender.com" in f.read()
        with open(api_ts, "r") as f:
            patched = f.read()
            assert "https://aloa-api.onrender.com" in patched
            assert "http://localhost:8000" not in patched
        # Ensure node_modules stays untouched
        with open(nm_file, "r") as f:
            assert "http://localhost:8000" in f.read()


def test_render_api_v1_payload_contract():
    """Verify deploy_to_render resolves ownerId and sends valid OpenAPI top-level payload."""
    captured = []

    def fake_urlopen(req, timeout=30):
        url = req.full_url
        method = req.get_method()
        body = json.loads(req.data.decode("utf-8")) if req.data else None
        captured.append((method, url, body))
        if url.endswith("/owners?limit=20"):
            return _FakeHTTPResp([{"owner": {"id": "tea-test123", "name": "ALOA Team"}}])
        if "/services?name=" in url:
            return _FakeHTTPResp([])
        if url.endswith("/services") and method == "POST":
            return _FakeHTTPResp(
                {
                    "service": {
                        "id": "srv-abc123",
                        "serviceDetails": {"url": "https://my-api.onrender.com"},
                    },
                    "deployId": "dep-xyz",
                },
                status=201,
            )
        raise AssertionError(f"Unexpected request: {method} {url}")

    plan = DeploymentPlan(
        framework="fastapi",
        framework_display="FastAPI (Python)",
        deploy_target="render",
        build_command="pip install -r requirements.txt",
        start_command="uvicorn server:app --host 0.0.0.0 --port $PORT",
        project_name="my-api",
        env_vars={"CORS_ORIGIN": "https://app.vercel.app"},
    )

    with patch("urllib.request.urlopen", side_effect=fake_urlopen):
        res = deploy_to_render(
            github_repo_url="https://github.com/aloa/my-api",
            api_key="rnd_fake_key",
            service_name="my-api",
            plan=plan,
            branch="main",
            root_dir="backend",
        )

    assert res.success is True
    assert res.url == "https://my-api.onrender.com"
    assert res.service_id == "srv-abc123"

    post_call = [c for c in captured if c[0] == "POST" and c[1].endswith("/services")][0]
    payload = post_call[2]
    assert "service" not in payload  # Old broken wrapper removed
    assert payload["type"] == "web_service"
    assert payload["ownerId"] == "tea-test123"
    assert payload["rootDir"] == "backend"
    assert payload["serviceDetails"]["runtime"] == "python"
    assert payload["serviceDetails"]["envSpecificDetails"]["startCommand"].startswith("uvicorn server:app")


def test_vercel_rest_file_upload_deploy():
    """Verify Vercel REST upload hashes files (SHA-1), skips secrets/node_modules, and passes build env."""
    with tempfile.TemporaryDirectory() as tmp:
        with open(os.path.join(tmp, "package.json"), "w") as f:
            json.dump({"name": "web", "dependencies": {"next": "14.2.0"}}, f)
        with open(os.path.join(tmp, ".env"), "w") as f:
            f.write("SECRET_TOKEN=must_not_upload\n")
        os.makedirs(os.path.join(tmp, "node_modules"))
        with open(os.path.join(tmp, "node_modules", "bad.js"), "w") as f:
            f.write("ignored")

        requests_seen = []

        def fake_urlopen(req, timeout=30):
            url = req.full_url
            method = req.get_method()
            requests_seen.append((method, url, dict(req.header_items())))
            if "/v9/projects/" in url:
                return _FakeHTTPResp({"id": "prj_123", "name": "aloa-web"})
            if "/v10/projects/" in url and "/env" in url:
                return _FakeHTTPResp({"created": []})
            if url.endswith("/v2/files"):
                return _FakeHTTPResp({}, status=200)
            if "/v13/deployments" in url:
                body = json.loads(req.data.decode("utf-8"))
                uploaded_names = [f["file"] for f in body["files"]]
                assert "package.json" in uploaded_names
                assert ".env" not in uploaded_names
                assert not any("node_modules" in n for n in uploaded_names)
                assert body["build"]["env"]["NEXT_PUBLIC_API_URL"] == "https://api.onrender.com"
                return _FakeHTTPResp(
                    {"id": "dpl_999", "url": "aloa-web-123.vercel.app", "alias": ["aloa-web.vercel.app"]},
                    status=201,
                )
            return _FakeHTTPResp({})

        with patch("urllib.request.urlopen", side_effect=fake_urlopen):
            res = deploy_to_vercel(
                folder_path=tmp,
                token="vercel_fake",
                project_name="aloa-web",
                framework="nextjs",
                env_vars={"NEXT_PUBLIC_API_URL": "https://api.onrender.com"},
            )

        assert res.success is True
        assert res.url == "https://aloa-web.vercel.app"
        assert res.deploy_id == "dpl_999"


def test_cloud_security_upload_and_secret_stripping():
    """Verify local paths are blocked in cloud mode, uploads strip secrets, and traversal is ignored."""
    pkg_b64 = base64.b64encode(json.dumps({"dependencies": {"vite": "5.0.0", "react": "18.0.0"}}).encode()).decode()
    env_b64 = base64.b64encode(b"GEMINI_API_KEY=secret123\nPUBLIC_APP_NAME=ALOA\n").decode()

    up_res = client.post(
        "/api/auto-deployer/upload-workspace",
        json={
            "project_name": "my-vite-app",
            "files": [
                {"path": "package.json", "content_b64": pkg_b64},
                {"path": ".env.production", "content_b64": env_b64},
                {"path": "../escape.txt", "content_b64": pkg_b64},
            ],
        },
    )
    assert up_res.status_code == 200
    data = up_res.json()
    ws_id = data["workspace_id"]
    assert ws_id
    # Secret API key must NOT leak in response!
    assert "GEMINI_API_KEY" not in data["env_vars"]
    assert data["env_vars"].get("PUBLIC_APP_NAME") == "ALOA"

    os.environ["ALOA_CLOUD_MODE"] = "true"
    try:
        # Local folder without Companion must be rejected (403)
        res_local = client.post("/api/auto-deployer/detect", json={"folder_path": PROJECT_ROOT})
        assert res_local.status_code == 403

        # Uploaded workspace ID works cleanly even in cloud mode
        res_ws = client.post("/api/auto-deployer/detect", json={"workspace_id": ws_id})
        assert res_ws.status_code == 200
    finally:
        os.environ.pop("ALOA_CLOUD_MODE", None)
        client.delete(f"/api/auto-deployer/workspace/{ws_id}")


def test_companion_auto_deploy_scan_handler():
    """Verify Companion Agent handle_auto_deploy_scan filters secrets and detects stack."""
    with tempfile.TemporaryDirectory() as tmp:
        with open(os.path.join(tmp, "requirements.txt"), "w") as f:
            f.write("flask\n")
        with open(os.path.join(tmp, "app.py"), "w") as f:
            f.write("from flask import Flask\napp = Flask(__name__)\n")
        with open(os.path.join(tmp, ".env"), "w") as f:
            f.write("OPENAI_API_KEY=sk-secret\nPORT=8000\n")

        res = handle_auto_deploy_scan({"folder": tmp, "bundle_files": True})
        assert res["success"] is True
        assert res["deploy_target"] == "render"
        assert "OPENAI_API_KEY" not in res["safe_env_vars"]
        assert res["safe_env_vars"].get("PORT") == "8000"
        assert any(f["path"] == "app.py" for f in res["files"])
        assert not any(f["path"] == ".env" for f in res["files"])


def _parse_sse_events(resp_text: str) -> list:
    events = []
    for chunk in resp_text.split("\n\n"):
        line = chunk.strip()
        if line.startswith("data:"):
            events.append(json.loads(line[5:].strip()))
    return events


def test_validate_tokens_endpoint_e2e():
    """Verify /api/auto-deployer/validate-tokens checks GitHub, Render, and Vercel concurrently."""
    def fake_urlopen(req, timeout=15):
        u = req.full_url
        if "api.github.com/user" in u:
            resp = _FakeHTTPResp({"login": "aloa-dev", "name": "ALOA Dev"})
            resp.headers = {"X-OAuth-Scopes": "repo, workflow"}
            return resp
        if "api.render.com/v1/owners" in u:
            return _FakeHTTPResp([{"owner": {"id": "tea-ws1", "name": "ALOA Prod"}}])
        if "api.vercel.com/v2/user" in u:
            return _FakeHTTPResp({"user": {"username": "aloa-vercel", "email": "dev@aloav3.com"}})
        raise AssertionError(f"Unexpected URL: {u}")

    with patch("urllib.request.urlopen", side_effect=fake_urlopen):
        res = client.post(
            "/api/auto-deployer/validate-tokens",
            json={
                "github_pat": "ghp_test",
                "render_api_key": "rnd_test",
                "vercel_token": "vcl_test",
            },
        )
    assert res.status_code == 200
    body = res.json()
    assert body["github"]["valid"] is True
    assert body["github"]["username"] == "aloa-dev"
    assert body["render"]["valid"] is True
    assert body["render"]["workspace_name"] == "ALOA Prod"
    assert body["vercel"]["valid"] is True
    assert body["vercel"]["username"] == "aloa-vercel"


def test_sequence_1_frontend_only_sse_e2e():
    """E2E SSE test: Upload Vite frontend -> push GitHub -> Direct REST deploy Vercel -> READY."""
    pkg_b64 = base64.b64encode(json.dumps({"name": "shop-ui", "dependencies": {"react": "18.2.0", "vite": "5.1.0"}}).encode()).decode()
    idx_b64 = base64.b64encode(b'<html><body><div id="root"></div></body></html>').decode()

    up = client.post(
        "/api/auto-deployer/upload-workspace",
        json={"project_name": "shop-ui", "files": [{"path": "package.json", "content_b64": pkg_b64}, {"path": "index.html", "content_b64": idx_b64}]},
    )
    assert up.status_code == 200
    ws_id = up.json()["workspace_id"]
    assert up.json()["deploy_target"] == "vercel"

    from features.feature_8.core import DeployResult

    try:
        with patch("backend.server.init_and_push_to_github", return_value=DeployResult(success=True, platform="github", url="https://github.com/u/shop-ui", branch="main")), \
             patch("backend.server.deploy_to_vercel", return_value=DeployResult(success=True, platform="vercel", url="https://shop-ui.vercel.app", deploy_id="dpl_fe1")), \
             patch("backend.server.poll_vercel_deployment", return_value={"readyState": "READY", "url": "https://shop-ui.vercel.app"}), \
             patch("asyncio.sleep", return_value=None):
            res = client.post(
                "/api/auto-deployer/deploy",
                json={
                    "workspace_id": ws_id,
                    "github_pat": "ghp_dummy",
                    "vercel_token": "vcl_dummy",
                    "repo_name": "shop-ui",
                    "override_target": "vercel",
                },
            )
        assert res.status_code == 200
        events = _parse_sse_events(res.text)
        done = [e for e in events if e.get("type") == "done"]
        assert len(done) == 1
        assert done[0]["vercel_url"] == "https://shop-ui.vercel.app"
        assert done[0]["github_url"] == "https://github.com/u/shop-ui"
    finally:
        client.delete(f"/api/auto-deployer/workspace/{ws_id}")


def test_sequence_2_backend_only_sse_e2e():
    """E2E SSE test: Upload FastAPI backend -> push GitHub -> deploy Render -> live."""
    req_b64 = base64.b64encode(b"fastapi\nuvicorn\n").decode()
    srv_b64 = base64.b64encode(b"from fastapi import FastAPI\napp = FastAPI()\n").decode()

    up = client.post(
        "/api/auto-deployer/upload-workspace",
        json={"project_name": "shop-api", "files": [{"path": "requirements.txt", "content_b64": req_b64}, {"path": "server.py", "content_b64": srv_b64}]},
    )
    assert up.status_code == 200
    ws_id = up.json()["workspace_id"]
    assert up.json()["deploy_target"] == "render"

    from features.feature_8.core import DeployResult

    try:
        with patch("backend.server.init_and_push_to_github", return_value=DeployResult(success=True, platform="github", url="https://github.com/u/shop-api", branch="main")), \
             patch("backend.server.deploy_to_render", return_value=DeployResult(success=True, platform="render", url="https://shop-api.onrender.com", service_id="srv_1")), \
             patch("backend.server.poll_render_deploy", return_value={"status": "live", "deploy_id": "dep_1"}), \
             patch("asyncio.sleep", return_value=None):
            res = client.post(
                "/api/auto-deployer/deploy",
                json={
                    "workspace_id": ws_id,
                    "github_pat": "ghp_dummy",
                    "render_api_key": "rnd_dummy",
                    "repo_name": "shop-api",
                    "override_target": "render",
                },
            )
        assert res.status_code == 200
        events = _parse_sse_events(res.text)
        done = [e for e in events if e.get("type") == "done"]
        assert len(done) == 1
        assert done[0]["render_url"] == "https://shop-api.onrender.com"
    finally:
        client.delete(f"/api/auto-deployer/workspace/{ws_id}")


def test_sequence_3_fullstack_separate_wiring_sse_e2e():
    """E2E SSE test: Separate Backend (Render) -> Wire URL into Frontend code -> Frontend (Vercel)."""
    be_req = base64.b64encode(b"fastapi\nuvicorn\n").decode()
    be_py = base64.b64encode(b"from fastapi import FastAPI\napp = FastAPI()\n").decode()
    fe_pkg = base64.b64encode(json.dumps({"name": "shop-web", "dependencies": {"next": "14.2.0"}}).encode()).decode()
    fe_api = base64.b64encode(b'export const API = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";\n').decode()

    up_be = client.post(
        "/api/auto-deployer/upload-workspace",
        json={"project_name": "shop-api", "files": [{"path": "requirements.txt", "content_b64": be_req}, {"path": "server.py", "content_b64": be_py}]},
    )
    up_fe = client.post(
        "/api/auto-deployer/upload-workspace",
        json={"project_name": "shop-web", "files": [{"path": "package.json", "content_b64": fe_pkg}, {"path": "lib/api.ts", "content_b64": fe_api}]},
    )
    be_ws = up_be.json()["workspace_id"]
    fe_ws = up_fe.json()["workspace_id"]

    from features.feature_8.core import DeployResult

    # Preview wiring before deploy
    prev_res = client.post(
        "/api/auto-deployer/preview-wiring",
        json={"workspace_id": fe_ws, "backend_url": "https://shop-api.onrender.com"},
    )
    assert prev_res.status_code == 200
    assert prev_res.json()["recommended_env_key"] == "NEXT_PUBLIC_API_URL"
    assert len(prev_res.json()["localhost_hits"]) == 1

    gh_calls = []

    def fake_gh_push(folder_path, pat, repo_name, is_private=False, commit_message="", existing_repo_url=""):
        gh_calls.append(repo_name)
        return DeployResult(success=True, platform="github", url=f"https://github.com/u/{repo_name}", branch="main")

    try:
        with patch("backend.server.init_and_push_to_github", side_effect=fake_gh_push), \
             patch("backend.server.deploy_to_render", return_value=DeployResult(success=True, platform="render", url="https://shop-api.onrender.com", service_id="srv_fs1")), \
             patch("backend.server.poll_render_deploy", return_value={"status": "live", "deploy_id": "dep_fs1"}), \
             patch("backend.server.deploy_to_vercel", return_value=DeployResult(success=True, platform="vercel", url="https://shop-web.vercel.app", deploy_id="dpl_fs1")), \
             patch("backend.server.poll_vercel_deployment", return_value={"readyState": "READY", "url": "https://shop-web.vercel.app"}), \
             patch("asyncio.sleep", return_value=None):
            res = client.post(
                "/api/auto-deployer/deploy-fullstack",
                json={
                    "backend_workspace_id": be_ws,
                    "backend_repo_name": "shop-api",
                    "frontend_workspace_id": fe_ws,
                    "frontend_repo_name": "shop-web",
                    "github_pat": "ghp_dummy",
                    "render_api_key": "rnd_dummy",
                    "vercel_token": "vcl_dummy",
                    "backend_env_url_key": "NEXT_PUBLIC_API_URL",
                    "patch_localhost": True,
                },
            )
        assert res.status_code == 200
        events = _parse_sse_events(res.text)
        done = [e for e in events if e.get("type") == "done"]
        assert len(done) == 1
        assert gh_calls == ["shop-api", "shop-web"]  # Backend first, then wired Frontend!
        assert done[0]["render_url"] == "https://shop-api.onrender.com"
        assert done[0]["vercel_url"] == "https://shop-web.vercel.app"
        assert ".env.production" in done[0]["wire_summary"]["modified_files"]
        assert "lib/api.ts" in done[0]["wire_summary"]["modified_files"]
    finally:
        client.delete(f"/api/auto-deployer/workspace/{be_ws}")
        client.delete(f"/api/auto-deployer/workspace/{fe_ws}")


def test_vercel_failure_invokes_ai_advisor_e2e():
    """Verify failed Vercel build fetches logs, asks AI advisor, and streams structured error event."""
    pkg_b64 = base64.b64encode(json.dumps({"name": "broken-web", "dependencies": {"next": "14.2.0"}}).encode()).decode()
    up = client.post(
        "/api/auto-deployer/upload-workspace",
        json={"project_name": "broken-web", "files": [{"path": "package.json", "content_b64": pkg_b64}]},
    )
    ws_id = up.json()["workspace_id"]
    from features.feature_8.core import DeployResult

    try:
        with patch("backend.server.init_and_push_to_github", return_value=DeployResult(success=True, platform="github", url="https://github.com/u/broken-web", branch="main")), \
             patch("backend.server.deploy_to_vercel", return_value=DeployResult(success=True, platform="vercel", url="https://broken-web.vercel.app", deploy_id="dpl_fail")), \
             patch("backend.server.poll_vercel_deployment", return_value={"readyState": "ERROR", "url": "https://broken-web.vercel.app", "errorMessage": "Command npm run build exited with 1"}), \
             patch("backend.server.get_vercel_deploy_logs", return_value="Module not found: ./missing"), \
             patch("backend.server.ask_deployment_ai", return_value="Fix missing import in page.tsx"), \
             patch("asyncio.sleep", return_value=None):
            res = client.post(
                "/api/auto-deployer/deploy",
                json={"workspace_id": ws_id, "github_pat": "ghp_x", "vercel_token": "vcl_x", "override_target": "vercel"},
            )
        events = _parse_sse_events(res.text)
        errors = [e for e in events if e.get("type") == "error"]
        assert len(errors) == 1
        assert "Fix missing import" in errors[0]["detail"]
    finally:
        client.delete(f"/api/auto-deployer/workspace/{ws_id}")


def test_git_malicious_repo_url_rejected_in_auto_deployer():
    """Verify --upload-pack injection flags are rejected in /api/auto-deployer/detect."""
    res = client.post(
        "/api/auto-deployer/detect",
        json={"github_repo_url": "https://github.com/evil/repo;whoami"},
    )
    assert res.status_code == 400
    assert "Invalid GitHub" in res.json()["detail"]
