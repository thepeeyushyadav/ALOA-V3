import os
import sys
import warnings
import re

# --- 1. SETUP & DEPENDENCY CHECK ---
warnings.filterwarnings("ignore")
os.environ["GRPC_VERBOSITY"] = "ERROR"

try:
    from google import genai
    from fpdf import FPDF

    # --- youtube-transcript-api v1.x (new instance-based API) ---
    from youtube_transcript_api import YouTubeTranscriptApi

except ImportError as e:
    print(f"\n[CRITICAL ERROR] Library Missing: {e}")
    print("Run: pip install google-genai youtube-transcript-api fpdf2")
    sys.exit()

from features.ai_router import (
    GEMINI_MODELS as _ROUTER_GEMINI_MODELS,
    call_feature as _router_call_feature,
    get_keys as _router_get_keys,
)

# Load Gemini API keys from pool (5-key rotation + OpenRouter/Groq/Cohere fallback)
_gemini_pool = _router_get_keys("gemini", limit=5)
API_KEY = _gemini_pool[0] if _gemini_pool else os.environ.get("GEMINI_API_KEY_1", "")
client = None
if API_KEY:
    try:
        client = genai.Client(api_key=API_KEY)
    except Exception:
        client = None

# Verified model preference order
GEMINI_MODELS = list(_ROUTER_GEMINI_MODELS)

# Create a reusable API instance (youtube-transcript-api v1.x)
ytt_api = YouTubeTranscriptApi()

# --- 3. CORE FUNCTIONS ---

def get_video_id(url):
    """Extracts the 11-character Video ID from a YouTube URL."""
    if "v=" in url:
        return url.split("v=")[1].split("&")[0]
    elif "youtu.be/" in url:
        return url.split("youtu.be/")[1].split("?")[0]
    return None

def fetch_transcript(video_id):
    """
    Fetches the transcript using youtube-transcript-api v1.x.
    Tries English first, then Hindi, then falls back to any available transcript.
    """
    try:
        # Try common languages first (en, hi)
        try:
            transcript = ytt_api.fetch(video_id, languages=["en", "hi"])
        except Exception:
            # Fallback: get the first available transcript
            transcript_list = ytt_api.list(video_id)
            first_transcript = next(iter(transcript_list))
            transcript = first_transcript.fetch()

        # FetchedTranscript is iterable, each snippet has .text attribute
        full_text = " ".join([snippet.text for snippet in transcript])
        return full_text

    except Exception as e:
        error_msg = str(e)
        if "Subtitles are disabled" in error_msg or "TranscriptsDisabled" in error_msg:
            return "ERROR: Subtitles are disabled for this video."
        if "cookies" in error_msg or "IpBlocked" in error_msg or "RequestBlocked" in error_msg:
            return "ERROR: YouTube blocked access (Try a different video)."
        return f"ERROR: {error_msg}"

def generate_structured_notes(transcript):
    """Generates structured study notes from transcript using the Feature 4 AI router."""
    prompt = f"""
Act as an Expert Professor. Analyze this lecture/video transcript and create crisp, comprehensive, exam-ready study notes.

TRANSCRIPT START:
{transcript[:25000]}
TRANSCRIPT END.

INSTRUCTIONS:
1. Only output "NOT_EDUCATIONAL" if the transcript is pure instrumental music or meaningless gibberish. For any lecture, coding tutorial, product demo, tech talk, podcast, or walkthrough, generate full notes.
2. Write in clear English Markdown (translate or summarize Hindi/mixed speech cleanly into English):
   # [Clear Descriptive Title]
   ### 🎯 Core Concept
   ### 📖 Detailed Breakdown
   ### ⚙️ Workflow / Steps
   ### 🚀 Applications
   ### 📝 Summary
"""
    try:
        return _router_call_feature(
            "feature_4",
            prompt,
            models_by_provider={"gemini": GEMINI_MODELS},
            temperature=0.2,
            max_tokens=4096,
            timeout=60,
            title="ALOA YouTube Notes",
        )
    except Exception as e:
        return f"AI PROCESSING ERROR: {e}"


def render_notes_pdf(title: str, content: str, out_path: str) -> bool:
    """Generate a clean, styled A4 PDF from Markdown study notes."""
    try:
        EMOJI_MAP = {
            "\U0001f3af": ">>", "\U0001f4d6": ">>", "\u2699\ufe0f": ">>",
            "\U0001f680": ">>", "\U0001f4dd": ">>", "\u2705": "[v]",
            "\u274c": "[x]", "\u2b50": "[*]", "\U0001f4a1": "[TIP]",
            "\u26a0\ufe0f": "[!]", "\U0001f511": "[KEY]",
            "\U0001f4cc": "[>]", "\U0001f3c6": "[GOAL]", "\U0001f525": "[HOT]",
            "\u2019": "'", "\u2018": "'", "\u201c": '"', "\u201d": '"',
            "\u2013": "-", "\u2014": "--", "\u2026": "...",
            "\u2022": "-", "\u2192": "->", "\u2190": "<-",
        }

        def clean(text: str) -> str:
            for emoji, alt in EMOJI_MAP.items():
                text = text.replace(emoji, alt)
            return text.encode("latin-1", "replace").decode("latin-1")

        def strip_md_inline(text: str) -> str:
            text = re.sub(r'\*\*(.+?)\*\*', r'\1', text)
            text = re.sub(r'`([^`]+)`', r'\1', text)
            return text.strip()

        def write_rich(pdf, text: str, x0: float, lh: float, sz: int):
            # Support both **bold** and `inline code` cleanly without overflowing right margin
            tokens = re.split(r'(\*\*.+?\*\*|`[^`]+`)', text)
            pdf.set_x(x0)
            right_edge = pdf.w - pdf.r_margin
            for tok in tokens:
                if not tok:
                    continue
                if tok.startswith("**") and tok.endswith("**") and len(tok) > 4:
                    inner = tok[2:-2]
                    pdf.set_font("helvetica", "B", sz)
                elif tok.startswith("`") and tok.endswith("`") and len(tok) > 2:
                    inner = tok[1:-1]
                    pdf.set_font("courier", "", max(sz - 1, 8))
                else:
                    inner = tok
                    pdf.set_font("helvetica", "", sz)

                words = inner.split(" ")
                for j, word in enumerate(words):
                    space = " " if j < len(words) - 1 else ""
                    chunk = word + space
                    if not chunk:
                        continue
                    cw = pdf.get_string_width(chunk)
                    max_line_w = max(right_edge - x0, 20)
                    if cw > max_line_w:
                        # Hard-wrap extra-long tokens/URLs character-by-character
                        for ch in chunk:
                            chw = pdf.get_string_width(ch)
                            if pdf.get_x() + chw > right_edge:
                                pdf.ln(lh)
                                pdf.set_x(x0)
                            pdf.cell(chw, lh, ch)
                    else:
                        if pdf.get_x() + cw > right_edge:
                            pdf.ln(lh)
                            pdf.set_x(x0)
                        pdf.cell(cw, lh, chunk)

        COLORS = {
            "concept":     (14, 116, 144),
            "breakdown":   (37,  99, 235),
            "step":        (124, 58, 237),
            "workflow":    (124, 58, 237),
            "application": (5,  150, 105),
            "example":     (5,  150, 105),
            "summary":     (220, 38,  38),
            "takeaway":    (220, 38,  38),
            "key":         (234, 88,  12),
            "formula":     (168, 85, 247),
        }

        def pick_color(text: str):
            low = text.lower()
            for k, c in COLORS.items():
                if k in low:
                    return c
            return (14, 116, 144)

        SZ = 10
        HZ = 12
        LM = 18
        RM = 15
        LH = 6.2
        BIND = 8

        class NotesPDF(FPDF):
            def header(self):
                pass
            def footer(self):
                self.set_y(-14)
                self.set_font("helvetica", "I", 8)
                self.set_text_color(160, 160, 160)
                self.cell(0, 8, f"ALOA Notes  |  Page {self.page_no()}", align="C")

        pdf = NotesPDF(format="A4")
        pdf.set_margins(LM, 20, RM)
        pdf.set_auto_page_break(auto=True, margin=22)
        pdf.add_page()
        epw = pdf.w - LM - RM

        # Measure wrapped title lines portably across all fpdf/fpdf2 versions
        clean_title = clean(strip_md_inline(title or "Lecture Notes"))
        pdf.set_font("helvetica", "B", 16)
        line_count = 1
        cur_w = 0.0
        space_w = pdf.get_string_width(" ")
        for word in clean_title.split(" "):
            ww = pdf.get_string_width(word)
            if cur_w == 0.0:
                cur_w = ww
            elif cur_w + space_w + ww <= epw:
                cur_w += space_w + ww
            else:
                line_count += 1
                cur_w = ww
        banner_h = max(44.0, 22.0 + line_count * 8.5 + 8.0)

        pdf.set_fill_color(10, 15, 30)
        pdf.rect(0, 0, pdf.w, banner_h, style="F")
        pdf.set_fill_color(14, 116, 144)
        pdf.rect(0, 0, 5, banner_h, style="F")

        pdf.set_xy(LM, 9)
        pdf.set_font("helvetica", "B", 7.5)
        pdf.set_text_color(56, 189, 248)
        pdf.cell(epw, 5, "ALOA YOUTUBE NOTES  |  AI-GENERATED STUDY GUIDE", align="L")

        pdf.set_xy(LM, 18)
        pdf.set_font("helvetica", "B", 16)
        pdf.set_text_color(248, 250, 252)
        pdf.multi_cell(epw, 8.5, clean_title)
        pdf.set_y(banner_h + 7)

        blank = 0
        in_code_block = False
        code_lines = []

        def flush_code_block():
            nonlocal code_lines
            if not code_lines:
                return
            pdf.ln(2)
            pdf.set_font("courier", "", 8.5)
            pdf.set_fill_color(241, 245, 249)
            pdf.set_text_color(30, 41, 59)
            for cl in code_lines:
                pdf.set_x(LM + 2)
                pdf.multi_cell(epw - 4, 5.2, " " + clean(cl), fill=True)
            pdf.ln(3)
            code_lines = []

        for raw in content.split("\n"):
            raw_stripped = raw.strip()

            # Fenced code blocks
            if raw_stripped.startswith("```"):
                if in_code_block:
                    flush_code_block()
                    in_code_block = False
                else:
                    in_code_block = True
                    code_lines = []
                continue
            if in_code_block:
                code_lines.append(raw.rstrip())
                continue

            indent_spaces = len(raw) - len(raw.lstrip(" "))
            cs = clean(raw_stripped)

            if cs.startswith("# ") and not cs.startswith("## "):
                continue

            if not cs:
                blank += 1
                if blank <= 1:
                    pdf.ln(LH * 0.5)
                continue
            blank = 0

            # Horizontal rule
            if cs in ("---", "***", "___"):
                y_hr = pdf.get_y() + 2
                pdf.set_draw_color(203, 213, 225)
                pdf.line(LM, y_hr, LM + epw, y_hr)
                pdf.ln(5)
                continue

            # Headings (##, ###, ####)
            if cs.startswith(("## ", "### ", "#### ")):
                level = len(cs) - len(cs.lstrip("#"))
                htext = strip_md_inline(cs.lstrip("#").strip())
                col = pick_color(htext)
                r, g, b = col
                if level >= 4:
                    pdf.ln(3)
                    pdf.set_x(LM)
                    pdf.set_font("helvetica", "B", 10.5)
                    pdf.set_text_color(r, g, b)
                    pdf.multi_cell(epw, 6.5, htext)
                    pdf.ln(1.5)
                else:
                    pdf.ln(5)
                    by = pdf.get_y()
                    pdf.set_fill_color(r, g, b)
                    pdf.rect(LM - 6, by + 0.5, 4, 7.5, style="F")
                    pdf.set_x(LM)
                    pdf.set_font("helvetica", "B", HZ)
                    pdf.set_text_color(r, g, b)
                    pdf.multi_cell(epw, 7.5, htext)
                    y2 = pdf.get_y()
                    lc = tuple(min(255, c + 165) for c in col)
                    pdf.set_draw_color(*lc)
                    pdf.set_line_width(0.3)
                    pdf.line(LM, y2, LM + epw, y2)
                    pdf.set_line_width(0.2)
                    pdf.ln(3.5)
                continue

            # Bullets (preserving sub-bullet indentation)
            if cs.startswith("- ") or cs.startswith("* "):
                extra_indent = 6 if indent_spaces >= 2 else 0
                tx = LM + BIND + extra_indent
                cy = pdf.get_y() + LH / 2 + 0.2
                pdf.set_fill_color(14, 116, 144)
                if extra_indent:
                    pdf.ellipse(LM + extra_indent + 3, cy - 1.0, 1.8, 1.8, style="D")
                else:
                    pdf.ellipse(LM + 2.5, cy - 1.3, 2.3, 2.3, style="F")
                pdf.set_x(tx)
                pdf.set_text_color(30, 41, 59)
                write_rich(pdf, cs[2:].strip(), tx, LH, SZ)
                pdf.ln(LH + 1.5)
                continue

            # Numbered list
            m = re.match(r'^(\d+)\.\s+(.+)$', cs)
            if m:
                tx = LM + BIND
                pdf.set_x(LM + 1)
                pdf.set_font("helvetica", "B", SZ)
                pdf.set_text_color(14, 116, 144)
                pdf.cell(BIND - 1, LH, f"{m.group(1)}.")
                pdf.set_x(tx)
                pdf.set_text_color(30, 41, 59)
                write_rich(pdf, m.group(2), tx, LH, SZ)
                pdf.ln(LH + 1.5)
                continue

            # Normal paragraph (and blockquotes)
            if cs.startswith("> "):
                cs = cs[2:].strip()
            pdf.set_x(LM)
            pdf.set_text_color(30, 41, 59)
            write_rich(pdf, cs, LM, LH, SZ)
            pdf.ln(LH + 1.0)

        if in_code_block:
            flush_code_block()

        pdf.output(out_path)
        return os.path.isfile(out_path) and os.path.getsize(out_path) > 0
    except Exception as e:
        print(f"[PDF] Error: {e}")
        return False


def save_notes_to_file(title, content):
    """Saves structured notes to MD and styled PDF."""
    clean_title = "".join(x for x in title if x.isalnum() or x in " _-").strip()
    if not clean_title:
        clean_title = "Lecture_Notes"

    md_filename = f"{clean_title}.md"
    pdf_filename = f"{clean_title}.pdf"

    with open(md_filename, "w", encoding="utf-8") as f:
        f.write(content)

    ok = render_notes_pdf(title, content, pdf_filename)
    if not ok:
        return md_filename, None, "Error saving PDF"

    return md_filename, pdf_filename, "Success"