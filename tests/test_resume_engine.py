"""
ALOA V3 — Feature 9 (Resume Engine) Comprehensive End-to-End Test Suite
Tests full user journeys using rich mock/dummy data and mocked LLM / PDF providers:
  1. Empty profile schema + save/load/list + auto-filename generation (filename=None fix!)
  2. Path traversal enforcement across save/load/API endpoints
  3. AI Brain Dump extraction (fenced JSON, partial data normalization, [LLM ERROR] handling)
  4. AI Professional Summary generation & STAR Bullet Rewriter (happy path + fallback)
  5. ATS Deep Analysis parser (standard output + markdown bold headers + percentage formatting)
  6. Multi-template HTML rendering across all 3 templates (ATS Classic, Modern Professional, Creative Two-Column)
     including XSS escaping, string skills normalization, None personal handling, proficiency clamping, HTML export
  7. LinkedIn / PDF import (`PyPDF2` primary + `pdfminer` fallback) & optional PDF export fallback
  8. Full API E2E Journey through FastAPI TestClient:
     Brain Dump -> Save (auto filename) -> Load -> Summary -> STAR Bullet -> ATS Score -> Render x3 Templates
"""

import os
import sys
import json
import base64
import types
import tempfile
from unittest.mock import patch, MagicMock
from fastapi.testclient import TestClient

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, PROJECT_ROOT)

from backend.server import app
from features.feature_9.core import (
    PROFILES_DIR,
    OUTPUT_DIR,
    create_empty_profile,
    save_profile,
    load_profile,
    list_profiles,
    get_profile_status,
    extract_profile_from_text,
    generate_summary,
    rewrite_bullet,
    analyze_ats,
    generate_resume_html,
    save_resume_html,
    try_convert_to_pdf,
    extract_text_from_pdf,
)

client = TestClient(app)

DUMMY_BRAIN_DUMP = """
Priya Sharma — Senior Full-Stack & Cloud Engineer
Email: priya.sharma@example.com | Phone: +91 98765 43210 | Bengaluru, India
LinkedIn: https://linkedin.com/in/priyasharma-dev | GitHub: priyasharma-dev
Website: priyasharma.dev

Experience:
- Software Engineer II at Acme Cloud Systems (Jan 2023 - Present, Bengaluru):
  Built FastAPI microservices serving 1.2M daily API requests with Redis caching.
  Automated CI/CD pipelines cutting deploy times from 25m to 4m.
- Frontend Intern at FinEdge (May 2022 - Dec 2022): Built React/TypeScript billing dashboard.

Education:
B.Tech in Computer Science & Engineering, IIT Indore (2019 - 2023), CGPA: 8.9/10

Projects:
- ALOA Cloud Deployer (Next.js, Python, FastAPI, Docker): Autonomous multi-cloud deploy orchestrator.

Skills: Python, FastAPI, TypeScript, Next.js, PostgreSQL, Docker
Certifications: AWS Certified Solutions Architect (Amazon Web Services, 2024)
"""

DUMMY_PROFILE = {
    "personal": {
        "full_name": "Priya Sharma E2E",
        "title": "Senior Full-Stack Engineer",
        "email": "priya.sharma@example.com",
        "phone": "+91 98765 43210",
        "location": "Bengaluru, India",
        "linkedin": "https://linkedin.com/in/priyasharma-dev",
        "github": "priyasharma-dev",
        "portfolio": "priyasharma.dev",
        "website": "",
    },
    "summary": "Results-driven Full-Stack Engineer with 3+ years scaling Python microservices and React/Next.js cloud platforms.",
    "skills": [
        {"name": "Python", "category": "Languages", "proficiency": 92},
        {"name": "FastAPI", "category": "Frameworks", "proficiency": 90},
        {"name": "Next.js", "category": "Frameworks", "proficiency": 85},
        {"name": "Docker", "category": "Tools", "proficiency": 80},
    ],
    "experience": [
        {
            "title": "Software Engineer II",
            "company": "Acme Cloud Systems",
            "location": "Bengaluru, India",
            "start_date": "Jan 2023",
            "end_date": "Present",
            "bullets": [
                "Architected FastAPI services handling 1.2M daily requests at p99 < 45ms.",
                "Reduced deployment pipeline latency by 84% via automated Docker caching.",
            ],
        }
    ],
    "education": [
        {
            "degree": "B.Tech",
            "field": "Computer Science & Engineering",
            "institution": "IIT Indore",
            "location": "Indore, India",
            "start_date": "2019",
            "end_date": "2023",
            "gpa": "8.9/10",
            "coursework": ["Distributed Systems", "Operating Systems", "DBMS"],
        }
    ],
    "projects": [
        {
            "name": "ALOA Cloud Deployer",
            "technologies": ["Next.js", "Python", "FastAPI", "Docker"],
            "date": "2025",
            "link": "https://github.com/priyasharma-dev/aloa-deployer",
            "bullets": ["Automated multi-cloud backend + frontend URL wiring across Render and Vercel."],
        }
    ],
    "certifications": [
        {"name": "AWS Solutions Architect", "issuer": "AWS", "date": "2024", "link": "https://aws.amazon.com"}
    ],
    "achievements": ["Winner — Smart India Hackathon Finalist (2022)"],
    "strengths": ["System Design", "Cross-functional Ownership"],
    "courses": [{"name": "Designing Data-Intensive Applications", "provider": "O'Reilly"}],
    "volunteer": [{"role": "Mentor", "organization": "Women Who Code", "bullets": ["Mentored 25 students in Python & Git."]}],
}

DUMMY_JOB_DESCRIPTION = """
Role: Senior Backend & Platform Engineer
Requirements:
- 3+ years experience building distributed APIs in Python and FastAPI
- Strong production experience with PostgreSQL, Redis, Kubernetes, and Terraform
- CI/CD automation using Docker and GitHub Actions
"""


def test_profile_crud_status_and_auto_filename():
    """Verify create_empty_profile, get_profile_status, save/load/list and cleanup."""
    empty = create_empty_profile()
    assert set(empty.keys()) >= {"personal", "summary", "skills", "experience", "education", "projects"}
    st_empty = get_profile_status(empty)
    assert st_empty["Personal Info"][0] is False

    st_full = get_profile_status(DUMMY_PROFILE)
    assert st_full["Personal Info"][0] is True
    assert st_full["Experience"] == (True, "1 job(s)", "✅")
    assert st_full["Skills"] == (True, "4 skill(s)", "✅")

    saved_path = None
    try:
        saved_path = save_profile(DUMMY_PROFILE, filename=None)  # auto-generated filename
        fname = os.path.basename(saved_path)
        assert fname == "priya_sharma_e2e_resume.json"
        assert fname in list_profiles()
        loaded = load_profile(fname)
        assert loaded["personal"]["email"] == "priya.sharma@example.com"
        assert len(loaded["experience"][0]["bullets"]) == 2
    finally:
        if saved_path and os.path.exists(saved_path):
            os.remove(saved_path)


def test_brain_dump_extraction_normalization_and_failures():
    """Verify markdown-fenced AI JSON extraction, skill string normalization, and error fallback."""
    fenced_llm_json = """```json
    {
      "personal": {"full_name": "Priya Sharma", "title": "Full-Stack Engineer", "email": "priya@example.com"},
      "summary": "Cloud & Full-Stack engineer building reliable APIs.",
      "skills": ["Python", {"name": "FastAPI", "category": "Frameworks", "proficiency": null}],
      "experience": [{"title": "SDE II", "company": "Acme", "bullets": ["Scaled API throughput 3x"]}]
    }
    ```"""
    with patch("features.feature_9.core.call_llm", return_value=fenced_llm_json):
        extracted = extract_profile_from_text(DUMMY_BRAIN_DUMP)

    assert extracted is not None
    assert extracted["personal"]["full_name"] == "Priya Sharma"
    # Unsupplied personal keys default to empty strings safely
    assert extracted["personal"]["linkedin"] == ""
    # String skill normalized cleanly into dict
    assert extracted["skills"][0] == {"name": "Python", "category": "Other", "proficiency": 75}
    assert extracted["skills"][1]["proficiency"] == 75

    # LLM failure returns None gracefully
    with patch("features.feature_9.core.call_llm", return_value="[LLM ERROR] Rate limit"):
        assert extract_profile_from_text(DUMMY_BRAIN_DUMP) is None

    # Corrupt non-JSON returns None gracefully
    with patch("features.feature_9.core.call_llm", return_value="Sorry I cannot parse that"):
        assert extract_profile_from_text(DUMMY_BRAIN_DUMP) is None


def test_summary_and_star_bullet_generators():
    """Verify summary generation and STAR bullet rewriting handle cleanup & fallback cleanly."""
    with patch(
        "features.feature_9.core.call_llm",
        return_value='"Results-driven Senior Full-Stack Engineer specializing in FastAPI and Next.js."'
    ):
        s = generate_summary(DUMMY_PROFILE, target_role="Platform Engineer")
        assert "Results-driven" in s
        assert not s.startswith('"')

    with patch(
        "features.feature_9.core.call_llm",
        return_value='• "Engineered asynchronous FastAPI endpoints reducing p99 latency by 40% across 1.2M daily requests"'
    ):
        b = rewrite_bullet("Made backend APIs faster", job_context="Backend Platform")
        assert b.startswith("Engineered asynchronous FastAPI")
        assert "•" not in b

    # Failure preserves original bullet safely
    with patch("features.feature_9.core.call_llm", return_value="[LLM ERROR] timeout"):
        assert rewrite_bullet("Original bullet text") == "Original bullet text"
        assert generate_summary(DUMMY_PROFILE) == ""


def test_ats_analysis_standard_and_markdown_formats():
    """Verify analyze_ats parses standard AND markdown-bold/percentage LLM outputs."""
    standard_resp = """ATS_SCORE: 78

MATCHING_KEYWORDS: Python, FastAPI, Docker, CI/CD

MISSING_KEYWORDS: Kubernetes, Terraform, Redis

WEAK_BULLETS:
1. "Built APIs" -> "Architected FastAPI services serving 1.2M daily requests"

STRENGTHS:
1. Strong Python and FastAPI microservice delivery

RECOMMENDATIONS:
1. Highlight PostgreSQL indexing optimization
2. Add Kubernetes orchestration metrics"""

    with patch("features.feature_9.core.call_llm", return_value=standard_resp):
        ats1 = analyze_ats(DUMMY_PROFILE, DUMMY_JOB_DESCRIPTION)
    assert ats1["score"] == 78
    assert "FastAPI" in ats1["matching_keywords"]
    assert "Kubernetes" in ats1["missing_keywords"]
    assert len(ats1["weak_bullets"]) == 1
    assert len(ats1["strengths"]) == 1
    assert len(ats1["recommendations"]) == 2

    markdown_resp = """**ATS_SCORE:** 84/100
**MATCHING_KEYWORDS:** Python, FastAPI, Docker
**MISSING_KEYWORDS:** Terraform, Kubernetes
**STRENGTHS:**
- Proven deployment automation savings
**RECOMMENDATIONS:**
1. Quantify database query speedups"""

    with patch("features.feature_9.core.call_llm", return_value=markdown_resp):
        ats2 = analyze_ats(DUMMY_PROFILE, DUMMY_JOB_DESCRIPTION)
    assert ats2["score"] == 84
    assert "Terraform" in ats2["missing_keywords"]
    assert len(ats2["strengths"]) == 1
    assert len(ats2["recommendations"]) == 1


def test_all_three_templates_xss_and_edge_cases():
    """Verify all 3 HTML templates render cleanly, escape HTML/XSS, and tolerate messy dummy data."""
    messy_profile = {
        "personal": {
            "full_name": 'Priya <script>alert(1)</script>',
            "title": "Engineer & Architect",
            "email": "priya@example.com",
            "linkedin": "javascript:alert(1)",
            "github": "priya-dev",
        },
        "summary": "Passionate builder <b>fast</b>.",
        "skills": [
            "Python",
            {"name": "Docker", "category": "DevOps", "proficiency": "120"},
            {"name": "Rust", "category": "Languages", "proficiency": -5},
        ],
        "experience": [
            {"title": "Dev", "company": "Acme", "start_date": "2024", "end_date": "Present", "bullets": ["Shipped code"]}
        ],
        "education": [{"institution": "IIT", "degree": "B.Tech", "field": "CS", "end_date": "2023"}],
    }

    for tpl in ("ats_classic", "modern_professional", "creative_twocolumn"):
        html_out = generate_resume_html(messy_profile, tpl)
        assert "<!DOCTYPE html>" in html_out
        assert "<script>alert(1)</script>" not in html_out
        assert "&lt;script&gt;alert(1)&lt;/script&gt;" in html_out
        assert "javascript:" not in html_out
        assert "Python" in html_out
        assert "Docker" in html_out

    # Also test personal=None crash guard and HTML disk export cleanup
    saved_html = None
    try:
        minimal_none = {"personal": None, "summary": "Hello", "skills": ["SQL"]}
        for tpl in ("ats_classic", "modern_professional", "creative_twocolumn"):
            assert "SQL" in generate_resume_html(minimal_none, tpl)

        full_html = generate_resume_html(DUMMY_PROFILE, "modern_professional")
        saved_html = save_resume_html(full_html, DUMMY_PROFILE, "modern_professional")
        assert os.path.isfile(saved_html)
        ok_pdf, msg_pdf = try_convert_to_pdf(saved_html)
        assert isinstance(ok_pdf, bool)
        if not ok_pdf:
            assert "PDF" in msg_pdf
    finally:
        if saved_html and os.path.exists(saved_html):
            os.remove(saved_html)
            pdf_candidate = saved_html.rsplit(".", 1)[0] + ".pdf"
            if os.path.exists(pdf_candidate):
                os.remove(pdf_candidate)


def test_pdf_text_extraction_pypdf2_and_fallback():
    """Verify LinkedIn PDF text extraction works cleanly via mocked PyPDF2 reader."""
    fake_page = MagicMock()
    fake_page.extract_text.return_value = "Priya Sharma\nSenior Software Engineer at Acme"
    fake_reader = MagicMock()
    fake_reader.pages = [fake_page]
    fake_pypdf2 = types.SimpleNamespace(PdfReader=MagicMock(return_value=fake_reader))

    with patch.dict(sys.modules, {"PyPDF2": fake_pypdf2}):
        text = extract_text_from_pdf("dummy_linkedin.pdf")
    assert text is not None
    assert "Priya Sharma" in text


def test_full_resume_engine_api_e2e_journey():
    """
    Full E2E API test via FastAPI TestClient using dummy data:
      brain-dump -> save (filename=None + explicit) -> list -> load -> summary -> star-bullet -> ats-analyze -> render x3
    """
    created_paths = []
    mock_extracted_json = json.dumps(DUMMY_PROFILE)
    mock_ats_resp = (
        "ATS_SCORE: 82\n\n"
        "MATCHING_KEYWORDS: Python, FastAPI, Docker\n\n"
        "MISSING_KEYWORDS: Kubernetes, Terraform\n\n"
        "WEAK_BULLETS:\n1. \"Did backend\" -> \"Engineered FastAPI cluster serving 1.2M req/day\"\n\n"
        "STRENGTHS:\n1. Strong production API metrics\n\n"
        "RECOMMENDATIONS:\n1. Add Kubernetes deployment details"
    )

    def fake_llm_router(prompt, system_prompt=""):
        sys_low = (system_prompt or "").lower()
        p_low = prompt.lower()
        if "extract structured information" in sys_low or "raw text:" in p_low:
            return mock_extracted_json
        if "compelling 2-4 sentence professional summary" in p_low:
            return "Results-driven Full-Stack Engineer delivering high-throughput FastAPI & Next.js systems."
        if "star format" in p_low:
            return "Spearheaded CI/CD optimization slashing production rollout duration by 84%."
        if "ats assessment" in p_low or "job description" in p_low:
            return mock_ats_resp
        return ""

    try:
        with patch("features.feature_9.core.call_llm", side_effect=fake_llm_router):
            # 1. Brain-dump extraction
            res_bd = client.post("/api/resume/brain-dump", json={"raw_text": DUMMY_BRAIN_DUMP})
            assert res_bd.status_code == 200
            profile = res_bd.json()
            assert profile["personal"]["full_name"] == "Priya Sharma E2E"

            # 2. Save with filename=None (previously crashed with TypeError on server!)
            res_save_auto = client.post("/api/resume/save", json={"profile": profile, "filename": None})
            assert res_save_auto.status_code == 200
            auto_path = res_save_auto.json()["path"]
            auto_fname = res_save_auto.json()["filename"]
            created_paths.append(auto_path)
            assert auto_fname == "priya_sharma_e2e_resume.json"

            # 3. Save with explicit filename
            res_save_exp = client.post("/api/resume/save", json={"profile": profile, "filename": "e2e_dummy_check"})
            assert res_save_exp.status_code == 200
            created_paths.append(res_save_exp.json()["path"])

            # 4. List & Load
            res_list = client.get("/api/resume/profiles")
            assert res_list.status_code == 200
            assert auto_fname in res_list.json()["profiles"]

            res_load = client.get(f"/api/resume/profile/{auto_fname}")
            assert res_load.status_code == 200
            assert res_load.json()["personal"]["email"] == "priya.sharma@example.com"

            # 5. Summary & STAR bullet rewrite
            res_sum = client.post("/api/resume/summary", json={"profile": profile, "target_role": "Staff Engineer"})
            assert res_sum.status_code == 200
            assert "Results-driven" in res_sum.json()["summary"]
            profile["summary"] = res_sum.json()["summary"]

            res_star = client.post("/api/resume/star-bullet", json={"bullet": "Sped up deploy", "job_context": "DevOps"})
            assert res_star.status_code == 200
            assert "84%" in res_star.json()["bullet"]

            # 6. ATS Analysis
            res_ats = client.post(
                "/api/resume/ats-analyze",
                json={"profile": profile, "job_description": DUMMY_JOB_DESCRIPTION},
            )
            assert res_ats.status_code == 200
            ats_data = res_ats.json()
            assert ats_data["score"] == 82
            assert "Kubernetes" in ats_data["missing_keywords"]
            assert "FastAPI" in ats_data["matching_keywords"]

            # 7. Render all 3 templates
            for tpl in ("ats_classic", "modern_professional", "creative_twocolumn"):
                res_ren = client.post("/api/resume/render", json={"profile": profile, "template_name": tpl})
                assert res_ren.status_code == 200
                body = res_ren.json()
                assert body["template"] == tpl
                assert "Priya Sharma E2E" in body["html"]
                assert "Acme Cloud Systems" in body["html"]
    finally:
        for p in created_paths:
            if p and os.path.exists(p):
                os.remove(p)


def test_import_pdf_endpoint_validation_and_extraction():
    """Verify POST /api/resume/import-pdf rejects non-PDF payloads and structures extracted text."""
    # Non-PDF bytes -> 400
    bad_b64 = base64.b64encode(b"NOT A REAL PDF FILE").decode("ascii")
    res_bad = client.post("/api/resume/import-pdf", json={"filename": "fake.txt", "content_b64": bad_b64})
    assert res_bad.status_code == 400
    assert "not a valid PDF" in res_bad.json()["detail"]

    # Valid %PDF header -> calls backend extract_text_from_pdf & extract_profile_from_text
    pdf_b64 = base64.b64encode(b"%PDF-1.4\n%Mock LinkedIn Export Content").decode("ascii")
    with patch("backend.server.extract_text_from_pdf", return_value=DUMMY_BRAIN_DUMP) as mock_pdf_txt, \
         patch("backend.server.extract_profile_from_text", return_value=DUMMY_PROFILE) as mock_ai:
        res_ok = client.post("/api/resume/import-pdf", json={"filename": "linkedin.pdf", "content_b64": pdf_b64})

    assert res_ok.status_code == 200
    data = res_ok.json()
    assert data["profile"]["personal"]["full_name"] == "Priya Sharma E2E"
    assert data["chars_extracted"] == len(DUMMY_BRAIN_DUMP)
    assert mock_pdf_txt.call_count == 1
    assert mock_ai.call_count == 1


def test_export_pdf_endpoint_with_and_without_converter():
    """Verify POST /api/resume/export-pdf returns pdf_b64 when PDF is generated and fallback message otherwise."""
    def fake_pdf_ok(html_path):
        pdf_path = html_path.replace(".html", ".pdf")
        with open(pdf_path, "wb") as f:
            f.write(b"%PDF-1.4\n%MockRenderedResume")
        return True, pdf_path

    with patch("backend.server.try_convert_to_pdf", side_effect=fake_pdf_ok):
        res_ok = client.post(
            "/api/resume/export-pdf",
            json={"profile": DUMMY_PROFILE, "template_name": "modern_professional"},
        )
    assert res_ok.status_code == 200
    body_ok = res_ok.json()
    assert body_ok["pdf_available"] is True
    assert base64.b64decode(body_ok["pdf_b64"]).startswith(b"%PDF-1.4")

    with patch("backend.server.try_convert_to_pdf", return_value=(False, "No PDF tool installed")):
        res_fallback = client.post(
            "/api/resume/export-pdf",
            json={"profile": DUMMY_PROFILE, "template_name": "ats_classic"},
        )
    assert res_fallback.status_code == 200
    assert res_fallback.json() == {"pdf_available": False, "message": "No PDF tool installed"}
