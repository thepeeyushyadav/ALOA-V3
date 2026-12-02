"""
ALOA V3 — YouTube Notes & PDF Generator Test Suite
Tests:
  1. render_notes_pdf handles long multi-line titles, H2/H3/H4 headings, **bold**, `inline code`,
     fenced code blocks, nested bullets, numbered steps, horizontal rules, and ultra-long URLs
  2. Output file has valid %PDF- magic header and non-trivial size
  3. /api/youtube-notes/generate streams valid SSE events and downloadable PDF via /api/youtube-notes/download
"""

import json
import os
import sys
import tempfile
from fastapi.testclient import TestClient

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, PROJECT_ROOT)

from features.feature_4.core import render_notes_pdf
from backend.server import app, NOTES_DIR, NOTES_HISTORY_FILE

client = TestClient(app)


def test_render_notes_pdf_complex_markdown():
    md = (
        "# Autonomous Laptop Operating Agent V3 Comprehensive Lecture Notes And Architecture Deep Dive\n\n"
        "### 🎯 **Core Concept**\n"
        "Use `run_winget_action()` with **strict validation** and visit "
        "https://example.com/extremely/long/url/segment/that/must/wrap/cleanly/without/overflowing/margin.\n\n"
        "#### Subheading Four Details\n"
        "- Primary point one with **emphasis**\n"
        "  - Nested detail with `inline_var`\n"
        "1. First numbered step\n"
        "2. Second numbered step\n"
        "```python\n"
        "def solve(x):\n"
        "    return x * 2\n"
        "```\n"
        "---\n"
        "### 📝 Summary\n"
        "Everything rendered properly.\n"
    )
    with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as tf:
        out_path = tf.name

    try:
        ok = render_notes_pdf(
            "Autonomous Laptop Operating Agent V3 Comprehensive Lecture Notes And Architecture Deep Dive",
            md,
            out_path,
        )
        assert ok is True
        with open(out_path, "rb") as f:
            raw = f.read()
        assert raw.startswith(b"%PDF-")
        assert len(raw) > 1500
    finally:
        if os.path.exists(out_path):
            os.remove(out_path)


def test_youtube_notes_generate_and_download_flow(monkeypatch):
    had_history = os.path.exists(NOTES_HISTORY_FILE)
    orig_history = None
    if had_history:
        with open(NOTES_HISTORY_FILE, "r", encoding="utf-8") as f:
            orig_history = f.read()

    monkeypatch.setattr("backend.server.fetch_transcript", lambda vid: "Sample educational lecture transcript.")
    monkeypatch.setattr(
        "backend.server.generate_structured_notes",
        lambda tr: "# Test Lecture Notes\n\n### 🎯 Core Concept\nTesting PDF output.\n\n### 📝 Summary\nAll good.\n",
    )

    pdf_file = None
    md_file = None
    try:
        res = client.post("/api/youtube-notes/generate", json={"url": "https://youtu.be/dQw4w9WgXcQ"})
        assert res.status_code == 200
        events = []
        for line in res.text.splitlines():
            if line.startswith("data: "):
                events.append(json.loads(line[6:]))

        done_events = [e for e in events if e.get("type") == "done"]
        assert len(done_events) == 1
        pdf_file = done_events[0]["pdf_file"]
        md_file = f"{done_events[0]['note_id']}_Test_Lecture_Notes.md"
        assert pdf_file and pdf_file.endswith(".pdf")

        dl = client.get(f"/api/youtube-notes/download/{pdf_file}")
        assert dl.status_code == 200
        assert dl.content.startswith(b"%PDF-")
    finally:
        for fname in (pdf_file, md_file):
            if fname:
                p = os.path.join(NOTES_DIR, fname)
                if os.path.exists(p):
                    os.remove(p)
        if had_history and orig_history is not None:
            with open(NOTES_HISTORY_FILE, "w", encoding="utf-8") as f:
                f.write(orig_history)
        elif not had_history and os.path.exists(NOTES_HISTORY_FILE):
            os.remove(NOTES_HISTORY_FILE)
