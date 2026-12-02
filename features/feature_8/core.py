"""
╔══════════════════════════════════════════════════════════════════╗
║  ALOA AUTO-DEPLOYER — Feature 8 Core Engine (v1.0)               ║
║  Autonomous Deployment: Detect → Git Push → Deploy → Live URL    ║
║                                                                  ║
║  Subsystems:                                                     ║
║    1. Framework Detection Engine (project type + deploy target)  ║
║    2. GitHub Operations (create repo + push via REST API)        ║
║    3. Vercel Deployment Client (CLI primary, REST fallback)      ║
║    4. Render Deployment Client (REST API)                        ║
║    5. AI Deployment Advisor (Hugging Face + OpenRouter fallback) ║
╚══════════════════════════════════════════════════════════════════╝
"""

import os
import sys
import json
import re
import shutil
import hashlib
import subprocess
import urllib.request
import urllib.error
import urllib.parse
import time
from dataclasses import dataclass, field
from typing import Optional, Tuple, List, Dict, Any

# Reuse Feature 6's scanning utilities
from features.feature_6.core import (
    scan_source_files,
    SOURCE_EXTENSIONS,
    SKIP_DIRS,
    detect_project_type,
)


# ══════════════════════════════════════════════════════════
# DATA MODELS
# ══════════════════════════════════════════════════════════

@dataclass
class DeploymentPlan:
    """Describes what the agent will deploy and where."""
    framework: str              # "nextjs", "react", "vue", "python", "node_backend", "spring_boot", etc.
    framework_display: str      # Human-readable: "Next.js", "React (Vite)", etc.
    deploy_target: str          # "vercel", "render", "both"
    build_command: str          # e.g., "npm run build", "pip install -r requirements.txt"
    start_command: str          # e.g., "npm start", "python app.py"
    project_name: str           # Derived from folder name
    is_fullstack: bool = False  # True if client/ + server/ detected
    frontend_path: str = ""     # Relative path to frontend (for full-stack)
    backend_path: str = ""      # Relative path to backend (for full-stack)
    env_vars: Dict[str, str] = field(default_factory=dict)  # Suggested env vars


@dataclass
class DeployResult:
    """Result of a deployment operation."""
    success: bool
    platform: str               # "github", "vercel", "render"
    url: str = ""               # The live URL or repo URL
    message: str = ""           # Human-readable status message
    error: str = ""             # Error details if failed
    branch: str = "main"        # Pushed/deployed branch name
    service_id: str = ""        # Render service ID or Vercel project/deploy ID
    deploy_id: str = ""         # Specific deployment ID for polling/logs
    logs: str = ""              # Error/build log snippet if failed


# ══════════════════════════════════════════════════════════
# FRAMEWORK DETECTION ENGINE
# ══════════════════════════════════════════════════════════

# Deployment-specific project signatures
FRONTEND_MARKERS = {
    "next.config.js": "nextjs",
    "next.config.ts": "nextjs",
    "next.config.mjs": "nextjs",
    "gatsby-config.js": "gatsby",
    "gatsby-config.ts": "gatsby",
    "nuxt.config.js": "nuxt",
    "nuxt.config.ts": "nuxt",
    "svelte.config.js": "svelte",
    "astro.config.mjs": "astro",
    "angular.json": "angular",
    "vue.config.js": "vue",
    "vite.config.js": "vite_frontend",
    "vite.config.ts": "vite_frontend",
}

BACKEND_MARKERS = {
    "pom.xml": "spring_boot",
    "build.gradle": "spring_boot",
    "manage.py": "django",
    "Pipfile": "python_backend",
    "go.mod": "go_backend",
    "Cargo.toml": "rust_backend",
    "Gemfile": "ruby_backend",
}

# Folders that indicate a full-stack monorepo
FULLSTACK_FRONTEND_DIRS = {"client", "frontend", "web", "app", "ui"}
FULLSTACK_BACKEND_DIRS = {"server", "backend", "api", "service"}

# Framework → deployment target mapping
DEPLOY_TARGET_MAP = {
    "nextjs": "vercel",
    "react": "vercel",
    "vue": "vercel",
    "vite_frontend": "vercel",
    "gatsby": "vercel",
    "nuxt": "vercel",
    "svelte": "vercel",
    "astro": "vercel",
    "angular": "vercel",
    "static_html": "vercel",
    "spring_boot": "render",
    "django": "render",
    "flask": "render",
    "fastapi": "render",
    "python_backend": "render",
    "node_backend": "render",
    "go_backend": "render",
    "rust_backend": "render",
    "ruby_backend": "render",
}

# Framework display names
FRAMEWORK_NAMES = {
    "nextjs": "Next.js",
    "react": "React",
    "vue": "Vue.js",
    "vite_frontend": "Vite (Frontend)",
    "gatsby": "Gatsby",
    "nuxt": "Nuxt.js",
    "svelte": "SvelteKit",
    "astro": "Astro",
    "angular": "Angular",
    "static_html": "Static HTML/CSS/JS",
    "spring_boot": "Spring Boot (Java)",
    "django": "Django (Python)",
    "flask": "Flask (Python)",
    "fastapi": "FastAPI (Python)",
    "python_backend": "Python Backend",
    "node_backend": "Node.js Backend",
    "go_backend": "Go Backend",
    "rust_backend": "Rust Backend",
    "ruby_backend": "Ruby Backend",
    "unknown": "Unknown Project",
}


def _read_json_safe(filepath):
    """Read a JSON file safely, returns dict or None."""
    try:
        with open(filepath, 'r', encoding='utf-8', errors='replace') as f:
            return json.load(f)
    except Exception:
        return None


def parse_env_file(folder_path: str) -> Dict[str, str]:
    """
    Reads environment variables from .env files in the project folder.
    Checks: .env, .env.local, .env.production, .env.example (in priority order).
    
    Returns a dict of {KEY: VALUE} pairs.
    Skips comments (#) and blank lines.
    """
    env_vars = {}

    # Check multiple .env file variants (priority order)
    env_files = [
        ".env",
        ".env.local",
        ".env.production",
        ".env.example",    # Use as fallback — may have placeholder values
    ]

    found_file = None
    for env_file in env_files:
        env_path = os.path.join(folder_path, env_file)
        if os.path.isfile(env_path):
            found_file = env_path
            break

    if not found_file:
        return env_vars

    try:
        with open(found_file, 'r', encoding='utf-8', errors='replace') as f:
            for line in f:
                line = line.strip()

                # Skip empty lines and comments
                if not line or line.startswith('#'):
                    continue

                # Parse KEY=VALUE (handle optional 'export' prefix)
                if line.startswith('export '):
                    line = line[7:].strip()

                if '=' not in line:
                    continue

                key, _, value = line.partition('=')
                key = key.strip()
                value = value.strip()

                # Remove surrounding quotes if present
                if len(value) >= 2:
                    if (value.startswith('"') and value.endswith('"')) or \
                       (value.startswith("'") and value.endswith("'")):
                        value = value[1:-1]

                if key:
                    env_vars[key] = value

    except Exception:
        pass

    return env_vars


def _check_package_json_for_framework(folder_path):
    """
    Inspects package.json to distinguish between frontend frameworks
    and Node.js backends (Express, Fastify, etc.).
    """
    pkg_path = os.path.join(folder_path, "package.json")
    pkg = _read_json_safe(pkg_path)
    if not pkg:
        return None

    all_deps = {}
    all_deps.update(pkg.get("dependencies", {}))
    all_deps.update(pkg.get("devDependencies", {}))

    # Check for specific frontend frameworks
    if "next" in all_deps:
        return "nextjs"
    if "gatsby" in all_deps:
        return "gatsby"
    if "nuxt" in all_deps or "nuxt3" in all_deps:
        return "nuxt"
    if "@sveltejs/kit" in all_deps or "svelte" in all_deps:
        return "svelte"
    if "astro" in all_deps:
        return "astro"
    if "@angular/core" in all_deps:
        return "angular"
    if "vue" in all_deps:
        return "vue"
    if "react" in all_deps:
        return "react"

    # Check for backend frameworks (Express, Fastify, Koa, etc.)
    backend_deps = {"express", "fastify", "koa", "hapi", "@hapi/hapi", "nestjs", "@nestjs/core"}
    if any(dep in all_deps for dep in backend_deps):
        return "node_backend"

    # Vite without react/vue explicit match
    if "vite" in all_deps:
        return "vite_frontend"

    # Has package.json but can't determine — check scripts
    scripts = pkg.get("scripts", {})
    if "start" in scripts and "build" not in scripts:
        return "node_backend"
    return None


def _inspect_package_json_commands(folder_path: str) -> Tuple[Optional[str], Optional[str]]:
    """Inspect package.json scripts/main to derive accurate build and start commands."""
    pkg = _read_json_safe(os.path.join(folder_path, "package.json"))
    if not pkg:
        return None, None
    scripts = pkg.get("scripts", {}) or {}
    main_file = pkg.get("main", "")
    build_cmd = "npm install && npm run build" if "build" in scripts else "npm install"
    start_cmd = None
    if "start" in scripts:
        start_cmd = "npm start"
    elif main_file:
        start_cmd = f"node {main_file}"
    else:
        for candidate in ("server.js", "index.js", "app.js", "src/index.js", "src/server.js"):
            if os.path.isfile(os.path.join(folder_path, candidate)):
                start_cmd = f"node {candidate}"
                break
    return build_cmd, start_cmd


def _check_python_for_framework(folder_path, parent_folder: Optional[str] = None):
    """
    Inspects requirements.txt / pyproject.toml / .py files to distinguish
    between Flask, Django, FastAPI, and generic Python backends.
    """
    # Check requirements.txt (local folder first, then optional monorepo root)
    req_candidates = [os.path.join(folder_path, "requirements.txt")]
    if parent_folder:
        req_candidates.append(os.path.join(parent_folder, "requirements.txt"))

    for req_path in req_candidates:
        if os.path.isfile(req_path):
            try:
                with open(req_path, 'r', encoding='utf-8', errors='replace') as f:
                    content = f.read().lower()
                if "django" in content:
                    return "django"
                if "fastapi" in content or "uvicorn" in content:
                    return "fastapi"
                if "flask" in content:
                    return "flask"
                return "python_backend"
            except Exception:
                pass

    # Check pyproject.toml
    pyproject_path = os.path.join(folder_path, "pyproject.toml")
    if os.path.isfile(pyproject_path):
        try:
            with open(pyproject_path, 'r', encoding='utf-8', errors='replace') as f:
                content = f.read().lower()
            if "django" in content:
                return "django"
            if "fastapi" in content or "uvicorn" in content:
                return "fastapi"
            if "flask" in content:
                return "flask"
            return "python_backend"
        except Exception:
            pass

    # Has manage.py? Definitely Django
    if os.path.isfile(os.path.join(folder_path, "manage.py")):
        return "django"

    # Scan top-level .py files in folder_path for FastAPI/Flask signatures
    try:
        py_files = [f for f in os.listdir(folder_path) if f.endswith(".py")]
        for pf in py_files[:6]:
            try:
                with open(os.path.join(folder_path, pf), "r", encoding="utf-8", errors="replace") as f:
                    head = f.read(4096).lower()
                if "fastapi" in head:
                    return "fastapi"
                if "flask" in head:
                    return "flask"
            except Exception:
                continue
        if py_files:
            return "python_backend"
    except Exception:
        pass

    return None


def detect_deployment_plan(folder_path: str) -> DeploymentPlan:
    """
    Analyzes a project folder and returns a complete DeploymentPlan.

    Detection strategy (layered):
      1. Check for full-stack monorepo structure (client/ + server/)
      2. Check for deployment-specific marker files (next.config.js, pom.xml, etc.)
      3. Inspect package.json dependencies
      4. Inspect Python requirements
      5. Fall back to Feature 6's generic detection
    """
    folder_name = os.path.basename(os.path.abspath(folder_path))
    project_name = re.sub(r'[^a-zA-Z0-9-]', '-', folder_name).lower().strip('-')
    if not project_name:
        project_name = "my-project"

    # ── Step 1: Check for full-stack monorepo (preserve actual disk casing!) ──
    dir_map: Dict[str, str] = {}
    try:
        for d in sorted(os.listdir(folder_path)):
            if os.path.isdir(os.path.join(folder_path, d)) and d not in SKIP_DIRS:
                dir_map[d.lower()] = d
    except Exception:
        pass

    # Priority order when picking canonical subdirs
    fe_key = next((k for k in ("frontend", "client", "web", "app", "ui") if k in dir_map), None)
    be_key = next((k for k in ("backend", "server", "api", "service") if k in dir_map), None)

    if fe_key and be_key:
        fe_rel = dir_map[fe_key]
        be_rel = dir_map[be_key]
        fe_folder = os.path.join(folder_path, fe_rel)
        be_folder = os.path.join(folder_path, be_rel)

        fe_framework = _check_package_json_for_framework(fe_folder) or "react"
        be_framework = (
            _check_package_json_for_framework(be_folder)
            or _check_python_for_framework(be_folder, parent_folder=folder_path)
            or "python_backend"
        )

        return DeploymentPlan(
            framework="fullstack",
            framework_display=f"Full-Stack ({FRAMEWORK_NAMES.get(fe_framework, fe_framework)} + {FRAMEWORK_NAMES.get(be_framework, be_framework)})",
            deploy_target="both",
            build_command="(see sub-projects)",
            start_command="(see sub-projects)",
            project_name=project_name,
            is_fullstack=True,
            frontend_path=fe_rel,
            backend_path=be_rel,
        )

    # ── Step 2: Check deployment-specific marker files ──
    try:
        files_in_root = set(os.listdir(folder_path))
    except Exception:
        files_in_root = set()

    for marker_file, framework in FRONTEND_MARKERS.items():
        if marker_file in files_in_root:
            target = DEPLOY_TARGET_MAP.get(framework, "vercel")
            build_cmd, start_cmd = _get_commands_for_framework(framework, folder_path)
            return DeploymentPlan(
                framework=framework,
                framework_display=FRAMEWORK_NAMES.get(framework, framework),
                deploy_target=target,
                build_command=build_cmd,
                start_command=start_cmd,
                project_name=project_name,
            )

    for marker_file, framework in BACKEND_MARKERS.items():
        if marker_file in files_in_root:
            target = DEPLOY_TARGET_MAP.get(framework, "render")
            build_cmd, start_cmd = _get_commands_for_framework(framework, folder_path)
            return DeploymentPlan(
                framework=framework,
                framework_display=FRAMEWORK_NAMES.get(framework, framework),
                deploy_target=target,
                build_command=build_cmd,
                start_command=start_cmd,
                project_name=project_name,
            )

    # ── Step 3: Inspect package.json ──
    if "package.json" in files_in_root:
        framework = _check_package_json_for_framework(folder_path)
        if framework:
            target = DEPLOY_TARGET_MAP.get(framework, "vercel")
            build_cmd, start_cmd = _get_commands_for_framework(framework, folder_path)
            return DeploymentPlan(
                framework=framework,
                framework_display=FRAMEWORK_NAMES.get(framework, framework),
                deploy_target=target,
                build_command=build_cmd,
                start_command=start_cmd,
                project_name=project_name,
            )

    # ── Step 4: Inspect Python requirements or .py entry points ──
    if (
        "requirements.txt" in files_in_root
        or "pyproject.toml" in files_in_root
        or "manage.py" in files_in_root
        or any(f.endswith(".py") for f in files_in_root)
    ):
        framework = _check_python_for_framework(folder_path)
        if framework:
            target = DEPLOY_TARGET_MAP.get(framework, "render")
            build_cmd, start_cmd = _get_commands_for_framework(framework, folder_path)
            return DeploymentPlan(
                framework=framework,
                framework_display=FRAMEWORK_NAMES.get(framework, framework),
                deploy_target=target,
                build_command=build_cmd,
                start_command=start_cmd,
                project_name=project_name,
            )

    # ── Step 5: Check for static HTML site ──
    if "index.html" in files_in_root:
        return DeploymentPlan(
            framework="static_html",
            framework_display="Static HTML/CSS/JS",
            deploy_target="vercel",
            build_command="(none — static site)",
            start_command="(none — static site)",
            project_name=project_name,
        )

    # ── Fallback: Use Feature 6 detection ──
    proj_type, _ = detect_project_type(folder_path)
    framework = proj_type if proj_type != "unknown" else "unknown"
    target = DEPLOY_TARGET_MAP.get(framework, "render")

    return DeploymentPlan(
        framework=framework,
        framework_display=FRAMEWORK_NAMES.get(framework, "Unknown Project"),
        deploy_target=target,
        build_command="(auto-detect)",
        start_command="(auto-detect)",
        project_name=project_name,
    )


def _get_commands_for_framework(framework: str, folder_path: str) -> Tuple[str, str]:
    """Returns (build_command, start_command) for a given framework."""
    commands = {
        "nextjs":          ("npm install && npm run build", "npm start"),
        "react":           ("npm install && npm run build", "npx serve -s build"),
        "vue":             ("npm install && npm run build", "npx serve -s dist"),
        "vite_frontend":   ("npm install && npm run build", "npx serve -s dist"),
        "gatsby":          ("npm install && npm run build", "npx serve -s public"),
        "nuxt":            ("npm install && npm run build", "npm start"),
        "svelte":          ("npm install && npm run build", "npm start"),
        "astro":           ("npm install && npm run build", "npm start"),
        "angular":         ("npm install && npm run build", "npx serve -s dist"),
        "static_html":     ("(none)", "(none)"),
        "spring_boot":     ("mvn clean install -DskipTests", "java -jar target/*.jar"),
        "django":          ("pip install -r requirements.txt", "gunicorn config.wsgi:application"),
        "flask":           ("pip install -r requirements.txt", "gunicorn app:app"),
        "fastapi":         ("pip install -r requirements.txt", "uvicorn main:app --host 0.0.0.0 --port $PORT"),
        "python_backend":  ("pip install -r requirements.txt", "python app.py"),
        "node_backend":    ("npm install", "npm start"),
        "go_backend":      ("go build -o app", "./app"),
        "rust_backend":    ("cargo build --release", "./target/release/app"),
        "ruby_backend":    ("bundle install", "ruby app.rb"),
    }

    build_cmd, start_cmd = commands.get(framework, ("(auto-detect)", "(auto-detect)"))

    # Inspect package.json for Node backends and Vite/CRA nuance
    if framework == "node_backend":
        pkg_build, pkg_start = _inspect_package_json_commands(folder_path)
        if pkg_build:
            build_cmd = pkg_build
        if pkg_start:
            start_cmd = pkg_start

    # Try to refine Python start command by finding the actual entry point
    if framework in ("flask", "fastapi", "python_backend"):
        for candidate in ["server.py", "main.py", "app.py", "run.py", "wsgi.py", "asgi.py", "backend/server.py"]:
            full = os.path.join(folder_path, candidate)
            if os.path.isfile(full):
                mod = candidate.replace(".py", "").replace("/", ".").replace("\\", ".")
                if framework == "fastapi":
                    start_cmd = f"uvicorn {mod}:app --host 0.0.0.0 --port $PORT"
                elif framework == "flask":
                    start_cmd = f"gunicorn {mod}:app"
                else:
                    start_cmd = f"python {candidate}"
                break

    # Refine Django start command
    if framework == "django":
        # Find the WSGI module by looking for wsgi.py
        for root, dirs, files in os.walk(folder_path):
            dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
            if "wsgi.py" in files:
                rel = os.path.relpath(root, folder_path).replace(os.sep, ".")
                start_cmd = f"gunicorn {rel}.wsgi:application"
                break

    return build_cmd, start_cmd


# ══════════════════════════════════════════════════════════
# FULL-STACK WIRING ENGINE (Inject Render URL into Frontend)
# ══════════════════════════════════════════════════════════

FRONTEND_CODE_EXTS = {".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs", ".vue", ".svelte", ".html"}
LOCALHOST_API_RE = re.compile(
    r"""(['"`])(https?://(?:localhost|127\.0\.0\.1)(?::\d{2,5})?)(\/[^'"`]*)?\1"""
)
ENV_API_KEY_RE = re.compile(
    r"""\b((?:NEXT_PUBLIC|VITE|REACT_APP|NUXT_PUBLIC|PUBLIC)_[A-Z0-9_]*(?:API|BACKEND|SERVER|BASE)[A-Z0-9_]*URL[A-Z0-9_]*)\b"""
    r"""|\b((?:NEXT_PUBLIC|VITE|REACT_APP)_[A-Z0-9_]*(?:API|BACKEND|SERVER)[A-Z0-9_]*)\b"""
)


def scan_frontend_backend_url_targets(fe_folder: str) -> Dict[str, Any]:
    """
    Scan a frontend workspace to discover:
      1. Env var names referencing the backend API URL (e.g. NEXT_PUBLIC_API_URL, VITE_API_URL)
      2. Hardcoded localhost/127.0.0.1 URL occurrences in source files
      3. Recommended env var key for this framework
    """
    if not fe_folder or not os.path.isdir(fe_folder):
        return {
            "recommended_env_key": "NEXT_PUBLIC_API_URL",
            "detected_env_keys": [],
            "localhost_hits": [],
            "has_env_production": False,
        }

    detected_keys: List[str] = []
    localhost_hits: List[Dict[str, Any]] = []
    seen_hits = set()

    for root, dirs, files in os.walk(fe_folder):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
        for fname in sorted(files):
            ext = os.path.splitext(fname)[1].lower()
            if ext not in FRONTEND_CODE_EXTS and not fname.startswith(".env"):
                continue
            full_path = os.path.join(root, fname)
            rel_path = os.path.relpath(full_path, fe_folder).replace("\\", "/")
            try:
                if os.path.getsize(full_path) > 512_000:
                    continue
                with open(full_path, "r", encoding="utf-8", errors="replace") as f:
                    content = f.read()
            except Exception:
                continue

            for m in ENV_API_KEY_RE.finditer(content):
                k = m.group(1) or m.group(2)
                if k and k not in detected_keys:
                    detected_keys.append(k)

            if ext in FRONTEND_CODE_EXTS:
                for line_no, line in enumerate(content.splitlines(), 1):
                    lm = LOCALHOST_API_RE.search(line)
                    if lm:
                        hit_key = (rel_path, line_no)
                        if hit_key not in seen_hits:
                            seen_hits.add(hit_key)
                            localhost_hits.append({
                                "file": rel_path,
                                "line": line_no,
                                "matched_url": lm.group(2) + (lm.group(3) or ""),
                                "snippet": line.strip()[:160],
                            })

    # Choose default env key based on framework if none detected
    framework = _check_package_json_for_framework(fe_folder) or ""
    if detected_keys:
        recommended = detected_keys[0]
    elif framework in ("vite_frontend", "svelte", "vue"):
        recommended = "VITE_API_URL"
    elif framework == "react":
        recommended = "REACT_APP_API_URL"
    elif framework == "nuxt":
        recommended = "NUXT_PUBLIC_API_URL"
    else:
        recommended = "NEXT_PUBLIC_API_URL"

    return {
        "recommended_env_key": recommended,
        "detected_env_keys": detected_keys,
        "localhost_hits": localhost_hits[:40],
        "has_env_production": os.path.isfile(os.path.join(fe_folder, ".env.production")),
    }


def inject_backend_url_into_frontend(
    fe_folder: str,
    backend_url: str,
    env_key: str = "NEXT_PUBLIC_API_URL",
    patch_localhost: bool = True,
) -> Dict[str, Any]:
    """
    Inject the live Render backend URL into the frontend codebase:
      1. Writes/updates `.env.production` with `<env_key>=<backend_url>`
      2. Optionally replaces hardcoded `http://localhost:<port>` fallbacks in source files
    Returns summary dict with `modified_files` and `previews`.
    """
    clean_url = backend_url.strip().rstrip("/")
    clean_key = (env_key or "NEXT_PUBLIC_API_URL").strip()
    modified_files: List[str] = []
    previews: List[Dict[str, Any]] = []

    if not fe_folder or not os.path.isdir(fe_folder) or not clean_url:
        return {"modified_files": modified_files, "previews": previews}

    # 1. Update / create .env.production
    env_prod_path = os.path.join(fe_folder, ".env.production")
    existing_lines: List[str] = []
    replaced_key = False
    if os.path.isfile(env_prod_path):
        try:
            with open(env_prod_path, "r", encoding="utf-8", errors="replace") as f:
                existing_lines = f.read().splitlines()
        except Exception:
            existing_lines = []

    new_lines: List[str] = []
    for line in existing_lines:
        if line.strip().startswith(f"{clean_key}="):
            new_lines.append(f"{clean_key}={clean_url}")
            replaced_key = True
        else:
            new_lines.append(line)
    if not replaced_key:
        new_lines.append(f"{clean_key}={clean_url}")

    new_env_content = "\n".join(new_lines).rstrip() + "\n"
    try:
        with open(env_prod_path, "w", encoding="utf-8") as f:
            f.write(new_env_content)
        modified_files.append(".env.production")
        previews.append({
            "file": ".env.production",
            "before": "\n".join(existing_lines) or "(new file)",
            "after": new_env_content.strip(),
        })
    except Exception:
        pass

    # 2. Patch hardcoded localhost/127.0.0.1 URLs in source files
    if patch_localhost:
        for root, dirs, files in os.walk(fe_folder):
            dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
            for fname in sorted(files):
                ext = os.path.splitext(fname)[1].lower()
                if ext not in FRONTEND_CODE_EXTS:
                    continue
                full_path = os.path.join(root, fname)
                rel_path = os.path.relpath(full_path, fe_folder).replace("\\", "/")
                try:
                    if os.path.getsize(full_path) > 512_000:
                        continue
                    with open(full_path, "r", encoding="utf-8", errors="replace") as f:
                        orig_text = f.read()
                except Exception:
                    continue

                if "localhost" not in orig_text and "127.0.0.1" not in orig_text:
                    continue

                def _replace_local(match: re.Match) -> str:
                    quote = match.group(1)
                    suffix = match.group(3) or ""
                    return f"{quote}{clean_url}{suffix}{quote}"

                patched_text = LOCALHOST_API_RE.sub(_replace_local, orig_text)
                if patched_text != orig_text:
                    try:
                        with open(full_path, "w", encoding="utf-8") as f:
                            f.write(patched_text)
                        modified_files.append(rel_path)
                        import difflib as _difflib
                        diff_str = "".join(_difflib.unified_diff(
                            orig_text.splitlines(keepends=True),
                            patched_text.splitlines(keepends=True),
                            fromfile=f"a/{rel_path}",
                            tofile=f"b/{rel_path}",
                        ))
                        previews.append({
                            "file": rel_path,
                            "diff": diff_str[:1200],
                        })
                    except Exception:
                        continue

    return {
        "modified_files": modified_files,
        "previews": previews,
        "env_key": clean_key,
        "backend_url": clean_url,
    }


# ══════════════════════════════════════════════════════════
# GITHUB OPERATIONS
# ══════════════════════════════════════════════════════════

def _sanitize_secret(text: str, secret: str) -> str:
    """Redact any credential/PAT from error strings and logs."""
    if not text or not secret:
        return text or ""
    return text.replace(secret, "***")


def validate_github_pat(pat: str) -> Dict[str, Any]:
    """Validate a GitHub Personal Access Token and return owner identity + scopes."""
    pat = (pat or "").strip()
    if not pat:
        return {"valid": False, "error": "GitHub PAT is empty."}
    headers = {
        "Authorization": f"Bearer {pat}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "ALOA-V3-AutoDeployer",
    }
    try:
        req = urllib.request.Request("https://api.github.com/user", headers=headers)
        with urllib.request.urlopen(req, timeout=15) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            scopes = resp.headers.get("X-OAuth-Scopes", "")
            return {
                "valid": True,
                "username": data.get("login", ""),
                "name": data.get("name") or data.get("login", ""),
                "scopes": [s.strip() for s in scopes.split(",") if s.strip()],
            }
    except urllib.error.HTTPError as e:
        return {"valid": False, "error": f"GitHub auth failed (HTTP {e.code}). Check PAT & repo scope."}
    except Exception as e:
        return {"valid": False, "error": f"GitHub connection error: {str(e)}"}


def get_github_repo_info(pat: str, repo_url: str) -> Dict[str, Any]:
    """Fetch GitHub repository metadata (numeric id for Vercel gitSource, default_branch, owner, name)."""
    clean_url = (repo_url or "").strip().rstrip("/")
    if clean_url.endswith(".git"):
        clean_url = clean_url[:-4]
    parts = clean_url.split("/")
    if len(parts) < 2:
        return {"success": False, "error": f"Invalid GitHub URL: {repo_url}"}
    owner, repo = parts[-2], parts[-1]
    headers = {
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "ALOA-V3-AutoDeployer",
    }
    if pat:
        headers["Authorization"] = f"Bearer {pat.strip()}"
    try:
        req = urllib.request.Request(f"https://api.github.com/repos/{owner}/{repo}", headers=headers)
        with urllib.request.urlopen(req, timeout=20) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            return {
                "success": True,
                "id": data.get("id"),
                "full_name": data.get("full_name", f"{owner}/{repo}"),
                "owner": owner,
                "name": repo,
                "default_branch": data.get("default_branch", "main"),
                "html_url": data.get("html_url", clean_url),
                "private": bool(data.get("private", False)),
            }
    except urllib.error.HTTPError as e:
        return {"success": False, "error": f"GitHub repo lookup failed (HTTP {e.code})"}
    except Exception as e:
        return {"success": False, "error": str(e)}


def clone_github_repo_to_workspace(repo_url: str, pat: str, dest_dir: str) -> Tuple[bool, str]:
    """Clone a GitHub repository into a clean local workspace directory (PAT optional for public repos)."""
    clean_url = (repo_url or "").strip()
    if os.path.exists(dest_dir):
        def _rm_ro(func, path, _):
            import stat as _stat
            os.chmod(path, _stat.S_IWRITE)
            func(path)
        shutil.rmtree(dest_dir, onerror=_rm_ro)

    auth_url = clean_url
    if pat and clean_url.startswith("https://"):
        auth_url = clean_url.replace("https://", f"https://x-access-token:{pat.strip()}@", 1)

    try:
        res = subprocess.run(
            ["git", "clone", "--depth", "1", auth_url, dest_dir],
            capture_output=True, text=True, timeout=120
        )
        if res.returncode != 0:
            return False, _sanitize_secret(res.stderr.strip(), pat)
        # Immediately strip token from local .git/config
        clean_origin = clean_url if clean_url.endswith(".git") else f"{clean_url.rstrip('/')}.git"
        subprocess.run(
            ["git", "remote", "set-url", "origin", clean_origin],
            cwd=dest_dir, capture_output=True, text=True, timeout=10
        )
        return True, "Repository cloned successfully."
    except Exception as e:
        return False, _sanitize_secret(str(e), pat)


def create_github_repo(pat: str, repo_name: str, is_private: bool = False) -> Tuple[bool, str]:
    """
    Creates a new GitHub repository using the GitHub REST API.
    Returns (success, repo_clone_url_or_error).
    """
    url = "https://api.github.com/user/repos"
    headers = {
        "Authorization": f"Bearer {pat}",
        "Content-Type": "application/json",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "ALOA-V3-AutoDeployer",
    }
    body = json.dumps({
        "name": repo_name,
        "private": is_private,
        "auto_init": False,  # We push from local — don't initialize with README
        "description": "Deployed by ALOA Auto-Deployer",
    }).encode("utf-8")

    try:
        req = urllib.request.Request(url, data=body, headers=headers, method="POST")
        with urllib.request.urlopen(req, timeout=30) as resp:
            result = json.loads(resp.read().decode("utf-8"))
            html_url = result.get("html_url", "")
            return True, html_url
    except urllib.error.HTTPError as e:
        error_body = e.read().decode("utf-8", errors="replace")
        try:
            error_json = json.loads(error_body)
            errors = error_json.get("errors", [])
            if any("name already exists" in str(err) for err in errors):
                # Repo already exists — try to get its URL
                return _get_existing_repo_url(pat, repo_name)
            return False, f"GitHub API Error {e.code}: {error_json.get('message', error_body)}"
        except Exception:
            return False, f"GitHub API Error {e.code}: {error_body[:300]}"
    except Exception as e:
        return False, f"GitHub connection error: {str(e)}"


def _get_existing_repo_url(pat: str, repo_name: str) -> Tuple[bool, str]:
    """Gets the URL of an existing repo owned by the authenticated user."""
    url = "https://api.github.com/user/repos?type=owner&per_page=100"
    headers = {
        "Authorization": f"Bearer {pat}",
        "Accept": "application/vnd.github+json",
        "User-Agent": "ALOA-V3-AutoDeployer",
    }
    try:
        req = urllib.request.Request(url, headers=headers)
        with urllib.request.urlopen(req, timeout=30) as resp:
            repos = json.loads(resp.read().decode("utf-8"))
            for repo in repos:
                if repo.get("name", "").lower() == repo_name.lower():
                    return True, repo.get("html_url", "")
        return False, f"Repository '{repo_name}' already exists but could not fetch its URL."
    except Exception as e:
        return False, f"Could not check existing repos: {str(e)}"


def init_and_push_to_github(
    folder_path: str,
    pat: str,
    repo_name: str,
    is_private: bool = False,
    commit_message: str = "Initial commit — deployed by ALOA",
    existing_repo_url: str = "",
) -> DeployResult:
    """
    Full pipeline: Create (or reuse) GitHub repo → git init → .gitignore → add → commit → push.
    Ensures local git identity exists, cleans PAT from remote URL after push, and records pushed branch.
    """
    pat = (pat or "").strip()

    if existing_repo_url:
        repo_html_url = existing_repo_url.strip().rstrip("/")
        if repo_html_url.endswith(".git"):
            repo_html_url = repo_html_url[:-4]
    else:
        success, repo_url_or_error = create_github_repo(pat, repo_name, is_private)
        if not success:
            return DeployResult(
                success=False, platform="github",
                error=repo_url_or_error,
                message=f"Failed to create GitHub repo: {repo_url_or_error}"
            )
        repo_html_url = repo_url_or_error

    parts = repo_html_url.rstrip("/").split("/")
    if len(parts) >= 2:
        username = parts[-2]
        actual_repo = parts[-1]
        clean_remote_url = f"https://github.com/{username}/{actual_repo}.git"
        auth_remote_url = f"https://x-access-token:{pat}@github.com/{username}/{actual_repo}.git"
    else:
        return DeployResult(
            success=False, platform="github",
            error="Could not parse GitHub URL",
            message="Failed to construct authenticated URL"
        )

    # 2. Git init (if not already a git repo)
    git_dir = os.path.join(folder_path, ".git")
    if not os.path.isdir(git_dir):
        result = subprocess.run(
            ["git", "init", "-b", "main"], cwd=folder_path,
            capture_output=True, text=True, timeout=30
        )
        if result.returncode != 0:
            # Older git without -b support
            result = subprocess.run(
                ["git", "init"], cwd=folder_path,
                capture_output=True, text=True, timeout=30
            )
            if result.returncode != 0:
                return DeployResult(
                    success=False, platform="github",
                    error=result.stderr.strip(),
                    message="git init failed"
                )

    # Ensure local git author identity exists so commits never fail on fresh machines/containers
    cfg_email = subprocess.run(
        ["git", "config", "user.email"], cwd=folder_path, capture_output=True, text=True
    )
    if not cfg_email.stdout.strip():
        subprocess.run(
            ["git", "config", "user.email", "hello.aloav3@gmail.com"],
            cwd=folder_path, capture_output=True, text=True
        )
    cfg_name = subprocess.run(
        ["git", "config", "user.name"], cwd=folder_path, capture_output=True, text=True
    )
    if not cfg_name.stdout.strip():
        subprocess.run(
            ["git", "config", "user.name", "ALOA Auto-Deployer"],
            cwd=folder_path, capture_output=True, text=True
        )

    # 3. Create .gitignore if it doesn't exist
    gitignore_path = os.path.join(folder_path, ".gitignore")
    if not os.path.isfile(gitignore_path):
        _create_smart_gitignore(folder_path)

    # 4. Add all files
    subprocess.run(["git", "add", "."], cwd=folder_path, capture_output=True, text=True, timeout=30)

    # 5. Commit (allow empty if repo already has HEAD and nothing changed)
    result = subprocess.run(
        ["git", "commit", "-m", commit_message],
        cwd=folder_path, capture_output=True, text=True, timeout=30
    )
    if result.returncode != 0 and "nothing to commit" not in (result.stdout + result.stderr).lower():
        return DeployResult(
            success=False, platform="github",
            error=result.stderr.strip() or result.stdout.strip(),
            message="git commit failed"
        )

    # 6. Determine current branch name
    branch_result = subprocess.run(
        ["git", "branch", "--show-current"],
        cwd=folder_path, capture_output=True, text=True, timeout=10
    )
    branch = branch_result.stdout.strip() or "main"

    # 7. Set authenticated remote, push, then immediately scrub PAT from .git/config
    subprocess.run(
        ["git", "remote", "remove", "origin"],
        cwd=folder_path, capture_output=True, text=True, timeout=10
    )
    subprocess.run(
        ["git", "remote", "add", "origin", auth_remote_url],
        cwd=folder_path, capture_output=True, text=True, timeout=10
    )

    try:
        result = subprocess.run(
            ["git", "push", "-u", "origin", branch, "--force"],
            cwd=folder_path, capture_output=True, text=True, timeout=120
        )
        if result.returncode != 0:
            err_clean = _sanitize_secret(result.stderr.strip() or result.stdout.strip(), pat)
            return DeployResult(
                success=False, platform="github",
                error=err_clean,
                message="git push failed",
                branch=branch,
            )
    finally:
        # Remove PAT from .git/config regardless of success or failure
        subprocess.run(
            ["git", "remote", "set-url", "origin", clean_remote_url],
            cwd=folder_path, capture_output=True, text=True, timeout=10
        )

    return DeployResult(
        success=True, platform="github",
        url=repo_html_url,
        message=f"Code pushed to {repo_html_url} (branch: {branch})",
        branch=branch,
    )


def _create_smart_gitignore(folder_path: str):
    """Creates a sensible .gitignore based on detected project type."""
    ignore_lines = [
        "# Dependencies",
        "node_modules/",
        "venv/",
        ".venv/",
        "env/",
        "",
        "# Build output",
        "dist/",
        "build/",
        ".next/",
        "out/",
        "target/",
        "__pycache__/",
        "*.pyc",
        "",
        "# Environment",
        ".env",
        ".env.local",
        ".env.*.local",
        "",
        "# IDE",
        ".idea/",
        ".vscode/",
        "*.swp",
        "*.swo",
        "",
        "# OS",
        ".DS_Store",
        "Thumbs.db",
        "",
        "# Logs",
        "*.log",
        "npm-debug.log*",
    ]

    gitignore_path = os.path.join(folder_path, ".gitignore")
    try:
        with open(gitignore_path, 'w', encoding='utf-8') as f:
            f.write("\n".join(ignore_lines) + "\n")
    except Exception:
        pass


# ══════════════════════════════════════════════════════════
# VERCEL DEPLOYMENT CLIENT
# ══════════════════════════════════════════════════════════

# Files/folders excluded from direct Vercel uploads (mirrors .vercelignore defaults)
_VERCEL_UPLOAD_SKIP_DIRS = SKIP_DIRS | {".next", "dist", "build", "out", ".vercel", ".turbo"}
_VERCEL_UPLOAD_SKIP_FILES = {".env", ".env.local", ".env.development", ".DS_Store", "Thumbs.db"}


def validate_vercel_token(token: str) -> Dict[str, Any]:
    """Validate a Vercel personal/team access token via GET /v2/user."""
    token = (token or "").strip()
    if not token:
        return {"valid": False, "error": "Vercel token is empty."}
    headers = {"Authorization": f"Bearer {token}"}
    try:
        req = urllib.request.Request("https://api.vercel.com/v2/user", headers=headers)
        with urllib.request.urlopen(req, timeout=15) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            user = data.get("user", data)
            return {
                "valid": True,
                "username": user.get("username", ""),
                "email": user.get("email", ""),
                "name": user.get("name") or user.get("username", ""),
            }
    except urllib.error.HTTPError as e:
        return {"valid": False, "error": f"Vercel auth failed (HTTP {e.code}). Check token permissions."}
    except Exception as e:
        return {"valid": False, "error": f"Vercel connection error: {str(e)}"}


def check_vercel_cli_available() -> bool:
    """Check if npx/vercel CLI is available on the system."""
    return shutil.which("npx") is not None


def deploy_to_vercel(
    folder_path: str,
    token: str,
    project_name: str = "",
    framework: str = "",
    github_repo_url: str = "",
    env_vars: Dict[str, str] = None,
    root_directory: str = "",
    github_pat: str = "",
    branch: str = "main",
) -> DeployResult:
    """
    Deploy a project to Vercel cleanly in both cloud and local environments:
      1. If local/workspace files exist on disk -> Direct Vercel REST API upload
         (SHA-1 /v2/files + /v13/deployments + /v10/projects env vars). Works on
         cloud containers without npx/Node CLI and requires zero GitHub App link.
      2. Else if github_repo_url is provided -> GitHub-linked Vercel REST deployment
         via /v10/projects + /v13/deployments gitSource (using numeric GitHub repoId).
      3. Fallback to safe non-shell Vercel CLI only if REST upload cannot run and npx exists.
    """
    clean_token = (token or "").strip()
    clean_name = re.sub(r"[^a-z0-9-]", "-", (project_name or "aloa-app").lower()).strip("-") or "aloa-app"
    merged_env = dict(env_vars or {})

    if folder_path and os.path.isdir(folder_path):
        rest_res = _deploy_vercel_rest_files(
            folder_path=folder_path,
            token=clean_token,
            project_name=clean_name,
            framework=framework,
            env_vars=merged_env,
        )
        if rest_res.success or not check_vercel_cli_available():
            return rest_res
        # Optional CLI fallback only when REST failed before deployment creation and npx is local
        if not rest_res.deploy_id and check_vercel_cli_available():
            return _deploy_vercel_cli(folder_path, clean_token, clean_name, merged_env)
        return rest_res

    return _deploy_vercel_api_github(
        token=clean_token,
        project_name=clean_name,
        framework=framework,
        github_repo_url=github_repo_url,
        env_vars=merged_env,
        root_directory=root_directory,
        github_pat=github_pat,
        branch=branch,
    )


def _get_vercel_production_domain(token: str, deployment_id_or_url: str) -> str:
    """Resolve canonical production domain (e.g. https://my-app.vercel.app) for a Vercel deployment."""
    headers = {"Authorization": f"Bearer {token}"}
    deploy_host = deployment_id_or_url.replace("https://", "").replace("http://", "").strip("/")
    try:
        req = urllib.request.Request(
            f"https://api.vercel.com/v13/deployments/{urllib.parse.quote(deploy_host, safe='')}",
            headers=headers, method="GET"
        )
        with urllib.request.urlopen(req, timeout=15) as resp:
            deploy_info = json.loads(resp.read().decode("utf-8"))
            aliases = deploy_info.get("alias", []) or []
            for alias in aliases:
                if isinstance(alias, str) and alias.endswith(".vercel.app"):
                    return f"https://{alias}"
            if aliases and isinstance(aliases[0], str):
                return f"https://{aliases[0]}"
            pname = deploy_info.get("name", "")
            if pname:
                return f"https://{pname}.vercel.app"
            durl = deploy_info.get("url", "")
            if durl:
                return durl if durl.startswith("http") else f"https://{durl}"
    except Exception:
        pass
    return ""


def _ensure_vercel_project_and_env(
    token: str,
    project_name: str,
    framework: str = "",
    env_vars: Optional[Dict[str, str]] = None,
    root_directory: str = "",
) -> Tuple[Optional[str], str]:
    """
    Create Vercel project if missing (GET/POST /v10/projects) and upsert environment variables
    so both production and preview builds receive values like NEXT_PUBLIC_API_URL.
    Returns (project_id, actual_project_name).
    """
    headers = {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json",
    }
    vercel_slug = VERCEL_FRAMEWORK_SLUGS.get(framework)
    project_id = None
    actual_name = project_name

    # Check if project exists first
    try:
        req = urllib.request.Request(
            f"https://api.vercel.com/v9/projects/{urllib.parse.quote(project_name, safe='')}",
            headers=headers, method="GET"
        )
        with urllib.request.urlopen(req, timeout=20) as resp:
            proj = json.loads(resp.read().decode("utf-8"))
            project_id = proj.get("id")
            actual_name = proj.get("name", project_name)
    except urllib.error.HTTPError as e:
        if e.code == 404:
            payload: Dict[str, Any] = {"name": project_name}
            if vercel_slug is not None and framework in VERCEL_FRAMEWORK_SLUGS:
                payload["framework"] = vercel_slug
            if root_directory:
                payload["rootDirectory"] = root_directory
            try:
                req = urllib.request.Request(
                    "https://api.vercel.com/v10/projects",
                    data=json.dumps(payload).encode("utf-8"),
                    headers=headers,
                    method="POST",
                )
                with urllib.request.urlopen(req, timeout=30) as resp:
                    proj = json.loads(resp.read().decode("utf-8"))
                    project_id = proj.get("id")
                    actual_name = proj.get("name", project_name)
            except Exception:
                pass
    except Exception:
        pass

    # Upsert env vars into project
    if env_vars:
        env_payload = [
            {
                "key": str(k),
                "value": str(v),
                "type": "plain" if str(k).startswith(("NEXT_PUBLIC_", "VITE_", "REACT_APP_", "NUXT_PUBLIC_", "PUBLIC_")) else "encrypted",
                "target": ["production", "preview"],
            }
            for k, v in env_vars.items()
            if k
        ]
        if env_payload:
            target_id = urllib.parse.quote(project_id or actual_name, safe="")
            try:
                req = urllib.request.Request(
                    f"https://api.vercel.com/v10/projects/{target_id}/env?upsert=true",
                    data=json.dumps(env_payload).encode("utf-8"),
                    headers=headers,
                    method="POST",
                )
                with urllib.request.urlopen(req, timeout=20):
                    pass
            except Exception:
                # Fallback individually if batch upsert fails on older project settings
                for item in env_payload:
                    try:
                        req = urllib.request.Request(
                            f"https://api.vercel.com/v10/projects/{target_id}/env?upsert=true",
                            data=json.dumps(item).encode("utf-8"),
                            headers=headers,
                            method="POST",
                        )
                        with urllib.request.urlopen(req, timeout=15):
                            pass
                    except Exception:
                        continue

    return project_id, actual_name


def _deploy_vercel_rest_files(
    folder_path: str,
    token: str,
    project_name: str,
    framework: str = "",
    env_vars: Optional[Dict[str, str]] = None,
) -> DeployResult:
    """
    Upload project source files directly via Vercel REST API:
      1. Ensure Vercel project exists & upsert build/runtime env vars
      2. Hash files (SHA-1) & upload via POST https://api.vercel.com/v2/files
      3. Create production deployment via POST https://api.vercel.com/v13/deployments
    Works identically on Windows desktop AND headless Linux cloud containers.
    """
    from concurrent.futures import ThreadPoolExecutor

    if not token:
        return DeployResult(
            success=False, platform="vercel",
            error="Vercel token is required.",
            message="Missing Vercel token"
        )

    files_to_upload: List[Tuple[str, bytes]] = []
    max_total_bytes = 45 * 1024 * 1024  # 45 MB safety guard for API uploads
    running_bytes = 0

    for root, dirs, files in os.walk(folder_path):
        dirs[:] = sorted([d for d in dirs if d not in _VERCEL_UPLOAD_SKIP_DIRS])
        for fname in sorted(files):
            if fname in _VERCEL_UPLOAD_SKIP_FILES:
                continue
            full_path = os.path.join(root, fname)
            rel_path = os.path.relpath(full_path, folder_path).replace("\\", "/")
            try:
                fsize = os.path.getsize(full_path)
                if fsize > 10 * 1024 * 1024:
                    continue
                if running_bytes + fsize > max_total_bytes:
                    return DeployResult(
                        success=False, platform="vercel",
                        error="Project source exceeds 45 MB direct upload limit.",
                        message="Bundle too large for direct upload"
                    )
                with open(full_path, "rb") as f:
                    raw = f.read()
                running_bytes += len(raw)
                files_to_upload.append((rel_path, raw))
            except Exception:
                continue

    if not files_to_upload:
        return DeployResult(
            success=False, platform="vercel",
            error="No deployable source files found in folder.",
            message="Empty workspace"
        )

    project_id, actual_name = _ensure_vercel_project_and_env(
        token=token, project_name=project_name, framework=framework, env_vars=env_vars
    )

    def _upload_one(item: Tuple[str, bytes]) -> Dict[str, Any]:
        rel_path, raw = item
        sha1_hex = hashlib.sha1(raw).hexdigest()
        req = urllib.request.Request(
            "https://api.vercel.com/v2/files",
            data=raw,
            headers={
                "Authorization": f"Bearer {token}",
                "Content-Length": str(len(raw)),
                "x-vercel-digest": sha1_hex,
                "Content-Type": "application/octet-stream",
            },
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=45):
            pass
        return {"file": rel_path, "sha": sha1_hex, "size": len(raw)}

    try:
        with ThreadPoolExecutor(max_workers=8) as pool:
            uploaded_refs = list(pool.map(_upload_one, files_to_upload))
    except urllib.error.HTTPError as e:
        err = e.read().decode("utf-8", errors="replace")[:300]
        return DeployResult(
            success=False, platform="vercel",
            error=f"Vercel file upload error {e.code}: {err}",
            message="Vercel file upload failed"
        )
    except Exception as e:
        return DeployResult(
            success=False, platform="vercel",
            error=str(e),
            message="Vercel file upload failed"
        )

    vercel_slug = VERCEL_FRAMEWORK_SLUGS.get(framework)
    project_settings: Dict[str, Any] = {}
    if framework in VERCEL_FRAMEWORK_SLUGS:
        project_settings["framework"] = vercel_slug
    if framework in ("vue", "vite_frontend"):
        project_settings["buildCommand"] = "npm run build"
        project_settings["outputDirectory"] = "dist"
    elif framework == "react":
        project_settings["buildCommand"] = "npm run build"
        project_settings["outputDirectory"] = "build"

    deploy_payload: Dict[str, Any] = {
        "name": actual_name,
        "target": "production",
        "files": uploaded_refs,
    }
    if project_settings:
        deploy_payload["projectSettings"] = project_settings

    # Pass env at build + runtime directly too so first build always sees NEXT_PUBLIC_* / VITE_*
    if env_vars:
        str_env = {str(k): str(v) for k, v in env_vars.items() if k}
        if str_env:
            deploy_payload["env"] = str_env
            deploy_payload["build"] = {"env": str_env}

    try:
        req = urllib.request.Request(
            "https://api.vercel.com/v13/deployments?skipAutoDetectionConfirmation=1",
            data=json.dumps(deploy_payload).encode("utf-8"),
            headers={
                "Authorization": f"Bearer {token}",
                "Content-Type": "application/json",
            },
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=60) as resp:
            result = json.loads(resp.read().decode("utf-8"))
            deploy_id = result.get("id", "")
            raw_url = result.get("url", "")
            aliases = result.get("alias", []) or []
            canonical_url = ""
            for a in aliases:
                if isinstance(a, str) and a.endswith(".vercel.app"):
                    canonical_url = f"https://{a}"
                    break
            if not canonical_url:
                canonical_url = f"https://{actual_name}.vercel.app" if actual_name else (
                    f"https://{raw_url}" if raw_url and not raw_url.startswith("http") else raw_url
                )
            return DeployResult(
                success=True,
                platform="vercel",
                url=canonical_url,
                service_id=project_id or actual_name,
                deploy_id=deploy_id,
                message=f"Vercel deployment started: {canonical_url}",
            )
    except urllib.error.HTTPError as e:
        err = e.read().decode("utf-8", errors="replace")
        return DeployResult(
            success=False, platform="vercel",
            error=f"Vercel API Error {e.code}: {err[:350]}",
            message="Vercel deployment creation failed"
        )
    except Exception as e:
        return DeployResult(
            success=False, platform="vercel",
            error=str(e),
            message="Vercel deployment error"
        )


def poll_vercel_deployment(token: str, deploy_id: str) -> Dict[str, Any]:
    """Check current Vercel deployment status (QUEUED/INITIALIZING/BUILDING/READY/ERROR)."""
    if not token or not deploy_id:
        return {"readyState": "UNKNOWN", "url": ""}
    try:
        req = urllib.request.Request(
            f"https://api.vercel.com/v13/deployments/{urllib.parse.quote(deploy_id, safe='')}",
            headers={"Authorization": f"Bearer {token}"},
            method="GET",
        )
        with urllib.request.urlopen(req, timeout=15) as resp:
            info = json.loads(resp.read().decode("utf-8"))
            aliases = info.get("alias", []) or []
            best_url = ""
            for a in aliases:
                if isinstance(a, str) and a.endswith(".vercel.app"):
                    best_url = f"https://{a}"
                    break
            if not best_url and info.get("name"):
                best_url = f"https://{info['name']}.vercel.app"
            elif not best_url and info.get("url"):
                u = info["url"]
                best_url = u if u.startswith("http") else f"https://{u}"
            return {
                "readyState": info.get("readyState", info.get("status", "UNKNOWN")),
                "url": best_url,
                "errorCode": info.get("errorCode", ""),
                "errorMessage": info.get("errorMessage", ""),
                "inspectorUrl": info.get("inspectorUrl", ""),
            }
    except Exception as e:
        return {"readyState": "UNKNOWN", "url": "", "errorMessage": str(e)}


def get_vercel_deploy_logs(token: str, deploy_id: str, max_lines: int = 40) -> str:
    """Fetch recent build/deployment log lines from Vercel for failure diagnosis."""
    if not token or not deploy_id:
        return ""
    try:
        req = urllib.request.Request(
            f"https://api.vercel.com/v3/deployments/{urllib.parse.quote(deploy_id, safe='')}/events?builds=1",
            headers={"Authorization": f"Bearer {token}"},
            method="GET",
        )
        with urllib.request.urlopen(req, timeout=20) as resp:
            events = json.loads(resp.read().decode("utf-8"))
            lines: List[str] = []
            if isinstance(events, list):
                for ev in events:
                    text = ""
                    payload = ev.get("payload", {}) if isinstance(ev, dict) else {}
                    if isinstance(payload, dict):
                        text = payload.get("text", "")
                    if not text and isinstance(ev, dict):
                        text = ev.get("text", "")
                    if text:
                        lines.append(str(text).rstrip())
            return "\n".join(lines[-max_lines:])
    except Exception:
        return ""


def _deploy_vercel_cli(
    folder_path: str,
    token: str,
    project_name: str = "",
    env_vars: Dict[str, str] = None,
) -> DeployResult:
    """Deploy via Vercel CLI using parameterized subprocess list (no unsafe shell string concat)."""
    npx_bin = shutil.which("npx")
    if not npx_bin:
        return DeployResult(
            success=False, platform="vercel",
            error="npx command not found. Please install Node.js.",
            message="Node.js/npx not found on system"
        )

    cmd = [npx_bin, "-y", "vercel", "--prod", f"--token={token}", "--yes"]
    if env_vars:
        for key, value in env_vars.items():
            if key:
                cmd.extend(["-e", f"{key}={value}", "-b", f"{key}={value}"])

    deploy_env = {**os.environ, "CI": "false"}
    if env_vars:
        deploy_env.update({str(k): str(v) for k, v in env_vars.items()})

    try:
        result = subprocess.run(
            cmd,
            cwd=folder_path,
            capture_output=True,
            text=True,
            timeout=300,
            shell=False,
            env=deploy_env,
        )

        combined = (result.stdout or "") + "\n" + (result.stderr or "")
        production_url = ""
        inspect_url = ""
        for line in combined.splitlines():
            s = line.strip()
            if s.startswith("Production:"):
                for part in s.split():
                    if part.startswith("https://"):
                        production_url = part
                        break
            elif s.startswith("Inspect:"):
                for part in s.split():
                    if part.startswith("https://"):
                        inspect_url = part
                        break

        build_error = ""
        if "exited with" in combined or "Error:" in combined:
            for line in combined.splitlines():
                s = line.strip()
                if s.startswith("Error:") or "exited with" in s:
                    build_error = s
                    break

        if result.returncode == 0 and production_url:
            real_url = _get_vercel_production_domain(token, production_url) or production_url
            return DeployResult(
                success=True, platform="vercel",
                url=real_url,
                message=f"Deployed to Vercel: {real_url}"
            )
        elif production_url and build_error:
            return DeployResult(
                success=False, platform="vercel",
                error=f"Build failed: {build_error}",
                message=f"Vercel build error — check logs at: {inspect_url or 'vercel.com'}"
            )
        elif result.returncode == 0:
            for line in reversed(combined.splitlines()):
                s = line.strip()
                if s.startswith("https://"):
                    return DeployResult(success=True, platform="vercel", url=s, message=f"Deployed to Vercel: {s}")
            return DeployResult(success=True, platform="vercel", url="", message="Vercel deployment completed.")
        else:
            err_msg = _sanitize_secret(build_error or result.stderr[:250] or result.stdout[:250] or "Unknown error", token)
            return DeployResult(success=False, platform="vercel", error=err_msg, message="Vercel CLI deployment failed")
    except subprocess.TimeoutExpired:
        return DeployResult(success=False, platform="vercel", error="Deployment timed out after 5 minutes", message="Vercel deployment timed out")
    except Exception as e:
        return DeployResult(success=False, platform="vercel", error=_sanitize_secret(str(e), token), message="Vercel deployment error")


# Map our internal framework names to Vercel's expected framework slugs
VERCEL_FRAMEWORK_SLUGS = {
    "nextjs": "nextjs",
    "react": "create-react-app",
    "vue": "vue",
    "vite_frontend": "vite",
    "gatsby": "gatsby",
    "nuxt": "nuxtjs",
    "svelte": "svelte",
    "astro": "astro",
    "angular": "angular",
    "static_html": None,
}


def _deploy_vercel_api_github(
    token: str,
    project_name: str,
    framework: str,
    github_repo_url: str,
    env_vars: Optional[Dict[str, str]] = None,
    root_directory: str = "",
    github_pat: str = "",
    branch: str = "main",
) -> DeployResult:
    """
    Deploy via Vercel REST API linked to a GitHub repository:
      1. Ensure Vercel project exists + upsert env vars + rootDirectory
      2. Fetch numeric GitHub repoId via GitHub REST API
      3. Trigger production deployment via POST /v13/deployments with gitSource
    """
    if not github_repo_url:
        return DeployResult(
            success=False, platform="vercel",
            error="No GitHub repo URL provided. Push to GitHub first.",
            message="GitHub repo required for Vercel API deployment"
        )

    clean_url = github_repo_url.strip().rstrip("/")
    if clean_url.endswith(".git"):
        clean_url = clean_url[:-4]
    parts = clean_url.split("/")
    if len(parts) < 2:
        return DeployResult(
            success=False, platform="vercel",
            error=f"Could not parse GitHub URL: {github_repo_url}",
            message="Invalid GitHub URL"
        )
    repo_owner, repo_name = parts[-2], parts[-1]
    clean_proj_name = re.sub(r"[^a-z0-9-]", "-", (project_name or repo_name).lower()).strip("-") or repo_name

    project_id, actual_name = _ensure_vercel_project_and_env(
        token=token,
        project_name=clean_proj_name,
        framework=framework,
        env_vars=env_vars,
        root_directory=root_directory,
    )

    repo_info = get_github_repo_info(github_pat, clean_url)
    repo_id = repo_info.get("id") if repo_info.get("success") else None
    ref_branch = branch or (repo_info.get("default_branch") if repo_info.get("success") else "main") or "main"

    headers = {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json",
    }

    if repo_id:
        vercel_slug = VERCEL_FRAMEWORK_SLUGS.get(framework)
        deploy_payload: Dict[str, Any] = {
            "name": actual_name,
            "target": "production",
            "gitSource": {
                "type": "github",
                "repoId": repo_id,
                "ref": ref_branch,
            },
        }
        if framework in VERCEL_FRAMEWORK_SLUGS and vercel_slug is not None:
            deploy_payload["projectSettings"] = {"framework": vercel_slug}
        if env_vars:
            str_env = {str(k): str(v) for k, v in env_vars.items() if k}
            if str_env:
                deploy_payload["env"] = str_env
                deploy_payload["build"] = {"env": str_env}
        try:
            req = urllib.request.Request(
                "https://api.vercel.com/v13/deployments?skipAutoDetectionConfirmation=1",
                data=json.dumps(deploy_payload).encode("utf-8"),
                headers=headers,
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=60) as resp:
                result = json.loads(resp.read().decode("utf-8"))
                deploy_id = result.get("id", "")
                deploy_url = f"https://{actual_name}.vercel.app"
                return DeployResult(
                    success=True,
                    platform="vercel",
                    url=deploy_url,
                    service_id=project_id or actual_name,
                    deploy_id=deploy_id,
                    message=f"Vercel GitHub deployment triggered: {deploy_url}",
                )
        except urllib.error.HTTPError as e:
            err = e.read().decode("utf-8", errors="replace")
            if "github" in err.lower() and ("install" in err.lower() or "connect" in err.lower()):
                return DeployResult(
                    success=False, platform="vercel",
                    error="Vercel GitHub App is not installed for this repo. Upload folder instead or connect GitHub at vercel.com/account/integrations.",
                    message="Vercel GitHub App connection required"
                )
            return DeployResult(
                success=False, platform="vercel",
                error=f"Vercel API Error {e.code}: {err[:300]}",
                message="Vercel deployment failed"
            )
        except Exception as e:
            return DeployResult(
                success=False, platform="vercel",
                error=str(e),
                message="Vercel API error"
            )

    deploy_url = f"https://{actual_name}.vercel.app"
    return DeployResult(
        success=True,
        platform="vercel",
        url=deploy_url,
        service_id=project_id or actual_name,
        message=f"Vercel project configured: {deploy_url}",
    )


def _trigger_deploy_via_git_push(folder_path: str):
    """Triggers a Vercel Git webhook by doing a clean commit + push if needed."""
    try:
        subprocess.run(
            ["git", "commit", "--allow-empty", "-m", "trigger vercel deploy"],
            cwd=folder_path, capture_output=True, text=True, timeout=15
        )
        subprocess.run(
            ["git", "push"],
            cwd=folder_path, capture_output=True, text=True, timeout=60
        )
    except Exception:
        pass


def _trigger_vercel_redeploy(token: str, project_name: str) -> DeployResult:
    """Lookup existing Vercel project domain cleanly."""
    headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}
    try:
        req = urllib.request.Request(
            f"https://api.vercel.com/v9/projects/{urllib.parse.quote(project_name, safe='')}",
            headers=headers, method="GET"
        )
        with urllib.request.urlopen(req, timeout=20) as resp:
            project = json.loads(resp.read().decode("utf-8"))
            pname = project.get("name", project_name)
            deploy_url = f"https://{pname}.vercel.app"
            return DeployResult(
                success=True, platform="vercel",
                url=deploy_url, service_id=project.get("id", pname),
                message=f"Vercel project ready: {deploy_url}"
            )
    except Exception:
        deploy_url = f"https://{project_name}.vercel.app"
        return DeployResult(success=True, platform="vercel", url=deploy_url, message=f"Vercel project: {deploy_url}")


# ══════════════════════════════════════════════════════════
# RENDER DEPLOYMENT CLIENT (REST API v1)
# ══════════════════════════════════════════════════════════

RENDER_API_BASE = "https://api.render.com/v1"


def get_render_owners(api_key: str) -> Tuple[bool, List[Dict[str, str]], str]:
    """Fetch authorized Render workspace/owner records (GET /v1/owners)."""
    headers = {
        "Authorization": f"Bearer {api_key.strip()}",
        "Accept": "application/json",
    }
    try:
        req = urllib.request.Request(f"{RENDER_API_BASE}/owners?limit=20", headers=headers, method="GET")
        with urllib.request.urlopen(req, timeout=20) as resp:
            raw = json.loads(resp.read().decode("utf-8"))
            owners: List[Dict[str, str]] = []
            for entry in raw if isinstance(raw, list) else []:
                own = entry.get("owner", entry) if isinstance(entry, dict) else {}
                if own.get("id"):
                    owners.append({
                        "id": own["id"],
                        "name": own.get("name", own["id"]),
                        "type": own.get("type", "user"),
                        "email": own.get("email", ""),
                    })
            if not owners:
                return False, [], "No Render workspace/owner found for this API key."
            return True, owners, ""
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", errors="replace")
        return False, [], f"Render auth error (HTTP {e.code}): {body[:200]}"
    except Exception as e:
        return False, [], str(e)


def validate_render_key(api_key: str) -> Dict[str, Any]:
    """Validate a Render API key and return primary workspace details."""
    api_key = (api_key or "").strip()
    if not api_key:
        return {"valid": False, "error": "Render API key is empty."}
    ok, owners, err = get_render_owners(api_key)
    if not ok:
        return {"valid": False, "error": err}
    primary = owners[0]
    return {
        "valid": True,
        "owner_id": primary["id"],
        "workspace_name": primary["name"],
        "owners": owners,
    }


def find_render_service(api_key: str, service_name: str) -> Optional[Dict[str, Any]]:
    """Find an existing Render service matching `service_name`."""
    headers = {
        "Authorization": f"Bearer {api_key.strip()}",
        "Accept": "application/json",
    }
    try:
        qs = urllib.parse.urlencode({"name": service_name, "limit": 10})
        req = urllib.request.Request(f"{RENDER_API_BASE}/services?{qs}", headers=headers, method="GET")
        with urllib.request.urlopen(req, timeout=20) as resp:
            items = json.loads(resp.read().decode("utf-8"))
            for item in items if isinstance(items, list) else []:
                svc = item.get("service", item) if isinstance(item, dict) else {}
                if svc.get("name", "").lower() == service_name.lower():
                    return svc
    except Exception:
        pass
    return None


def poll_render_deploy(api_key: str, service_id: str) -> Dict[str, Any]:
    """Poll latest Render deploy state for a service (GET /v1/services/{id}/deploys)."""
    if not api_key or not service_id:
        return {"status": "unknown", "deploy_id": ""}
    headers = {
        "Authorization": f"Bearer {api_key.strip()}",
        "Accept": "application/json",
    }
    try:
        req = urllib.request.Request(
            f"{RENDER_API_BASE}/services/{urllib.parse.quote(service_id, safe='')}/deploys?limit=1",
            headers=headers, method="GET"
        )
        with urllib.request.urlopen(req, timeout=15) as resp:
            items = json.loads(resp.read().decode("utf-8"))
            if isinstance(items, list) and items:
                dep = items[0].get("deploy", items[0]) if isinstance(items[0], dict) else {}
                return {
                    "status": dep.get("status", "unknown"),
                    "deploy_id": dep.get("id", ""),
                    "finishedAt": dep.get("finishedAt"),
                }
    except Exception:
        pass
    return {"status": "unknown", "deploy_id": ""}


def deploy_to_render(
    github_repo_url: str,
    api_key: str,
    service_name: str,
    plan: DeploymentPlan,
    branch: str = "main",
    root_dir: str = "",
    owner_id: str = "",
) -> DeployResult:
    """
    Create or redeploy a Web Service on Render via REST API v1 (`POST /v1/services`).
    Automatically resolves `ownerId` from `GET /v1/owners`, sends valid `serviceDetails`
    OpenAPI structure (with legacy schema fallback), updates envVars, and triggers deploy.
    """
    clean_key = (api_key or "").strip()
    if not clean_key:
        return DeployResult(success=False, platform="render", error="Render API key is required.", message="Missing Render key")

    clean_repo = (github_repo_url or "").strip()
    if clean_repo.endswith(".git"):
        clean_repo = clean_repo[:-4]
    clean_service_name = re.sub(r"[^a-z0-9-]", "-", (service_name or "aloa-api").lower()).strip("-") or "aloa-api"

    # Resolve workspace ownerId automatically
    if not owner_id:
        ok_own, owners, own_err = get_render_owners(clean_key)
        if not ok_own:
            return DeployResult(success=False, platform="render", error=own_err, message="Render authentication failed")
        owner_id = owners[0]["id"]

    headers = {
        "Authorization": f"Bearer {clean_key}",
        "Content-Type": "application/json",
        "Accept": "application/json",
    }

    env_list = [
        {"key": str(k), "value": str(v)}
        for k, v in (plan.env_vars or {}).items()
        if k
    ]

    # Check if service already exists — update env & trigger redeploy cleanly
    existing = find_render_service(clean_key, clean_service_name)
    if existing and existing.get("id"):
        svc_id = existing["id"]
        svc_url = existing.get("serviceDetails", {}).get("url") or f"https://{clean_service_name}.onrender.com"
        if env_list:
            try:
                req_env = urllib.request.Request(
                    f"{RENDER_API_BASE}/services/{svc_id}/env-vars",
                    data=json.dumps(env_list).encode("utf-8"),
                    headers=headers,
                    method="PUT",
                )
                with urllib.request.urlopen(req_env, timeout=20):
                    pass
            except Exception:
                pass
        try:
            req_dep = urllib.request.Request(
                f"{RENDER_API_BASE}/services/{svc_id}/deploys",
                data=json.dumps({"clearCache": "do_not_clear"}).encode("utf-8"),
                headers=headers,
                method="POST",
            )
            with urllib.request.urlopen(req_dep, timeout=30) as resp:
                dep_res = json.loads(resp.read().decode("utf-8"))
                dep_id = dep_res.get("id", dep_res.get("deploy", {}).get("id", ""))
                return DeployResult(
                    success=True,
                    platform="render",
                    url=svc_url,
                    service_id=svc_id,
                    deploy_id=dep_id,
                    branch=branch or "main",
                    message=f"Triggered redeploy on existing Render service: {svc_url}",
                )
        except urllib.error.HTTPError as e:
            err = e.read().decode("utf-8", errors="replace")[:300]
            return DeployResult(success=False, platform="render", error=f"Render redeploy error {e.code}: {err}", message="Render redeploy failed")

    runtime_map = {
        "django": "python",
        "flask": "python",
        "fastapi": "python",
        "python_backend": "python",
        "node_backend": "node",
        "spring_boot": "docker",
        "go_backend": "go",
        "rust_backend": "rust",
        "ruby_backend": "ruby",
    }
    runtime = runtime_map.get(plan.framework, "python" if "python" in plan.framework else "node")

    service_details: Dict[str, Any] = {
        "runtime": runtime,
        "plan": "free",
        "region": "oregon",
    }
    if runtime != "docker":
        service_details["envSpecificDetails"] = {
            "buildCommand": plan.build_command,
            "startCommand": plan.start_command,
        }

    payload: Dict[str, Any] = {
        "type": "web_service",
        "name": clean_service_name,
        "ownerId": owner_id,
        "repo": clean_repo,
        "branch": branch or "main",
        "autoDeploy": "yes",
        "serviceDetails": service_details,
    }
    if root_dir:
        payload["rootDir"] = root_dir.strip("/")
    if env_list:
        payload["envVars"] = env_list

    def _post_create(req_payload: Dict[str, Any]) -> Tuple[int, str]:
        req = urllib.request.Request(
            f"{RENDER_API_BASE}/services",
            data=json.dumps(req_payload).encode("utf-8"),
            headers=headers,
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=60) as resp:
                return resp.status, resp.read().decode("utf-8")
        except urllib.error.HTTPError as he:
            return he.code, he.read().decode("utf-8", errors="replace")

    status, resp_text = _post_create(payload)

    # Compatibility retry if Render API expects legacy flat buildCommand/startCommand or `env`
    if status == 400 and ("envSpecificDetails" in resp_text or "runtime" in resp_text):
        alt_details: Dict[str, Any] = {
            "env": runtime,
            "plan": "free",
            "region": "oregon",
        }
        if runtime != "docker":
            alt_details["buildCommand"] = plan.build_command
            alt_details["startCommand"] = plan.start_command
        alt_payload = {**payload, "serviceDetails": alt_details}
        status, resp_text = _post_create(alt_payload)

    if status in (200, 201):
        result = json.loads(resp_text)
        service = result.get("service", result)
        svc_id = service.get("id", "")
        svc_url = service.get("serviceDetails", {}).get("url", "") or f"https://{clean_service_name}.onrender.com"
        dep_id = result.get("deployId", "")
        return DeployResult(
            success=True,
            platform="render",
            url=svc_url,
            service_id=svc_id,
            deploy_id=dep_id,
            branch=branch or "main",
            message=f"Render service created: {svc_url}",
        )

    try:
        err_json = json.loads(resp_text)
        err_msg = err_json.get("message", resp_text[:300])
    except Exception:
        err_msg = resp_text[:300]
    return DeployResult(
        success=False,
        platform="render",
        error=f"Render API Error {status}: {err_msg}",
        message="Render deployment failed",
    )


# ══════════════════════════════════════════════════════════
# AI DEPLOYMENT ADVISOR (Hugging Face + OpenRouter fallback)
# ══════════════════════════════════════════════════════════

# API Keys & Unified Router
from features.ai_router import (
    HUGGINGFACE_MODELS as _ROUTER_HF_MODELS,
    call_feature as _router_call_feature,
    get_keys as _router_get_keys,
)

HUGGINGFACE_API_URL = "https://router.huggingface.co/v1/chat/completions"
_or_pool_f8 = _router_get_keys("openrouter", limit=3)
OPENROUTER_API_KEY = _or_pool_f8[0] if _or_pool_f8 else os.environ.get("OPENROUTER_API_KEY", "")
OPENROUTER_MODEL = "openrouter/auto"


def _load_huggingface_key() -> str:
    """Load the Hugging Face API key from .env or environment."""
    hf_pool = _router_get_keys("huggingface", limit=3)
    if hf_pool:
        return hf_pool[0]

    # Try loading from .env files in common locations
    env_paths = [
        os.path.join(os.getcwd(), ".env"),
        os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", ".env"),
    ]
    for env_path in env_paths:
        if os.path.isfile(env_path):
            try:
                with open(env_path, 'r', encoding='utf-8') as f:
                    for line in f:
                        line = line.strip()
                        if line.startswith(("HF_API_KEY_1=", "HUGGINGFACE_API_KEY=")):
                            val = line.split("=", 1)[1].strip().strip('"').strip("'")
                            if val and not val.startswith("your_"):
                                return val
            except Exception:
                continue

    return ""


def _call_huggingface(prompt: str) -> str:
    """Call the Hugging Face Inference Router API."""
    hf_key = _load_huggingface_key()
    if not hf_key:
        raise EnvironmentError("Hugging Face API key not found.")

    headers = {
        "Authorization": f"Bearer {hf_key}",
        "Content-Type": "application/json",
    }
    body = json.dumps({
        "model": _ROUTER_HF_MODELS[0],
        "messages": [{"role": "user", "content": prompt}],
        "max_tokens": 1024,
        "temperature": 0.2,
    }).encode("utf-8")

    req = urllib.request.Request(HUGGINGFACE_API_URL, data=body, headers=headers, method="POST")
    with urllib.request.urlopen(req, timeout=60) as resp:
        result = json.loads(resp.read().decode("utf-8"))
        return result["choices"][0]["message"]["content"]


def _call_openrouter_advisor(prompt: str) -> str:
    """Fallback: Call OpenRouter API for deployment advice."""
    headers = {
        "Authorization": f"Bearer {OPENROUTER_API_KEY}",
        "Content-Type": "application/json",
        "HTTP-Referer": "https://aloa-agent.local",
        "X-Title": "ALOA Auto-Deployer",
    }
    body = json.dumps({
        "model": OPENROUTER_MODEL,
        "messages": [
            {"role": "system", "content": "You are ALOA's deployment advisor. Help configure and troubleshoot cloud deployments. Be concise and actionable."},
            {"role": "user", "content": prompt}
        ],
        "max_tokens": 1024,
    }).encode("utf-8")

    req = urllib.request.Request(
        "https://openrouter.ai/api/v1/chat/completions",
        data=body, headers=headers, method="POST"
    )
    with urllib.request.urlopen(req, timeout=60) as resp:
        result = json.loads(resp.read().decode("utf-8"))
        return result['choices'][0]['message']['content']


def ask_deployment_ai(prompt: str) -> str:
    """
    Smart AI advisor with multi-key rotation and automatic failover.
    Tries Hugging Face (3 keys) -> OpenRouter (3 keys) -> Groq (2 keys) -> Gemini (2 keys) -> Cohere (2 keys).
    """
    sys_prompt = (
        "You are ALOA's deployment advisor. Help configure and troubleshoot "
        "cloud deployments. Be concise and actionable."
    )
    try:
        return _router_call_feature(
            "feature_8",
            prompt,
            system_prompt=sys_prompt,
            max_tokens=1024,
            temperature=0.2,
            timeout=60,
            title="ALOA Auto-Deployer",
        )
    except Exception as e:
        return f"⚠️ AI advisor unavailable: {str(e)}"


def generate_render_yaml(plan: DeploymentPlan) -> str:
    """
    Auto-generates a render.yaml (Infrastructure as Code) blueprint
    for Render deployments.
    """
    runtime_map = {
        "django": "python",
        "flask": "python",
        "fastapi": "python",
        "python_backend": "python",
        "node_backend": "node",
        "go_backend": "go",
        "rust_backend": "rust",
        "ruby_backend": "ruby",
    }
    runtime = runtime_map.get(plan.framework, "node")

    yaml_content = f"""# render.yaml — Auto-generated by ALOA Auto-Deployer
services:
  - type: web
    name: {plan.project_name}
    runtime: {runtime}
    plan: free
    buildCommand: "{plan.build_command}"
    startCommand: "{plan.start_command}"
    autoDeploy: true
"""

    # Add environment variables if any
    if plan.env_vars:
        yaml_content += "    envVars:\n"
        for key, value in plan.env_vars.items():
            yaml_content += f"      - key: {key}\n        value: {value}\n"

    return yaml_content


def generate_vercel_json(plan: DeploymentPlan) -> str:
    """
    Auto-generates a vercel.json configuration file
    for Vercel deployments.
    """
    config = {
        "version": 2,
        "name": plan.project_name,
    }

    # Add framework-specific settings
    if plan.framework == "static_html":
        config["builds"] = [{"src": "**/*", "use": "@vercel/static"}]
    elif plan.framework in ("react", "vue", "vite_frontend"):
        config["buildCommand"] = plan.build_command.split("&&")[-1].strip() if "&&" in plan.build_command else plan.build_command
        config["outputDirectory"] = "dist" if plan.framework in ("vue", "vite_frontend") else "build"

    return json.dumps(config, indent=2)


# ══════════════════════════════════════════════════════════
# DEPLOYMENT CONFIG MANAGEMENT
# ══════════════════════════════════════════════════════════

CONFIG_FILENAME = ".aloa_deploy_config.json"


def load_deploy_config() -> Dict[str, str]:
    """Load saved deployment credentials from local config."""
    config_path = os.path.join(os.getcwd(), CONFIG_FILENAME)
    if os.path.isfile(config_path):
        try:
            with open(config_path, 'r', encoding='utf-8') as f:
                return json.load(f)
        except Exception:
            pass
    return {}


def save_deploy_config(config: Dict[str, str]):
    """Save deployment credentials to local config."""
    config_path = os.path.join(os.getcwd(), CONFIG_FILENAME)
    try:
        with open(config_path, 'w', encoding='utf-8') as f:
            json.dump(config, f, indent=2)
    except Exception:
        pass


def mask_token(token: str) -> str:
    """Masks a token for safe display: shows first 6 and last 4 chars."""
    if len(token) <= 12:
        return "***"
    return token[:6] + "..." + token[-4:]
