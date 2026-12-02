"""
╔══════════════════════════════════════════════════════════════════╗
║  ALOA RESUME ENGINE — Feature 9 Core (v1.0)                     ║
║  Profile Management · LLM Integration · ATS Analysis             ║
╚══════════════════════════════════════════════════════════════════╝
"""

import os
import sys
import json
import re
import copy
import time
import html as html_mod
import urllib.request
import urllib.error
import warnings
import webbrowser
import subprocess

warnings.filterwarnings("ignore")

try:
    from google import genai
except ImportError:
    genai = None

from features.ai_router import (
    GEMINI_MODELS as _ROUTER_GEMINI_MODELS,
    call_feature as _router_call_feature,
    call_provider as _router_call_provider,
    get_keys as _router_get_keys,
)

# ══════════════════════════════════════════════════════════
# API KEYS (Unified Pool + Multi-Provider Failover)
# ══════════════════════════════════════════════════════════

_gemini_pool_f9 = _router_get_keys("gemini", limit=5)
_or_pool_f9 = _router_get_keys("openrouter", limit=3)

GEMINI_API_KEY_1 = _gemini_pool_f9[0] if _gemini_pool_f9 else os.environ.get("GEMINI_API_KEY_1", "")
GEMINI_API_KEY_2 = _gemini_pool_f9[1] if len(_gemini_pool_f9) > 1 else os.environ.get("GEMINI_API_KEY_2", "")
OPENROUTER_API_KEY = _or_pool_f9[0] if _or_pool_f9 else os.environ.get("OPENROUTER_API_KEY", "")
OPENROUTER_MODEL = "openrouter/auto"
GEMINI_MODELS = list(_ROUTER_GEMINI_MODELS)

# ══════════════════════════════════════════════════════════
# DIRECTORIES
# ══════════════════════════════════════════════════════════

FEATURE_DIR = os.path.dirname(os.path.abspath(__file__))
PROFILES_DIR = os.path.join(FEATURE_DIR, "profiles")
OUTPUT_DIR = os.path.join(FEATURE_DIR, "output")


def ensure_dirs():
    """Create profiles and output directories if they don't exist."""
    os.makedirs(PROFILES_DIR, exist_ok=True)
    os.makedirs(OUTPUT_DIR, exist_ok=True)


# ══════════════════════════════════════════════════════════
# EMPTY PROFILE SCHEMA
# ══════════════════════════════════════════════════════════

EMPTY_PROFILE = {
    "personal": {
        "full_name": "",
        "title": "",
        "email": "",
        "phone": "",
        "location": "",
        "linkedin": "",
        "github": "",
        "portfolio": "",
        "website": ""
    },
    "summary": "",
    "skills": [],
    "experience": [],
    "internships": [],
    "education": [],
    "projects": [],
    "certifications": [],
    "achievements": [],
    "strengths": [],
    "courses": [],
    "volunteer": []
}


def create_empty_profile():
    """Return a deep copy of the empty profile template."""
    return copy.deepcopy(EMPTY_PROFILE)


# ══════════════════════════════════════════════════════════
# PROFILE I/O
# ══════════════════════════════════════════════════════════

def save_profile(profile, filename=None, profiles_dir=None):
    """Save profile to JSON file safely without path traversal. Returns the file path."""
    ensure_dirs()
    base_dir = profiles_dir or PROFILES_DIR
    os.makedirs(base_dir, exist_ok=True)
    if filename:
        if ".." in filename or "/" in filename or "\\" in filename:
            raise ValueError("Invalid filename: Path traversal detected")
        clean_name = os.path.basename(filename)
        clean_name = re.sub(r'[^a-zA-Z0-9_\-\.]', '', clean_name)
        if not clean_name:
            clean_name = "untitled_resume"
        filename = clean_name
    else:
        name = ((profile or {}).get("personal") or {}).get("full_name", "untitled")
        name = str(name or "untitled").strip()
        name = re.sub(r'[^a-zA-Z0-9_\- ]', '', name).replace(' ', '_').lower()
        filename = f"{name}_resume.json" if name else "untitled_resume.json"

    if not filename.endswith(".json"):
        filename += ".json"

    resolved_path = os.path.abspath(os.path.join(base_dir, filename))
    canonical_root = os.path.realpath(os.path.abspath(base_dir))
    canonical_target = os.path.realpath(resolved_path)
    try:
        if os.path.commonpath([canonical_root, canonical_target]) != canonical_root:
            raise ValueError("Invalid filename: Path traversal detected")
    except Exception:
        raise ValueError("Invalid filename: Path traversal detected")

    with open(canonical_target, 'w', encoding='utf-8') as f:
        json.dump(profile, f, indent=2, ensure_ascii=False)
    return canonical_target


def load_profile(filename, profiles_dir=None):
    """Load profile from JSON file safely without path traversal."""
    if not filename:
        return None
    if ".." in filename or "/" in filename or "\\" in filename:
        raise ValueError("Invalid filename: Path traversal detected")
    clean_name = os.path.basename(filename)
    clean_name = re.sub(r'[^a-zA-Z0-9_\-\.]', '', clean_name)
    if not clean_name.endswith(".json"):
        clean_name += ".json"

    base_dir = profiles_dir or PROFILES_DIR
    resolved_path = os.path.abspath(os.path.join(base_dir, clean_name))
    canonical_root = os.path.realpath(os.path.abspath(base_dir))
    canonical_target = os.path.realpath(resolved_path)
    try:
        if os.path.commonpath([canonical_root, canonical_target]) != canonical_root:
            return None
    except Exception:
        return None

    if not os.path.isfile(canonical_target):
        return None
    with open(canonical_target, 'r', encoding='utf-8') as f:
        return json.load(f)


def list_profiles(profiles_dir=None):
    """List all saved profile filenames inside the selected directory."""
    ensure_dirs()
    base_dir = profiles_dir or PROFILES_DIR
    os.makedirs(base_dir, exist_ok=True)
    return [f for f in os.listdir(base_dir) if f.endswith('.json')]


def get_profile_status(profile):
    """
    Returns a dict mapping section name -> (has_data, count_or_length, emoji).
    Used to show which sections are filled in the edit menu.
    """
    status = {}
    p = profile.get("personal", {})
    has_personal = bool(p.get("full_name"))
    status["Personal Info"] = (has_personal, p.get("full_name", "Empty"), "✅" if has_personal else "⬜")

    summ = profile.get("summary", "")
    status["Summary"] = (bool(summ), f"{len(summ.split())} words" if summ else "Empty", "✅" if summ else "⬜")

    exp = profile.get("experience", [])
    status["Experience"] = (bool(exp), f"{len(exp)} job(s)" if exp else "Empty", "✅" if exp else "⬜")

    edu = profile.get("education", [])
    status["Education"] = (bool(edu), f"{len(edu)} entry(s)" if edu else "Empty", "✅" if edu else "⬜")

    proj = profile.get("projects", [])
    status["Projects"] = (bool(proj), f"{len(proj)} project(s)" if proj else "Empty", "✅" if proj else "⬜")

    skills = profile.get("skills", [])
    status["Skills"] = (bool(skills), f"{len(skills)} skill(s)" if skills else "Empty", "✅" if skills else "⬜")

    certs = profile.get("certifications", [])
    status["Certifications"] = (bool(certs), f"{len(certs)} cert(s)" if certs else "Empty", "✅" if certs else "⬜")

    ach = profile.get("achievements", [])
    status["Achievements"] = (bool(ach), f"{len(ach)} item(s)" if ach else "Empty", "✅" if ach else "⬜")

    strengths = profile.get("strengths", [])
    status["Strengths"] = (bool(strengths), f"{len(strengths)} item(s)" if strengths else "Empty", "✅" if strengths else "⬜")

    return status


# ══════════════════════════════════════════════════════════
# LLM INTEGRATION
# ══════════════════════════════════════════════════════════

def _call_gemini(prompt, system_prompt=""):
    """Call Gemini API across up to 5 rotating keys and fallback models."""
    try:
        return _router_call_provider(
            "gemini",
            [{"role": "user", "content": prompt}],
            system_prompt=system_prompt,
            models=GEMINI_MODELS,
            key_limit=5,
            extra_keys=[GEMINI_API_KEY_1, GEMINI_API_KEY_2],
            max_tokens=4096,
            temperature=0.2,
            timeout=90,
            feature_name="feature_9",
            title="ALOA Resume Engine",
        )
    except Exception:
        return None


def _call_openrouter(prompt, system_prompt=""):
    """Call OpenRouter (3-key cycle) as fallback."""
    try:
        return _router_call_provider(
            "openrouter",
            [{"role": "user", "content": prompt}],
            system_prompt=system_prompt,
            key_limit=3,
            extra_keys=[OPENROUTER_API_KEY],
            max_tokens=4096,
            temperature=0.2,
            timeout=90,
            feature_name="feature_9",
            title="ALOA Resume Engine",
        )
    except Exception as e:
        return f"[LLM ERROR] {str(e)}"


def call_llm(prompt, system_prompt=""):
    """Call LLM across priority route: Gemini (5) -> OpenRouter (3) -> Cohere (3) -> Groq (3)."""
    try:
        return _router_call_feature(
            "feature_9",
            prompt,
            system_prompt=system_prompt,
            models_by_provider={"gemini": GEMINI_MODELS},
            max_tokens=4096,
            temperature=0.2,
            timeout=90,
            title="ALOA Resume Engine",
        )
    except Exception as e:
        return f"[LLM ERROR] {str(e)}"


# ══════════════════════════════════════════════════════════
# AI EXTRACTION — Brain Dump → Structured Profile
# ══════════════════════════════════════════════════════════

EXTRACTION_SYSTEM = """You are a resume data extraction AI for the ALOA assistant. 
You extract structured information from raw text (LinkedIn bios, old resumes, career descriptions) and return it as a clean JSON object.
You MUST return ONLY valid JSON with no markdown formatting, no code fences, and no explanation."""

EXTRACTION_PROMPT_TEMPLATE = """Extract ALL information from the following raw text and return it as a valid JSON object.

The JSON MUST follow this EXACT schema:
{{
    "personal": {{
        "full_name": "string",
        "title": "string (professional title/role)",
        "email": "string",
        "phone": "string",
        "location": "string (city, state/country)",
        "linkedin": "string (URL or username)",
        "github": "string (URL or username)",
        "portfolio": "string (URL)",
        "website": "string (URL)"
    }},
    "summary": "string (2-4 sentence professional summary — write one if not explicitly stated)",
    "skills": [
        {{"name": "string", "category": "string (Languages/Frameworks/Tools/Databases/Soft Skills/Other)", "proficiency": 75}}
    ],
    "experience": [
        {{
            "title": "string (job title)",
            "company": "string",
            "location": "string",
            "start_date": "string (e.g. Jun 2024)",
            "end_date": "string (e.g. Present)",
            "bullets": ["string (action-oriented, starting with strong verb, include metrics if possible)"]
        }}
    ],
    "education": [
        {{
            "degree": "string (e.g. Bachelor of Science)",
            "field": "string (e.g. Computer Science)",
            "institution": "string",
            "location": "string",
            "start_date": "string",
            "end_date": "string",
            "gpa": "string",
            "coursework": ["string"]
        }}
    ],
    "projects": [
        {{
            "name": "string",
            "technologies": ["string"],
            "date": "string",
            "link": "string",
            "bullets": ["string (what was built, impact, technologies used)"]
        }}
    ],
    "certifications": [
        {{"name": "string", "issuer": "string", "date": "string", "link": "string"}}
    ],
    "achievements": ["string"],
    "strengths": ["string"],
    "courses": [
        {{"name": "string", "provider": "string"}}
    ],
    "volunteer": [
        {{"role": "string", "organization": "string", "bullets": ["string"]}}
    ]
}}

Rules:
- Extract as much information as possible from the text
- For skills proficiency, estimate 1-100 based on context (default 75 if uncertain)
- Make bullet points action-oriented, starting with strong verbs
- If information is not available, use empty string "" or empty array []
- Generate a professional summary if one isn't explicitly provided
- Return ONLY the JSON object, nothing else

───────────────────
RAW TEXT:
{raw_text}
───────────────────"""


def _normalize_extracted_profile(profile: dict) -> dict:
    """Merge extracted fields onto canonical EMPTY_PROFILE defaults cleanly."""
    base = create_empty_profile()
    if not isinstance(profile, dict):
        return base
    for key in base:
        val = profile.get(key)
        if val is None:
            continue
        if key == "personal" and isinstance(val, dict):
            base["personal"].update({k: ("" if v is None else str(v)) for k, v in val.items() if k in base["personal"]})
        elif key == "skills" and isinstance(val, list):
            norm_skills = []
            for item in val:
                if isinstance(item, str) and item.strip():
                    norm_skills.append({"name": item.strip(), "category": "Other", "proficiency": 75})
                elif isinstance(item, dict) and item.get("name"):
                    norm_skills.append({
                        "name": str(item.get("name", "")),
                        "category": str(item.get("category") or "Other"),
                        "proficiency": item.get("proficiency") if item.get("proficiency") is not None else 75,
                    })
            base["skills"] = norm_skills
        elif isinstance(base[key], list) and isinstance(val, list):
            base[key] = val
        elif isinstance(base[key], str):
            base[key] = str(val)
    return base


def extract_profile_from_text(raw_text):
    """
    Use AI to extract a structured resume profile from raw text.
    Returns a profile dict or None on failure.
    """
    prompt = EXTRACTION_PROMPT_TEMPLATE.format(raw_text=raw_text)
    response = call_llm(prompt, system_prompt=EXTRACTION_SYSTEM)

    if not response or response.startswith("[LLM ERROR]"):
        return None

    # Try to parse JSON from the response
    try:
        cleaned = response.strip()
        cleaned = re.sub(r'^```(?:json)?\s*', '', cleaned)
        cleaned = re.sub(r'\s*```$', '', cleaned)
        cleaned = cleaned.strip()

        profile = json.loads(cleaned)
        return _normalize_extracted_profile(profile)
    except json.JSONDecodeError:
        json_match = re.search(r'\{[\s\S]*\}', response)
        if json_match:
            try:
                profile = json.loads(json_match.group())
                return _normalize_extracted_profile(profile)
            except json.JSONDecodeError:
                pass
        return None


# ══════════════════════════════════════════════════════════
# AI — Professional Summary Generator
# ══════════════════════════════════════════════════════════

def generate_summary(profile, target_role=""):
    """Generate a professional summary from profile data."""
    context = json.dumps(profile, indent=2)
    role_hint = f" targeting the role of '{target_role}'" if target_role else ""

    prompt = f"""Based on this resume profile data, write a compelling 2-4 sentence professional summary{role_hint}.

The summary should:
- Start with a strong descriptor (e.g., "Results-driven...", "Detail-oriented...")  
- Mention years of experience and key domain expertise
- Highlight 2-3 top skills or achievements
- Be written in third person without pronouns (no "I", "he", "she")
- Be suitable for the top of a professional resume

Profile Data:
{context}

Return ONLY the summary text, nothing else."""

    result = call_llm(prompt)
    if result and not result.startswith("[LLM ERROR]"):
        return result.strip().strip('"').strip("'")
    return ""


# ══════════════════════════════════════════════════════════
# AI — Bullet Point Rewriter (STAR Format)
# ══════════════════════════════════════════════════════════

def rewrite_bullet(bullet, job_context=""):
    """Rewrite a resume bullet point to be more impactful using STAR format."""
    prompt = f"""Rewrite this resume bullet point to be more impactful and results-oriented.

Original: {bullet}
Job Context: {job_context if job_context else 'General'}

Rules:
- Start with a strong action verb
- Include quantified metrics/results if possible (even estimated)
- Follow STAR format (Situation, Task, Action, Result) compressed into one bullet
- Keep it to 1-2 lines maximum
- Do NOT use first person pronouns

Return ONLY the rewritten bullet point, nothing else."""

    result = call_llm(prompt)
    if result and not result.startswith("[LLM ERROR]"):
        return result.strip().strip('•').strip('-').strip().strip('"')
    return bullet


# ══════════════════════════════════════════════════════════
# ATS ANALYSIS ENGINE
# ══════════════════════════════════════════════════════════

ATS_SYSTEM = """You are an expert ATS (Applicant Tracking System) analyzer and career coach for the ALOA assistant.
You analyze resumes against job descriptions with extreme precision."""

ATS_PROMPT_TEMPLATE = """Analyze this resume against the job description and provide a detailed ATS assessment.

═══ RESUME DATA ═══
{resume_json}

═══ JOB DESCRIPTION ═══
{jd_text}

Provide your analysis in this EXACT format (keep the labels exactly as shown):

ATS_SCORE: <number 0-100>

MATCHING_KEYWORDS: <comma-separated list of keywords found in BOTH the resume and JD>

MISSING_KEYWORDS: <comma-separated list of important JD keywords that are MISSING from the resume>

WEAK_BULLETS:
1. "<original bullet>" → "<improved version>"
2. "<original bullet>" → "<improved version>"

STRENGTHS:
1. <what the resume does well relative to this JD>
2. <another strength>

RECOMMENDATIONS:
1. <specific actionable improvement>
2. <specific actionable improvement>
3. <specific actionable improvement>
4. <specific actionable improvement>
5. <specific actionable improvement>"""


def analyze_ats(profile, job_description):
    """
    Analyze resume profile against a job description.
    Returns a dict with score, matching/missing keywords, recommendations.
    """
    resume_json = json.dumps(profile, indent=2)
    prompt = ATS_PROMPT_TEMPLATE.format(
        resume_json=resume_json,
        jd_text=job_description
    )
    response = call_llm(prompt, system_prompt=ATS_SYSTEM)

    if not response or response.startswith("[LLM ERROR]"):
        return {"error": response or "AI analysis failed."}

    # Parse the response (tolerate CRLF, optional markdown bold markers, and optional sections)
    norm_resp = response.replace("\r\n", "\n")
    result = {
        "raw_response": response,
        "score": 0,
        "matching_keywords": [],
        "missing_keywords": [],
        "weak_bullets": [],
        "strengths": [],
        "recommendations": []
    }

    score_match = re.search(r'\*{0,2}ATS_SCORE\*{0,2}:\*{0,2}\s*(\d+)', norm_resp, re.IGNORECASE)
    if score_match:
        result["score"] = max(0, min(100, int(score_match.group(1))))

    mk_match = re.search(
        r'\*{0,2}MATCHING_KEYWORDS\*{0,2}:\*{0,2}\s*(.+?)(?=\n\s*\n|\n\s*\*{0,2}(?:MISSING_KEYWORDS|WEAK_BULLETS|STRENGTHS|RECOMMENDATIONS):|\Z)',
        norm_resp, re.DOTALL | re.IGNORECASE
    )
    if mk_match:
        kws = mk_match.group(1).strip()
        result["matching_keywords"] = [k.strip() for k in kws.split(',') if k.strip()]

    miss_match = re.search(
        r'\*{0,2}MISSING_KEYWORDS\*{0,2}:\*{0,2}\s*(.+?)(?=\n\s*\n|\n\s*\*{0,2}(?:WEAK_BULLETS|STRENGTHS|RECOMMENDATIONS):|\Z)',
        norm_resp, re.DOTALL | re.IGNORECASE
    )
    if miss_match:
        kws = miss_match.group(1).strip()
        result["missing_keywords"] = [k.strip() for k in kws.split(',') if k.strip()]

    wb_match = re.search(
        r'\*{0,2}WEAK_BULLETS\*{0,2}:\*{0,2}\s*(.+?)(?=\n\s*\n|\n\s*\*{0,2}(?:STRENGTHS|RECOMMENDATIONS):|\Z)',
        norm_resp, re.DOTALL | re.IGNORECASE
    )
    if wb_match:
        bullets_text = wb_match.group(1).strip()
        result["weak_bullets"] = [
            b.strip() for b in bullets_text.split('\n')
            if b.strip() and (b.strip()[0].isdigit() or b.strip().startswith(('-', '•', '*')))
        ]

    str_match = re.search(
        r'\*{0,2}STRENGTHS\*{0,2}:\*{0,2}\s*(.+?)(?=\n\s*\n|\n\s*\*{0,2}RECOMMENDATIONS:|\Z)',
        norm_resp, re.DOTALL | re.IGNORECASE
    )
    if str_match:
        items = str_match.group(1).strip()
        result["strengths"] = [
            s.strip() for s in items.split('\n')
            if s.strip() and (s.strip()[0].isdigit() or s.strip().startswith(('-', '•', '*')))
        ]

    rec_match = re.search(r'\*{0,2}RECOMMENDATIONS\*{0,2}:\*{0,2}\s*(.+?)\Z', norm_resp, re.DOTALL | re.IGNORECASE)
    if rec_match:
        items = rec_match.group(1).strip()
        result["recommendations"] = [
            r.strip() for r in items.split('\n')
            if r.strip() and (r.strip()[0].isdigit() or r.strip().startswith(('-', '•', '*')))
        ]

    return result


# ══════════════════════════════════════════════════════════
# RESUME GENERATION — HTML Output
# ══════════════════════════════════════════════════════════

def generate_resume_html(profile, template_name="ats_classic"):
    """
    Generate a resume HTML document from the profile using the specified template.
    Returns the HTML string.
    """
    from features.feature_9.templates import (
        render_ats_classic,
        render_modern_professional,
        render_creative_twocolumn,
    )

    renderers = {
        "ats_classic": render_ats_classic,
        "modern_professional": render_modern_professional,
        "creative_twocolumn": render_creative_twocolumn,
    }

    renderer = renderers.get(template_name, render_ats_classic)
    return renderer(profile)


def save_resume_html(html_content, profile, template_name="ats_classic"):
    """Save the generated HTML to a file. Returns the file path."""
    ensure_dirs()
    name = profile.get("personal", {}).get("full_name", "resume").strip()
    name = re.sub(r'[^a-zA-Z0-9_\- ]', '', name).replace(' ', '_').lower()
    filename = f"{name}_{template_name}.html" if name else f"resume_{template_name}.html"
    path = os.path.join(OUTPUT_DIR, filename)

    with open(path, 'w', encoding='utf-8') as f:
        f.write(html_content)
    return path


def open_in_browser(filepath):
    """Open an HTML file in the default browser."""
    try:
        abs_path = os.path.abspath(filepath)
        webbrowser.open(f'file:///{abs_path.replace(os.sep, "/")}')
        return True
    except Exception:
        return False


def open_in_editor(filepath):
    """Open a file in the default editor (Windows)."""
    try:
        os.startfile(filepath)
        return True
    except Exception:
        try:
            subprocess.Popen(['notepad', filepath])
            return True
        except Exception:
            return False


def try_convert_to_pdf(html_path):
    """
    Attempt to convert HTML to PDF using available libraries.
    Returns (success, pdf_path_or_error).
    """
    pdf_path = html_path.rsplit('.', 1)[0] + '.pdf'

    # Method 1: weasyprint
    try:
        from weasyprint import HTML as WeasyHTML  # type: ignore
        WeasyHTML(filename=html_path).write_pdf(pdf_path)
        return True, pdf_path
    except ImportError:
        pass
    except Exception as e:
        pass

    # Method 2: pdfkit
    try:
        import pdfkit  # type: ignore
        pdfkit.from_file(html_path, pdf_path)
        return True, pdf_path
    except ImportError:
        pass
    except Exception:
        pass

    return False, "No PDF converter available. Use browser Print → Save as PDF (Ctrl+P)."


# ══════════════════════════════════════════════════════════
# LINKEDIN PDF IMPORT
# ══════════════════════════════════════════════════════════

def extract_text_from_pdf(pdf_path):
    """
    Extract raw text from a PDF file (e.g. LinkedIn profile export).
    Returns the extracted text string, or None on failure.
    """
    # Try PyPDF2 first
    try:
        from PyPDF2 import PdfReader
        reader = PdfReader(pdf_path)
        if getattr(reader, "is_encrypted", False):
            try:
                reader.decrypt("")
            except Exception:
                pass
        text_parts = []
        for page in reader.pages:
            page_text = page.extract_text()
            if page_text:
                text_parts.append(page_text)
        if text_parts:
            return "\n\n".join(text_parts)
    except ImportError:
        pass
    except Exception:
        pass

    # Fallback: try pdfminer.six if available
    try:
        from pdfminer.high_level import extract_text as pdfminer_extract  # type: ignore
        text = pdfminer_extract(pdf_path)
        if text and text.strip():
            return text
    except ImportError:
        pass
    except Exception:
        pass

    return None
