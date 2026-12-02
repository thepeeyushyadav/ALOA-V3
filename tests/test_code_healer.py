"""
ALOA V3 — Code Healer (Feature 6) End-to-End Test Suite
Tests:
  1. Project detection (Python + Node Vite/dev scripts) & safe preloaded remote context
  2. False-positive suppression on INFO stderr vs real crash detection
  3. Python AST syntax validation on AI-generated patches + context refresh after apply
  4. Full API flow: /scan -> /run (crash) -> /fix (SSE diff) -> /apply (.bak + write) -> /run (pass)
  5. Freeform /chat returning diff directly when FIX_FILE + FIXED_CODE are emitted
"""

import json
import os
import sys
import tempfile
from fastapi.testclient import TestClient

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, PROJECT_ROOT)

from features.feature_6 import core as f6_core
from aloa_agent.actions import handle_code_healer_scan
from backend.server import app

client = TestClient(app)


def test_node_dev_script_and_stderr_noise_filtering():
    with tempfile.TemporaryDirectory() as tmp:
        pkg_path = os.path.join(tmp, "package.json")
        with open(pkg_path, "w", encoding="utf-8") as f:
            json.dump({"name": "demo", "scripts": {"dev": "vite"}}, f)

        files = f6_core.scan_source_files(tmp)
        ptype, dcmd = f6_core.detect_project_type(tmp)
        rcmd, _ = f6_core.auto_detect_run_command(tmp, files, ptype, dcmd)
        assert ptype == "node"
        assert rcmd == "npm run dev"

    # Harmless INFO/Uvicorn stderr must NOT falsely count as crash
    has_err, _ = f6_core.detect_errors_in_output("", "INFO:     Started server process [123]\nINFO:     Application startup complete.")
    assert has_err is False

    # Real traceback MUST count as error
    has_err_real, err_txt = f6_core.detect_errors_in_output("", "ZeroDivisionError: division by zero")
    assert has_err_real is True and "ZeroDivisionError" in err_txt


def test_remote_scan_bundles_file_contents_and_safe_context():
    with tempfile.TemporaryDirectory() as tmp:
        app_py = os.path.join(tmp, "app.py")
        with open(app_py, "w", encoding="utf-8") as f:
            f.write("print(10 / 0)\n")

        scan = handle_code_healer_scan({"folder": tmp})
        assert scan["success"] is True
        assert "app.py" in scan["source_files"]
        assert "print(10 / 0)" in scan["file_contents"]["app.py"]

        # Relative source_files + fake Windows/Linux root must NOT raise ValueError
        agent = f6_core.ALOAAgent(
            folder_path="C:\\FakeRemotePath\\demo",
            source_files=scan["source_files"],
            proj_type=scan["project_type"],
            run_command=scan["run_command"],
            preloaded_contents=scan["file_contents"],
        )
        assert "print(10 / 0)" in agent.project_context


def test_ast_validation_rejects_broken_python_fix():
    with tempfile.TemporaryDirectory() as tmp:
        buggy = os.path.join(tmp, "main.py")
        with open(buggy, "w", encoding="utf-8") as f:
            f.write("print(1)\n")
        agent = f6_core.ALOAAgent(tmp, [buggy], "python", "python main.py")

        bad_reply = "Here:\nFIX_FILE: main.py\nFIXED_CODE:\n```python\ndef broken(:\n    pass\n```"
        assert agent.parse_fix_from_response(bad_reply) == (None, None)

        good_reply = "Fixed:\nFIX_FILE: ./main.py\nFIXED_CODE:\n```python\nprint(2)\n```"
        fpath, fcode = agent.parse_fix_from_response(good_reply)
        assert fpath == "main.py"
        assert fcode == "print(2)\n"


def test_code_healer_full_scan_run_fix_apply_rerun(monkeypatch):
    with tempfile.TemporaryDirectory() as tmp:
        main_py = os.path.join(tmp, "main.py")
        with open(main_py, "w", encoding="utf-8") as f:
            f.write("x = 1 / 0\nprint(x)\n")

        # 1. Scan & load project
        r_scan = client.post("/api/code-healer/scan", json={"folder": tmp})
        assert r_scan.status_code == 200
        scan_data = r_scan.json()
        sid = scan_data["session_id"]
        assert scan_data["project_type"] == "python"
        assert "main.py" in scan_data["run_command"]

        # 2. Run project -> expects error_found SSE event
        r_run_1 = client.post(
            "/api/code-healer/run",
            json={"folder": tmp, "run_command": scan_data["run_command"], "session_id": sid},
        )
        assert r_run_1.status_code == 200
        assert "error_found" in r_run_1.text
        assert "ZeroDivisionError" in r_run_1.text

        # 3. Mock AI fix reply -> /fix must yield diff
        monkeypatch.setattr(
            f6_core.ALOAAgent,
            "send_message",
            lambda self, msg, purpose="chat": (
                "Division by zero in main.py.\n"
                "FIX_FILE: main.py\n"
                "FIXED_CODE:\n```python\nx = 10 / 2\nprint(int(x))\n```"
            ),
        )
        r_fix = client.post(
            "/api/code-healer/fix",
            json={"folder": tmp, "error_text": "ZeroDivisionError: division by zero", "session_id": sid},
        )
        assert r_fix.status_code == 200
        assert '"type": "fix_ready"' in r_fix.text
        assert '"fix_file": "main.py"' in r_fix.text

        # 4. Also test /chat returning parsed fix_ready directly
        r_chat = client.post("/api/code-healer/chat", json={"session_id": sid, "message": "Find bugs"})
        assert r_chat.status_code == 200
        assert r_chat.json()["fix_ready"] is True
        assert r_chat.json()["fix_file"] == "main.py"

        # 5. Apply fix -> creates .bak and updates file + agent context
        r_apply = client.post("/api/code-healer/apply", json={"session_id": sid})
        assert r_apply.status_code == 200
        assert r_apply.json()["success"] is True
        assert os.path.exists(main_py + ".bak")

        # 6. Re-run -> passes cleanly!
        r_run_2 = client.post(
            "/api/code-healer/run",
            json={"folder": tmp, "run_command": scan_data["run_command"], "session_id": sid},
        )
        assert r_run_2.status_code == 200
        assert '"type": "success"' in r_run_2.text
        assert '"output": "5"' in r_run_2.text


def test_code_healer_list_dirs_local_and_cloud_guard(monkeypatch):
    with tempfile.TemporaryDirectory() as tmp:
        sub = os.path.join(tmp, "sample_proj")
        os.makedirs(sub, exist_ok=True)

        monkeypatch.delenv("ALOA_CLOUD_MODE", raising=False)
        monkeypatch.delenv("RENDER", raising=False)
        r_local = client.get("/api/code-healer/list-dirs", params={"path": tmp})
        assert r_local.status_code == 200
        data = r_local.json()
        assert data["current_path"] == os.path.abspath(tmp)
        assert any(d["name"] == "sample_proj" for d in data["dirs"])

    monkeypatch.setenv("ALOA_CLOUD_MODE", "true")
    r_cloud = client.get("/api/code-healer/list-dirs")
    assert r_cloud.status_code == 403
