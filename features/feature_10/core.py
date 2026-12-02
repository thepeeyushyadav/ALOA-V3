"""
╔══════════════════════════════════════════════════════════════════╗
║  ALOA RADAR — Feature 10 Core Engine (v3.0)                     ║
║  Sources: HN · Dev.to · GitHub · Reddit · PyPI · Company News   ║
║  Intel: Resume-aware · 5-section Professional AI Report         ║
╚══════════════════════════════════════════════════════════════════╝
"""

import os
import re
import json
import time
import hashlib
import requests
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date, datetime

try:
    from bs4 import BeautifulSoup  # type: ignore[import]
    BS4_AVAILABLE = True
except ImportError:
    BeautifulSoup = None  # type: ignore[assignment,misc]
    BS4_AVAILABLE = False

from features.ai_router import (
    call_feature as _router_call_feature,
    get_keys as _router_get_keys,
)

_radar_groq_keys = _router_get_keys("groq", limit=2)
GROQ_API_KEY = _radar_groq_keys[0] if _radar_groq_keys else os.environ.get("GROQ_API_KEY", "")

FEATURE_DIR    = os.path.dirname(os.path.abspath(__file__))
CACHE_DIR      = os.path.join(FEATURE_DIR, "cache")
ALOA_ROOT      = os.path.dirname(os.path.dirname(FEATURE_DIR))
WATCHLIST_PATH = os.path.join(ALOA_ROOT, "radar_watchlist.json")

DEFAULT_WATCHLIST = {
    "user_name":        "",
    "current_role":     "",
    "career_interests": [],
    "target_companies": [],
    "tech_stack":       ["Python", "JavaScript"],
    "keywords":         [],
    "subreddits":       ["programming", "Python", "webdev"],
    "packages":         [],
    "npm_packages":     [],
    "resume_text":      "",     # optional — enhances AI report quality
}

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0.0.0 Safari/537.36"
    )
}

REDDIT_HEADERS = {
    "User-Agent": "ALOA-Radar/3.0 (personal developer intel brief)"
}

# Report section keys — must match exactly what we ask the AI to output
REPORT_SECTIONS = [
    "CURRENT AFFAIRS",
    "TECH NEWS",
    "TRENDING TECH",
    "GENERAL KNOWLEDGE",
    "SUGGESTIONS",
]


# ──────────────────────────────────────────────────────────
#  UTILITIES
# ──────────────────────────────────────────────────────────

def strip_markdown(text):
    """Remove markdown formatting so AI output renders cleanly in terminal."""
    text = re.sub(r'\*\*([^*]+)\*\*', r'\1', text)
    text = re.sub(r'\*([^*]+)\*',     r'\1', text)
    text = re.sub(r'#{1,6}\s*',       '',    text)
    text = re.sub(r'`([^`]+)`',       r'\1', text)
    text = re.sub(r'\[([^\]]+)\]\([^)]+\)', r'\1', text)
    return text.strip()


def _to_devto_tag(name):
    """Normalize a tech name to a Dev.to-compatible tag."""
    return re.sub(r'[\s\-\.]+', '', name.lower())


def extract_pdf_text(path, max_chars=5000):
    """Extract text from a PDF file (up to max_chars) via PyPDF2 with pdfminer fallback."""
    text = ""
    try:
        import PyPDF2
        with open(path, "rb") as f:
            reader = PyPDF2.PdfReader(f)
            for page in reader.pages[:8]:
                text += (page.extract_text() or "") + "\n"
                if len(text) >= max_chars:
                    break
        if text.strip():
            return text[:max_chars].strip()
    except Exception:
        pass

    try:
        from pdfminer.high_level import extract_text as pdfminer_extract
        text = pdfminer_extract(path) or ""
        if text.strip():
            return text[:max_chars].strip()
    except Exception:
        pass
    return ""


def normalize_watchlist(data=None):
    """Normalize a watchlist dict, coercing lists/strings cleanly and keeping schema defaults."""
    raw = data if isinstance(data, dict) else {}
    out = {}
    for k, default_val in DEFAULT_WATCHLIST.items():
        val = raw.get(k, default_val)
        if isinstance(default_val, list):
            if isinstance(val, str):
                items = [x.strip() for x in val.split(",") if x.strip()]
            elif isinstance(val, list):
                items = [str(x).strip() for x in val if str(x).strip()]
            else:
                items = list(default_val)
            # Preserve order while deduplicating case-insensitively
            seen = set()
            deduped = []
            for item in items:
                key = item.lower()
                if key not in seen:
                    seen.add(key)
                    deduped.append(item)
            out[k] = deduped
        else:
            out[k] = str(val or "").strip() if val is not None else ""
    return out


def watchlist_fingerprint(watchlist):
    """Stable short hash of a watchlist so stale-stack cache entries auto-invalidate."""
    wl = normalize_watchlist(watchlist)
    canonical = {
        "user_name": wl["user_name"],
        "current_role": wl["current_role"],
        "target_companies": sorted(x.lower() for x in wl["target_companies"]),
        "tech_stack": sorted(x.lower() for x in wl["tech_stack"]),
        "keywords": sorted(x.lower() for x in wl["keywords"]),
        "packages": sorted(x.lower() for x in wl["packages"]),
        "npm_packages": sorted(x.lower() for x in wl["npm_packages"]),
        "resume_sha": hashlib.sha256(wl["resume_text"][:2000].encode("utf-8")).hexdigest()[:12],
    }
    raw = json.dumps(canonical, sort_keys=True)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]


# ──────────────────────────────────────────────────────────
#  WATCHLIST
# ──────────────────────────────────────────────────────────

def load_watchlist(watchlist_path=None):
    target = watchlist_path or WATCHLIST_PATH
    if os.path.exists(target):
        try:
            with open(target, "r", encoding="utf-8") as f:
                data = json.load(f)
            return normalize_watchlist(data)
        except Exception:
            pass
    return None


def save_watchlist(data, watchlist_path=None):
    target = watchlist_path or WATCHLIST_PATH
    parent = os.path.dirname(os.path.abspath(target))
    if parent:
        os.makedirs(parent, exist_ok=True)
    clean = normalize_watchlist(data)
    with open(target, "w", encoding="utf-8") as f:
        json.dump(clean, f, indent=2, ensure_ascii=False)
    return clean


# ──────────────────────────────────────────────────────────
#  CACHE  (one file per calendar day)
# ──────────────────────────────────────────────────────────

def _cache_path(cache_dir=None):
    target_dir = cache_dir or CACHE_DIR
    os.makedirs(target_dir, exist_ok=True)
    return os.path.join(target_dir, f"brief_{date.today().strftime('%Y%m%d')}.json")


def load_cache(cache_dir=None):
    p = _cache_path(cache_dir)
    if os.path.exists(p):
        try:
            with open(p, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            pass
    return None


def save_cache(data, cache_dir=None):
    data["cached_at"] = datetime.now().isoformat()
    with open(_cache_path(cache_dir), "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)


# ──────────────────────────────────────────────────────────
#  HTTP HELPER
# ──────────────────────────────────────────────────────────

def _get(url, timeout=12, hdrs=None, **kwargs):
    try:
        r = requests.get(url, timeout=timeout, headers=hdrs or HEADERS, **kwargs)
        r.raise_for_status()
        return r
    except Exception:
        return None


def _extract_og_image_fast(url):
    """Attempt a fast, bounded HEAD/first-chunk read to extract og:image / twitter:image."""
    if not url or not url.startswith(("http://", "https://")):
        return ""
    if "news.google.com" in url or "news.ycombinator.com" in url:
        return ""
    try:
        from urllib.parse import urljoin
        r = _get(url, timeout=2.5, stream=True)
        if not r:
            return ""
        raw = b""
        if hasattr(r, "iter_content"):
            for chunk in r.iter_content(chunk_size=8192):
                raw += chunk
                if len(raw) >= 32768:
                    break
            try:
                r.close()
            except Exception:
                pass
        else:
            raw = (getattr(r, "content", b"") or b"")[:32768]
        html = raw.decode("utf-8", errors="ignore")
        for pat in (
            r'<meta[^>]+property=["\']og:image["\'][^>]+content=["\']([^"\']+)["\']',
            r'<meta[^>]+content=["\']([^"\']+)["\'][^>]+property=["\']og:image["\']',
            r'<meta[^>]+name=["\']twitter:image(?::src)?["\'][^>]+content=["\']([^"\']+)["\']',
        ):
            m = re.search(pat, html, re.IGNORECASE)
            if m:
                img = urljoin(url, m.group(1).strip())
                if img.startswith(("http://", "https://")) and not img.lower().endswith(".ico"):
                    return img
    except Exception:
        pass
    return ""


# ──────────────────────────────────────────────────────────
#  SOURCE: HACKER NEWS
# ──────────────────────────────────────────────────────────

def fetch_hackernews(keywords=None, limit=5):
    """Top HN stories fetched concurrently — keyword matches first, top stories as fill."""
    r = _get("https://hacker-news.firebaseio.com/v0/topstories.json")
    if not r:
        return []

    ids = (r.json() or [])[:35]
    kws = [k.lower().strip() for k in (keywords or []) if str(k).strip()]

    def _fetch_item(sid):
        sr = _get(f"https://hacker-news.firebaseio.com/v0/item/{sid}.json", timeout=8)
        if not sr:
            return None
        try:
            item = sr.json()
        except Exception:
            return None
        if not item or item.get("type") != "story" or not item.get("title"):
            return None
        return {
            "title":    item.get("title", ""),
            "url":      item.get("url") or f"https://news.ycombinator.com/item?id={sid}",
            "score":    item.get("score", 0),
            "comments": item.get("descendants", 0),
        }

    ordered = [None] * len(ids)
    with ThreadPoolExecutor(max_workers=10) as pool:
        futs = {pool.submit(_fetch_item, sid): idx for idx, sid in enumerate(ids)}
        for fut in as_completed(futs):
            idx = futs[fut]
            try:
                ordered[idx] = fut.result()
            except Exception:
                ordered[idx] = None

    hits, fallback = [], []
    for entry in ordered:
        if not entry:
            continue
        t_low = entry["title"].lower()
        (hits if (kws and any(kw in t_low for kw in kws)) else fallback).append(entry)

    selected = (hits + fallback)[:limit]
    if selected:
        with ThreadPoolExecutor(max_workers=min(6, len(selected))) as img_pool:
            imgs = list(img_pool.map(lambda it: _extract_og_image_fast(it.get("url", "")), selected))
            for item, img in zip(selected, imgs):
                if img:
                    item["image"] = img
    return selected


# ──────────────────────────────────────────────────────────
#  SOURCE: DEV.TO  (properly tag-normalized)
# ──────────────────────────────────────────────────────────

def fetch_devto(tags=None, limit=6):
    """Top Dev.to articles for the user's tech tags fetched concurrently."""
    raw_tags = [t for t in (tags or []) if _to_devto_tag(t)][:5]
    if not raw_tags:
        return []

    def _fetch_tag(raw_tag):
        tag = _to_devto_tag(raw_tag)
        r = _get("https://dev.to/api/articles", params={"tag": tag, "per_page": 6, "top": 7}, timeout=10)
        if not r:
            return []
        try:
            return [(raw_tag, a) for a in (r.json() or [])]
        except Exception:
            return []

    articles, seen = [], set()
    with ThreadPoolExecutor(max_workers=min(5, len(raw_tags))) as pool:
        for batch in pool.map(_fetch_tag, raw_tags):
            for raw_tag, a in batch:
                url = a.get("url", "")
                if url and url not in seen:
                    seen.add(url)
                    articles.append({
                        "title":     a.get("title", ""),
                        "url":       url,
                        "author":    a.get("user", {}).get("name", "unknown"),
                        "reactions": a.get("positive_reactions_count", 0),
                        "tag":       raw_tag,
                        "image":     a.get("cover_image") or a.get("social_image") or "",
                    })

    articles.sort(key=lambda x: x["reactions"], reverse=True)
    return articles[:limit]


# ──────────────────────────────────────────────────────────
#  SOURCE: GITHUB TRENDING
# ──────────────────────────────────────────────────────────

def fetch_github_trending(limit=5):
    """Scrape GitHub Trending page. Requires beautifulsoup4."""
    repos = []
    if not BS4_AVAILABLE:
        return repos
    r = _get("https://github.com/trending")
    if not r:
        return repos

    soup = BeautifulSoup(r.text, "html.parser")
    for card in soup.find_all("article", class_="Box-row")[:int(limit)]:
        try:
            h2   = card.find("h2")
            link = h2.find("a") if h2 else None
            if not link:
                continue
            path    = link.get("href", "").strip("/")
            desc_el = card.find("p")
            desc    = desc_el.get_text(strip=True) if desc_el else ""

            stars_today = ""
            for span in card.find_all("span"):
                txt = span.get_text(strip=True)
                if "stars today" in txt:
                    stars_today = txt.replace("stars today", "").strip()
                    break

            repos.append({
                "name":        path.replace("/", " / "),
                "url":         f"https://github.com/{path}",
                "description": desc[:100],
                "stars_today": stars_today,
                "image":       f"https://opengraph.githubassets.com/1/{path}" if "/" in path else "",
            })
        except Exception:
            continue

    return repos


# ──────────────────────────────────────────────────────────
#  SOURCE: REDDIT
# ──────────────────────────────────────────────────────────

def fetch_reddit(subreddits=None, limit=5):
    """Hot non-stickied posts via Reddit's public JSON API."""
    return []  # Bypassed due to Reddit API 403 blocks
    
    posts = []
    for sub in (subreddits or ["programming"])[:3]:
        r = _get(f"https://www.reddit.com/r/{sub}/hot.json",
                 params={"limit": 8}, hdrs=REDDIT_HEADERS)
        if r:
            try:
                for child in r.json()["data"]["children"]:
                    post = child["data"]
                    if post.get("stickied"):
                        continue
                    posts.append({
                        "title":     post.get("title", ""),
                        "url":       f"https://reddit.com{post.get('permalink', '')}",
                        "score":     post.get("score", 0),
                        "subreddit": sub,
                    })
            except Exception:
                pass
        time.sleep(0.5)

    posts.sort(key=lambda x: x["score"], reverse=True)
    return posts[:limit]


# ──────────────────────────────────────────────────────────
#  SOURCE: GOOGLE NEWS RSS HELPER (Company + Global Field)
# ──────────────────────────────────────────────────────────

def _fetch_google_news_rss(query_str, limit=4):
    """Parse headlines from Google News RSS for a query string."""
    query = requests.utils.quote(query_str)
    url = f"https://news.google.com/rss/search?q={query}&hl=en-IN&gl=IN&ceid=IN:en"
    r = _get(url, timeout=10)
    if not r:
        return []
    items = []
    try:
        root = ET.fromstring(r.content)
        for item in root.findall(".//item"):
            if len(items) >= limit:
                break
            raw_title = (item.findtext("title") or "").strip()
            source = ""
            title = raw_title
            if " - " in raw_title:
                title, source = [p.strip() for p in raw_title.rsplit(" - ", 1)]
            link = (item.findtext("link") or "").strip()
            pub_date = (item.findtext("pubDate") or "").strip()
            if pub_date:
                # Trim "Mon, 01 Dec 2026 12:30:00 GMT" -> "01 Dec 2026"
                parts = pub_date.split()
                if len(parts) >= 4:
                    pub_date = " ".join(parts[1:4])
            if title:
                items.append({
                    "title": title,
                    "source": source,
                    "url": link,
                    "published": pub_date,
                })
    except ET.ParseError:
        pass
    return items


def fetch_company_news(companies, limit_per=2):
    """Fetch recent headlines concurrently for each target company via Google News RSS."""
    targets = [str(c).strip() for c in (companies or []) if str(c).strip()][:6]
    if not targets:
        return []

    def _for_company(company):
        rows = _fetch_google_news_rss(f'"{company}"', limit=limit_per)
        return [
            {"company": company, "title": r["title"], "url": r["url"], "source": r["source"], "published": r["published"]}
            for r in rows
        ]

    all_news = []
    with ThreadPoolExecutor(max_workers=min(6, len(targets))) as pool:
        for batch in pool.map(_for_company, targets):
            all_news.extend(batch)
    return all_news


def fetch_field_news(tech_stack=None, current_role="", keywords=None, limit=8):
    """Fetch global current affairs and industry news tailored to user's role, field, and stack."""
    stack = [str(s).strip() for s in (tech_stack or []) if str(s).strip()]
    kws = [str(k).strip() for k in (keywords or []) if str(k).strip()]
    role = str(current_role or "").strip()

    queries = []
    if stack:
        top_stack = " OR ".join(f'"{s}"' if " " in s else s for s in stack[:4])
        queries.append(("Tech Stack", f"({top_stack}) software update OR release OR technology when:14d"))
    if role or kws:
        focus = [role] if role else []
        focus.extend(kws[:3])
        terms = " OR ".join(f'"{f}"' if " " in f else f for f in focus if f)
        if terms:
            queries.append(("Your Field", f"({terms}) industry news OR trends when:14d"))
    queries.append(("Global Tech", "artificial intelligence software engineering tech news when:14d"))

    all_items, seen_titles = [], set()
    with ThreadPoolExecutor(max_workers=len(queries)) as pool:
        futs = {pool.submit(_fetch_google_news_rss, q, 4): label for label, q in queries}
        for fut in as_completed(futs):
            label = futs[fut]
            try:
                rows = fut.result()
            except Exception:
                rows = []
            for r in rows:
                t_key = r["title"].lower()
                if t_key not in seen_titles:
                    seen_titles.add(t_key)
                    all_items.append({
                        "topic": label,
                        "title": r["title"],
                        "source": r["source"],
                        "url": r["url"],
                        "published": r["published"],
                    })
    return all_items[:limit]


# ──────────────────────────────────────────────────────────
#  SOURCE: PYPI & NPM VERSION TRACKERS (UPGRADES)
# ──────────────────────────────────────────────────────────

def fetch_pypi_updates(packages):
    """Latest released version for each tracked PyPI package fetched concurrently."""
    pkgs = [str(p).strip().lower() for p in (packages or []) if str(p).strip()][:12]
    if not pkgs:
        return []

    def _fetch_one(pkg):
        r = _get(f"https://pypi.org/pypi/{requests.utils.quote(pkg)}/json", timeout=8)
        if not r:
            return None
        try:
            info = r.json()["info"]
            return {
                "package": pkg,
                "latest":  info["version"],
                "summary": (info.get("summary") or "")[:120],
                "url":     f"https://pypi.org/project/{pkg}/",
            }
        except Exception:
            return None

    updates = []
    with ThreadPoolExecutor(max_workers=min(8, len(pkgs))) as pool:
        for res in pool.map(_fetch_one, pkgs):
            if res:
                updates.append(res)
    return updates


def fetch_npm_updates(packages):
    """Latest released version for each tracked npm package fetched concurrently."""
    pkgs = [str(p).strip().lower() for p in (packages or []) if str(p).strip()][:12]
    if not pkgs:
        return []

    def _fetch_one(pkg):
        r = _get(f"https://registry.npmjs.org/{requests.utils.quote(pkg, safe='@/')}/latest", timeout=8)
        if not r:
            return None
        try:
            data = r.json()
            ver = data.get("version", "")
            if not ver:
                return None
            return {
                "package": pkg,
                "latest": ver,
                "description": (data.get("description") or "")[:120],
                "url": f"https://www.npmjs.com/package/{pkg}",
            }
        except Exception:
            return None

    updates = []
    with ThreadPoolExecutor(max_workers=min(8, len(pkgs))) as pool:
        for res in pool.map(_fetch_one, pkgs):
            if res:
                updates.append(res)
    return updates


# ──────────────────────────────────────────────────────────
#  RESUME -> WATCHLIST EXTRACTION & PROFILE ADAPTER
# ──────────────────────────────────────────────────────────

_TECH_TO_PYPI = {
    "fastapi": "fastapi", "langchain": "langchain", "langgraph": "langgraph",
    "django": "django", "flask": "flask", "pytorch": "torch", "torch": "torch",
    "tensorflow": "tensorflow", "scikit-learn": "scikit-learn", "pandas": "pandas",
    "numpy": "numpy", "openai": "openai", "anthropic": "anthropic",
    "pydantic": "pydantic", "streamlit": "streamlit", "opencv": "opencv-python",
    "transformers": "transformers", "celery": "celery",
}

_TECH_TO_NPM = {
    "next.js": "next", "nextjs": "next", "react": "react", "reactjs": "react",
    "react.js": "react", "typescript": "typescript", "tailwind": "tailwindcss",
    "tailwindcss": "tailwindcss", "express": "express", "expressjs": "express",
    "nestjs": "@nestjs/core", "vite": "vite", "prisma": "prisma", "vue": "vue",
}

_KNOWN_STACK_TERMS = [
    ("Python", [r"\bpython\b"]), ("JavaScript", [r"\bjavascript\b", r"\bjs\b"]), ("TypeScript", [r"\btypescript\b", r"\bts\b"]),
    ("Java", [r"\bjava\b"]), ("Go", [r"\bgolang\b", r"(?:^|[\s,/|])go(?:$|[\s,/|])"]), ("Rust", [r"\brust\b"]),
    ("C++", [r"(?:^|[\s,/|])c\+\+(?:$|[\s,/|])"]), ("React", [r"\breact(?:\.js|js)?\b"]), ("Next.js", [r"\bnext(?:\.js|js)\b"]),
    ("Node.js", [r"\bnode(?:\.js|js)\b"]), ("FastAPI", [r"\bfastapi\b"]), ("Django", [r"\bdjango\b"]),
    ("Flask", [r"\bflask\b"]), ("Spring Boot", [r"\bspring\s*boot\b"]), ("Docker", [r"\bdocker\b"]),
    ("Kubernetes", [r"\bkubernetes\b", r"\bk8s\b"]), ("AWS", [r"\baws\b", r"\bamazon web services\b"]),
    ("PostgreSQL", [r"\bpostgresql\b", r"\bpostgres\b"]), ("MongoDB", [r"\bmongodb\b"]), ("Redis", [r"\bredis\b"]),
    ("Machine Learning", [r"\bmachine learning\b"]), ("Deep Learning", [r"\bdeep learning\b"]),
    ("Generative AI", [r"\bgenerative ai\b", r"\bgenai\b", r"\bllms?\b"]), ("LangChain", [r"\blangchain\b"]),
    ("LangGraph", [r"\blanggraph\b"]), ("PyTorch", [r"\bpytorch\b"]), ("TensorFlow", [r"\btensorflow\b"]),
    ("Tailwind CSS", [r"\btailwind(?:\s*css)?\b"]), ("GraphQL", [r"\bgraphql\b"]),
]


def profile_to_resume_text(profile):
    """Convert a Feature 9 Resume Engine profile dict into readable plain text for Radar."""
    if not isinstance(profile, dict):
        return ""
    p = profile.get("personal") or {}
    lines = []
    if p.get("full_name"):
        lines.append(f"{p.get('full_name')} — {p.get('title', '')}".strip(" —"))
    if p.get("location") or p.get("email"):
        lines.append(" | ".join(x for x in (p.get("location"), p.get("email"), p.get("linkedin"), p.get("github")) if x))
    if profile.get("summary"):
        lines.append(f"\nSUMMARY\n{profile['summary']}")
    skills = profile.get("skills") or []
    if skills:
        names = [s.get("name", "") if isinstance(s, dict) else str(s) for s in skills]
        lines.append(f"\nSKILLS\n{', '.join(n for n in names if n)}")
    for exp in (profile.get("experience") or [])[:5]:
        if isinstance(exp, dict):
            lines.append(f"\nEXPERIENCE: {exp.get('title', '')} at {exp.get('company', '')} ({exp.get('start_date', '')} - {exp.get('end_date', '')})")
            for b in (exp.get("bullets") or [])[:4]:
                if b:
                    lines.append(f"• {b}")
    for proj in (profile.get("projects") or [])[:4]:
        if isinstance(proj, dict):
            techs = ", ".join(proj.get("technologies") or [])
            lines.append(f"\nPROJECT: {proj.get('name', '')} [{techs}]")
            for b in (proj.get("bullets") or [])[:3]:
                if b:
                    lines.append(f"• {b}")
    return "\n".join(lines).strip()[:5000]


def _fallback_extract_watchlist(resume_text, existing=None):
    """Deterministic keyword extractor when LLM is offline or returns malformed output."""
    low = (resume_text or "").lower()
    detected_stack = []
    for label, patterns in _KNOWN_STACK_TERMS:
        if any(re.search(pat, low) for pat in patterns):
            detected_stack.append(label)
    if not detected_stack:
        detected_stack = list((existing or {}).get("tech_stack") or ["Python", "JavaScript"])

    pypi_pkgs = []
    npm_pkgs = []
    for term in detected_stack:
        t_low = term.lower()
        if t_low in _TECH_TO_PYPI and _TECH_TO_PYPI[t_low] not in pypi_pkgs:
            pypi_pkgs.append(_TECH_TO_PYPI[t_low])
        if t_low in _TECH_TO_NPM and _TECH_TO_NPM[t_low] not in npm_pkgs:
            npm_pkgs.append(_TECH_TO_NPM[t_low])

    first_line = next((ln.strip() for ln in (resume_text or "").splitlines() if ln.strip()), "")
    guessed_name = ""
    if first_line and len(first_line.split()) <= 5 and "@" not in first_line and "|" not in first_line:
        guessed_name = first_line.split("—")[0].split("-")[0].strip()

    subreddits = ["programming"]
    if any(x in detected_stack for x in ("Machine Learning", "Deep Learning", "Generative AI")):
        subreddits.append("MachineLearning")
    if "Python" in detected_stack:
        subreddits.append("Python")
    if any(x in detected_stack for x in ("React", "Next.js", "JavaScript", "TypeScript")):
        subreddits.append("webdev")

    return normalize_watchlist({
        **(existing or {}),
        "user_name": (existing or {}).get("user_name") or guessed_name,
        "tech_stack": detected_stack[:15],
        "keywords": (existing or {}).get("keywords") or detected_stack[:5] + ["Tech Hiring", "AI Releases"],
        "packages": pypi_pkgs[:8] or (existing or {}).get("packages") or [],
        "npm_packages": npm_pkgs[:8] or (existing or {}).get("npm_packages") or [],
        "subreddits": subreddits[:5],
        "resume_text": (resume_text or "")[:5000],
    })


def extract_watchlist_from_resume(resume_text, existing=None):
    """Analyze a resume (or profile text) with AI to build a tailored ALOA Radar watchlist."""
    text = (resume_text or "").strip()[:5000]
    if not text:
        return {**normalize_watchlist(existing), "field_summary": ""}

    base = normalize_watchlist(existing)
    prompt = f"""Analyze this developer resume and extract a structured JSON tech intelligence watchlist.

RESUME:
{text[:3500]}

Return STRICT JSON ONLY (no markdown code fences, no extra prose) with these exact keys:
{{
  "user_name": "candidate full name if clear else empty string",
  "current_role": "concise role title / domain e.g. AI & Full-Stack Engineer",
  "field_summary": "1 concise sentence describing their specialization and domain",
  "tech_stack": ["6 to 15 specific languages, frameworks, AI/cloud tools from the resume"],
  "keywords": ["5 to 8 high-signal current affairs & career keywords for their field"],
  "target_companies": ["3 to 6 relevant top companies hiring for this field, keep short names"],
  "packages": ["3 to 8 PyPI package names if Python/AI is used, lowercase e.g. fastapi, langchain"],
  "npm_packages": ["3 to 8 npm package names if JS/TS/React is used, lowercase e.g. next, react, typescript"],
  "subreddits": ["3 to 5 relevant dev subreddits without r/"]
}}"""

    try:
        raw = _router_call_feature(
            "feature_10",
            prompt,
            max_tokens=1800,
            temperature=0.2,
            timeout=45,
            title="ALOA Radar Resume Analyzer",
        ).strip()
        if raw and not raw.startswith("[LLM ERROR]"):
            m = re.search(r'\{.*\}', raw, re.DOTALL)
            if m:
                parsed = json.loads(m.group(0))
                if isinstance(parsed, dict):
                    merged = normalize_watchlist({
                        "user_name": parsed.get("user_name") or base.get("user_name", ""),
                        "current_role": parsed.get("current_role") or base.get("current_role", ""),
                        "tech_stack": parsed.get("tech_stack") or base.get("tech_stack", []),
                        "keywords": parsed.get("keywords") or base.get("keywords", []),
                        "target_companies": parsed.get("target_companies") or base.get("target_companies", []),
                        "packages": parsed.get("packages") or base.get("packages", []),
                        "npm_packages": parsed.get("npm_packages") or base.get("npm_packages", []),
                        "subreddits": [str(s).lstrip("r/") for s in (parsed.get("subreddits") or base.get("subreddits", []))],
                        "resume_text": text,
                    })
                    return {**merged, "field_summary": str(parsed.get("field_summary") or "").strip()}
    except Exception:
        pass

    fallback = _fallback_extract_watchlist(text, existing=base)
    return {**fallback, "field_summary": "Extracted directly from resume skills and technical terms."}


def explain_radar_item(title, source_type="news", url="", watchlist=None):
    """Explain why a specific headline, trending repo, or package update matters for the user's resume/stack."""
    wl = normalize_watchlist(watchlist)
    stack = ", ".join(wl.get("tech_stack") or []) or "general software engineering"
    role = wl.get("current_role") or "software developer"
    prompt = f"""Developer Role: {role}
Tech Stack: {stack}
News / Update ({source_type}): {title}
URL: {url}

In plain text (zero markdown asterisks/headers), write:
1. Why this matters for their stack and target field (2 sentences).
2. One concrete action, upgrade check, or interview talking point to take today (1-2 sentences)."""

    try:
        raw = _router_call_feature(
            "feature_10",
            prompt,
            max_tokens=1000,
            temperature=0.4,
            timeout=30,
            title="ALOA Radar Item Analyst",
        ).strip()
        if raw and not raw.startswith("[LLM ERROR]"):
            return strip_markdown(raw)
    except Exception:
        pass
    return f"Relevant to your {stack} track — inspect the link for release notes, breaking changes, and interview context."


# ──────────────────────────────────────────────────────────
#  AI INTELLIGENCE REPORT  (Groq — structured 5-section report)
# ──────────────────────────────────────────────────────────

def _parse_report(text):
    """
    Parse the AI's bracketed-section output into a dict.
    E.g. [CURRENT AFFAIRS] ... [TECH NEWS] ... → {"CURRENT AFFAIRS": "...", ...}
    """
    result  = {}
    cleaned = re.sub(r'\*{1,2}(\[(?:' + '|'.join(re.escape(s) for s in REPORT_SECTIONS) + r')\])\*{1,2}', r'\1', text)
    parts   = re.split(r'\[(' + '|'.join(re.escape(s) for s in REPORT_SECTIONS) + r')\]', cleaned)
    i = 1
    while i < len(parts) - 1:
        key  = parts[i].strip()
        body = strip_markdown(parts[i + 1]).strip()
        if key and body:
            result[key] = body
        i += 2
    return result


def ai_generate_report(watchlist, brief):
    """
    Generate a professional 5-section intelligence report.
    Uses 2-key alternating Groq rotation with Cohere/OpenRouter/Gemini fallback.
    Optionally uses the user's resume for highly targeted suggestions.
    Returns a dict {section_name: content} or None on failure.
    """
    try:
        name      = watchlist.get("user_name", "")      or "the developer"
        role      = watchlist.get("current_role", "")   or "developer"
        stack     = ", ".join(watchlist.get("tech_stack",       [])) or "general tech"
        companies = ", ".join(watchlist.get("target_companies", [])) or "not specified"
        resume    = watchlist.get("resume_text", "").strip()

        hn      = "; ".join(s["title"] for s in brief.get("hackernews",   [])[:5]) or "none"
        co_news = "; ".join(f"{n['company']}: {n['title']}"
                            for n in brief.get("company_news", [])[:4]) or "none"
        field_n = "; ".join(f"{n.get('topic', 'Field')}: {n['title']}"
                            for n in brief.get("field_news",   [])[:5]) or "none"
        gh      = "; ".join(f"{r['name']}: {r['description']}"
                            for r in brief.get("github",       [])[:3]) or "none"
        devto   = "; ".join(a["title"] for a in brief.get("devto",       [])[:4]) or "none"
        reddit  = "; ".join(p["title"] for p in brief.get("reddit",      [])[:3]) or "none"
        pkgs    = "; ".join(f"PyPI {p['package']} v{p['latest']}"
                            for p in brief.get("packages",     [])) or "none"
        npm_p   = "; ".join(f"npm {p['package']} v{p['latest']}"
                            for p in brief.get("npm_packages", [])) or "none"

        resume_block = (
            f"\n\nRESUME / PROFILE SUMMARY:\n{resume[:2500]}"
            if resume else ""
        )

        prompt = f"""You are ALOA, a professional intelligence analyst for developers.

DEVELOPER PROFILE:
Name            : {name}
Role            : {role}
Tech Stack      : {stack}
Target Companies: {companies}{resume_block}

TODAY'S FETCHED DATA:
Hacker News     : {hn}
Field Affairs   : {field_n}
Company News    : {co_news}
GitHub Trending : {gh}
Dev.to Articles : {devto}
Reddit Hot      : {reddit}
PyPI Upgrades   : {pkgs}
npm Upgrades    : {npm_p}

Generate a professional intelligence brief for {name}.
Use EXACTLY these section markers in this exact order.
Write each section as flowing prose — no bullets in the first 4 sections.
SUGGESTIONS may use numbered lines (1. 2. 3.).

[CURRENT AFFAIRS]
2-3 sentences on the most important global tech, AI, and industry current affairs today.

[TECH NEWS]
2-3 sentences on upgrades, releases, and news most directly relevant to this person's tech stack ({stack}) and target companies.

[TRENDING TECH]
2 sentences on what is rising fastest in open-source and engineering right now based on GitHub and Dev.to data.

[GENERAL KNOWLEDGE]
1-2 sentences — one interesting, share-worthy innovation or insight from today's data that broadens perspective.

[SUGGESTIONS]
3 specific, actionable career or upgrade steps tailored to {name}'s resume, stack, and today's ecosystem updates.
Format: 1. <suggestion>  2. <suggestion>  3. <suggestion>

ABSOLUTE RULES:
- Plain text only. Zero markdown. No asterisks. No bold or italics. No colons after labels.
- Each section concise (under 85 words).
- Do not repeat section header names in the body text."""

        raw = _router_call_feature(
            "feature_10",
            prompt,
            max_tokens=2800,
            temperature=0.6,
            timeout=60,
            title="ALOA Radar",
        ).strip()
        if not raw or raw.startswith("[LLM ERROR]"):
            return None
        parsed = _parse_report(raw)
        return parsed if parsed else {"RAW": strip_markdown(raw)}

    except Exception:
        return None


# ──────────────────────────────────────────────────────────
#  MAIN BUILD FUNCTION
# ──────────────────────────────────────────────────────────

def build_brief(watchlist, force_refresh=False, cache_dir=None, use_disk_cache=True):
    """
    Build the full Radar brief concurrently across all live sources.
    Uses today's cache unless force_refresh=True or watchlist changed.
    """
    wl = normalize_watchlist(watchlist)
    fp = watchlist_fingerprint(wl)

    if use_disk_cache and not force_refresh:
        cached = load_cache(cache_dir=cache_dir)
        if cached and (cached.get("watchlist_hash") is None or cached.get("watchlist_hash") == fp):
            cached["from_cache"] = True
            return cached

    stack        = wl.get("tech_stack",       [])
    keywords     = wl.get("keywords",         [])
    subreddits   = wl.get("subreddits",       ["programming"])
    packages     = wl.get("packages",         [])
    npm_packages = wl.get("npm_packages",     [])
    companies    = wl.get("target_companies", [])
    role         = wl.get("current_role",     "")

    with ThreadPoolExecutor(max_workers=8) as pool:
        f_hn    = pool.submit(fetch_hackernews, stack + keywords, 6)
        f_co    = pool.submit(fetch_company_news, companies, 2)
        f_field = pool.submit(fetch_field_news, stack, role, keywords, 8)
        f_gh    = pool.submit(fetch_github_trending, 6)
        f_dev   = pool.submit(fetch_devto, stack, 6)
        f_red   = pool.submit(fetch_reddit, subreddits, 5)
        f_pypi  = pool.submit(fetch_pypi_updates, packages)
        f_npm   = pool.submit(fetch_npm_updates, npm_packages)

        def _safe(fut, default):
            try:
                return fut.result()
            except Exception:
                return default

        brief = {
            "date":           date.today().strftime("%B %d, %Y"),
            "watchlist_hash": fp,
            "hackernews":     _safe(f_hn,    []),
            "company_news":   _safe(f_co,    []),
            "field_news":     _safe(f_field, []),
            "github":         _safe(f_gh,    []),
            "devto":          _safe(f_dev,   []),
            "reddit":         _safe(f_red,   []),
            "packages":       _safe(f_pypi,  []),
            "npm_packages":   _safe(f_npm,   []),
            "report":         None,
            "from_cache":     False,
        }

    brief["report"] = ai_generate_report(wl, brief)
    if use_disk_cache:
        save_cache(brief, cache_dir=cache_dir)
    else:
        brief["cached_at"] = datetime.now().isoformat()
    return brief
