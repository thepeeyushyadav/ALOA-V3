"""
ALOA V3 — Exam Pilot (Feature 5) Test Suite
Tests:
  1. Multi-word phrase, code symbol, and option-letter fallback coordinate matching
  2. Next / Save & Next navigation button detection (prefers bottom action bar over top link)
  3. Quiz-finished & final-question detection helpers
  4. ExamPilotController start/status/stop and auto-complete lifecycle with mocked screen + Vision
  5. FastAPI /api/exam-pilot/* endpoints and cloud-mode 403 guard
"""

import os
import sys
import time
import numpy as np
from fastapi.testclient import TestClient

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, PROJECT_ROOT)

from features.feature_5 import core as f5_core
from aloa_agent import actions
from backend.server import app

client = TestClient(app)


def test_find_coordinates_phrase_and_letter_fallback():
    ocr = {
        "text": ["Q1:", "The", "CPU", "runs", "A)", "The", "stack", "grows", "down", "B)", "Heap", "Save", "&", "Next"],
        "left": [10, 40, 75, 115, 20, 50, 90, 140, 190, 20, 50, 700, 745, 765],
        "top":  [10, 10, 10, 10,  80, 80, 80, 80,  80,  140, 140, 500, 500, 500],
        "width": [25, 25, 30, 35, 20, 25, 35, 40,  40,  20,  35,  40,  15,  40],
        "height": [20] * 14,
    }
    # Must select option A at y=80, NOT question word "The" at y=10
    coords = f5_core.find_coordinates_of_text("The stack grows down", ocr)
    assert coords is not None and coords[1] == 90

    # Option letter fallback if option text was distorted
    letter_coords = f5_core.find_coordinates_of_text("completely garbled text", ocr, option_letter="B")
    assert letter_coords == (30, 150)

    # Next / Save & Next button detection (midpoint between Save (720) and Next (785))
    next_coords = f5_core.find_next_button_coords(ocr)
    assert next_coords is not None
    assert 720 <= next_coords[0] <= 785 and next_coords[1] == 510


def test_code_option_and_bottom_next_disambiguation():
    """Verify code options match exact row over lookalike options, and bottom Next beats top-bar Next."""
    ocr = {
        "text": [
            "1", "/", "30", "Next", ">",
            "How", "can", "you", "print", "the", "result", "of", "6", "divided", "by", "2?",
            "System.out.println(6", "/", "2);",
            "div(6,", "2);",
            "System.out.println(div(6,", "2));",
            "None", "of", "the", "above",
            "Submit", "Next",
        ],
        "left": [
            860, 880, 900, 950, 990,
            20, 60, 95, 130, 175, 210, 260, 285, 305, 360, 385,
            560, 710, 725,
            560, 610,
            560, 730,
            560, 610, 635, 670,
            800, 920,
        ],
        "top": [
            15, 15, 15, 15, 15,
            80, 80, 80, 80, 80, 80, 80, 80, 80, 80, 80,
            150, 150, 150,
            210, 210,
            270, 270,
            330, 330, 330, 330,
            465, 465,
        ],
        "width": [25] * 29,
        "height": [20] * 29,
    }
    ans_coords = f5_core.find_coordinates_of_text("System.out.println(6 / 2);", ocr)
    assert ans_coords is not None
    # Row y=150 -> center 160 (NOT lookalike row y=270 or question row y=80)
    assert ans_coords[1] == 160

    # Bottom-right [Next] (y=465 -> center 475) must beat top-bar Next (y=15 -> center 25)
    next_coords = f5_core.find_next_button_coords(ocr)
    assert next_coords is not None
    assert next_coords[1] == 475


def test_quiz_completion_detection_helpers():
    assert f5_core.parse_progress_is_last("30 / 30") is True
    assert f5_core.parse_progress_is_last("1 / 30") is False
    assert f5_core.parse_progress_is_last("Question 10 of 10") is True

    assert f5_core.detect_completion_from_text("Quiz Completed! Your score is 28/30") == "quiz_finished"
    assert f5_core.detect_completion_from_text("Are you sure you want to submit?") == "submit_confirmation"
    assert f5_core.detect_completion_from_text("How can you print 6 / 2?") is None

    parsed = f5_core._parse_ai_json('{"has_mcq": true, "screen_type": "quiz_finished"}')
    assert parsed["has_mcq"] is False


def test_exam_pilot_controller_start_and_stop(monkeypatch):
    ctrl = actions._ExamPilotController()
    res = ctrl.start(countdown_sec=3, step_delay_sec=1.0, auto_click=False, auto_next=False)
    assert res["success"] is True
    assert res["status"]["running"] is True
    assert res["status"]["phase"] == "countdown"

    stopped = ctrl.stop("Test stop")
    assert stopped["success"] is True
    assert stopped["status"]["running"] is False
    assert stopped["status"]["phase"] == "stopped"


def test_exam_pilot_controller_auto_clicks_and_stops_on_quiz_end(monkeypatch):
    import pyautogui

    clicks = []
    monkeypatch.setattr(pyautogui, "moveTo", lambda x, y, duration=0: None)
    monkeypatch.setattr(pyautogui, "click", lambda: clicks.append(True))

    frames_seen = {"count": 0}

    def fake_capture_frame():
        frames_seen["count"] += 1
        img = np.full((100, 100), 240 if frames_seen["count"] == 1 else 210, dtype=np.uint8)
        bgr = np.dstack([img, img, img])
        return {
            "bgr": bgr,
            "gray": img,
            "png_bytes": b"fake",
            "width": 1000,
            "height": 500,
            "mon_left": 0,
            "mon_top": 0,
            "screen_w": 1000,
            "screen_h": 500,
        }

    def fake_vision(buf, mime_type="image/png"):
        if frames_seen["count"] == 1:
            return {
                "has_mcq": True,
                "screen_type": "mcq",
                "question_summary": "print result of 6 divided by 2",
                "question_progress": "1 / 30",
                "is_last_question": False,
                "correct_option_text": "System.out.println(6 / 2);",
                "option_letter": "A",
                "confidence": "High",
                "reason": "Option A prints 6 divided by 2 in Java.",
                "answer_point": [550, 300],
                "next_point": [930, 950],
            }
        return {
            "has_mcq": False,
            "screen_type": "quiz_finished",
            "reason": "Score summary screen detected.",
        }

    monkeypatch.setattr(f5_core, "capture_screen_frame", fake_capture_frame)
    monkeypatch.setattr(f5_core, "analyze_screen_with_vision", fake_vision)

    ctrl = actions._ExamPilotController()
    ctrl.start(countdown_sec=0, step_delay_sec=0.1, auto_click=True, auto_next=True)

    # Wait up to 4 seconds for controller to solve Q1 and stop upon seeing quiz_finished
    deadline = time.time() + 4.0
    while time.time() < deadline:
        snap = ctrl.snapshot()
        if not snap["running"] and snap["phase"] == "completed":
            break
        time.sleep(0.05)

    snap = ctrl.snapshot()
    assert snap["phase"] == "completed"
    assert snap["running"] is False
    assert snap["solved_count"] == 1
    assert snap["latest_answer"]["correct_option_text"] == "System.out.println(6 / 2);"
    assert snap["latest_answer"]["next_clicked"] is True
    assert len(clicks) == 2  # Option click + Next click


def test_exam_pilot_api_endpoints_and_cloud_guard(monkeypatch):
    # Cloud mode without paired session_id must return 403 for start/stop
    monkeypatch.setenv("ALOA_CLOUD_MODE", "true")
    r_start = client.post("/api/exam-pilot/start", json={"countdown_sec": 5})
    assert r_start.status_code == 403

    r_status = client.get("/api/exam-pilot/status")
    assert r_status.status_code == 200
    assert r_status.json()["cloud_unpaired"] is True

    # Local mode start/status/stop
    monkeypatch.delenv("ALOA_CLOUD_MODE", raising=False)
    monkeypatch.delenv("RENDER", raising=False)
    if sys.platform == "win32":
        st = client.post("/api/exam-pilot/start", json={"countdown_sec": 5, "auto_click": False, "auto_next": False})
        assert st.status_code == 200
        assert st.json()["status"]["running"] is True

        sp = client.post("/api/exam-pilot/stop", json={})
        assert sp.status_code == 200
        assert sp.json()["status"]["running"] is False


def test_exam_pilot_solve_screen_cloud_guard_and_vision_proxy(monkeypatch):
    import base64
    from backend.device_manager import device_manager

    monkeypatch.setenv("ALOA_CLOUD_MODE", "true")
    sample_b64 = base64.b64encode(b"fake-jpeg-bytes").decode("ascii")

    # Rejects unauthenticated/unregistered callers in cloud mode
    r_denied = client.post("/api/exam-pilot/solve-screen", json={"image_b64": sample_b64})
    assert r_denied.status_code == 403

    # Register fake active companion agent
    device_manager.active_agents["agent_test_f5"] = object()
    try:
        # Unsupported MIME must fail with 400
        r_bad_mime = client.post(
            "/api/exam-pilot/solve-screen",
            json={"agent_id": "agent_test_f5", "image_b64": sample_b64, "image_mime": "image/bmp"},
        )
        assert r_bad_mime.status_code == 400

        monkeypatch.setattr(
            f5_core,
            "analyze_screen_with_vision",
            lambda buf, mime_type="image/jpeg": {
                "has_mcq": True,
                "screen_type": "mcq",
                "correct_option_text": "System.out.println(6 / 2);",
                "option_letter": "A",
                "confidence": "High",
                "reason": "Cloud proxy verified.",
                "answer_point": [550, 290],
                "next_point": [930, 960],
            },
        )
        r_ok = client.post(
            "/api/exam-pilot/solve-screen",
            json={"agent_id": "agent_test_f5", "image_b64": sample_b64, "image_mime": "image/jpeg"},
        )
        assert r_ok.status_code == 200
        payload = r_ok.json()
        assert payload["success"] is True
        assert payload["answer"]["option_letter"] == "A"
    finally:
        device_manager.active_agents.pop("agent_test_f5", None)


def test_companion_remote_api_fallback_without_local_keys(monkeypatch):
    from aloa_agent.client import _ws_url_to_http_base

    assert _ws_url_to_http_base("wss://api.aloav3.com/ws/agent") == "https://api.aloav3.com"
    assert _ws_url_to_http_base("ws://localhost:8000/ws/agent") == "http://localhost:8000"

    monkeypatch.setattr(f5_core, "has_local_ai_keys", lambda: False)
    ctrl = actions._ExamPilotController()
    called = {}

    def fake_remote(remote_cfg, img_bytes, image_mime="image/jpeg", ocr_text=None):
        called["cfg"] = remote_cfg
        called["bytes"] = img_bytes
        called["mime"] = image_mime
        return {
            "has_mcq": True,
            "correct_option_text": "Option B",
            "option_letter": "B",
            "answer_point": [500, 400],
            "next_point": [900, 950],
        }

    monkeypatch.setattr(ctrl, "_solve_via_remote_api", fake_remote)

    img = np.full((60, 60), 230, dtype=np.uint8)
    frame = {
        "gray": img,
        "bgr": np.dstack([img, img, img]),
        "image_bytes": b"jpeg-payload",
        "image_mime": "image/jpeg",
    }
    res, _ = ctrl._analyze_frame(
        f5_core,
        frame,
        remote_cfg={"api_base_url": "https://api.aloav3.com", "agent_id": "agent_123"},
    )
    assert res["option_letter"] == "B"
    assert called["cfg"]["api_base_url"] == "https://api.aloav3.com"
    assert called["bytes"] == b"jpeg-payload"


def test_companion_client_routes_exam_pilot_concurrently(monkeypatch):
    import asyncio
    from aloa_agent.client import AgentClient

    sent = []

    class DummyWs:
        async def send(self, text):
            sent.append(text)

    ac = AgentClient("wss://api.aloav3.com/ws/agent", ui=None)
    ac.ws = DummyWs()
    ac.agent_id = "agent_xyz"

    captured = {}

    def fake_start(payload):
        captured["start_payload"] = payload
        return {"success": True, "status": {"running": True, "phase": "countdown"}}

    def fake_stop(payload):
        return {"success": True, "status": {"running": False, "phase": "stopped"}}

    monkeypatch.setattr("aloa_agent.client.handle_exam_pilot_start", fake_start)
    monkeypatch.setattr("aloa_agent.client.handle_exam_pilot_stop", fake_stop)

    async def _run():
        await ac._process_message({
            "type": "ACTION_DISPATCH",
            "request_id": "req_1",
            "action": "EXAM_PILOT_START",
            "payload": {"countdown_sec": 5},
        })
        await ac._process_message({
            "type": "ACTION_DISPATCH",
            "request_id": "req_2",
            "action": "EXAM_PILOT_STOP",
            "payload": {},
        })

    asyncio.run(_run())
    assert captured["start_payload"]["api_base_url"] == "https://api.aloav3.com"
    assert captured["start_payload"]["agent_id"] == "agent_xyz"
    assert len(sent) == 2

