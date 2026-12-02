"""
ALOA V3 — App Manager & Winget Resolution Test Suite
Tests:
  1. Canonical Winget ID resolution for Spotify, VS Code, Chrome, VLC, WhatsApp, Instagram
  2. Strict injection sanitization on app names and package IDs
  3. Accurate Winget return code handling (-1978335212 = failure, NOT already installed!)
  4. Backend parse_command extracts app_id & source properly
  5. Local SSE install endpoint reports errors honestly instead of faking success
"""

import os
import sys
import subprocess
import pytest
from fastapi.testclient import TestClient

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, PROJECT_ROOT)

from aloa_agent import actions
from backend.server import app, parse_command

client = TestClient(app)


def test_winget_resolution_common_apps():
    assert actions.resolve_winget_package("Spotify") == ("--id", "Spotify.Spotify", None)
    assert actions.resolve_winget_package("Visual Studio Code") == ("--id", "Microsoft.VisualStudioCode", None)
    assert actions.resolve_winget_package("VS Code") == ("--id", "Microsoft.VisualStudioCode", None)
    assert actions.resolve_winget_package("Google Chrome") == ("--id", "Google.Chrome", None)
    assert actions.resolve_winget_package("VLC media player") == ("--id", "VideoLAN.VLC", None)
    assert actions.resolve_winget_package("WhatsApp", source="msstore") == ("--id", "9NKSQGP7F2NH", "msstore")
    assert actions.resolve_winget_package("Instagram") == ("--id", "9NBLGGH5L9XT", "msstore")


def test_winget_query_sanitization_blocks_injection():
    assert actions.sanitize_app_query("VLC media player") == "VLC media player"
    assert actions.sanitize_app_query("Notepad++") == "Notepad++"

    for bad in ("Spotify & calc.exe", "app; whoami", "bad|pipe", "$(cmd)", "../secret"):
        with pytest.raises(ValueError):
            actions.sanitize_app_query(bad)


def test_winget_error_not_treated_as_already_installed(monkeypatch):
    def fake_run(cmd, **kwargs):
        return subprocess.CompletedProcess(
            args=cmd,
            returncode=-1978335212,  # No package found matching input criteria
            stdout="No package found matching input criteria.",
            stderr="",
        )

    monkeypatch.setattr(actions.subprocess, "run", fake_run)
    outcome = actions.run_winget_action("install", app_name="NonExistentAppXYZ")
    assert outcome["success"] is False
    assert outcome["already_installed"] is False
    assert "no matching" in outcome["error"].lower()


def test_parse_command_extracts_id_and_source():
    parsed = parse_command(
        'winget install "Spotify" -e --silent --accept-package-agreements --accept-source-agreements',
        "Install Spotify",
    )
    assert parsed["action"] == "install"
    assert parsed["app_name"] == "Spotify"
    assert parsed["app_id"] == "Spotify.Spotify"

    wa = parse_command(
        'winget install "WhatsApp" --source msstore -e --silent',
        "Install WhatsApp",
    )
    assert wa["app_id"] == "9NKSQGP7F2NH"
    assert wa["source"] == "msstore"


def test_execute_endpoint_reports_failure_honestly(monkeypatch):
    monkeypatch.delenv("ALOA_CLOUD_MODE", raising=False)
    monkeypatch.delenv("RENDER", raising=False)
    monkeypatch.setattr(
        "backend.server.run_winget_action",
        lambda *args, **kwargs: {
            "success": False,
            "already_installed": False,
            "return_code": -1978335212,
            "resolved_target": "FakeApp",
            "error": "No matching application package found in Winget.",
        },
    )
    if sys.platform != "win32":
        pytest.skip("Local Windows fallback test only runs on win32")

    res = client.post(
        "/api/app-manager/execute",
        json={
            "action": "install",
            "action_label": "Install",
            "app_name": "FakeApp",
            "command": 'winget install "FakeApp"',
        },
    )
    assert res.status_code == 200
    body = res.text
    assert '"type": "error"' in body
    assert "Installed successfully" not in body


def test_winget_list_precheck_and_hinglish_fallback(monkeypatch):
    """Verify already-installed pre-check short-circuits fast and multi-line/Hinglish commands parse cleanly."""
    calls = []

    def fake_run(cmd, **kwargs):
        calls.append(cmd)
        if cmd[1] == "list":
            return subprocess.CompletedProcess(
                args=cmd,
                returncode=0,
                stdout="Name    Id\n--------------------------\nVisual Studio Code Microsoft.VisualStudioCode 1.99.0 winget\n",
                stderr="",
            )
        raise AssertionError("Should not invoke winget install when winget list already confirms installation")

    monkeypatch.setattr(actions.subprocess, "run", fake_run)
    outcome = actions.run_winget_action("install", app_name="VS Code")
    assert outcome["success"] is True
    assert outcome["already_installed"] is True
    assert len(calls) == 1 and calls[0][1] == "list"

    parsed = parse_command("Thinking...\nHere is the command:\nwinget install \"Spotify\" -e --silent", "Install Spotify")
    assert parsed["action"] == "install"
    assert parsed["app_id"] == "Spotify.Spotify"

    hinglish = parse_command("Sure I can help with that.", "vlc download karo")
    assert hinglish["action"] == "install"
    assert hinglish["app_id"] == "VideoLAN.VLC"
