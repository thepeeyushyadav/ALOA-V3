"""
ALOA V3 — Feature 10 (ALOA Radar) Comprehensive End-to-End Test Suite
Covers:
  1. Watchlist normalization & SHA-256 fingerprint cache invalidation
  2. Regex-bounded resume stack extraction fallback (prevents false "Go" inside "Django")
  3. AI resume-to-watchlist extraction + Feature 9 ResumeProfile conversion
  4. Concurrent multi-source build_brief (HN, Dev.to, GitHub, Company News, Field News, PyPI, npm) + 5-section report parsing
  5. FastAPI E2E journey: GET/PUT watchlist -> PDF/Text/Feature9 extract -> POST brief -> GET brief -> POST ask
  6. Path traversal & non-PDF security guards on /api/radar/extract-from-resume
"""

import os
import sys
import json
import base64
from unittest.mock import patch, MagicMock
import pytest
from fastapi.testclient import TestClient

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, PROJECT_ROOT)

from backend.server import app
import features.feature_10.core as radar_core

client = TestClient(app)

SAMPLE_RESUME_TEXT = """
Aarav Mehta — Senior AI & Full-Stack Engineer
Bengaluru, India | aarav.mehta@example.com

SUMMARY
Building production FastAPI services, LangGraph multi-agent workflows, and Next.js + TypeScript web apps.

SKILLS
Python, TypeScript, FastAPI, Django Framework, Next.js, React, Docker, PostgreSQL, LangChain, LangGraph
"""


@pytest.fixture(autouse=True)
def isolated_radar_storage(tmp_path, monkeypatch):
    """Redirect WATCHLIST_PATH and CACHE_DIR to pytest tmp_path so real workspace files stay untouched."""
    wl_path = str(tmp_path / "radar_watchlist.json")
    cache_dir = str(tmp_path / "cache")
    monkeypatch.setattr(radar_core, "WATCHLIST_PATH", wl_path)
    monkeypatch.setattr(radar_core, "CACHE_DIR", cache_dir)
    yield tmp_path


def _mock_http_get(url, timeout=12, hdrs=None, **kwargs):
    resp = MagicMock()
    resp.status_code = 200
    if "hacker-news.firebaseio.com/v0/topstories.json" in url:
        resp.json.return_value = [101, 102]
        return resp
    if "hacker-news.firebaseio.com/v0/item/101.json" in url:
        resp.json.return_value = {"type": "story", "title": "FastAPI 0.140 Released with Native Async Improvements", "url": "https://example.com/hn1", "score": 410, "descendants": 88}
        return resp
    if "hacker-news.firebaseio.com/v0/item/102.json" in url:
        resp.json.return_value = {"type": "story", "title": "PostgreSQL 18 Indexing Benchmark", "url": "https://example.com/hn2", "score": 195, "descendants": 42}
        return resp
    if "dev.to/api/articles" in url:
        resp.json.return_value = [{"title": "Next.js 16 Streaming Patterns", "url": "https://dev.to/a/nextjs16", "user": {"name": "Dev Author"}, "positive_reactions_count": 72}]
        return resp
    if "github.com/trending" in url:
        resp.text = """
        <html><body>
          <article class="Box-row">
            <h2><a href="/langchain-ai/langgraph">langchain-ai / langgraph</a></h2>
            <p>Build resilient language agents as graphs.</p>
            <span>512 stars today</span>
          </article>
        </body></html>
        """
        return resp
    if "news.google.com/rss/search" in url:
        xml = """<?xml version="1.0" encoding="UTF-8"?>
        <rss><channel>
          <item>
            <title>OpenAI launches next-gen agent tooling - TechCrunch</title>
            <link>https://news.google.com/articles/1</link>
            <pubDate>Tue, 01 Dec 2026 09:00:00 GMT</pubDate>
          </item>
        </channel></rss>"""
        resp.content = xml.encode("utf-8")
        return resp
    if "pypi.org/pypi/" in url:
        resp.json.return_value = {"info": {"version": "0.140.1", "summary": "FastAPI framework"}}
        return resp
    if "registry.npmjs.org/" in url:
        resp.json.return_value = {"version": "16.1.0", "description": "The React Framework"}
        return resp
    return None


def test_watchlist_normalization_and_fallback_boundaries():
    """Verify fallback extractor captures real stack without false 'Go' match inside 'Django'."""
    with patch.object(radar_core, "_router_call_feature", return_value="[LLM ERROR] timeout"):
        wl = radar_core.extract_watchlist_from_resume(SAMPLE_RESUME_TEXT)
    assert wl is not None
    assert "Python" in wl["tech_stack"]
    assert "Django" in wl["tech_stack"]
    assert "Next.js" in wl["tech_stack"]
    assert "FastAPI" in wl["tech_stack"]
    assert "Go" not in wl["tech_stack"], "Django substring must never false-trigger Go"
    assert "fastapi" in wl["packages"]
    assert "next" in wl["npm_packages"]


def test_build_brief_multi_source_and_cache_invalidation():
    """Verify concurrent multi-source brief construction, 5-section AI parse, and fingerprint cache invalidation."""
    wl_py = radar_core.normalize_watchlist({
        "user_name": "Aarav",
        "current_role": "AI Engineer",
        "tech_stack": ["Python", "FastAPI", "Next.js"],
        "keywords": ["AI Agents"],
        "target_companies": ["OpenAI"],
        "packages": ["fastapi"],
        "npm_packages": ["next"],
    })

    ai_report_text = """
[CURRENT AFFAIRS]
OpenAI expanded developer agent APIs amid rapid global enterprise adoption.

[TECH NEWS]
FastAPI v0.140.1 and Next.js v16.1.0 shipped major async and streaming gains directly relevant to your stack.

[TRENDING TECH]
LangGraph is trending on GitHub while Dev.to highlights Next.js streaming patterns.

[GENERAL KNOWLEDGE]
PostgreSQL 18 indexing upgrades cut tail latency on analytical workloads.

[SUGGESTIONS]
1. Upgrade your backend microservices to FastAPI v0.140.1 and benchmark async throughput.
2. Experiment with LangGraph stateful agent workflows for portfolio impact.
3. Track OpenAI agent SDK announcements ahead of technical interviews.
"""

    with patch.object(radar_core, "_get", side_effect=_mock_http_get), \
         patch.object(radar_core, "_router_call_feature", return_value=ai_report_text):
        brief = radar_core.build_brief(wl_py, force_refresh=True)

    assert brief["from_cache"] is False
    assert len(brief["hackernews"]) == 2
    assert brief["hackernews"][0]["title"].startswith("FastAPI 0.140")
    assert len(brief["github"]) == 1
    assert brief["github"][0]["stars_today"] == "512"
    assert brief["packages"][0]["latest"] == "0.140.1"
    assert brief["npm_packages"][0]["latest"] == "16.1.0"
    assert len(brief["company_news"]) >= 1
    assert len(brief["field_news"]) >= 1
    assert brief["report"]["CURRENT AFFAIRS"].startswith("OpenAI")
    assert "1." in brief["report"]["SUGGESTIONS"]

    # Same watchlist should hit today's cache instantly
    cached_brief = radar_core.build_brief(wl_py, force_refresh=False)
    assert cached_brief["from_cache"] is True

    # Changing tech stack must auto-invalidate today's cache without force_refresh
    wl_rust = {**wl_py, "tech_stack": ["Rust", "WebAssembly"], "packages": ["tokio"]}
    with patch.object(radar_core, "_get", side_effect=_mock_http_get), \
         patch.object(radar_core, "_router_call_feature", return_value=ai_report_text):
        refreshed = radar_core.build_brief(wl_rust, force_refresh=False)
    assert refreshed["from_cache"] is False
    assert refreshed["watchlist_hash"] != brief["watchlist_hash"]


def test_radar_api_e2e_resume_extract_brief_and_ask():
    """Full API E2E journey: watchlist GET/PUT -> text & PDF & Feature 9 extract -> brief -> ask."""
    # 1. Non-PDF rejected on extract-from-resume
    bad_b64 = base64.b64encode(b"PLAIN TEXT NOT PDF").decode("ascii")
    res_bad = client.post("/api/radar/extract-from-resume", json={"pdf_b64": bad_b64, "filename": "fake.pdf"})
    assert res_bad.status_code == 400
    assert "not a valid PDF" in res_bad.json()["detail"]

    # 2. Path traversal rejected cleanly when importing Feature 9 profile
    res_trav = client.post("/api/radar/extract-from-resume", json={"profile_filename": "../../etc/passwd.json"})
    assert res_trav.status_code == 400

    # 3. Valid PDF extraction via mocked PyPDF2 reader + AI extraction JSON
    ai_extract_json = json.dumps({
        "user_name": "Priya Sharma",
        "current_role": "AI & Backend Engineer",
        "field_summary": "Specializes in Python microservices and LLM agent platforms.",
        "tech_stack": ["Python", "FastAPI", "LangGraph", "Next.js", "Docker"],
        "keywords": ["AI Agents", "LLM Benchmarks", "Tech Hiring"],
        "target_companies": ["OpenAI", "Google"],
        "packages": ["fastapi", "langgraph"],
        "npm_packages": ["next", "typescript"],
        "subreddits": ["MachineLearning", "Python"],
    })
    pdf_b64 = base64.b64encode(b"%PDF-1.4\n%Mock Resume PDF Content").decode("ascii")
    with patch("backend.server.radar_extract_pdf_text", return_value=SAMPLE_RESUME_TEXT), \
         patch.object(radar_core, "_router_call_feature", return_value=ai_extract_json):
        res_ext = client.post("/api/radar/extract-from-resume", json={"pdf_b64": pdf_b64, "filename": "priya_cv.pdf"})
    assert res_ext.status_code == 200
    ext_data = res_ext.json()
    assert ext_data["success"] is True
    assert ext_data["watchlist"]["user_name"] == "Priya Sharma"
    assert "LangGraph" in ext_data["watchlist"]["tech_stack"]
    assert "next" in ext_data["watchlist"]["npm_packages"]

    # 4. Feature 9 profile conversion import
    fake_f9_profile = {
        "personal": {"full_name": "Rohan Verma", "title": "Platform Engineer", "email": "rohan@example.com"},
        "summary": "Cloud & Kubernetes engineer.",
        "skills": [{"name": "Kubernetes", "category": "DevOps", "proficiency": 90}],
        "experience": [{"title": "SRE", "company": "CloudCo", "start_date": "2024", "end_date": "Present", "bullets": ["Cut p99 by 40%"]}],
        "projects": [],
    }
    with patch("backend.server.load_profile", return_value=fake_f9_profile), \
         patch.object(radar_core, "_router_call_feature", return_value="[INVALID JSON FALLBACK]"):
        res_f9 = client.post("/api/radar/extract-from-resume", json={"profile_filename": "rohan.json", "auto_save": True})
    assert res_f9.status_code == 200
    assert res_f9.json()["watchlist"]["user_name"] == "Rohan Verma"

    # 5. PUT & GET watchlist
    wl_payload = {
        "user_name": "Priya Sharma",
        "current_role": "AI Engineer",
        "target_companies": ["OpenAI"],
        "tech_stack": ["Python", "FastAPI", "Next.js"],
        "keywords": ["AI Agents"],
        "subreddits": ["MachineLearning"],
        "packages": ["fastapi"],
        "npm_packages": ["next"],
        "resume_text": SAMPLE_RESUME_TEXT.strip(),
    }
    res_put = client.put("/api/radar/watchlist", json=wl_payload)
    assert res_put.status_code == 200
    res_get = client.get("/api/radar/watchlist")
    assert res_get.status_code == 200
    assert res_get.json()["has_resume"] is True
    assert res_get.json()["watchlist"]["user_name"] == "Priya Sharma"

    # 6. POST /api/radar/brief & GET /api/radar/brief & POST /api/radar/ask
    ai_report = (
        "[CURRENT AFFAIRS]\nAI governance shifts globally.\n\n"
        "[TECH NEWS]\nFastAPI v0.140.1 released.\n\n"
        "[TRENDING TECH]\nLangGraph grows fast.\n\n"
        "[GENERAL KNOWLEDGE]\nSQL optimizations matter.\n\n"
        "[SUGGESTIONS]\n1. Test FastAPI v0.140.1\n2. Build with LangGraph\n3. Monitor Next.js 16"
    )
    with patch.object(radar_core, "_get", side_effect=_mock_http_get), \
         patch.object(radar_core, "_router_call_feature", return_value=ai_report):
        res_post_brief = client.post("/api/radar/brief", json={"watchlist": wl_payload, "force_refresh": True})
    assert res_post_brief.status_code == 200
    b_body = res_post_brief.json()["brief"]
    assert b_body["packages"][0]["latest"] == "0.140.1"
    assert b_body["npm_packages"][0]["latest"] == "16.1.0"
    assert "FastAPI" in b_body["report"]["TECH NEWS"]

    res_get_brief = client.get("/api/radar/brief")
    assert res_get_brief.status_code == 200
    assert res_get_brief.json()["from_cache"] is True

    with patch.object(radar_core, "_router_call_feature", return_value="Upgrade FastAPI to benchmark async gains cleanly."):
        res_ask = client.post("/api/radar/ask", json={"title": "fastapi v0.140.1 release", "source_type": "PyPI Release", "watchlist": wl_payload})
    assert res_ask.status_code == 200
    assert "Upgrade FastAPI" in res_ask.json()["explanation"]
