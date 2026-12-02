import difflib
import json
import os
import re
import shutil
import time

try:
    import cv2
except ImportError:
    cv2 = None

try:
    import numpy as np
except ImportError:
    np = None

try:
    import pytesseract
except ImportError:
    pytesseract = None

try:
    import mss
except ImportError:
    mss = None

try:
    from google import genai
except ImportError:
    genai = None

# --- CONFIGURATION ---
_default_tesseract = r'C:\Program Files\Tesseract-OCR\tesseract.exe'
if pytesseract is not None:
    pytesseract.pytesseract.tesseract_cmd = (
        _default_tesseract if os.path.exists(_default_tesseract) else (shutil.which("tesseract") or _default_tesseract)
    )

from features.ai_router import (
    GEMINI_MODELS as _ROUTER_GEMINI_MODELS,
    call_feature as _router_call_feature,
    call_gemini_contents as _router_call_gemini_contents,
    get_keys as _router_get_keys,
)

# KEYS — Feature 5 Gemini key pool (up to 5 keys + Groq/OpenRouter fallback)
API_KEYS = _router_get_keys(
    "gemini",
    limit=5,
    extra_env_vars=["GEMINI_API_KEY_F5_1", "GEMINI_API_KEY_F5_2", "GEMINI_API_KEY_F5_3"],
)
if not API_KEYS:
    API_KEYS = [""]
current_key_index = 0

client = None

def configure_genai():
    global current_key_index, client
    try:
        if genai is not None and API_KEYS[current_key_index]:
            client = genai.Client(api_key=API_KEYS[current_key_index])
    except Exception:
        pass
configure_genai()

def rotate_api_key():
    global current_key_index
    current_key_index = (current_key_index + 1) % len(API_KEYS)
    configure_genai()
    print(f"\n ♻️  Switching Key...")


def has_local_ai_keys():
    """Return True if this process has local Gemini, Groq, or OpenRouter API keys configured."""
    return bool(
        _router_get_keys(
            "gemini",
            limit=1,
            extra_env_vars=["GEMINI_API_KEY_F5_1", "GEMINI_API_KEY_F5_2", "GEMINI_API_KEY_F5_3"],
        )
        or _router_get_keys("groq", limit=1)
        or _router_get_keys("openrouter", limit=1)
    )

# --- QUIZ COMPLETION & NOISE MARKERS ---
_QUIZ_END_MARKERS = (
    "quiz completed",
    "test completed",
    "exam completed",
    "assessment completed",
    "test submitted",
    "exam submitted",
    "quiz submitted",
    "thank you for submitting",
    "thanks for submitting",
    "successfully submitted",
    "your score is",
    "final score",
    "results summary",
    "assessment summary",
    "all questions answered",
)

_SUBMIT_CONFIRM_MARKERS = (
    "are you sure you want to submit",
    "confirm submission",
    "ready to submit your test",
    "finish and submit",
    "submit assessment",
)


# --- CORE FUNCTIONS ---

def _get_logical_screen_size():
    try:
        import pyautogui
        w, h = pyautogui.size()
        return int(w), int(h)
    except Exception:
        return None, None


def capture_screen():
    if mss is None or np is None or cv2 is None:
        raise RuntimeError("Local screen capture dependencies (mss, numpy, opencv-python) are not installed.")
    with mss.mss() as sct:
        # Monitor 1 capture
        monitor = sct.monitors[1]
        screenshot = sct.grab(monitor)
        img_np = np.array(screenshot)
        
        # Convert to Grayscale
        gray_image = cv2.cvtColor(img_np, cv2.COLOR_BGRA2GRAY)
        
        # FIX: Sirf Image return kar rahe hain (Tuple nahi)
        return gray_image


def capture_screen_frame():
    """
    Capture Monitor 1 with full color, grayscale, compressed JPEG bytes (for fast Vision upload),
    and monitor/logical dimension metadata for DPI-safe cursor mapping.
    """
    if mss is None or np is None or cv2 is None:
        raise RuntimeError("Local screen capture dependencies (mss, numpy, opencv-python) are not installed.")
    with mss.mss() as sct:
        monitor = sct.monitors[1]
        screenshot = sct.grab(monitor)
        bgra = np.array(screenshot)
        bgr = cv2.cvtColor(bgra, cv2.COLOR_BGRA2BGR)
        gray = cv2.cvtColor(bgra, cv2.COLOR_BGRA2GRAY)
        cap_h, cap_w = gray.shape[:2]
        log_w, log_h = _get_logical_screen_size()

        ok, enc = cv2.imencode(".jpg", bgr, [int(cv2.IMWRITE_JPEG_QUALITY), 85])
        image_mime = "image/jpeg"
        if not ok:
            ok, enc = cv2.imencode(".png", bgr)
            image_mime = "image/png"
        image_bytes = enc.tobytes() if ok else None

        return {
            "bgr": bgr,
            "gray": gray,
            "image_bytes": image_bytes,
            "image_mime": image_mime,
            "png_bytes": image_bytes,
            "width": cap_w,
            "height": cap_h,
            "mon_left": int(monitor.get("left", 0)),
            "mon_top": int(monitor.get("top", 0)),
            "screen_w": log_w or cap_w,
            "screen_h": log_h or cap_h,
        }


def map_norm_point_to_screen(point, meta):
    """Map normalized [0..1000] Vision coordinates [x, y] to screen click coordinates."""
    if not point or not isinstance(point, (list, tuple)) or len(point) < 2:
        return None
    try:
        nx = float(point[0])
        ny = float(point[1])
    except (TypeError, ValueError):
        return None
    if not (0.0 <= nx <= 1000.0 and 0.0 <= ny <= 1000.0):
        return None

    screen_w = int((meta or {}).get("screen_w") or (meta or {}).get("width") or 1920)
    screen_h = int((meta or {}).get("screen_h") or (meta or {}).get("height") or 1080)
    offset_x = int((meta or {}).get("mon_left") or 0)
    offset_y = int((meta or {}).get("mon_top") or 0)

    x = offset_x + int(round((nx / 1000.0) * screen_w))
    y = offset_y + int(round((ny / 1000.0) * screen_h))
    # Avoid PyAutoGUI fail-safe top-left corner (0,0) on accidental edge prediction
    x = max(offset_x + 4, min(offset_x + screen_w - 4, x))
    y = max(offset_y + 4, min(offset_y + screen_h - 4, y))
    return (x, y)


def map_ocr_point_to_screen(point, meta):
    """Scale pixel coordinates from captured image dimensions to logical screen coordinates."""
    if not point or not isinstance(point, (list, tuple)) or len(point) < 2:
        return None
    if not meta:
        return (int(point[0]), int(point[1]))
    cap_w = max(int(meta.get("width") or 1), 1)
    cap_h = max(int(meta.get("height") or 1), 1)
    screen_w = max(int(meta.get("screen_w") or cap_w), 1)
    screen_h = max(int(meta.get("screen_h") or cap_h), 1)
    offset_x = int(meta.get("mon_left") or 0)
    offset_y = int(meta.get("mon_top") or 0)
    sx = offset_x + int(round(float(point[0]) * (screen_w / cap_w)))
    sy = offset_y + int(round(float(point[1]) * (screen_h / cap_h)))
    return (sx, sy)


def compute_visual_signature(gray_img):
    """Compute a fast perceptual hash ignoring top/bottom HUD edge chrome."""
    if gray_img is None or gray_img.size == 0:
        return ""
    import hashlib
    h, w = gray_img.shape[:2]
    # Focus on center content band (skip top 7% header/timer and bottom 2% taskbar)
    y0, y1 = int(h * 0.07), int(h * 0.96)
    crop = gray_img[y0:y1, :] if y1 > y0 else gray_img
    small = cv2.resize(crop, (64, 36), interpolation=cv2.INTER_AREA)
    quantized = (small >> 4).astype(np.uint8)
    return hashlib.md5(quantized.tobytes()).hexdigest()[:12]


def normalize_question_signature(text):
    """Normalize a question string for duplicate/unchanged-question detection."""
    toks = re.findall(r"[a-z0-9]+", (text or "").lower())
    return " ".join(toks[:24])


def parse_progress_is_last(progress_str):
    """Return True if progress text clearly indicates current == total (e.g., '30 / 30')."""
    if not progress_str:
        return False
    m = re.search(r"(\d+)\s*(?:/|of)\s*(\d+)", str(progress_str), re.IGNORECASE)
    if not m:
        return False
    cur, tot = int(m.group(1)), int(m.group(2))
    return tot > 0 and cur >= tot


def detect_completion_from_text(text):
    """Check raw OCR text for strong quiz-finished or final-submit-confirmation signals."""
    low = " ".join((text or "").lower().split())
    if not low:
        return None
    if any(marker in low for marker in _SUBMIT_CONFIRM_MARKERS):
        return "submit_confirmation"
    if any(marker in low for marker in _QUIZ_END_MARKERS):
        return "quiz_finished"
    return None

def extract_text_with_coords(image):
    try:
        if image is None or cv2 is None or np is None or pytesseract is None:
            return None, None

        # Invert dark-background screens so Tesseract sees dark text on light paper
        if float(np.mean(image)) < 110.0:
            image = cv2.bitwise_not(image)

        # Upscale smaller captures for sharper OCR on UI buttons and options
        h_img, w_img = image.shape[:2]
        scale = 1.0
        if w_img < 1280:
            scale = 1.5
            image = cv2.resize(image, None, fx=scale, fy=scale, interpolation=cv2.INTER_CUBIC)

        # Simple Threshold (Black & White) - Best for Text
        _, thresh = cv2.threshold(image, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)

        data = pytesseract.image_to_data(thresh, output_type=pytesseract.Output.DICT)
        if scale != 1.0:
            for key in ("left", "top", "width", "height"):
                data[key] = [int(v / scale) for v in data[key]]

        full_text = " ".join([word for word in data['text'] if word.strip() != ""])
        return full_text, data
    except Exception as e:
        print(f"Vision Error: {e}")
        return None, None


def _parse_ai_json(raw_text):
    clean_text = (raw_text or "").replace("```json", "").replace("```", "").strip()
    match = re.search(r"\{.*\}", clean_text, re.DOTALL)
    if match:
        clean_text = match.group(0)
    parsed = json.loads(clean_text)
    if not isinstance(parsed, dict):
        raise ValueError("AI response is not a JSON object.")
    parsed.setdefault("has_mcq", bool(parsed.get("correct_option_text") or parsed.get("option_letter")))
    if parsed.get("screen_type") in ("quiz_finished", "submit_confirmation"):
        parsed["has_mcq"] = False
    if not parsed.get("is_last_question") and parsed.get("question_progress"):
        parsed["is_last_question"] = parse_progress_is_last(parsed.get("question_progress"))
    return parsed


def analyze_screen_with_vision(image_or_png, mime_type="image/png"):
    """
    Analyze the exam screen visually using Gemini Vision.
    Reads MCQ question/options without OCR mangling, detects quiz completion or final question,
    and returns normalized [0..1000] answer_point & next_point coordinates.
    """
    try:
        from google.genai import types
    except Exception as e:
        return {"error": f"google-genai unavailable: {e}"}

    png_bytes = None
    if isinstance(image_or_png, (bytes, bytearray)):
        png_bytes = bytes(image_or_png)
    elif image_or_png is not None and cv2 is not None:
        ok, enc = cv2.imencode(".png", image_or_png)
        if ok:
            png_bytes = enc.tobytes()

    if not png_bytes:
        return {"error": "Empty screenshot buffer for Vision analysis."}

    prompt = """You are ALOA Exam Pilot — an expert MCQ Solver analyzing a desktop screenshot.
RULES:
1. Ignore any small floating widget or overlay titled "ALOA Pilot", "ALOA Exam Pilot", or showing "Stop Pilot" / "Latest Answer". Analyze ONLY the underlying exam/quiz screen.
2. Detect whether an active multiple-choice question with selectable options is currently visible (`has_mcq`: true/false).
   - If the exam has ended (scorecard, thank you, "test submitted", dashboard, results summary, "test completed"), set `"has_mcq": false` and `"screen_type": "quiz_finished"`.
   - If a final "Confirm Submit / Are you sure you want to finish?" modal is open without an active question, set `"has_mcq": false` and `"screen_type": "submit_confirmation"`.
   - Otherwise if an active MCQ is visible, set `"has_mcq": true` and `"screen_type": "mcq"`.
3. Look for a question counter such as "1 / 30", "Question 10 of 10", etc. Put it in `"question_progress"` (or null).
   Set `"is_last_question": true` ONLY if we are on the final question (e.g., 30 / 30) OR the main Next button is visibly disabled/missing.
4. Read the question and every option carefully (preserve exact code syntax like `/`, `println`, parentheses, math symbols).
5. Pick the single best option and locate coordinates in normalized [0..1000] scale (`[x, y]` where 0,0 is top-left and 1000,1000 is bottom-right of THIS image):
   - `"answer_point"`: `[x, y]` center of the radio circle, checkbox, or option row to click.
   - `"next_point"`: `[x, y]` center of the main navigation button labeled `Next`, `Save & Next`, `Save & Continue`, or `Continue` (ALWAYS prefer the primary bottom navigation button over a tiny top-bar link). Set `null` if missing, disabled, or if the only navigation button is `Submit` / `Finish Exam` (NEVER point `next_point` at `Submit` or `Finish`!).
Return STRICT JSON only:
{
  "has_mcq": true,
  "screen_type": "mcq",
  "question_summary": "short normalized summary of the question stem",
  "question_progress": "1 / 30",
  "is_last_question": false,
  "correct_option_text": "exact visible option text without A/B/C/D prefix",
  "option_letter": "A",
  "confidence": "High",
  "reason": "1 concise sentence",
  "answer_point": [550, 290],
  "next_point": [933, 960]
}"""

    try:
        raw_text = _router_call_gemini_contents(
            [types.Part.from_bytes(data=png_bytes, mime_type=mime_type), prompt],
            models=_ROUTER_GEMINI_MODELS,
            key_limit=5,
            extra_env_vars=["GEMINI_API_KEY_F5_1", "GEMINI_API_KEY_F5_2", "GEMINI_API_KEY_F5_3"],
            feature_name="feature_5_vision",
        )
        return _parse_ai_json(raw_text)
    except Exception as e:
        return {"error": str(e)}


def get_ai_answer(context_text):
    completion_type = detect_completion_from_text(context_text)
    if completion_type:
        return {
            "has_mcq": False,
            "screen_type": completion_type,
            "question_progress": None,
            "is_last_question": False,
            "reason": "Completion or final submission screen detected.",
        }

    prompt = f"""
    You are an expert Quiz & MCQ Solver reading OCR text from a test screen.
    Ignore any small widget text mentioning "ALOA Pilot" or "Stop Pilot".
    If there is NO multiple-choice question on the screen (e.g., exam finished, score summary, submit confirmation, thank you page, dashboard, or blank), set "has_mcq": false and set "screen_type" to "quiz_finished", "submit_confirmation", or "other".
    Otherwise identify the single best answer option accurately. Also detect any question counter (like "1/30") in "question_progress" and whether it is the last question in "is_last_question".
    TEXT: "{context_text}"
    FORMAT (Strict JSON only, no markdown):
    {{"has_mcq": true, "screen_type": "mcq", "question_summary": "short summary", "question_progress": null, "is_last_question": false, "correct_option_text": "Exact option text without A/B/C/D prefix", "option_letter": "A", "confidence": "High", "reason": "1 concise sentence"}}
    """
    try:
        raw_text = _router_call_feature(
            "feature_5",
            prompt,
            models_by_provider={"gemini": _ROUTER_GEMINI_MODELS},
            extra_env_by_provider={
                "gemini": ["GEMINI_API_KEY_F5_1", "GEMINI_API_KEY_F5_2", "GEMINI_API_KEY_F5_3"]
            },
            temperature=0.1,
            max_tokens=700,
            timeout=30,
            title="ALOA Exam Pilot",
        )
        return _parse_ai_json(raw_text)
    except Exception as e:
        return {"error": str(e)}


def _norm_token(tok):
    return re.sub(r"[^a-z0-9]", "", (tok or "").lower())


def _split_alnum_tokens(text):
    return re.findall(r"[a-z0-9]+", (text or "").lower())


def _extract_ocr_words(ocr_data):
    ocr_words = []
    n_boxes = len((ocr_data or {}).get('text', []))
    for i in range(n_boxes):
        raw_tok = ocr_data['text'][i]
        norm = _norm_token(raw_tok)
        if norm:
            x = ocr_data['left'][i]
            y = ocr_data['top'][i]
            w = ocr_data['width'][i]
            h = ocr_data['height'][i]
            ocr_words.append((norm, raw_tok.strip(), x + w // 2, y + h // 2))
    return ocr_words


def _group_ocr_lines(ocr_words, y_tolerance=18):
    """Group OCR words into horizontal rows sorted top-to-bottom, left-to-right."""
    if not ocr_words:
        return []
    ordered = sorted(ocr_words, key=lambda item: (item[3], item[2]))
    lines = []
    for item in ordered:
        if not lines or abs(item[3] - lines[-1]["avg_y"]) > y_tolerance:
            lines.append({"items": [item], "avg_y": float(item[3])})
        else:
            lines[-1]["items"].append(item)
            ys = [w[3] for w in lines[-1]["items"]]
            lines[-1]["avg_y"] = sum(ys) / len(ys)
    for line in lines:
        line["items"].sort(key=lambda w: w[2])
    return lines


def find_coordinates_of_text(target_text, ocr_data, option_letter=None):
    """
    Locate screen coordinates for `target_text` using line-aware fuzzy/token matching,
    punct-split code matching, contiguous window matching, and option-letter fallback.
    """
    if not ocr_data:
        return None

    ocr_words = _extract_ocr_words(ocr_data)
    if not ocr_words:
        return None

    target_str = (target_text or "").strip()
    target_norm_words = [_norm_token(w) for w in target_str.split() if _norm_token(w)]
    target_sub_tokens = _split_alnum_tokens(target_str)

    if target_sub_tokens:
        # 1. Line-level matching (best for code/formula options vs long question stems)
        lines = _group_ocr_lines(ocr_words)
        target_joined = " ".join(target_sub_tokens)
        best_line_score = 0.0
        best_line_coords = None
        for line in lines:
            line_raw = " ".join(w[1] for w in line["items"])
            low_line = line_raw.lower()
            if "aloa pilot" in low_line or "stop pilot" in low_line:
                continue
            line_sub = _split_alnum_tokens(line_raw)
            if not line_sub:
                continue
            line_joined = " ".join(line_sub)
            seq_ratio = difflib.SequenceMatcher(None, target_joined, line_joined).ratio()
            # Symmetric F1 overlap over multiset-like counts prevents spurious matches inside long stems
            matched_cnt = sum(min(target_sub_tokens.count(t), line_sub.count(t)) for t in set(target_sub_tokens))
            prec = matched_cnt / max(len(line_sub), 1)
            rec = matched_cnt / max(len(target_sub_tokens), 1)
            f1 = (2 * prec * rec / (prec + rec)) if (prec + rec) > 0 else 0.0
            score = 0.55 * f1 + 0.45 * seq_ratio
            if score > best_line_score:
                best_line_score = score
                mid = line["items"][len(line["items"]) // 2]
                best_line_coords = (mid[2], mid[3])

        if best_line_coords and best_line_score >= 0.58:
            return best_line_coords

    if target_norm_words:
        # 2. Contiguous multi-word sequence scoring fallback
        best_score = 0
        best_coords = None
        win = len(target_norm_words)
        for i in range(len(ocr_words)):
            window = [w[0] for w in ocr_words[i:i + win + 2]]
            matched = sum(1 for t in target_norm_words if t in window)
            score = matched / max(len(target_norm_words), 1)
            if matched > best_score and score >= 0.5:
                best_score = matched
                mid_idx = min(i + max(win // 2, 0), len(ocr_words) - 1)
                best_coords = (ocr_words[mid_idx][2], ocr_words[mid_idx][3])

        if best_coords:
            return best_coords

        # 3. Single distinctive word fallback
        search_word = next((t for t in target_norm_words if len(t) > 2), target_norm_words[0])
        for norm, _raw, cx, cy in ocr_words:
            if search_word in norm and len(norm) > 1:
                return (cx, cy)

    # 4. Option letter fallback (e.g., "A)", "B.", "(C)")
    if option_letter:
        letter = re.sub(r"[^a-z]", "", option_letter.lower())
        if letter:
            for _norm, raw, cx, cy in ocr_words:
                low = raw.lower()
                if low in (f"{letter})", f"{letter}.", f"({letter})", f"[{letter}]"):
                    return (cx, cy)

    return None


def find_next_button_coords(ocr_data):
    """
    Locate screen coordinates of the quiz 'Next' / 'Save & Next' navigation button.
    Prioritizes multi-word phrases like 'save & next' / 'next question' over plain 'next'.
    Never selects 'Submit' or 'Finish' alone, and avoids tiny top-bar nav links if a bottom button exists.
    """
    ocr_words = _extract_ocr_words(ocr_data)
    if not ocr_words:
        return None

    phrases = [
        ("save", "next"),
        ("save", "and", "next"),
        ("next", "question"),
        ("save", "continue"),
    ]
    phrase_hits = []
    for p in phrases:
        plen = len(p)
        for i in range(len(ocr_words) - plen + 1):
            if ocr_words[i][0] != p[0]:
                continue
            slice_words = ocr_words[i:i + plen + 1]
            slice_norms = [w[0] for w in slice_words]
            if all(word in slice_norms for word in p):
                last_idx = max(slice_norms.index(word) for word in p)
                cx = (slice_words[0][2] + slice_words[last_idx][2]) // 2
                cy = (slice_words[0][3] + slice_words[last_idx][3]) // 2
                phrase_hits.append((cy, cx))

    if phrase_hits:
        phrase_hits.sort(reverse=True)
        return (phrase_hits[0][1], phrase_hits[0][0])

    # Single-word button fallbacks ("next", "continue") — prefer lower half of screen (navigation bar)
    single_candidates = []
    for norm, _raw, cx, cy in ocr_words:
        if norm in ("next", "continue", "proceed", "forward"):
            single_candidates.append((cy, cx))
    if single_candidates:
        single_candidates.sort(reverse=True)  # lowest Y = bottom navigation button
        cy, cx = single_candidates[0]
        return (cx, cy)

    return None