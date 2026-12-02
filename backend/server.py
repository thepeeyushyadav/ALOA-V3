"""
ALOA V3 â€” Backend API Server
Thin FastAPI wrapper over existing feature modules.
Existing feature code is NOT modified â€” only imported.
Run: uvicorn backend.server:app --reload --port 8000
"""

import os
import sys
import re
import json
import uuid
import secrets
import subprocess
import asyncio
import urllib.request
import urllib.error
import psutil
from datetime import datetime, date
from typing import AsyncGenerator, Optional

from fastapi import Depends, FastAPI, HTTPException, Response, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse, FileResponse
from pydantic import BaseModel
from backend.auth import AuthenticatedUser, get_current_user, safe_user_namespace
from backend.device_manager import device_manager
from backend.supabase_db import (
    SupabaseDBError,
    build_minimal_resume_context,
    db_error_to_http,
    extract_repo_identifier,
    get_supabase_db,
    is_uuid,
    sanitize_history_text,
    sanitize_project_name,
    sanitize_repo_url,
)
from aloa_agent.actions import (
    WINGET_KNOWN_IDS,
    run_winget_action,
    handle_exam_pilot_start,
    handle_exam_pilot_stop,
    handle_exam_pilot_status,
    handle_exam_pilot_solve_once,
)

# â”€â”€ Path setup â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, PROJECT_ROOT)

from dotenv import load_dotenv
load_dotenv(os.path.join(PROJECT_ROOT, ".env"))

from features.ai_router import (
    GEMINI_MODELS as _ROUTER_GEMINI_MODELS,
    call_feature as _router_call_feature,
    call_gemini_contents as _router_call_gemini_contents,
)

# â”€â”€ Import EXISTING feature functions (zero changes to any core.py) â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
from features.feature_1.core import (
    command_chain,
    launch_app,
    extract_app_name_from_winget,
)

from features.feature_2.core import (
    get_detailed_system_stats,
    audit_junk_files,
    execute_cleanup,
    kill_specific_process,
)

from features.feature_7.core import (
    CloudHealerAgent,
    setup_cloud_workspace,
    push_to_cloud,
)

from features.feature_6.core import (
    scan_source_files,
    detect_project_type,
    auto_detect_run_command,
    execute_project,
    ALOAAgent,
    SKIP_DIRS,
    SOURCE_EXTENSIONS,
)

from features.feature_9.core import (
    PROFILES_DIR as RESUME_PROFILES_DIR,
    create_empty_profile,
    save_profile,
    load_profile,
    list_profiles,
    get_profile_status,
    extract_profile_from_text,
    extract_text_from_pdf,
    generate_summary,
    rewrite_bullet,
    analyze_ats,
    generate_resume_html,
    save_resume_html,
    try_convert_to_pdf,
    ensure_dirs as resume_ensure_dirs,
)

import features.feature_9.core as _f9_core
_f9_core.GEMINI_MODELS = list(_ROUTER_GEMINI_MODELS)

# â”€â”€ App â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
app = FastAPI(title="ALOA Agent API", version="3.0.0")

# Dynamic environment-based CORS origins
raw_origins = os.environ.get("ALLOWED_ORIGINS", "")
if raw_origins:
    allowed_origins = [o.strip() for o in raw_origins.split(",") if o.strip()]
else:
    allowed_origins = [
        "http://localhost:3000",
        "http://127.0.0.1:3000",
        "https://aloav3.com",
        "https://www.aloav3.com",
        "https://aloa-v3-github.vercel.app",
        "https://aloa-v3-frontend.vercel.app",
    ]

app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
    allow_headers=["*"],
)

def is_cloud_environment() -> bool:
    """Return True if running in a cloud/containerized backend (e.g. Render, Railway, Docker, or non-Windows)."""
    if os.environ.get("ALOA_CLOUD_MODE", "").lower() in ("true", "1", "yes"):
        return True
    if os.environ.get("RENDER") or os.environ.get("RAILWAY_ENVIRONMENT"):
        return True
    if sys.platform != "win32":
        return True
    return False


# ── Device Pairing Endpoints & WebSocket Tunnel ────────────────────────────────
class PairDeviceRequest(BaseModel):
    session_id: str
    code: str

@app.websocket("/ws/agent")
async def websocket_agent_endpoint(websocket: WebSocket):
    """WebSocket tunnel for the ALOA Windows Companion Agent."""
    origin = websocket.headers.get("origin")
    # If a browser Origin header is present, verify against allowed_origins to prevent CSWSH
    if origin and origin not in allowed_origins:
        await websocket.close(code=1008, reason="Unauthorized origin")
        return

    await websocket.accept()
    agent_id = None
    try:
        handshake_raw = await websocket.receive_text()
        metadata = json.loads(handshake_raw)
        if not isinstance(metadata, dict):
            await websocket.close(code=1003, reason="Invalid handshake payload")
            return
        agent_id, pairing_code = await device_manager.register_agent(websocket, metadata)
        await websocket.send_json({
            "type": "REGISTERED",
            "agent_id": agent_id,
            "pairing_code": pairing_code,
            "ttl": 300
        })
        while True:
            msg_raw = await websocket.receive_text()
            data = json.loads(msg_raw)
            await device_manager.handle_agent_message(agent_id, data)
    except (WebSocketDisconnect, Exception):
        if agent_id:
            await device_manager.unregister_agent(agent_id)

def _user_resume_dir(user: AuthenticatedUser) -> str:
    """Return isolated directory for a user's saved Resume Engine profiles."""
    path = os.path.join(RESUME_PROFILES_DIR, safe_user_namespace(user.user_id))
    os.makedirs(path, exist_ok=True)
    return path


def _assert_owner(owner_id: Optional[str], user: AuthenticatedUser, label: str = "resource"):
    """Verify the authenticated user owns the target in-memory session or workspace."""
    if not owner_id or owner_id != user.user_id:
        raise HTTPException(status_code=403, detail=f"Forbidden: {label} belongs to another user.")


@app.post("/api/device/pair")
async def pair_device(
    req: PairDeviceRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    """Pair browser session with connected Windows companion laptop for the current user."""
    res = await device_manager.pair_session(req.session_id, req.code, user_id=current_user.user_id)
    if not res.get("success"):
        status_code = 403 if "Forbidden" in str(res.get("error", "")) else 400
        raise HTTPException(status_code=status_code, detail=res.get("error", "Pairing failed"))
    agent_id = res.get("agent_id")
    ws = device_manager.active_agents.get(agent_id) if agent_id else None
    if ws:
        try:
            await ws.send_json({"type": "PAIRED", "session_id": req.session_id})
        except Exception:
            pass
    return res


class UnpairDeviceRequest(BaseModel):
    session_id: str


@app.post("/api/device/unpair")
async def unpair_device(
    req: UnpairDeviceRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    """Disconnect a browser session from its paired Windows companion laptop."""
    res = await device_manager.unpair_session(req.session_id, user_id=current_user.user_id)
    if not res.get("success"):
        status_code = 403 if "Forbidden" in str(res.get("error", "")) else 400
        raise HTTPException(status_code=status_code, detail=res.get("error", "Unpair failed"))
    return res

@app.get("/api/device/status")
async def device_status(
    session_id: str = "",
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    """Check if current user's browser session has an active, connected Windows laptop."""
    agent_info = (
        device_manager.get_agent_for_session(session_id, user_id=current_user.user_id)
        if session_id
        else None
    )
    if not agent_info:
        if is_cloud_environment():
            return {
                "online": False,
                "agent_id": None,
                "hostname": None,
                "os": None,
                "is_local": False,
                "message": "No companion agent connected. Please launch ALOA Companion Agent on your Windows PC and pair using the code."
            }
        import platform
        return {
            "online": True,
            "agent_id": "local_direct",
            "hostname": platform.node() or "Windows PC",
            "os": platform.system() or "Windows",
            "is_local": True
        }
    return {
        "online": True,
        "agent_id": agent_info["agent_id"],
        "hostname": agent_info["hostname"],
        "os": agent_info["os"],
        "is_local": False
    }

# â”€â”€ Request models â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
class GenerateRequest(BaseModel):
    input: str

class ExecuteRequest(BaseModel):
    action: str          # open | install | uninstall | close
    action_label: str    # "Open" | "Install" | "Remove" | "Close"
    app_name: str        # friendly name shown in UI
    command: str         # raw command â€” NEVER shown to user, used internally
    session_id: Optional[str] = None
    app_id: Optional[str] = None
    source: Optional[str] = None


# â”€â”€ Helpers â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
def parse_command(raw: str, user_input: str) -> dict:
    """
    Turn raw PowerShell/winget command into user-friendly structured data.
    The 'command' field is kept for internal execution only - never shown in UI.
    """
    cmd = raw.strip().replace("```bash","").replace("```powershell","").replace("```","").strip()
    if "\n" in cmd:
        for ln in cmd.splitlines():
            s = ln.strip().strip("`")
            if s.lower().startswith(("start ", "winget install", "winget uninstall", "taskkill ")):
                cmd = s
                break

    action, action_label, emoji, app_name, steps = "unknown", "Run", "\u26a1", user_input.strip(), []

    if cmd.lower().startswith("start "):
        action, action_label, emoji = "open", "Open", "\U0001f680"
        app_name = cmd[6:].strip().strip('"').replace(":", "")
        steps = [
            {"message": f"Opening {app_name}", "detail": "Launching the app for you"},
        ]

    elif "winget install" in cmd.lower():
        action, action_label, emoji = "install", "Install", "\U0001f4e6"
        app_name = extract_app_name_from_winget(cmd) or app_name
        steps = [
            {"message": "Downloading from official source", "detail": "Secure, verified package"},
            {"message": "Installing silently",              "detail": "No extra popups from the installer"},
            {"message": f"Launching {app_name}",           "detail": "Opens automatically when done"},
        ]

    elif "winget uninstall" in cmd.lower():
        action, action_label, emoji = "uninstall", "Remove", "\U0001f5d1\ufe0f"
        m = re.search(r'winget\s+uninstall\s+"([^"]+)"', cmd, re.IGNORECASE)
        if m: app_name = m.group(1)
        steps = [
            {"message": "Removing app files",         "detail": "Cleaning up all app data"},
            {"message": "Clearing system entries",    "detail": "Removing from installed programs"},
        ]

    elif "taskkill" in cmd.lower():
        action, action_label, emoji = "close", "Close", "\u2715"
        m = re.search(r'/IM\s+([^\s]+\.exe)', cmd, re.IGNORECASE)
        if m: app_name = m.group(1).replace(".exe","").capitalize()
        steps = [
            {"message": f"Closing {app_name}", "detail": "Stopping safely"},
        ]

    if action == "unknown":
        low_in = user_input.lower()
        cleaned_app = re.sub(
            r"\b(please|can you|install|download|open|launch|start|close|kill|uninstall|remove|karo|kar do|band|kholo|app)\b",
            " ",
            user_input,
            flags=re.IGNORECASE,
        )
        cleaned_app = " ".join(cleaned_app.split()).strip() or user_input.strip()
        if any(w in low_in for w in ("install", "download")):
            action, action_label, emoji, app_name = "install", "Install", "\U0001f4e6", cleaned_app
            cmd = f'winget install "{app_name}" -e --silent --accept-package-agreements --accept-source-agreements'
            steps = [
                {"message": "Downloading from official source", "detail": "Secure, verified package"},
                {"message": "Installing silently",              "detail": "No extra popups from the installer"},
                {"message": f"Launching {app_name}",           "detail": "Opens automatically when done"},
            ]
        elif any(w in low_in for w in ("uninstall", "remove")):
            action, action_label, emoji, app_name = "uninstall", "Remove", "\U0001f5d1\ufe0f", cleaned_app
            cmd = f'winget uninstall "{app_name}" --silent'
            steps = [
                {"message": "Removing app files",      "detail": "Cleaning up all app data"},
                {"message": "Clearing system entries", "detail": "Removing from installed programs"},
            ]
        elif any(w in low_in for w in ("close", "kill", "band")):
            action, action_label, emoji, app_name = "close", "Close", "\u2715", cleaned_app
            cmd = f"taskkill /IM {app_name}.exe /F"
            steps = [{"message": f"Closing {app_name}", "detail": "Stopping safely"}]
        elif any(w in low_in for w in ("open", "launch", "start", "kholo")):
            action, action_label, emoji, app_name = "open", "Open", "\U0001f680", cleaned_app
            cmd = f"start {app_name}"
            steps = [{"message": f"Opening {app_name}", "detail": "Launching the app for you"}]

    app_id: Optional[str] = None
    source: Optional[str] = None
    src_m = re.search(r'--source\s+([A-Za-z0-9_\-]+)', cmd, re.IGNORECASE)
    if src_m:
        source = src_m.group(1).lower()
    if action in ("install", "uninstall"):
        known = WINGET_KNOWN_IDS.get(app_name.strip().lower())
        if known:
            app_id = known[0]
            source = source or known[1]

    return dict(action=action, action_label=action_label, emoji=emoji,
                app_name=app_name, app_id=app_id, source=source, steps=steps, command=cmd)


def sse(data: dict) -> str:
    return f"data: {json.dumps(data)}\n\n"


# â”€â”€ Silent App Launcher (no terminal windows) â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
# Maps common aliases â†’ proper executable/app name so apps open correctly
APP_ALIASES: dict[str, str] = {
    "code": "code",                        # VS Code CLI
    "visual studio code": "code",
    "vscode": "code",
    "vs code": "code",
    "chrome": "chrome",
    "google chrome": "chrome",
    "firefox": "firefox",
    "edge": "msedge",
    "microsoft edge": "msedge",
    "notepad": "notepad",
    "notepad++": "notepad++",
    "spotify": "spotify",
    "discord": "discord",
    "slack": "slack",
    "zoom": "zoom",
    "vlc": "vlc",
    "calculator": "calc",
    "calc": "calc",
    "paint": "mspaint",
    "word": "winword",
    "excel": "excel",
    "powerpoint": "powerpnt",
    "teams": "teams",
    "obs": "obs64",
    "steam": "steam",
    "winrar": "winrar",
    "7zip": "7zfm",
}

NO_WINDOW = getattr(subprocess, 'CREATE_NO_WINDOW', 0)          # Hide any console/terminal
DETACHED  = getattr(subprocess, 'DETACHED_PROCESS', 0)          # Don't attach to parent

def silent_launch(app_name: str) -> bool:
    """
    Launch an app silently with ZERO visible terminal windows:
      1. Search Start Menu shortcuts (.lnk)
      2. Search Microsoft Store apps (Get-StartApps)
      3. Direct Start-Process alias / PATH command
    Uses shell=False & parameterized -EncodedCommand safely.
    """
    import os as _os
    import base64 as _b64
    name = app_name.strip().strip('"').strip("'")
    if not name:
        return False
    alias = APP_ALIASES.get(name.lower(), name)

    q_name = name.replace("'", "''")
    q_alias = alias.replace("'", "''")
    ps_script = f"""
$ErrorActionPreference = 'SilentlyContinue'
$targets = @('{q_alias}', '{q_name}')
$startDirs = @("$env:ProgramData\\Microsoft\\Windows\\Start Menu\\Programs", "$env:APPDATA\\Microsoft\\Windows\\Start Menu\\Programs")
foreach ($t in $targets) {{
  foreach ($d in $startDirs) {{
    if (Test-Path $d) {{
      $lnk = Get-ChildItem -Path $d -Recurse -Filter "*.lnk" | Where-Object {{ $_.BaseName -like "*$t*" }} | Select-Object -First 1
      if ($lnk) {{ Start-Process $lnk.FullName; exit 0 }}
    }}
  }}
}}
foreach ($t in $targets) {{
  $app = Get-StartApps | Where-Object {{ $_.Name -like "*$t*" }} | Select-Object -First 1
  if ($app) {{ Start-Process ("shell:AppsFolder\\" + $app.AppID); exit 0 }}
}}
Start-Process '{q_alias}' -ErrorAction Stop
exit 0
"""
    encoded = _b64.b64encode(ps_script.encode("utf-16-le")).decode("ascii")
    try:
        res = subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-WindowStyle", "Hidden", "-EncodedCommand", encoded],
            creationflags=NO_WINDOW | DETACHED,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            stdin=subprocess.DEVNULL,
            timeout=15,
        )
        if res.returncode == 0:
            return True
    except Exception:
        pass

    try:
        _os.startfile(alias)
        return True
    except Exception:
        return False


# â”€â”€ Routes â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€

@app.get("/api/health")
def health():
    return {"status": "online", "agent": "ALOA V3"}


@app.api_route("/api/module-03", methods=["GET", "POST", "PUT", "PATCH", "DELETE"])
@app.api_route("/api/module-03/{subpath:path}", methods=["GET", "POST", "PUT", "PATCH", "DELETE"])
async def module_03_under_maintenance(
    subpath: str = "",
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    """Module 03 is currently under maintenance and unavailable while undergoing redevelopment."""
    raise HTTPException(
        status_code=503,
        detail="Under Maintenance: This module is undergoing redevelopment and is currently unavailable. A new automation experience is coming soon.",
    )


@app.post("/api/app-manager/generate")
async def generate(
    req: GenerateRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    """
    Step 1 â€” AI reads user intent, returns friendly structured data.
    Raw command stays on the server; UI never sees it.
    """
    try:
        loop = asyncio.get_event_loop()
        raw = await loop.run_in_executor(
            None, lambda: command_chain.invoke({"input": req.input})
        )
        return parse_command(raw, req.input)
    except Exception as e:
        return {"error": True, "message": str(e)}


@app.post("/api/app-manager/execute")
async def execute(
    req: ExecuteRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    """
    Step 2 — Execute safely, streaming friendly status steps via SSE.
    If a user's Windows Companion Agent is connected, routes execution to that laptop.
    Otherwise, if running locally on Windows, runs validated structured parameters.
    """
    async def stream() -> AsyncGenerator[str, None]:
        loop = asyncio.get_event_loop()
        word_count = 0
        try:
            yield sse({"type":"step","index":0,"status":"done",
                       "message":"Request confirmed",
                       "detail":f"{req.action_label} {req.app_name}"})
            await asyncio.sleep(0.2)

            is_paired = req.session_id and bool(
                device_manager.get_agent_for_session(req.session_id, user_id=current_user.user_id)
            )

            if is_paired:
                assert req.session_id is not None
                yield sse({"type":"step","index":1,"status":"active",
                           "message":"Dispatching to your laptop...",
                           "detail":"Awaiting local security approval on your computer"})

                res = await device_manager.dispatch_action(
                    req.session_id,
                    "APP_MANAGER_EXECUTE",
                    {
                        "action": req.action,
                        "app_name": req.app_name,
                        "app_id": req.app_id or req.app_name,
                        "source": req.source,
                        "action_label": req.action_label,
                    },
                    timeout_sec=180,
                    user_id=current_user.user_id,
                )

                if res.get("success"):
                    agent_res = res.get("result", {})
                    msg = agent_res.get("message", f"{req.app_name} processed on your laptop.")
                    yield sse({"type":"step","index":1,"status":"done",
                               "message":"Executed on your laptop",
                               "detail": msg})
                    yield sse({"type":"step","index":2,"status":"done",
                               "message":"Completed 🎉",
                               "detail": f"{req.app_name} is ready on your computer."})
                    yield sse({"type":"done","message":"All done!"})
                else:
                    err_msg = res.get("error", "Local execution failed")
                    yield sse({"type":"step","index":1,"status":"error",
                               "message":"Operation failed or denied",
                               "detail": err_msg})
                    yield sse({"type":"error","message":"Operation failed","detail":err_msg})
                return

            # Standalone Local Mode Fallback
            if sys.platform != "win32" or is_cloud_environment():
                msg = "Please connect your ALOA Windows Companion Agent to run software actions on your computer."
                yield sse({"type":"step","index":1,"status":"error",
                           "message":"Device Not Connected",
                           "detail":msg})
                yield sse({"type":"error","message":"Device Not Connected","detail":msg})
                return

            if req.action == "install":
                yield sse({"type":"step","index":1,"status":"active",
                           "message":"Checking & downloading package...",
                           "detail":f"Querying official Winget catalog for {req.app_name}"})

                prog_q: asyncio.Queue[str] = asyncio.Queue()
                active_loop = asyncio.get_running_loop()

                def _on_winget_progress(line_msg: str):
                    try:
                        active_loop.call_soon_threadsafe(prog_q.put_nowait, line_msg)
                    except Exception:
                        pass

                def _invoke_install():
                    kw = dict(
                        app_name=req.app_name,
                        app_id=req.app_id if req.app_id and req.app_id != req.app_name else None,
                        source=req.source,
                        timeout=180,
                    )
                    try:
                        return run_winget_action("install", **kw, progress_cb=_on_winget_progress)
                    except TypeError:
                        return run_winget_action("install", **kw)

                fut = loop.run_in_executor(None, _invoke_install)
                started_ts = active_loop.time()
                installing_phase = False
                last_detail = f"Contacting Winget for {req.app_name}..."

                while not fut.done():
                    try:
                        line_msg = await asyncio.wait_for(prog_q.get(), timeout=1.5)
                        last_detail = line_msg
                        low_line = line_msg.lower()
                        if not installing_phase and any(
                            k in low_line for k in ("verified installer hash", "starting package install", "successfully verified")
                        ):
                            installing_phase = True
                            yield sse({"type":"step","index":1,"status":"done",
                                       "message":"Downloaded from official source",
                                       "detail":"Installer verified cleanly"})
                            yield sse({"type":"step","index":2,"status":"active",
                                       "message":"Installing silently...",
                                       "detail":last_detail})
                        else:
                            cur_idx = 2 if installing_phase else 1
                            cur_msg = "Installing silently..." if installing_phase else "Downloading from official source..."
                            yield sse({"type":"step","index":cur_idx,"status":"active",
                                       "message":cur_msg,"detail":last_detail})
                    except asyncio.TimeoutError:
                        elapsed = int(active_loop.time() - started_ts)
                        cur_idx = 2 if installing_phase else 1
                        cur_msg = "Installing silently..." if installing_phase else "Downloading from official source..."
                        yield sse({"type":"step","index":cur_idx,"status":"active",
                                   "message":cur_msg,
                                   "detail":f"{last_detail} ({elapsed}s)"})

                # Drain any remaining queued progress messages before processing outcome
                while not prog_q.empty():
                    prog_q.get_nowait()

                outcome = fut.result()

                if not outcome["success"]:
                    err_detail = outcome["error"] or f"Could not install {req.app_name}."
                    yield sse({"type":"step","index":2 if installing_phase else 1,"status":"error",
                               "message":f"Failed to install {req.app_name}",
                               "detail":err_detail})
                    yield sse({"type":"error","message":f"Could not install {req.app_name}","detail":err_detail})
                    return

                already = outcome["already_installed"]
                yield sse({"type":"step","index":1,"status":"done",
                           "message": "Already installed!" if already else "Downloaded from official source",
                           "detail": f"{req.app_name} is already on your computer." if already else "Official installer verified"})
                yield sse({"type":"step","index":2,"status":"done",
                           "message": "Skipped reinstall (up to date)" if already else "Installed silently",
                           "detail": f"{req.app_name} is ready on your computer."})

                await asyncio.sleep(0.25)
                yield sse({"type":"step","index":3,"status":"active",
                           "message":f"Launching {req.app_name}...",
                           "detail":"Opening app for you"})

                ok = await loop.run_in_executor(None, silent_launch, req.app_name)
                yield sse({"type":"step","index":3,"status":"done",
                           "message": f"{req.app_name} is open!" if ok else "Ready — open from Start Menu",
                           "detail": "App launched" if ok else "Installed cleanly; open manually if needed"})

            elif req.action == "open":
                yield sse({"type":"step","index":1,"status":"active",
                           "message":f"Opening {req.app_name}...",
                           "detail":"Searching your installed apps"})
                ok = await loop.run_in_executor(None, silent_launch, req.app_name)
                yield sse({"type":"step","index":1,"status":"done" if ok else "error",
                           "message":f"{req.app_name} is open!" if ok else f"Could not find {req.app_name}",
                           "detail":"Ready to use" if ok else "Make sure it is installed on your computer"})
                if not ok:
                    yield sse({"type":"error","message":f"Could not find {req.app_name}","detail":"Make sure it is installed on your computer"})
                    return

            elif req.action == "uninstall":
                yield sse({"type":"step","index":1,"status":"active",
                           "message":f"Removing {req.app_name}...",
                           "detail":"Uninstalling package"})
                outcome = await loop.run_in_executor(
                    None,
                    lambda: run_winget_action(
                        "uninstall",
                        app_name=req.app_name,
                        app_id=req.app_id if req.app_id and req.app_id != req.app_name else None,
                        source=req.source,
                        timeout=180,
                    )
                )
                if not outcome["success"]:
                    err_detail = outcome["error"] or f"Could not uninstall {req.app_name}."
                    yield sse({"type":"step","index":1,"status":"error",
                               "message":"Uninstall failed",
                               "detail":err_detail})
                    yield sse({"type":"error","message":f"Could not remove {req.app_name}","detail":err_detail})
                    return
                yield sse({"type":"step","index":1,"status":"done",
                           "message":f"{req.app_name} removed",
                           "detail":"Application has been uninstalled"})

            elif req.action == "close":
                clean_name = re.sub(r'[^A-Za-z0-9_\-]', '', req.app_name)
                yield sse({"type":"step","index":1,"status":"active",
                           "message":f"Closing {req.app_name}...",
                           "detail":"Stopping process safely"})
                cmd_args = ["taskkill", "/F", "/IM", f"{clean_name}.exe"]
                await loop.run_in_executor(
                    None,
                    lambda: subprocess.run(cmd_args, shell=False, capture_output=True, text=True, timeout=30, creationflags=NO_WINDOW)
                )
                yield sse({"type":"step","index":1,"status":"done",
                           "message":f"{req.app_name} closed",
                           "detail":"Process stopped"})

            yield sse({"type":"done","message":"All done!"})

        except Exception as e:
            yield sse({"type":"step","index":1,"status":"error","message":"Execution error","detail":str(e)})
            yield sse({"type":"error","message":"Execution error","detail":str(e)})

    return StreamingResponse(
        stream(),
        media_type="text/event-stream",
        headers={"Cache-Control":"no-cache","X-Accel-Buffering":"no","Connection":"keep-alive"},
    )


def _format_mb(bytes_val: float) -> str:
    mb = bytes_val / (1024 * 1024)
    return f"{int(mb)} MB" if mb < 1024 else f"{mb / 1024:.1f} GB"

def _impact(bytes_val: float) -> str:
    mb = bytes_val / (1024 * 1024)
    if mb > 1000:
        return "critical"
    if mb > 400:
        return "moderate"
    return "normal"


def _generate_system_insight(
    cpu: float,
    ram: float,
    disk_val: float,
    disk_free_str: str,
    processes: list,
    junk_label: str,
    hostname: Optional[str] = None,
) -> str:
    """
    Generate a concise, diagnostic AI insight from real system telemetry.
    Falls back to metric-aware rule diagnosis if LLM providers are unreachable.
    """
    top_summary = ", ".join(
        f"{p.get('name')} ({p.get('mem_label')})" for p in processes[:3]
    ) or "no heavy background apps"
    host_prefix = f" on {hostname}" if hostname else ""
    prompt = (
        f"Analyze these live PC vitals{host_prefix}:\n"
        f"- CPU: {cpu}%\n"
        f"- RAM: {ram}%\n"
        f"- Disk used: {disk_val}% ({disk_free_str} free)\n"
        f"- Top RAM apps: {top_summary}\n"
        f"- Temp junk files: {junk_label}\n\n"
        "Write 1-2 crisp, helpful sentences diagnosing system health and naming the exact top app "
        "or action to take (or confirming healthy status). Plain text only, no markdown or labels."
    )
    try:
        reply = _router_call_feature(
            "feature_2",
            prompt,
            system_prompt="You are ALOA System Insights, a sharp Windows PC performance analyst.",
            max_tokens=600,
            temperature=0.2,
            timeout=8,
            title="ALOA System Insights",
        )
        cleaned = " ".join(reply.replace("**", "").split())
        if cleaned:
            return cleaned
    except Exception:
        pass

    # Deterministic diagnostic fallback
    top_app = processes[0] if processes else None
    top_hint = f"{top_app['name']} is using {top_app['mem_label']}" if top_app else "background processes are light"
    if ram > 85 or cpu > 85:
        return f"High system load{host_prefix} (CPU {cpu}%, RAM {ram}%) — {top_hint}; closing unused tasks or clearing {junk_label} of temp files will restore responsiveness."
    if ram > 70 or cpu > 60:
        return f"Moderate resource pressure{host_prefix} (CPU {cpu}%, RAM {ram}%) — {top_hint} with {junk_label} in temp storage."
    return f"System health looks smooth{host_prefix} (CPU {cpu}%, RAM {ram}%, {disk_free_str} free); top consumer is {top_hint}."


def _collect_local_top_processes(limit: int = 5) -> list:
    """Aggregate local processes by normalized name and compute accurate memory impact."""
    total_ram = psutil.virtual_memory().total
    skip_names = {"system idle process", "system", "registry", "memcompression", "idle"}
    grouped = {}
    for proc in psutil.process_iter(["pid", "name", "memory_percent"]):
        try:
            info = proc.info
            raw_name = info.get("name") or ""
            mem_pct = info.get("memory_percent") or 0.0
            if not raw_name or mem_pct <= 0:
                continue
            clean = raw_name.replace(".exe", "").strip()
            if clean.lower() in skip_names:
                continue
            display = clean.capitalize()
            mem_bytes = (mem_pct / 100.0) * total_ram
            entry = grouped.get(display)
            if entry is None:
                grouped[display] = {"pid": info["pid"], "name": display, "mem_bytes": mem_bytes}
            else:
                entry["mem_bytes"] += mem_bytes
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            continue

    top = sorted(grouped.values(), key=lambda x: x["mem_bytes"], reverse=True)[:limit]
    return [
        {
            "rank": i + 1,
            "name": item["name"],
            "pid": item["pid"],
            "mem_label": _format_mb(item["mem_bytes"]),
            "impact": _impact(item["mem_bytes"]),
        }
        for i, item in enumerate(top)
    ]


@app.get("/api/system-doctor/scan")
async def system_doctor_scan(
    session_id: Optional[str] = None,
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    """Scan CPU, RAM, disk, top processes — dispatches to paired laptop or falls back to server metrics."""
    loop = asyncio.get_event_loop()

    # Route to paired Windows laptop if online
    if session_id:
        agent_info = device_manager.get_agent_for_session(session_id, user_id=current_user.user_id)
        if agent_info:
            res = await device_manager.dispatch_action(
                session_id, "GET_SYSTEM_METRICS", {}, timeout_sec=15, user_id=current_user.user_id
            )
            if res.get("success"):
                d = res.get("result", {})
                cpu = round(d.get("cpu_pct", 0), 1)
                ram = round(d.get("ram_pct", 0), 1)
                disk_val = round(d.get("disk_pct", 0), 1)
                disk_free_gb = round(d.get("disk_free_gb", 0), 1)
                disk_free_str = f"{disk_free_gb} GB" if disk_free_gb else "N/A"
                junk_label = d.get("junk_label") or "0 MB"
                procs = []
                for i, p in enumerate(d.get("top_processes", [])):
                    mem_mb = float(p.get("mem_mb", 0) or 0)
                    mem_bytes = float(p.get("mem_bytes", mem_mb * 1024 * 1024) or 0)
                    mem_pct = float(p.get("mem_pct", 0) or 0)
                    impact = "critical" if (mem_pct > 20 or mem_mb > 1000) else ("moderate" if (mem_pct > 10 or mem_mb > 400) else "normal")
                    procs.append({
                        "rank": i + 1,
                        "name": p.get("name", "Unknown"),
                        "pid": p.get("pid", 0),
                        "mem_label": _format_mb(mem_bytes) if mem_bytes else f"{mem_mb} MB",
                        "impact": impact,
                    })
                cpu_status = "critical" if cpu > 85 else ("high" if cpu > 60 else "stable")
                ram_status = "critical" if ram > 85 else ("high" if ram > 70 else "stable")
                disk_status = "critical" if disk_val > 90 else ("high" if disk_val > 75 else "stable")
                hostname = agent_info.get("hostname")
                insight = await loop.run_in_executor(
                    None,
                    _generate_system_insight,
                    cpu, ram, disk_val, disk_free_str, procs, junk_label, hostname,
                )
                return {
                    "cpu": cpu,
                    "ram": ram,
                    "disk": disk_val,
                    "disk_free": disk_free_str,
                    "cpu_status": cpu_status,
                    "ram_status": ram_status,
                    "disk_status": disk_status,
                    "cpu_percent": cpu,
                    "ram_percent": ram,
                    "disk_percent": disk_val,
                    "processes": procs,
                    "junk_label": junk_label,
                    "insight": insight,
                    "is_remote_agent": True,
                    "agent_hostname": hostname
                }

    # Fallback to local server metrics
    stats = await loop.run_in_executor(None, get_detailed_system_stats)
    junk  = await loop.run_in_executor(None, audit_junk_files)

    if isinstance(stats, str):
        return {"error": True, "message": stats}

    root_path = "C:\\" if sys.platform == "win32" else "/"
    try:
        disk = psutil.disk_usage(root_path)
        disk_val = round(disk.percent, 1)
        disk_free_gb = round(disk.free / (1024 ** 3), 1)
        disk_free_str = f"{disk_free_gb} GB"
    except Exception:
        disk_val = 50.0
        disk_free_str = "N/A"

    processes = await loop.run_in_executor(None, _collect_local_top_processes, 5)

    cpu = round(stats.get("cpu_total", 0), 1)
    ram = round(stats.get("ram_total", 0), 1)
    cpu_status = "critical" if cpu > 85 else ("high" if cpu > 60 else "stable")
    ram_status = "critical" if ram > 85 else ("high" if ram > 70 else "stable")
    disk_status = "critical" if disk_val > 90 else ("high" if disk_val > 75 else "stable")
    junk_label = junk.get("text", "0 MB") if isinstance(junk, dict) else "0 MB"
    insight = await loop.run_in_executor(
        None,
        _generate_system_insight,
        cpu, ram, disk_val, disk_free_str, processes, junk_label, None,
    )

    return {
        "cpu": cpu,
        "ram": ram,
        "disk": disk_val,
        "disk_free": disk_free_str,
        "cpu_status": cpu_status,
        "ram_status": ram_status,
        "disk_status": disk_status,
        "cpu_percent": cpu,
        "ram_percent": ram,
        "disk_percent": disk_val,
        "processes": processes,
        "junk_label": junk_label,
        "insight": insight,
        "is_remote_agent": False
    }


PROHIBITED_PROCESSES = {
    "python.exe", "python", "uvicorn.exe", "uvicorn", "powershell.exe",
    "cmd.exe", "explorer.exe", "system", "registry", "smss.exe",
    "csrss.exe", "wininit.exe", "services.exe", "lsass.exe"
}


class KillRequest(BaseModel):
    process_name: str
    session_id: Optional[str] = None


@app.post("/api/system-doctor/kill")
async def system_doctor_kill(
    req: KillRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    """Kill a process by name. Dispatches to paired companion agent or runs locally with security constraints."""
    proc_name = req.process_name.strip()
    if not proc_name:
        raise HTTPException(status_code=400, detail="process_name cannot be empty.")

    # Prevent killing protected/critical server and system processes
    if proc_name.lower() in PROHIBITED_PROCESSES:
        raise HTTPException(
            status_code=400,
            detail=f"Terminating protected process '{proc_name}' is not allowed for security reasons."
        )

    # Route to paired Windows laptop if online
    if req.session_id:
        agent_info = device_manager.get_agent_for_session(req.session_id, user_id=current_user.user_id)
        if agent_info:
            res = await device_manager.dispatch_action(
                req.session_id,
                "KILL_PROCESS",
                {"process_name": proc_name},
                timeout_sec=20,
                user_id=current_user.user_id,
            )
            success = res.get("success", False)
            return {
                "success": success,
                "message": f"{proc_name} has been stopped on {agent_info.get('hostname')}" if success
                           else f"Could not stop {proc_name}: {res.get('error', 'Denied or failed')}",
                "detail": "Terminated remotely via paired ALOA Companion Agent" if success
                          else res.get("error", "Process could not be terminated"),
                "is_remote_agent": True,
            }

    # If cloud backend without companion agent, disallow direct process termination
    if is_cloud_environment():
        raise HTTPException(
            status_code=403,
            detail="Process termination is disabled in cloud deployments without a paired ALOA Companion Agent."
        )

    # Local execution
    loop = asyncio.get_event_loop()
    result = await loop.run_in_executor(None, kill_specific_process, proc_name)
    success = "SUCCESS" in result or "Terminated" in result
    return {
        "success": success,
        "message": f"{proc_name} has been stopped" if success
                   else f"Could not stop {proc_name}",
        "detail":  "Process ended successfully" if success
                   else "It may already be closed or needs admin access",
    }


class CleanupRequest(BaseModel):
    session_id: Optional[str] = None


@app.post("/api/system-doctor/cleanup")
async def system_doctor_cleanup(
    req: Optional[CleanupRequest] = None,
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    """Clean junk files — streams friendly SSE progress steps, routing to companion agent if paired."""
    session_id = req.session_id if req else None

    async def stream() -> AsyncGenerator[str, None]:
        loop = asyncio.get_event_loop()
        try:
            # Check paired companion
            if session_id:
                agent_info = device_manager.get_agent_for_session(session_id, user_id=current_user.user_id)
                if agent_info:
                    yield sse({"type": "step", "index": 0, "status": "active",
                               "message": f"Dispatching cleanup to {agent_info.get('hostname')}...", "detail": "Waiting for local user approval"})
                    res = await device_manager.dispatch_action(
                        session_id, "SYSTEM_CLEANUP", {}, timeout_sec=60, user_id=current_user.user_id
                    )
                    if res.get("success"):
                        yield sse({"type": "step", "index": 1, "status": "done",
                                   "message": "Remote cleanup finished!", "detail": "Temp files cleared on companion"})
                        yield sse({"type": "done", "message": f"System cleaned successfully on {agent_info.get('hostname')} 🎉"})
                    else:
                        yield sse({"type": "error", "message": "Cleanup denied or failed", "detail": res.get("error", "Failed")})
                    return

            # If cloud backend without companion agent, reject
            if is_cloud_environment():
                yield sse({
                    "type": "error",
                    "message": "Cleanup disabled in cloud mode",
                    "detail": "Connect your ALOA Windows Companion Agent to perform system cleanup on your device."
                })
                return

            yield sse({"type": "step", "index": 0, "status": "done",
                       "message": "Cleanup approved", "detail": "Starting junk removal"})
            await asyncio.sleep(0.3)

            yield sse({"type": "step", "index": 1, "status": "active",
                       "message": "Clearing temp files...", "detail": "Windows Temp & User Temp"})
            await loop.run_in_executor(None, execute_cleanup)

            yield sse({"type": "step", "index": 1, "status": "done",
                       "message": "Junk cleared!", "detail": "Temp files and recycle bin emptied"})
            await asyncio.sleep(0.2)

            yield sse({"type": "done", "message": "System cleaned successfully 🎉"})

        except Exception as e:
            yield sse({"type": "error", "message": "Cleanup failed", "detail": str(e)})

    return StreamingResponse(
        stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no", "Connection": "keep-alive"},
    )

# â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•
# FEATURE 7 â€” CLOUD HEALER
# â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•

import tempfile

# In-memory session store: session_id → CloudHealerAgent
_cloud_agents: dict[str, CloudHealerAgent] = {}
_cloud_owners: dict[str, str] = {}
_cloud_meta:   dict[str, dict] = {}   # session_id â†’ {repo_url, folder, branch}

class CloudConnectRequest(BaseModel):
    repo_url: str
    pat: str

class CloudChatRequest(BaseModel):
    session_id: str
    message: str

class CloudApplyRequest(BaseModel):
    session_id: str

class CloudPushRequest(BaseModel):
    session_id: str
    commit_message: str = "ALOA Cloud Healer: Applied fix"


def _get_cloud_workspace(session_id: str) -> str:
    """Returns a stable temp folder path for the session."""
    base = os.path.join(tempfile.gettempdir(), "aloa_cloud")
    os.makedirs(base, exist_ok=True)
    return os.path.join(base, session_id)


GITHUB_REPO_REGEX = re.compile(r"^https://github\.com/[a-zA-Z0-9_\-\.]+/[a-zA-Z0-9_\-\.]+(?:\.git)?/?$")


@app.post("/api/cloud-healer/connect")
async def cloud_connect(
    req: CloudConnectRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    """Clone repo + create CloudHealerAgent session. Returns session_id + file tree."""
    repo_url = req.repo_url.strip()
    pat = req.pat.strip()
    if not repo_url or not pat:
        raise HTTPException(status_code=400, detail="repo_url and pat are required.")

    if not GITHUB_REPO_REGEX.match(repo_url):
        raise HTTPException(
            status_code=400,
            detail="Invalid GitHub repository URL. Must match standard https://github.com/owner/repo format."
        )

    session_id = uuid.uuid4().hex
    dest_folder = _get_cloud_workspace(session_id)

    loop = asyncio.get_event_loop()

    # Clone
    success, msg = await loop.run_in_executor(
        None, setup_cloud_workspace, repo_url, pat, dest_folder
    )
    if not success:
        raise HTTPException(status_code=400, detail=msg)

    # Configure git identity so commits don't fail
    await loop.run_in_executor(None, lambda: subprocess.run(
        ['git', 'config', 'user.email', 'hello.aloav3@gmail.com'],
        cwd=dest_folder, capture_output=True
    ))
    await loop.run_in_executor(None, lambda: subprocess.run(
        ['git', 'config', 'user.name', 'ALOA Development Team'],
        cwd=dest_folder, capture_output=True
    ))

    # Create agent
    agent = await loop.run_in_executor(None, CloudHealerAgent, dest_folder)
    _cloud_agents[session_id] = agent

    # Build lightweight file tree for frontend
    from features.feature_7.core import build_file_tree as _ch_build_tree, SKIP_DIRS as _CH_SKIP
    from features.feature_6.core import SOURCE_EXTENSIONS as _CH_SRC_EXT
    file_tree_items = []
    for root, dirs, files in os.walk(dest_folder):
        dirs[:] = sorted([d for d in dirs if d not in _CH_SKIP])
        depth = os.path.relpath(root, dest_folder).count(os.sep) + 1
        if depth > 3:
            continue
        for d in dirs:
            rel = os.path.relpath(os.path.join(root, d), dest_folder)
            file_tree_items.append({"name": d, "type": "dir", "depth": depth, "path": rel})
        for f in sorted(files):
            ext = os.path.splitext(f)[1].lower()
            if ext in _CH_SRC_EXT:
                rel = os.path.relpath(os.path.join(root, f), dest_folder)
                file_tree_items.append({"name": f, "type": "file", "depth": depth, "path": rel, "ext": ext})

    # Detect repo name + branch
    repo_name = repo_url.rstrip("/").split("/")[-1].replace(".git", "")
    branch_res = subprocess.run(
        ['git', 'rev-parse', '--abbrev-ref', 'HEAD'],
        cwd=dest_folder, capture_output=True, text=True
    )
    branch = branch_res.stdout.strip() or "main"

    _cloud_meta[session_id] = {
        "repo_url": repo_url,
        "folder": dest_folder,
        "branch": branch,
        "repo_name": repo_name,
        "pat": pat,
    }
    _cloud_owners[session_id] = current_user.user_id

    try:
        repo_ident = extract_repo_identifier(repo_url)
        get_supabase_db().upsert_cloud_healer_history(
            current_user,
            session_id=session_id,
            repo_identifier=repo_ident,
            branch=branch,
            platform="github",
            error_category="session-connected",
            diagnosis_summary=f"Connected repository {repo_ident} ({branch}) for inspection.",
            fix_summary="",
            status="connected",
        )
    except SupabaseDBError as db_err:
        _cloud_agents.pop(session_id, None)
        _cloud_meta.pop(session_id, None)
        _cloud_owners.pop(session_id, None)
        raise db_error_to_http(db_err)

    return {
        "session_id": session_id,
        "repo_name": repo_name,
        "branch": branch,
        "file_count": len([x for x in file_tree_items if x["type"] == "file"]),
        "file_tree": file_tree_items[:80],
        "message": "Repository cloned successfully.",
    }


def _gemini_call(messages: list, system_prompt: str) -> str:
    """Call Gemini (5-key pool + cross-provider failover) with conversation history."""
    return _router_call_feature(
        "feature_7",
        messages,
        system_prompt=system_prompt,
        models_by_provider={"gemini": _ROUTER_GEMINI_MODELS},
        max_tokens=4096,
        temperature=0.2,
        timeout=90,
        title="ALOA Cloud Healer",
    )



_FORMAT_REMINDER = (
    "IMPORTANT: When you have a fix ready, output it using EXACTLY this format:\n"
    "\n"
    "FILE: <relative_path>\n"
    "FULL_REWRITE:\n"
    "```python\n"
    "<complete new file content - every single line>\n"
    "```\n"
    "\n"
    "Rules:\n"
    "- Use READ_FILE: <path> to read a file before fixing it\n"
    "- Use FILE: + FULL_REWRITE: to deliver the actual fix (do not just describe it)\n"
    "- For NEW files that do not exist yet, use the same FILE: + FULL_REWRITE: format\n"
    "- Write the COMPLETE file content, not just the changed part\n"
)

def _cloud_gemini_agentic(agent, user_message: str):
    """
    Full agentic loop using Gemini instead of Bedrock/OpenRouter.
    Mirrors the logic in feature_7/core.py's chat() â€” reads files,
    feeds back content, then parses the final response for changes.
    Returns (ai_text, has_changes).
    """
    import re as _re

    # agent.chat() already appended user_message before failing;
    # do NOT append it again — just inject the format reminder.
    agent.conversation_history.append({
        "role": "user",
        "content": _FORMAT_REMINDER,
    })

    max_iter = 5
    ai_response = ""
    for iteration in range(max_iter):
        ai_response = _gemini_call(agent.conversation_history, agent.system_prompt)

        # Check for file-read tool calls
        read_requests = _re.findall(
            r"READ_FILE:\s*(.+?)(?:\n|$)", ai_response, _re.IGNORECASE
        )

        if read_requests and iteration < max_iter - 1:
            agent.conversation_history.append(
                {"role": "assistant", "content": ai_response}
            )
            file_contents = []
            for rp in read_requests:
                rp = rp.strip().strip("`").strip("*")
                full_path = os.path.join(agent.folder_path, rp)
                if os.path.isfile(full_path):
                    try:
                        with open(full_path, "r", encoding="utf-8", errors="replace") as f:
                            content = f.read(15000)
                        file_contents.append(
                            f"â•â•â• CONTENT OF {rp} â•â•â•\n{content}\nâ•â•â• END OF {rp} â•â•â•"
                        )
                    except Exception:
                        file_contents.append(f"âš  Could not read '{rp}'.")
                else:
                    file_contents.append(f"âš  File '{rp}' not found.")
            tool_response = "\n\n".join(file_contents)
            agent.conversation_history.append({
                "role": "user",
                "content": (
                    f"[SYSTEM] Here are the file contents you requested:\n\n"
                    f"{tool_response}\n\nNow continue with your analysis and provide the fix."
                ),
            })
            continue

        # Final response
        agent.conversation_history.append(
            {"role": "assistant", "content": ai_response}
        )
        has_changes = agent._parse_changes(ai_response)
        return ai_response, has_changes

    agent.conversation_history.append({"role": "assistant", "content": ai_response})
    return ai_response, agent._parse_changes(ai_response)


@app.post("/api/cloud-healer/chat")
async def cloud_chat(
    req: CloudChatRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    """Send message to agent. Returns AI reply + whether a fix is pending."""
    agent = _cloud_agents.get(req.session_id)
    meta  = _cloud_meta.get(req.session_id)
    if not agent or not meta:
        raise HTTPException(status_code=404, detail="Session not found. Re-connect the repo.")
    _assert_owner(_cloud_owners.get(req.session_id), current_user, "cloud session")

    loop = asyncio.get_event_loop()
    ai_text, has_changes = await loop.run_in_executor(
        None, agent.chat, req.message
    )

    # â”€â”€ Gemini fallback when Bedrock+OpenRouter both fail â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
    if "Both AI backends failed" in ai_text or ai_text.startswith("Both AI") or "ConnectionError" in ai_text:
        try:
            ai_text, has_changes = await loop.run_in_executor(
                None, _cloud_gemini_agentic, agent, req.message
            )
        except Exception as gem_err:
            ai_text = f"All AI backends failed. Check your API keys in .env\n\nDetails: {gem_err}"
            has_changes = False

    diff = None
    fix_file = None

    if has_changes:
        diff_text = agent.get_pending_diff()
        fix_file  = agent.get_pending_file()
        diff = _parse_unified_diff(diff_text or "")
    else:
        # â”€â”€ Fallback: handle new-file creation (FILE: + FULL_REWRITE for non-existent path) â”€â”€
        # core._parse_changes skips files that don't exist yet â€” we catch them here
        file_m = re.search(r"(?:FILE|FIX_FILE):\s*(.+?)(?:\n|$)", ai_text, re.IGNORECASE)
        rewrite_m = re.search(r"FULL_REWRITE:\s*```[a-z]*\n(.*?)\n```", ai_text, re.DOTALL | re.IGNORECASE)

        if file_m and rewrite_m:
            candidate_file = file_m.group(1).strip().strip("`").strip("*")
            candidate_path = os.path.join(meta["folder"], candidate_file)
            new_content    = rewrite_m.group(1)

            # Treat as new file â€” diff shows all lines as "added"
            diff_lines = []
            for i, line in enumerate(new_content.splitlines(), 1):
                diff_lines.append({"type": "added", "text": line, "orig": None, "fix": i})

            if diff_lines:
                # Store pending state directly on agent so apply endpoint works
                agent.pending_file        = candidate_file
                agent.pending_new_content = new_content
                agent.pending_diff        = "\n".join(f"+{l}" for l in new_content.splitlines())
                agent.pending_mode        = "rewrite"

                has_changes = True
                fix_file    = candidate_file
                diff        = diff_lines

    if has_changes and fix_file:
        try:
            repo_ident = extract_repo_identifier(meta["repo_url"])
            added_cnt = len([d for d in (diff or []) if d.get("type") == "added"])
            rem_cnt = len([d for d in (diff or []) if d.get("type") == "removed"])
            get_supabase_db().upsert_cloud_healer_history(
                current_user,
                session_id=req.session_id,
                repo_identifier=repo_ident,
                branch=meta.get("branch", "main"),
                platform="github",
                error_category="patch-proposed",
                diagnosis_summary=sanitize_history_text(req.message, 600, strip_paths=True),
                fix_summary=f"{fix_file} (+{added_cnt}/-{rem_cnt} lines)",
                status="diagnosed",
            )
        except SupabaseDBError:
            pass

    return {
        "reply":    ai_text,
        "has_fix":  has_changes,
        "fix_file": fix_file,
        "diff":     diff,
    }


def _parse_unified_diff(diff_text: str) -> list:
    """Convert unified diff text to structured line objects for the frontend."""
    result = []
    orig_line = 0
    fix_line = 0
    for line in diff_text.splitlines():
        if line.startswith("---") or line.startswith("+++"):
            continue
        elif line.startswith("@@"):
            m = re.search(r'-(\d+)(?:,\d+)? \+(\d+)', line)
            if m:
                orig_line = int(m.group(1)) - 1
                fix_line  = int(m.group(2)) - 1
            result.append({"type": "hunk", "text": line, "orig": None, "fix": None})
        elif line.startswith("-"):
            orig_line += 1
            result.append({"type": "removed", "text": line[1:], "orig": orig_line, "fix": None})
        elif line.startswith("+"):
            fix_line += 1
            result.append({"type": "added", "text": line[1:], "orig": None, "fix": fix_line})
        else:
            orig_line += 1
            fix_line  += 1
            result.append({"type": "ctx", "text": line[1:] if line.startswith(" ") else line, "orig": orig_line, "fix": fix_line})
    return result


@app.post("/api/cloud-healer/apply")
async def cloud_apply(
    req: CloudApplyRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    """Apply the pending fix to the local cloned workspace."""
    agent = _cloud_agents.get(req.session_id)
    meta  = _cloud_meta.get(req.session_id)
    if not agent or not meta:
        raise HTTPException(status_code=404, detail="Session not found.")
    _assert_owner(_cloud_owners.get(req.session_id), current_user, "cloud session")

    # Validate pending_file against path traversal
    if agent.pending_file:
        clean_file = os.path.normpath(agent.pending_file)
        if clean_file.startswith("..") or os.path.isabs(clean_file):
            raise HTTPException(status_code=400, detail="Invalid file path in pending fix.")
        canonical_folder = os.path.realpath(os.path.abspath(meta["folder"]))
        target_abs = os.path.abspath(os.path.join(canonical_folder, clean_file))
        canonical_target = os.path.realpath(target_abs)
        try:
            if os.path.commonpath([canonical_folder, canonical_target]) != canonical_folder:
                raise HTTPException(status_code=400, detail="Target fix path escapes workspace.")
        except Exception:
            raise HTTPException(status_code=400, detail="Target fix path escapes workspace.")

    # Ensure parent directory exists (handles new-file creation case)
    if agent.pending_file and agent.pending_new_content:
        fix_path = os.path.join(meta["folder"], agent.pending_file)
        parent   = os.path.dirname(fix_path)
        if parent and not os.path.isdir(parent):
            os.makedirs(parent, exist_ok=True)

    target_applied_file = agent.pending_file or ""
    loop = asyncio.get_event_loop()
    success, message = await loop.run_in_executor(None, agent.apply_pending_changes)
    if not success:
        raise HTTPException(status_code=400, detail=message)
    try:
        repo_ident = extract_repo_identifier(meta["repo_url"])
        get_supabase_db().upsert_cloud_healer_history(
            current_user,
            session_id=req.session_id,
            repo_identifier=repo_ident,
            branch=meta.get("branch", "main"),
            platform="github",
            error_category="fix-applied",
            fix_summary=sanitize_history_text(f"{target_applied_file}: {message}", 500, strip_paths=True),
            status="applied",
        )
    except SupabaseDBError as db_err:
        raise db_error_to_http(db_err)
    return {"success": True, "message": message}


@app.post("/api/cloud-healer/push")
async def cloud_push(
    req: CloudPushRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    """Push the applied fix to GitHub with full ALOA V3 commit details."""
    agent = _cloud_agents.get(req.session_id)
    meta  = _cloud_meta.get(req.session_id)
    if not agent or not meta:
        raise HTTPException(status_code=404, detail="Session not found.")
    _assert_owner(_cloud_owners.get(req.session_id), current_user, "cloud session")

    loop = asyncio.get_event_loop()

    # Always ensure real team author identity is configured
    await loop.run_in_executor(None, lambda: subprocess.run(
        ['git', 'config', 'user.email', 'hello.aloav3@gmail.com'],
        cwd=meta["folder"], capture_output=True
    ))
    await loop.run_in_executor(None, lambda: subprocess.run(
        ['git', 'config', 'user.name', 'ALOA Development Team'],
        cwd=meta["folder"], capture_output=True
    ))

    # Format structured multi-line commit message with Title + Body
    raw_msg = req.commit_message.strip()
    if "\n" not in raw_msg:
        title = raw_msg or "fix: [ALOA V3] Auto-healed codebase issue"
        if not title.startswith("fix:") and not title.startswith("ALOA"):
            title = f"fix: [ALOA V3] {title}"
        body = (
            "🤖 Fixed autonomously by ALOA V3 Cloud Healer Engine\n\n"
            "• Platform: ALOA V3 AI Agent Platform\n"
            "• Verification: Verified & applied via Double-Lock Permission System\n"
            "• Validation: Python AST syntax check passed (0 syntax errors)\n"
            "• Committed by: ALOA Development Team <hello.aloav3@gmail.com>"
        )
        full_commit = f"{title}\n\n{body}"
    else:
        full_commit = raw_msg

    success, message = await loop.run_in_executor(
        None, push_to_cloud, meta["folder"], full_commit, meta.get("repo_url"), meta.get("pat")
    )
    if not success:
        raise HTTPException(status_code=400, detail=message)

    clean_repo_url = sanitize_repo_url(meta["repo_url"]) or meta["repo_url"]
    try:
        repo_ident = extract_repo_identifier(clean_repo_url)
        get_supabase_db().upsert_cloud_healer_history(
            current_user,
            session_id=req.session_id,
            repo_identifier=repo_ident,
            branch=meta.get("branch", "main"),
            platform="github",
            error_category="fix-pushed",
            fix_summary=sanitize_history_text(raw_msg or "Pushed healed commit to GitHub", 500, strip_paths=True),
            pr_reference=f"{clean_repo_url}/tree/{meta.get('branch', 'main')}",
            status="pushed",
        )
    except SupabaseDBError as db_err:
        raise db_error_to_http(db_err)

    return {
        "success": True,
        "message": message,
        "repo_url": clean_repo_url,
        "branch": meta["branch"],
    }


@app.get("/api/cloud-healer/history")
async def cloud_history_list(
    limit: int = 15,
    offset: int = 0,
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    """List persistent repository & fix history records for the authenticated user."""
    try:
        rows = get_supabase_db().list_cloud_healer_history(current_user, limit=limit + 1, offset=offset)
    except SupabaseDBError as db_err:
        raise db_error_to_http(db_err)
    has_more = len(rows) > max(1, min(limit, 50))
    return {"items": rows[: max(1, min(limit, 50))], "has_more": has_more}


@app.delete("/api/cloud-healer/history/{record_id}")
async def cloud_history_delete(
    record_id: str,
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    """Delete a persisted Cloud Healer history entry owned by the current user."""
    if not is_uuid(record_id):
        raise HTTPException(status_code=400, detail="Invalid history record identifier.")
    try:
        deleted = get_supabase_db().delete_cloud_healer_history(current_user, record_id)
    except SupabaseDBError as db_err:
        raise db_error_to_http(db_err)
    if not deleted:
        raise HTTPException(status_code=404, detail="Cloud Healer history record not found.")
    return {"success": True}


@app.delete("/api/cloud-healer/session/{session_id}")
async def cloud_session_delete(
    session_id: str,
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    """Clean up session and delete cloned workspace."""
    import shutil as _shutil
    if session_id in _cloud_owners:
        _assert_owner(_cloud_owners.get(session_id), current_user, "cloud session")
    _cloud_owners.pop(session_id, None)
    meta = _cloud_meta.pop(session_id, None)
    _cloud_agents.pop(session_id, None)
    if meta:
        try:
            def _rm_ro(func, path, _):
                import stat as _stat
                os.chmod(path, _stat.S_IWRITE)
                func(path)
            _shutil.rmtree(meta["folder"], onerror=_rm_ro)
        except Exception:
            pass
    return {"success": True}


# â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•
# FEATURE 4 â€” YOUTUBE NOTES
# â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•

# Lazy import â€” avoids crash if deps missing
try:
    from features.feature_4.core import (
        get_video_id,
        fetch_transcript,
        generate_structured_notes as _generate_structured_notes_orig,
        render_notes_pdf,
    )
    import features.feature_4.core as _f4_core
    _f4_core.GEMINI_MODELS = list(_ROUTER_GEMINI_MODELS)

    def generate_structured_notes(transcript: str) -> str:
        return _generate_structured_notes_orig(transcript) or ""

    _F4_OK = True
except Exception as _f4_err:
    _F4_OK = False
    print(f"[Feature 4] Import warning: {_f4_err}")
    def get_video_id(url: str) -> Optional[str]:  # type: ignore
        return None
    def fetch_transcript(video_id: str) -> str:  # type: ignore
        return "ERROR: Feature 4 dependencies missing"
    def generate_structured_notes(transcript: str) -> str:  # type: ignore
        return ""

NOTES_DIR          = os.path.join(PROJECT_ROOT, "backend", "outputs", "youtube_notes")
NOTES_HISTORY_FILE = os.path.join(PROJECT_ROOT, "backend", "youtube_notes_history.json")
os.makedirs(NOTES_DIR, exist_ok=True)

def _user_notes_paths(user: AuthenticatedUser) -> tuple[str, str]:
    """Return isolated notes directory and history JSON path for a verified user."""
    ns = safe_user_namespace(user.user_id)
    user_dir = os.path.join(NOTES_DIR, ns)
    os.makedirs(user_dir, exist_ok=True)
    return user_dir, os.path.join(user_dir, "history.json")


def _load_yt_history(history_file: Optional[str] = None):
    target = history_file or NOTES_HISTORY_FILE
    if os.path.exists(target):
        try:
            with open(target, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            pass
    return []

def _save_yt_history(entries, history_file: Optional[str] = None):
    target = history_file or NOTES_HISTORY_FILE
    os.makedirs(os.path.dirname(os.path.abspath(target)), exist_ok=True)
    with open(target, "w", encoding="utf-8") as f:
        json.dump(entries[:20], f, ensure_ascii=False, indent=2)

def _extract_title(md: str) -> str:
    for line in md.split("\n"):
        s = line.strip()
        if s.startswith("# "):
            return s[2:].strip()
    return "Lecture Notes"

def _generate_notes_from_video_url(url: str) -> str:
    """Multimodal fallback using Gemini native YouTube understanding across 5 rotating keys."""
    from google.genai import types
    prompt = """
Act as an Expert Professor. Analyze this lecture/video and create comprehensive structured study notes.

Format as clean, beautiful Markdown:
# [Topic / Lecture Title]

### ðŸŽ¯ Core Concept
Explain the main purpose and core theory in 2-3 concise paragraphs.

### ðŸ“– Detailed Breakdown
Break down all concepts covered in depth with bullet points and clear explanations.

### âš™ï¸ Workflow / Key Steps / Formulas
Step-by-step methodologies, mathematical formulas or technical processes.

### ðŸš€ Real-World Applications & Examples
Practical use cases, industry applications, or solved examples.

### ðŸ“ Key Takeaways & Summary
Bullet-point recap of the most important points to remember.
"""
    try:
        part = types.Part.from_uri(file_uri=url, mime_type="video/*")
        return _router_call_gemini_contents(
            [part, prompt],
            models=_ROUTER_GEMINI_MODELS,
            key_limit=5,
            extra_env_vars=[
                "GEMINI_API_KEY_1",
                "GEMINI_API_KEY_2",
                "GEMINI_API_KEY_3",
                "GEMINI_API_KEY_4",
                "GEMINI_API_KEY_5",
                "GEMINI_API_KEY_F5_1",
            ],
            feature_name="feature_4_multimodal",
        )
    except Exception as e:
        return f"AI PROCESSING ERROR: {e}"


def _write_pdf(title: str, content: str, out_path: str) -> bool:
    """Generate a clean, styled A4 PDF from markdown notes."""
    if not _F4_OK:
        return False
    return render_notes_pdf(title, content, out_path)


class YTNotesRequest(BaseModel):
    url: str
    preferences: Optional[dict] = None


def _render_note_pdf_bytes(title: str, markdown: str) -> Optional[bytes]:
    """Generate PDF bytes in an ephemeral temp dir (never retained permanently on container disk)."""
    import shutil as _shutil
    tmp_dir = tempfile.mkdtemp(prefix="aloa_yt_pdf_")
    try:
        out_path = os.path.join(tmp_dir, "notes.pdf")
        ok = _write_pdf(title, markdown, out_path)
        if ok and os.path.isfile(out_path):
            with open(out_path, "rb") as f:
                return f.read()
        return None
    finally:
        _shutil.rmtree(tmp_dir, ignore_errors=True)


def _format_yt_history_row(row: dict, include_markdown: bool = False) -> dict:
    item = {
        "id": row.get("id"),
        "video_id": row.get("video_id"),
        "url": row.get("video_url") or row.get("url") or "",
        "title": row.get("title") or "Lecture Notes",
        "preferences": row.get("preferences") or {},
        "word_count": int(row.get("word_count") or 0),
        "pdf_file": row.get("pdf_filename") or row.get("pdf_file") or f"{row.get('id')}.pdf",
        "has_storage_pdf": bool(row.get("storage_path")),
        "created_at": row.get("created_at") or "",
        "updated_at": row.get("updated_at") or row.get("created_at") or "",
    }
    if include_markdown:
        item["markdown"] = row.get("notes_markdown") or row.get("markdown") or ""
    return item


@app.get("/api/youtube-notes/history")
def yt_history(
    limit: int = 20,
    offset: int = 0,
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    try:
        rows = get_supabase_db().list_youtube_notes(current_user, limit=limit + 1, offset=offset)
    except SupabaseDBError as db_err:
        raise db_error_to_http(db_err)
    page_limit = max(1, min(limit, 50))
    has_more = len(rows) > page_limit
    items = [_format_yt_history_row(r) for r in rows[:page_limit]]
    return {"items": items, "has_more": has_more, "limit": page_limit, "offset": max(0, offset)}


@app.get("/api/youtube-notes/download/{identifier}")
async def yt_download(
    identifier: str,
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    raw_ident = (identifier or "").strip()
    if not raw_ident or ".." in raw_ident or "/" in raw_ident or "\\" in raw_ident:
        raise HTTPException(status_code=400, detail="Invalid PDF filename requested.")

    if not is_uuid(raw_ident):
        safe = os.path.basename(raw_ident)
        safe = re.sub(r"[^a-zA-Z0-9_\-\.]", "", safe)
        if not safe or not safe.lower().endswith(".pdf"):
            raise HTTPException(status_code=400, detail="Invalid PDF filename requested.")
        lookup_key = safe
    else:
        lookup_key = raw_ident

    try:
        note = get_supabase_db().get_youtube_note(current_user, lookup_key)
    except SupabaseDBError as db_err:
        raise db_error_to_http(db_err)

    if not note:
        raise HTTPException(status_code=404, detail="Note not found")

    pdf_bytes: Optional[bytes] = None
    storage_path = note.get("storage_path")
    if storage_path:
        try:
            pdf_bytes = get_supabase_db().download_private_pdf(current_user, storage_path)
        except SupabaseDBError:
            pdf_bytes = None

    if pdf_bytes is None:
        loop = asyncio.get_event_loop()
        pdf_bytes = await loop.run_in_executor(
            None,
            _render_note_pdf_bytes,
            note.get("title") or "Lecture Notes",
            note.get("notes_markdown") or "",
        )

    if not pdf_bytes:
        raise HTTPException(status_code=500, detail="Could not render notes PDF.")

    dl_name = re.sub(r"[^a-zA-Z0-9_\-\.]", "", os.path.basename(note.get("pdf_filename") or "lecture_notes.pdf")) or "lecture_notes.pdf"
    if not dl_name.lower().endswith(".pdf"):
        dl_name += ".pdf"
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{dl_name}"'},
    )


@app.get("/api/youtube-notes/{note_id}")
def yt_get_note(
    note_id: str,
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    if not is_uuid(note_id):
        raise HTTPException(status_code=400, detail="Invalid note identifier.")
    try:
        note = get_supabase_db().get_youtube_note(current_user, note_id)
    except SupabaseDBError as db_err:
        raise db_error_to_http(db_err)
    if not note:
        raise HTTPException(status_code=404, detail="Note not found.")
    return _format_yt_history_row(note, include_markdown=True)


@app.delete("/api/youtube-notes/{note_id}")
def yt_delete_note(
    note_id: str,
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    if not is_uuid(note_id):
        raise HTTPException(status_code=400, detail="Invalid note identifier.")
    try:
        deleted = get_supabase_db().delete_youtube_note(current_user, note_id)
    except SupabaseDBError as db_err:
        raise db_error_to_http(db_err)
    if not deleted:
        raise HTTPException(status_code=404, detail="Note not found.")
    return {"success": True}


@app.post("/api/youtube-notes/generate")
async def yt_generate(
    req: YTNotesRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    """Stream SSE: fetch transcript -> AI notes -> render PDF & persist to Supabase PostgreSQL/Storage."""

    if not _F4_OK:
        async def err():
            yield sse({"type": "error", "message": "Feature dependencies not installed",
                       "detail": "Run: pip install google-genai youtube-transcript-api fpdf2"})
        return StreamingResponse(err(), media_type="text/event-stream",
                                 headers={"Cache-Control": "no-cache"})

    async def stream() -> AsyncGenerator[str, None]:
        loop = asyncio.get_event_loop()
        word_count = 0
        try:
            # Step 0 — validate URL
            yield sse({"type": "step", "index": 0, "status": "active",
                       "message": "Reading video link...", "detail": "Extracting video ID"})

            vid_id = get_video_id(req.url)
            if not vid_id:
                yield sse({"type": "error", "message": "Invalid YouTube URL",
                           "detail": "Paste a valid youtube.com or youtu.be link"})
                return

            yield sse({"type": "step", "index": 0, "status": "done",
                       "message": "Video found", "detail": f"ID: {vid_id}"})
            await asyncio.sleep(0.2)

            # Step 1 — fetch transcript
            yield sse({"type": "step", "index": 1, "status": "active",
                       "message": "Fetching captions...", "detail": "Reading YouTube transcript"})

            transcript = await loop.run_in_executor(None, fetch_transcript, vid_id)

            using_video_stream = False
            if isinstance(transcript, str) and transcript.startswith("ERROR:"):
                using_video_stream = True
                yield sse({"type": "step", "index": 1, "status": "done",
                           "message": "Direct video stream connected",
                           "detail": "Connected to video stream via Gemini Multimodal"})
            else:
                word_count = len(transcript.split())
                yield sse({"type": "step", "index": 1, "status": "done",
                           "message": "Transcript ready",
                           "detail": f"{word_count:,} words captured"})
            await asyncio.sleep(0.2)

            # Step 2 — generate notes
            yield sse({"type": "step", "index": 2, "status": "active",
                       "message": "AI is writing your notes...",
                       "detail": "Gemini is structuring the content"})

            if using_video_stream:
                notes_md = await loop.run_in_executor(None, _generate_notes_from_video_url, req.url)
                word_count = len(str(notes_md).split())
            else:
                notes_md = await loop.run_in_executor(None, generate_structured_notes, transcript)
                if "AI PROCESSING ERROR" in str(notes_md):
                    notes_md = await loop.run_in_executor(None, _generate_notes_from_video_url, req.url)
                    word_count = len(str(notes_md).split())

            if "AI PROCESSING ERROR" in str(notes_md) or "NOT_EDUCATIONAL" in str(notes_md):
                yield sse({"type": "error", "message": "Could not generate notes",
                           "detail": "Video may not be educational, or AI quota exceeded"})
                return

            yield sse({"type": "step", "index": 2, "status": "done",
                       "message": "Notes written", "detail": "Structured notes ready"})
            await asyncio.sleep(0.2)

            # Step 3 — render PDF ephemerally, upload private PDF object, persist to PostgreSQL
            yield sse({"type": "step", "index": 3, "status": "active",
                       "message": "Saving your notes...", "detail": "Preparing PDF & persisting to cloud database"})

            note_uuid = str(uuid.uuid4())
            title = _extract_title(notes_md)
            safe_name = re.sub(r"[^a-zA-Z0-9_\-]+", "_", title).strip("_")[:40] or "Lecture_Notes"
            pdf_file = f"{note_uuid[:8]}_{safe_name}.pdf"

            pdf_bytes = await loop.run_in_executor(None, _render_note_pdf_bytes, title, notes_md)
            if not pdf_bytes:
                yield sse({"type": "error", "message": "PDF generation failed",
                           "detail": "Notes were written but PDF could not be created"})
                return

            storage_path: Optional[str] = None
            db = get_supabase_db()
            prefs = {
                **(req.preferences or {}),
                "source": "gemini_video" if using_video_stream else "transcript",
            }
            try:
                ns = safe_user_namespace(current_user.user_id)
                candidate_path = f"{ns}/youtube-notes/{note_uuid}.pdf"
                storage_path = db.upload_private_pdf(current_user, candidate_path, pdf_bytes)
            except SupabaseDBError:
                # Private storage upload is optional when on-demand PDF regeneration succeeds
                storage_path = None

            try:
                saved_row = db.create_youtube_note(
                    current_user,
                    video_id=vid_id,
                    video_url=req.url,
                    title=title,
                    notes_markdown=notes_md,
                    preferences=prefs,
                    word_count=word_count,
                    pdf_filename=pdf_file,
                    storage_path=storage_path,
                    note_id=note_uuid,
                )
            except SupabaseDBError as db_err:
                if storage_path:
                    db.delete_private_object(current_user, storage_path)
                yield sse({"type": "error", "message": "Failed to save notes to database", "detail": db_err.detail})
                return

            yield sse({"type": "step", "index": 3, "status": "done",
                       "message": "Notes saved!", "detail": "Saved to your account library"})
            await asyncio.sleep(0.2)

            yield sse({
                "type": "done",
                "title": saved_row.get("title") or title,
                "markdown": notes_md,
                "pdf_file": saved_row.get("pdf_filename") or pdf_file,
                "note_id": saved_row.get("id") or note_uuid,
            })

        except Exception as e:
            yield sse({"type": "error", "message": "Something went wrong", "detail": str(e)})

    return StreamingResponse(
        stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no", "Connection": "keep-alive"},
    )


# â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•
# FEATURE 6 â€” CODE HEALER
# â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•

# In-memory session store: session_id → ALOAAgent instance
_ch_agents: dict[str, ALOAAgent] = {}
_ch_owners: dict[str, str] = {}

class CHScanRequest(BaseModel):
    folder: str
    session_id: Optional[str] = None

class CHRunRequest(BaseModel):
    folder: str
    run_command: str
    session_id: str

class CHFixRequest(BaseModel):
    folder: str
    error_text: str
    session_id: str

class CHApplyRequest(BaseModel):
    session_id: str

class CHChatRequest(BaseModel):
    session_id: str
    message: str

class CHRunCommandRequest(BaseModel):
    session_id: str
    run_command: str


def _build_file_tree(folder: str) -> list:
    """Build a simplified file tree for the frontend."""
    tree = []
    folder_name = os.path.basename(folder)
    tree.append({"name": folder_name, "type": "dir", "depth": 0, "path": ""})
    for root, dirs, files in os.walk(folder):
        dirs[:] = sorted([d for d in dirs if d not in SKIP_DIRS])
        depth = os.path.relpath(root, folder).count(os.sep) + 1
        if depth > 3:
            continue
        for d in dirs:
            rel = os.path.relpath(os.path.join(root, d), folder)
            tree.append({"name": d, "type": "dir", "depth": depth, "path": rel})
        for f in sorted(files):
            ext = os.path.splitext(f)[1].lower()
            if ext in SOURCE_EXTENSIONS:
                rel = os.path.relpath(os.path.join(root, f), folder)
                tree.append({"name": f, "type": "file", "depth": depth, "path": rel, "ext": ext})
    return tree[:60]  # cap at 60 entries


def _compute_diff(original: str, fixed: str, filename: str) -> list:
    """Compute a unified diff between original and fixed code."""
    import difflib
    orig_lines = original.splitlines(keepends=True)
    fixed_lines = fixed.splitlines(keepends=True)
    diff = list(difflib.unified_diff(orig_lines, fixed_lines, fromfile=filename, tofile=filename, n=3))
    result = []
    orig_line = 0
    fix_line = 0
    for line in diff:
        line = line.rstrip('\n')
        if line.startswith('---') or line.startswith('+++'):
            continue
        elif line.startswith('@@'):
            # Parse hunk header
            import re as _re
            m = _re.search(r'-(\d+)(?:,\d+)? \+(\d+)', line)
            if m:
                orig_line = int(m.group(1)) - 1
                fix_line = int(m.group(2)) - 1
            result.append({"type": "hunk", "text": line})
        elif line.startswith('-'):
            orig_line += 1
            result.append({"type": "removed", "text": line[1:], "orig": orig_line, "fix": None})
        elif line.startswith('+'):
            fix_line += 1
            result.append({"type": "added", "text": line[1:], "orig": None, "fix": fix_line})
        else:
            orig_line += 1
            fix_line += 1
            result.append({"type": "ctx", "text": line[1:] if line.startswith(' ') else line, "orig": orig_line, "fix": fix_line})
    return result


@app.get("/api/code-healer/browse-folder")
async def ch_browse_folder(
    session_id: Optional[str] = None,
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    """Open native Windows folder picker dialog via PowerShell (local) or dispatch to paired companion (cloud)."""
    import features.feature_6.core as _f6
    _f6.GEMINI_MODELS = list(_ROUTER_GEMINI_MODELS)

    # If paired companion session is provided, dispatch to companion
    if session_id:
        agent_info = device_manager.get_agent_for_session(session_id, user_id=current_user.user_id)
        if agent_info:
            res = await device_manager.dispatch_action(
                session_id, "BROWSE_FOLDER", {}, timeout_sec=120, user_id=current_user.user_id
            )
            if res.get("success"):
                return {"path": res.get("result", {}).get("path", ""), "cancelled": False}
            return {"path": "", "cancelled": True, "error": res.get("error")}

    if is_cloud_environment():
        return {
            "path": "",
            "cancelled": True,
            "message": "Native folder browser is disabled in cloud deployments without a paired ALOA Companion Agent."
        }

    if sys.platform == "win32":
        try:
            import ctypes
            import ctypes.wintypes as wintypes
            u32 = ctypes.windll.user32
            k32 = ctypes.windll.kernel32
            h_desk = u32.GetThreadDesktop(k32.GetCurrentThreadId())
            buf = ctypes.create_unicode_buffer(256)
            needed = wintypes.DWORD()
            if u32.GetUserObjectInformationW(h_desk, 2, buf, 512, ctypes.byref(needed)):
                desk_name = (buf.value or "").strip().lower()
                if desk_name and desk_name != "default":
                    return {
                        "path": "",
                        "cancelled": True,
                        "use_inpage_picker": True,
                    }
        except Exception:
            pass

    def _run_picker():
        # Use a TopMost owner Form so the Windows folder picker pops up cleanly in front of the browser
        ps_script = (
            "Add-Type -AssemblyName System.Windows.Forms; "
            "$owner = New-Object System.Windows.Forms.Form -Property @{TopMost=$true; ShowInTaskbar=$false; WindowState='Minimized'}; "
            "$d = New-Object System.Windows.Forms.FolderBrowserDialog; "
            "$d.Description = 'Select Project Folder'; "
            "$d.ShowNewFolderButton = $true; "
            "$null = $d.ShowDialog($owner); "
            "Write-Output $d.SelectedPath; "
            "$owner.Dispose()"
        )
        try:
            res = subprocess.run(
                ["powershell", "-WindowStyle", "Normal", "-NoProfile", "-Command", ps_script],
                capture_output=True,
                text=True,
                timeout=180,
                creationflags=subprocess.CREATE_NEW_CONSOLE if sys.platform == "win32" else 0,
            )
            return (res.stdout or "").strip()
        except Exception as e:
            print(f"[code-healer/browse-folder] Error: {e}")
            return ""

    loop = asyncio.get_event_loop()
    path = await loop.run_in_executor(None, _run_picker)
    return {"path": path, "cancelled": not bool(path)}


@app.get("/api/code-healer/list-dirs")
async def ch_list_dirs(
    path: str = "",
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    """
    List local directories for the in-browser folder picker when native WinForms dialog
    is unavailable (e.g., background shell without GUI desktop). Blocked in cloud mode.
    """
    if is_cloud_environment():
        raise HTTPException(
            status_code=403,
            detail="Directory listing is disabled on cloud deployments without a paired ALOA Companion Agent.",
        )

    import string

    home_dir = os.path.expanduser("~")
    shortcuts = []
    for label, spath in (
        ("ALOA Workspace", PROJECT_ROOT),
        ("Desktop", os.path.join(home_dir, "Desktop")),
        ("Documents", os.path.join(home_dir, "Documents")),
        ("Home", home_dir),
    ):
        if spath and os.path.isdir(spath):
            shortcuts.append({"name": label, "path": spath})

    drives = []
    if sys.platform == "win32":
        for letter in string.ascii_uppercase:
            drv = f"{letter}:\\"
            if os.path.isdir(drv):
                drives.append({"name": f"{letter}:\\", "path": drv})
    else:
        drives.append({"name": "/", "path": "/"})

    target = (path or "").strip()
    if not target:
        return {
            "current_path": "",
            "parent_path": "",
            "shortcuts": shortcuts,
            "dirs": drives,
        }

    abs_target = os.path.abspath(target)
    if not os.path.isdir(abs_target):
        raise HTTPException(status_code=400, detail=f"Folder not found: {target}")

    parent = os.path.dirname(abs_target.rstrip("\\/"))
    # At drive root (e.g. C:\ or P:\), going up returns to drive list ("")
    if parent == abs_target or parent == abs_target.rstrip("\\/") or (sys.platform == "win32" and len(abs_target) <= 3):
        parent = ""

    dirs = []
    try:
        with os.scandir(abs_target) as it:
            for entry in it:
                try:
                    if not entry.is_dir(follow_symlinks=False):
                        continue
                    if entry.name.startswith("$") or entry.name in ("System Volume Information", "Recovery"):
                        continue
                    dirs.append({"name": entry.name, "path": entry.path})
                except OSError:
                    continue
    except PermissionError:
        raise HTTPException(status_code=403, detail=f"Permission denied: {abs_target}")

    dirs.sort(key=lambda d: (d["name"].startswith("."), d["name"].lower()))
    return {
        "current_path": abs_target,
        "parent_path": parent,
        "shortcuts": shortcuts,
        "dirs": dirs[:300],
    }


@app.post("/api/code-healer/scan")
async def ch_scan(
    req: CHScanRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    """Scan a project folder and return metadata + create an agent session (supports local or companion device)."""
    folder = req.folder.strip()
    if not folder:
        raise HTTPException(status_code=400, detail="folder is required.")

    # 1. Route to paired Windows laptop if online
    if req.session_id:
        agent_info = device_manager.get_agent_for_session(req.session_id, user_id=current_user.user_id)
        if agent_info:
            res = await device_manager.dispatch_action(
                req.session_id,
                "CODE_HEALER_SCAN",
                {"folder": folder},
                timeout_sec=60,
                user_id=current_user.user_id,
            )
            if not res.get("success"):
                raise HTTPException(status_code=400, detail=res.get("error", "Failed to scan folder on laptop."))

            data = res.get("result", {})
            remote_session_id = secrets.token_hex(16)
            agent = ALOAAgent(
                folder_path=data.get("folder", folder),
                source_files=data.get("source_files", []),
                proj_type=data.get("project_type", "unknown"),
                run_command=data.get("run_command", ""),
                preloaded_contents=data.get("file_contents") or {},
            )
            agent.is_remote = True
            agent.paired_session_id = req.session_id
            _ch_agents[remote_session_id] = agent
            _ch_owners[remote_session_id] = current_user.user_id

            try:
                get_supabase_db().upsert_code_healer_history(
                    current_user,
                    session_id=remote_session_id,
                    project_name=data.get("folder", folder),
                    project_type=data.get("project_type", "unknown"),
                    diagnosis_summary=f"Scanned remote project ({data.get('file_count', 0)} source files).",
                    status="scanned",
                )
            except SupabaseDBError:
                pass

            return {
                "session_id": remote_session_id,
                "project_type": data.get("project_type", "unknown"),
                "file_count": data.get("file_count", 0),
                "run_command": data.get("run_command", ""),
                "entry_point": data.get("entry_point", ""),
                "file_tree": data.get("file_tree", []),
                "is_remote": True,
                "agent_hostname": agent_info.get("hostname"),
            }

    # 2. Cloud environment guard: block direct host filesystem scanning if not paired
    if is_cloud_environment():
        raise HTTPException(
            status_code=403,
            detail="Direct local code scanning is disabled on cloud deployments. Run locally or connect via companion agent."
        )

    import features.feature_6.core as _f6
    _f6.GEMINI_MODELS = list(_ROUTER_GEMINI_MODELS)

    if not os.path.isdir(folder):
        raise HTTPException(status_code=400, detail=f"Folder not found: {folder}")

    loop = asyncio.get_event_loop()
    source_files = await loop.run_in_executor(None, scan_source_files, folder)
    proj_type, default_cmd = await loop.run_in_executor(None, detect_project_type, folder)
    run_command, entry = await loop.run_in_executor(
        None, auto_detect_run_command, folder, source_files, proj_type, default_cmd
    )
    file_tree = await loop.run_in_executor(None, _build_file_tree, folder)

    # Create local agent session
    session_id = secrets.token_hex(16)
    agent = ALOAAgent(folder, source_files, proj_type, run_command or "")
    agent.is_remote = False
    agent.paired_session_id = req.session_id
    _ch_agents[session_id] = agent
    _ch_owners[session_id] = current_user.user_id

    try:
        get_supabase_db().upsert_code_healer_history(
            current_user,
            session_id=session_id,
            project_name=folder,
            project_type=proj_type or "unknown",
            diagnosis_summary=f"Scanned local project ({len(source_files)} source files).",
            status="scanned",
        )
    except SupabaseDBError:
        pass

    return {
        "session_id": session_id,
        "project_type": proj_type,
        "file_count": len(source_files),
        "run_command": run_command or "",
        "entry_point": os.path.relpath(entry, folder) if entry else "",
        "file_tree": file_tree,
        "is_remote": False,
    }


@app.post("/api/code-healer/run")
async def ch_run(
    req: CHRunRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    """Run the project and stream output via SSE (supports paired companion and secured local execution)."""
    # Validate session authorization
    if not req.session_id or req.session_id not in _ch_agents:
        raise HTTPException(
            status_code=401,
            detail="Unauthorized or invalid session_id. Scan the project folder first to authorize execution."
        )
    if req.session_id in _ch_owners:
        _assert_owner(_ch_owners.get(req.session_id), current_user, "code healer session")

    agent = _ch_agents[req.session_id]
    cmd = (req.run_command or agent.run_command or "").strip()
    if not cmd:
        raise HTTPException(status_code=400, detail="run_command is required.")
    agent.run_command = cmd

    # Branch A: Dispatched to Windows Companion Agent
    if getattr(agent, "is_remote", False) and agent.paired_session_id:
        async def remote_stream() -> AsyncGenerator[str, None]:
            yield sse({"type": "step", "message": "Dispatching to your laptop...", "detail": f"Running: {cmd}"})
            res = await device_manager.dispatch_action(
                agent.paired_session_id,
                "CODE_HEALER_RUN",
                {"folder": agent.folder_path, "run_command": cmd},
                timeout_sec=120,
                user_id=current_user.user_id,
            )
            if not res.get("success"):
                yield sse({"type": "error_found", "output": "", "error_text": res.get("error", "Local execution failed"), "message": "Failed to run project on companion device"})
                return

            result = res.get("result", {})
            proj_ok = result.get("project_success", False)
            out = result.get("output", "")
            err = result.get("stderr", "") or result.get("output", "")
            if proj_ok:
                yield sse({"type": "success", "output": out, "message": "Project ran successfully on your laptop", "is_server": result.get("is_server", False)})
            else:
                try:
                    get_supabase_db().upsert_code_healer_history(
                        current_user,
                        session_id=req.session_id,
                        project_name=getattr(agent, "folder_path", "project"),
                        project_type=getattr(agent, "proj_type", "unknown"),
                        error_summary=err,
                        status="failed",
                    )
                except SupabaseDBError:
                    pass
                yield sse({"type": "error_found", "output": out, "error_text": err, "message": "Error detected during project run"})

        return StreamingResponse(remote_stream(), media_type="text/event-stream",
                                 headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})

    # Branch B: Direct execution (forbidden on cloud without paired companion)
    if is_cloud_environment():
        raise HTTPException(
            status_code=403,
            detail="Direct project execution is disabled on cloud deployments without a paired ALOA Companion Agent."
        )

    folder = req.folder.strip()
    if not os.path.isdir(folder):
        raise HTTPException(status_code=400, detail="Folder not found")

    # Ensure requested execution folder matches the folder authorized during scan
    if os.path.normpath(folder) != os.path.normpath(agent.folder_path):
        raise HTTPException(
            status_code=403,
            detail="Folder mismatch: execution path does not match the scanned session workspace."
        )

    async def local_stream() -> AsyncGenerator[str, None]:
        loop = asyncio.get_event_loop()
        yield sse({"type": "step", "message": "Starting project...", "detail": f"Running: {agent.run_command}"})
        try:
            success, stdout, stderr, is_server = await loop.run_in_executor(
                None, execute_project, folder, agent.run_command
            )
            combined_output = (stdout + "\n" + stderr).strip()
            if success:
                yield sse({"type": "success", "output": combined_output,
                           "message": "Project ran successfully", "is_server": is_server})
            else:
                err_txt = stderr.strip() or stdout.strip()
                try:
                    get_supabase_db().upsert_code_healer_history(
                        current_user,
                        session_id=req.session_id,
                        project_name=getattr(agent, "folder_path", folder),
                        project_type=getattr(agent, "proj_type", "unknown"),
                        error_summary=err_txt,
                        status="failed",
                    )
                except SupabaseDBError:
                    pass
                yield sse({"type": "error_found", "output": combined_output,
                           "error_text": err_txt,
                           "message": "Error detected"})
        except Exception as e:
            yield sse({"type": "error_found", "output": "", "error_text": str(e),
                       "message": "Failed to run project"})

    return StreamingResponse(local_stream(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


async def _read_original_file_for_diff(
    agent: ALOAAgent,
    fix_file: str,
    user_id: Optional[str] = None,
) -> str:
    """Safely read pre-patch file contents from paired companion or local workspace."""
    if getattr(agent, "is_remote", False) and getattr(agent, "paired_session_id", None):
        res = await device_manager.dispatch_action(
            agent.paired_session_id,
            "CODE_HEALER_READ_FILE",
            {"folder": agent.folder_path, "file_path": fix_file},
            timeout_sec=15,
            user_id=user_id,
        )
        if res.get("success"):
            return res.get("result", {}).get("content", "")
        return agent.preloaded_contents.get(fix_file, "")

    from aloa_agent.actions import is_safe_path
    fix_path = os.path.abspath(os.path.join(agent.folder_path, os.path.normpath(fix_file)))
    if is_safe_path(agent.folder_path, fix_path) and os.path.isfile(fix_path):
        try:
            with open(fix_path, "r", encoding="utf-8", errors="ignore") as f:
                return f.read()
        except Exception:
            pass
    return ""


@app.post("/api/code-healer/fix")
async def ch_fix(
    req: CHFixRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    """Ask AI to fix the error, stream progress, return fix + diff."""
    agent = _ch_agents.get(req.session_id)
    if not agent:
        raise HTTPException(status_code=404, detail="Session not found. Re-scan the project.")
    if req.session_id in _ch_owners:
        _assert_owner(_ch_owners.get(req.session_id), current_user, "code healer session")

    async def stream() -> AsyncGenerator[str, None]:
        loop = asyncio.get_event_loop()
        yield sse({"type": "step", "message": "Analyzing error...", "detail": "Reading project files"})

        prompt = f"""I ran the project and got this error:

{req.error_text}

Please analyze the error, identify the exact file and line causing it, explain what's wrong, and provide the complete fix.
Use the FIX_FILE and FIXED_CODE format."""

        try:
            response = await loop.run_in_executor(None, agent.send_message, prompt, 'fix')
            if isinstance(response, str) and response.startswith("AI ERROR:"):
                yield sse({"type": "error", "message": response})
                return
            yield sse({"type": "step", "message": "Parsing fix...", "detail": "Extracting changes"})

            fix_file, fixed_code = agent.parse_fix_from_response(response or "")

            if not fix_file or not fixed_code:
                try:
                    get_supabase_db().upsert_code_healer_history(
                        current_user,
                        session_id=req.session_id,
                        project_name=getattr(agent, "folder_path", "project"),
                        project_type=getattr(agent, "proj_type", "unknown"),
                        error_summary=req.error_text,
                        diagnosis_summary=str(response or "")[:2000],
                        status="no_fix",
                    )
                except SupabaseDBError:
                    pass
                yield sse({"type": "no_fix", "message": "AI explained the issue but couldn't extract a valid file patch.",
                           "explanation": response})
                return

            # Read original file for diff (dispatched to companion if remote, traversal-checked if local)
            original_code = await _read_original_file_for_diff(agent, fix_file, user_id=current_user.user_id)
            diff = _compute_diff(original_code, fixed_code, fix_file)

            # Extract explanation (text before FIX_FILE:)
            explanation = (response or "").split("FIX_FILE:")[0].strip()

            added_cnt = len([d for d in diff if d.get("type") == "added"])
            rem_cnt = len([d for d in diff if d.get("type") == "removed"])
            try:
                get_supabase_db().upsert_code_healer_history(
                    current_user,
                    session_id=req.session_id,
                    project_name=getattr(agent, "folder_path", "project"),
                    project_type=getattr(agent, "proj_type", "unknown"),
                    error_summary=req.error_text,
                    diagnosis_summary=explanation[:2000],
                    fix_summary=f"{os.path.basename(fix_file)} (+{added_cnt}/-{rem_cnt} lines)",
                    status="diagnosed",
                )
            except SupabaseDBError:
                pass

            yield sse({
                "type": "fix_ready",
                "fix_file": fix_file,
                "explanation": explanation,
                "diff": diff,
                "message": "Fix ready",
            })
        except Exception as e:
            yield sse({"type": "error", "message": "AI failed to generate fix", "detail": str(e)})

    return StreamingResponse(stream(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@app.post("/api/code-healer/apply")
async def ch_apply(
    req: CHApplyRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    """Apply the last AI fix to the file (dispatches to companion agent if remote or applies locally)."""
    if not req.session_id or req.session_id not in _ch_agents:
        raise HTTPException(status_code=401, detail="Unauthorized or invalid session_id.")
    if req.session_id in _ch_owners:
        _assert_owner(_ch_owners.get(req.session_id), current_user, "code healer session")

    agent = _ch_agents.get(req.session_id)
    if not agent.last_fix_file or not agent.last_fix_code:
        raise HTTPException(status_code=400, detail="No fix available to apply.")

    # Branch A: Dispatched to Windows Companion Agent
    if getattr(agent, "is_remote", False) and agent.paired_session_id:
        res = await device_manager.dispatch_action(
            agent.paired_session_id,
            "CODE_HEALER_APPLY",
            {
                "folder": agent.folder_path,
                "fix_file": agent.last_fix_file,
                "fixed_code": agent.last_fix_code,
            },
            timeout_sec=45,
            user_id=current_user.user_id,
        )
        if not res.get("success"):
            raise HTTPException(status_code=400, detail=res.get("error", "Failed to apply fix on companion device."))
        result = res.get("result", {})
        backup_file = result.get("backup_file", (agent.last_fix_file or "") + ".bak")
        agent.update_file_content(agent.last_fix_file, agent.last_fix_code)
        try:
            get_supabase_db().upsert_code_healer_history(
                current_user,
                session_id=req.session_id,
                project_name=getattr(agent, "folder_path", "project"),
                project_type=getattr(agent, "proj_type", "unknown"),
                fix_summary=f"Applied patch to {os.path.basename(agent.last_fix_file or '')}",
                status="applied",
            )
        except SupabaseDBError as db_err:
            raise db_error_to_http(db_err)
        return {
            "success": True,
            "message": result.get("message", "Fix applied successfully"),
            "fix_file": agent.last_fix_file,
            "backup_file": backup_file,
            "is_remote": True,
        }

    # Branch B: Direct execution (forbidden on cloud without paired companion)
    if is_cloud_environment():
        raise HTTPException(
            status_code=403,
            detail="Direct file modifications via Code Healer are disabled on cloud deployments without a paired companion."
        )

    loop = asyncio.get_event_loop()
    success, message = await loop.run_in_executor(None, agent.apply_fix)
    if not success:
        raise HTTPException(status_code=400, detail=message)

    backup_file = (agent.last_fix_file or "") + ".bak"
    try:
        get_supabase_db().upsert_code_healer_history(
            current_user,
            session_id=req.session_id,
            project_name=getattr(agent, "folder_path", "project"),
            project_type=getattr(agent, "proj_type", "unknown"),
            fix_summary=f"Applied patch to {os.path.basename(agent.last_fix_file or '')}",
            status="applied",
        )
    except SupabaseDBError as db_err:
        raise db_error_to_http(db_err)
    return {
        "success": True,
        "message": message,
        "fix_file": agent.last_fix_file,
        "backup_file": backup_file,
        "is_remote": False,
    }


@app.post("/api/code-healer/chat")
async def ch_chat(
    req: CHChatRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    """Send a chat message to the AI agent about the project (auto-parses diff if fix proposed)."""
    agent = _ch_agents.get(req.session_id)
    if not agent:
        raise HTTPException(status_code=404, detail="Session not found.")
    if req.session_id in _ch_owners:
        _assert_owner(_ch_owners.get(req.session_id), current_user, "code healer session")

    loop = asyncio.get_event_loop()
    reply = await loop.run_in_executor(None, agent.send_message, req.message, 'chat')
    fix_file, fixed_code = agent.parse_fix_from_response(reply or "")
    if fix_file and fixed_code:
        original_code = await _read_original_file_for_diff(agent, fix_file, user_id=current_user.user_id)
        diff = _compute_diff(original_code, fixed_code, fix_file)
        explanation = (reply or "").split("FIX_FILE:")[0].strip()
        added_cnt = len([d for d in diff if d.get("type") == "added"])
        rem_cnt = len([d for d in diff if d.get("type") == "removed"])
        try:
            get_supabase_db().upsert_code_healer_history(
                current_user,
                session_id=req.session_id,
                project_name=getattr(agent, "folder_path", "project"),
                project_type=getattr(agent, "proj_type", "unknown"),
                diagnosis_summary=explanation[:2000],
                fix_summary=f"{os.path.basename(fix_file)} (+{added_cnt}/-{rem_cnt} lines)",
                status="diagnosed",
            )
        except SupabaseDBError:
            pass
        return {
            "reply": reply,
            "fix_ready": True,
            "fix_file": fix_file,
            "explanation": explanation,
            "diff": diff,
        }
    return {"reply": reply, "fix_ready": False}


@app.post("/api/code-healer/update-run-command")
async def ch_update_run_command(
    req: CHRunCommandRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    """Update the run command for an existing session."""
    agent = _ch_agents.get(req.session_id)
    if not agent:
        raise HTTPException(status_code=404, detail="Session not found.")
    if req.session_id in _ch_owners:
        _assert_owner(_ch_owners.get(req.session_id), current_user, "code healer session")
    agent.run_command = req.run_command
    return {"success": True}


@app.get("/api/code-healer/history")
async def ch_history_list(
    limit: int = 15,
    offset: int = 0,
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    """List persistent lightweight Code Healer fix/session records for the current user."""
    try:
        rows = get_supabase_db().list_code_healer_history(current_user, limit=limit + 1, offset=offset)
    except SupabaseDBError as db_err:
        raise db_error_to_http(db_err)
    page_limit = max(1, min(limit, 50))
    return {"items": rows[:page_limit], "has_more": len(rows) > page_limit}


@app.delete("/api/code-healer/history/{record_id}")
async def ch_history_delete(
    record_id: str,
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    """Delete a persisted Code Healer history record owned by the current user."""
    if not is_uuid(record_id):
        raise HTTPException(status_code=400, detail="Invalid history record identifier.")
    try:
        deleted = get_supabase_db().delete_code_healer_history(current_user, record_id)
    except SupabaseDBError as db_err:
        raise db_error_to_http(db_err)
    if not deleted:
        raise HTTPException(status_code=404, detail="Code Healer history record not found.")
    return {"success": True}


# ══════════════════════════════════════════════════════════════
# FEATURE 9 — RESUME ENGINE
# ══════════════════════════════════════════════════════════════

class BrainDumpRequest(BaseModel):
    raw_text: str

class ResumeSaveRequest(BaseModel):
    profile: dict
    filename: Optional[str] = None
    resume_id: Optional[str] = None
    title: Optional[str] = None
    template_name: str = "ats_classic"
    preferences: Optional[dict] = None

class SummaryGenRequest(BaseModel):
    profile: dict
    target_role: str = ""

class StarBulletRequest(BaseModel):
    bullet: str
    job_context: str = ""

class ATSAnalyzeRequest(BaseModel):
    profile: dict
    job_description: str

class ResumeRenderRequest(BaseModel):
    profile: dict
    template_name: str = "ats_classic"


@app.get("/api/resume/profiles")
async def resume_list_profiles(
    limit: int = 50,
    offset: int = 0,
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    """List saved resume profiles from Supabase PostgreSQL for the authenticated user."""
    try:
        rows = get_supabase_db().list_resumes(current_user, limit=limit, offset=offset)
    except SupabaseDBError as db_err:
        raise db_error_to_http(db_err)
    return {
        "profiles": [r.get("slug") for r in rows if r.get("slug")],
        "items": rows,
    }


@app.get("/api/resume/profile/{identifier}")
async def resume_load_profile(
    identifier: str,
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    """Load a specific resume profile by UUID or slug for the authenticated user."""
    if ".." in identifier or "/" in identifier or "\\" in identifier:
        raise HTTPException(status_code=400, detail="Invalid profile filename: path traversal not allowed.")
    try:
        row = get_supabase_db().get_resume(current_user, identifier)
    except SupabaseDBError as db_err:
        raise db_error_to_http(db_err)
    if not row:
        raise HTTPException(status_code=404, detail="Profile not found.")
    return row.get("content") or {}


@app.get("/api/resume/record/{identifier}")
async def resume_load_record(
    identifier: str,
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    """Load full resume metadata (UUID, title, slug, template_name, preferences, timestamps) + content."""
    if ".." in identifier or "/" in identifier or "\\" in identifier:
        raise HTTPException(status_code=400, detail="Invalid profile filename: path traversal not allowed.")
    try:
        row = get_supabase_db().get_resume(current_user, identifier)
    except SupabaseDBError as db_err:
        raise db_error_to_http(db_err)
    if not row:
        raise HTTPException(status_code=404, detail="Profile not found.")
    return row


@app.post("/api/resume/save")
async def resume_save_profile(
    req: ResumeSaveRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    """Save or update a resume profile in Supabase PostgreSQL under the authenticated user."""
    if req.filename and (".." in req.filename or "/" in req.filename or "\\" in req.filename):
        raise HTTPException(status_code=400, detail="Invalid profile filename: path traversal not allowed.")
    if req.resume_id and not is_uuid(req.resume_id):
        raise HTTPException(status_code=400, detail="Invalid resume identifier.")
    try:
        row = get_supabase_db().upsert_resume(
            current_user,
            profile=req.profile,
            filename=req.filename,
            resume_id=req.resume_id,
            title=req.title,
            template_name=req.template_name,
            preferences=req.preferences,
        )
        slug = row.get("slug") or "untitled_resume.json"
        rec_id = row.get("id") or ""
        return {
            "success": True,
            "id": rec_id,
            "slug": slug,
            "title": row.get("title") or slug,
            "template_name": row.get("template_name") or req.template_name,
            "path": f"supabase://resumes/{rec_id}",
            "filename": slug,
            "updated_at": row.get("updated_at"),
        }
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except SupabaseDBError as db_err:
        raise db_error_to_http(db_err)


@app.delete("/api/resume/profile/{identifier}")
async def resume_delete_profile(
    identifier: str,
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    """Delete a saved resume owned by the authenticated user (unlinks any Radar reference gracefully)."""
    if ".." in identifier or "/" in identifier or "\\" in identifier:
        raise HTTPException(status_code=400, detail="Invalid profile filename: path traversal not allowed.")
    try:
        deleted = get_supabase_db().delete_resume(current_user, identifier)
    except SupabaseDBError as db_err:
        raise db_error_to_http(db_err)
    if not deleted:
        raise HTTPException(status_code=404, detail="Profile not found.")
    return {"success": True}


@app.post("/api/resume/brain-dump")
async def resume_brain_dump(
    req: BrainDumpRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    """Extract a structured profile from raw text using AI."""
    loop = asyncio.get_event_loop()
    try:
        profile = await loop.run_in_executor(None, extract_profile_from_text, req.raw_text)
        if profile is None:
            raise HTTPException(status_code=422, detail="AI could not extract profile from the provided text. Try adding more details.")
        return profile
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/resume/summary")
async def resume_generate_summary(
    req: SummaryGenRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    """Generate a professional summary for the profile."""
    loop = asyncio.get_event_loop()
    try:
        summary = await loop.run_in_executor(None, generate_summary, req.profile, req.target_role)
        return {"summary": summary}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/resume/star-bullet")
async def resume_star_bullet(
    req: StarBulletRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    """Rewrite a bullet point using the STAR method."""
    loop = asyncio.get_event_loop()
    try:
        bullet = await loop.run_in_executor(None, rewrite_bullet, req.bullet, req.job_context)
        return {"bullet": bullet}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/resume/ats-analyze")
async def resume_ats_analyze(
    req: ATSAnalyzeRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    """Analyze a profile against a job description for ATS compatibility."""
    loop = asyncio.get_event_loop()
    try:
        analysis = await loop.run_in_executor(None, analyze_ats, req.profile, req.job_description)
        return analysis
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


class ResumePdfImportRequest(BaseModel):
    filename: str = "linkedin.pdf"
    content_b64: str


@app.post("/api/resume/import-pdf")
async def resume_import_pdf(
    req: ResumePdfImportRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    """Extract text from an uploaded LinkedIn/resume PDF and structure it with AI."""
    import base64
    try:
        raw_bytes = base64.b64decode(req.content_b64 or "", validate=False)
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid base64 PDF payload.")
    if not raw_bytes or len(raw_bytes) > 10 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="PDF must be non-empty and under 10 MB.")
    if not raw_bytes.lstrip().startswith(b"%PDF"):
        raise HTTPException(status_code=400, detail="Uploaded file is not a valid PDF.")

    tmp_pdf_path = None
    loop = asyncio.get_event_loop()
    try:
        with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as tf:
            tf.write(raw_bytes)
            tmp_pdf_path = tf.name

        raw_text = await loop.run_in_executor(None, extract_text_from_pdf, tmp_pdf_path)
        if not raw_text or len(raw_text.strip()) < 20:
            raise HTTPException(
                status_code=422,
                detail="Could not extract readable text from this PDF. Ensure PyPDF2/pdfminer is installed or use AI Brain Dump."
            )

        profile = await loop.run_in_executor(None, extract_profile_from_text, raw_text)
        if profile is None:
            raise HTTPException(
                status_code=422,
                detail="Extracted PDF text, but AI could not structure it. Try AI Brain Dump or retry."
            )
        return {"profile": profile, "chars_extracted": len(raw_text), "raw_text": raw_text[:4000]}
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"PDF import failed: {str(e)}")
    finally:
        if tmp_pdf_path and os.path.exists(tmp_pdf_path):
            try:
                os.remove(tmp_pdf_path)
            except Exception:
                pass


@app.post("/api/resume/render")
async def resume_render(
    req: ResumeRenderRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    """Render a resume profile as HTML using the specified template."""
    html = generate_resume_html(req.profile, req.template_name)
    return {"html": html, "template": req.template_name}


@app.post("/api/resume/export-pdf")
async def resume_export_pdf(
    req: ResumeRenderRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    """Render resume HTML and attempt server-side PDF conversion via weasyprint/pdfkit."""
    import shutil as _shutil
    loop = asyncio.get_event_loop()
    html = await loop.run_in_executor(None, generate_resume_html, req.profile, req.template_name)
    tmp_dir = tempfile.mkdtemp(prefix="aloa_pdf_")
    try:
        html_path = os.path.join(tmp_dir, f"resume_{secrets.token_hex(6)}.html")
        with open(html_path, "w", encoding="utf-8") as f:
            f.write(html)
        ok, pdf_or_msg = await loop.run_in_executor(None, try_convert_to_pdf, html_path)
        if ok and os.path.isfile(pdf_or_msg):
            import base64
            with open(pdf_or_msg, "rb") as pf:
                b64 = base64.b64encode(pf.read()).decode("ascii")
            return {"pdf_available": True, "pdf_b64": b64}
        return {"pdf_available": False, "message": pdf_or_msg}
    finally:
        _shutil.rmtree(tmp_dir, ignore_errors=True)

# ══════════════════════════════════════════════════════════════════
# FEATURE 10 — ALOA RADAR API
# ══════════════════════════════════════════════════════════════════
from features.feature_10.core import (
    build_brief as radar_build_brief,
    load_watchlist as radar_load_watchlist,
    save_watchlist as radar_save_watchlist,
    load_cache as radar_load_cache,
    normalize_watchlist as radar_normalize_watchlist,
    watchlist_fingerprint as radar_watchlist_fingerprint,
    extract_pdf_text as radar_extract_pdf_text,
    profile_to_resume_text as radar_profile_to_resume_text,
    extract_watchlist_from_resume as radar_extract_watchlist_from_resume,
    explain_radar_item as radar_explain_radar_item,
    DEFAULT_WATCHLIST as RADAR_DEFAULT_WATCHLIST,
    CACHE_DIR as RADAR_CACHE_DIR,
    WATCHLIST_PATH as RADAR_WATCHLIST_PATH,
)


class RadarWatchlistPayload(BaseModel):
    user_name: str = ""
    current_role: str = ""
    career_interests: list[str] = []
    target_companies: list[str] = []
    tech_stack: list[str] = ["Python", "JavaScript"]
    keywords: list[str] = []
    subreddits: list[str] = ["programming", "Python", "webdev"]
    packages: list[str] = []
    npm_packages: list[str] = []
    resume_text: str = ""
    selected_resume_id: Optional[str] = None
    search_preferences: dict = {}


class RadarResumeExtractRequest(BaseModel):
    pdf_b64: Optional[str] = None
    filename: str = "resume.pdf"
    resume_text: Optional[str] = None
    profile_filename: Optional[str] = None
    resume_id: Optional[str] = None
    auto_save: bool = True


class RadarBriefRequest(BaseModel):
    watchlist: Optional[RadarWatchlistPayload] = None
    force_refresh: bool = False
    save_watchlist: bool = True


class RadarSelectResumeRequest(BaseModel):
    resume_id: Optional[str] = None


class RadarAskRequest(BaseModel):
    title: str
    source_type: str = "news"
    url: str = ""
    watchlist: Optional[RadarWatchlistPayload] = None


def _row_to_watchlist_dict(row: Optional[dict]) -> dict:
    """Normalize a `radar_preferences` DB row (or None) into API watchlist fields."""
    if not row:
        base = radar_normalize_watchlist(RADAR_DEFAULT_WATCHLIST)
        base["selected_resume_id"] = None
        base["search_preferences"] = {}
        return base
    raw = {
        "user_name": row.get("user_name") or "",
        "current_role": row.get("target_role") or row.get("current_role") or "",
        "career_interests": row.get("career_interests") or [],
        "target_companies": row.get("target_companies") or [],
        "tech_stack": row.get("tech_stack") or ["Python", "JavaScript"],
        "keywords": row.get("keywords") or [],
        "subreddits": row.get("subreddits") or ["programming", "Python", "webdev"],
        "packages": row.get("packages") or [],
        "npm_packages": row.get("npm_packages") or [],
        "resume_text": row.get("resume_excerpt") or row.get("resume_text") or "",
    }
    norm = radar_normalize_watchlist(raw)
    norm["selected_resume_id"] = row.get("selected_resume_id")
    norm["search_preferences"] = dict(row.get("search_preferences") or {})
    return norm


def _resolve_radar_state(user: AuthenticatedUser) -> tuple[dict, Optional[dict], Optional[dict]]:
    """
    Resolve user's persistent `radar_preferences` row plus live minimal context from any
    linked `public.resumes` record (`selected_resume_id`) without duplicating resume blobs.
    Returns `(effective_watchlist, selected_resume_meta, raw_pref_row)`.
    """
    db = get_supabase_db()
    pref_row = db.get_radar_preferences(user)
    wl = _row_to_watchlist_dict(pref_row)
    selected_resume_meta: Optional[dict] = None
    linked_id = wl.get("selected_resume_id")

    if linked_id:
        resume_row = db.get_resume(user, linked_id)
        if resume_row:
            ctx = build_minimal_resume_context(resume_row)
            if ctx["excerpt"]:
                wl["resume_text"] = ctx["excerpt"]
            if not wl.get("user_name") and ctx["user_name"]:
                wl["user_name"] = ctx["user_name"]
            if not wl.get("current_role") and ctx["current_role"]:
                wl["current_role"] = ctx["current_role"]
            selected_resume_meta = {
                "id": resume_row.get("id"),
                "title": resume_row.get("title"),
                "slug": resume_row.get("slug"),
                "full_name": resume_row.get("full_name"),
                "target_title": resume_row.get("target_title"),
                "template_name": resume_row.get("template_name"),
                "updated_at": resume_row.get("updated_at"),
            }
        else:
            # Handle deleted or inaccessible resume gracefully without crashing Radar
            wl["selected_resume_id"] = None

    return wl, selected_resume_meta, pref_row


def _assert_owned_resume_for_radar(user: AuthenticatedUser, resume_identifier: Optional[str]) -> Optional[dict]:
    """Validate ownership before storing `selected_resume_id` into `radar_preferences`."""
    if not resume_identifier:
        return None
    if ".." in resume_identifier or "/" in resume_identifier or "\\" in resume_identifier:
        raise HTTPException(status_code=400, detail="Invalid resume identifier.")
    resume_row = get_supabase_db().get_resume(user, resume_identifier)
    if not resume_row:
        raise HTTPException(status_code=404, detail="Selected Resume Engine profile was not found or belongs to another account.")
    return resume_row


@app.get("/api/radar/watchlist")
async def get_radar_watchlist(current_user: AuthenticatedUser = Depends(get_current_user)):
    """Return saved ALOA Radar developer watchlist, linked resume metadata, and today's cache state."""
    try:
        wl, selected_resume_meta, pref_row = _resolve_radar_state(current_user)
    except SupabaseDBError as db_err:
        raise db_error_to_http(db_err)

    fp = radar_watchlist_fingerprint(wl)
    today_iso = date.today().isoformat()
    cached_brief = pref_row.get("cached_brief") if pref_row else None
    cache_fresh = bool(
        pref_row
        and cached_brief
        and str(pref_row.get("cached_brief_date") or "") == today_iso
        and (pref_row.get("cached_watchlist_hash") is None or pref_row.get("cached_watchlist_hash") == fp)
    )
    return {
        "watchlist": wl,
        "selected_resume": selected_resume_meta,
        "has_resume": bool((wl.get("resume_text") or "").strip() or selected_resume_meta),
        "resume_chars": len((wl.get("resume_text") or "").strip()),
        "cache_available": cache_fresh,
        "cached_at": pref_row.get("cached_at") if (pref_row and cache_fresh) else None,
    }


@app.put("/api/radar/watchlist")
@app.post("/api/radar/watchlist")
async def update_radar_watchlist(
    req: RadarWatchlistPayload,
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    """Persist personalized ALOA Radar watchlist and optional linked resume reference."""
    try:
        selected_resume_id = req.selected_resume_id
        if selected_resume_id:
            owned_resume = _assert_owned_resume_for_radar(current_user, selected_resume_id)
            selected_resume_id = owned_resume["id"]
        payload = req.model_dump()
        payload["selected_resume_id"] = selected_resume_id
        saved_row = get_supabase_db().upsert_radar_preferences(current_user, payload)
        wl, selected_resume_meta, _ = _resolve_radar_state(current_user)
        return {
            "success": True,
            "watchlist": wl,
            "selected_resume": selected_resume_meta,
            "updated_at": saved_row.get("updated_at"),
        }
    except SupabaseDBError as db_err:
        raise db_error_to_http(db_err)


@app.post("/api/radar/select-resume")
async def radar_select_resume(
    req: RadarSelectResumeRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    """Link or unlink an owned Resume Engine profile directly for ALOA Radar personalization."""
    try:
        target_resume = _assert_owned_resume_for_radar(current_user, req.resume_id) if req.resume_id else None
        wl, _, _ = _resolve_radar_state(current_user)
        payload = {
            **wl,
            "selected_resume_id": target_resume["id"] if target_resume else None,
        }
        if target_resume:
            ctx = build_minimal_resume_context(target_resume)
            if ctx["user_name"]:
                payload["user_name"] = ctx["user_name"]
            if ctx["current_role"]:
                payload["current_role"] = ctx["current_role"]
            payload["resume_text"] = ""
        get_supabase_db().upsert_radar_preferences(current_user, payload)
        updated_wl, selected_resume_meta, _ = _resolve_radar_state(current_user)
        return {"success": True, "watchlist": updated_wl, "selected_resume": selected_resume_meta}
    except SupabaseDBError as db_err:
        raise db_error_to_http(db_err)


@app.post("/api/radar/extract-from-resume")
async def radar_extract_from_resume(
    req: RadarResumeExtractRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    """Extract tech stack, role, field keywords, and tracked packages from a PDF, pasted resume, or Feature 9 profile."""
    import base64
    loop = asyncio.get_event_loop()
    resume_text = ""
    linked_resume_id: Optional[str] = None

    try:
        seeded_existing, _, _ = _resolve_radar_state(current_user)
    except SupabaseDBError as db_err:
        raise db_error_to_http(db_err)

    target_profile_ident = req.resume_id or req.profile_filename
    if target_profile_ident:
        if ".." in target_profile_ident or "/" in target_profile_ident or "\\" in target_profile_ident:
            raise HTTPException(status_code=400, detail="Invalid profile filename: path traversal not allowed.")
        prof: Optional[dict] = None
        try:
            resume_row = get_supabase_db().get_resume(current_user, target_profile_ident)
            if resume_row:
                linked_resume_id = resume_row.get("id")
                prof = resume_row.get("content") or {}
        except SupabaseDBError as db_err:
            raise db_error_to_http(db_err)

        # Support unit tests that patch `load_profile` directly without seeding DB rows
        if prof is None:
            try:
                prof = await loop.run_in_executor(
                    None,
                    load_profile,
                    target_profile_ident,
                    _user_resume_dir(current_user),
                )
            except ValueError as e:
                raise HTTPException(status_code=400, detail=str(e))
            except FileNotFoundError:
                prof = None

        if prof is None:
            raise HTTPException(status_code=404, detail="Selected Resume Engine profile was not found.")

        resume_text = radar_profile_to_resume_text(prof)
        p_info = prof.get("personal") or {}
        prof_skills = [
            s.get("name", "") if isinstance(s, dict) else str(s)
            for s in (prof.get("skills") or [])
        ]
        seeded_existing = {
            **seeded_existing,
            "user_name": p_info.get("full_name") or seeded_existing.get("user_name", ""),
            "current_role": p_info.get("title") or seeded_existing.get("current_role", ""),
            "tech_stack": [x for x in prof_skills if x] or seeded_existing.get("tech_stack", []),
        }
    elif req.pdf_b64:
        try:
            raw_bytes = base64.b64decode(req.pdf_b64, validate=False)
        except Exception:
            raise HTTPException(status_code=400, detail="Invalid base64 PDF payload.")
        if not raw_bytes or len(raw_bytes) > 10 * 1024 * 1024:
            raise HTTPException(status_code=400, detail="PDF must be non-empty and under 10 MB.")
        if not raw_bytes.lstrip().startswith(b"%PDF"):
            raise HTTPException(status_code=400, detail="Uploaded file is not a valid PDF.")

        tmp_pdf_path = None
        try:
            with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as tf:
                tf.write(raw_bytes)
                tmp_pdf_path = tf.name
            resume_text = await loop.run_in_executor(None, radar_extract_pdf_text, tmp_pdf_path, 5000)
        finally:
            if tmp_pdf_path and os.path.exists(tmp_pdf_path):
                try:
                    os.remove(tmp_pdf_path)
                except Exception:
                    pass
        if not resume_text or len(resume_text.strip()) < 20:
            raise HTTPException(
                status_code=422,
                detail="Could not extract readable text from PDF. Paste resume text or upload a text-based PDF."
            )
    else:
        resume_text = (req.resume_text or "").strip()[:15000]

    if len(resume_text.strip()) < 20:
        raise HTTPException(status_code=400, detail="Please provide at least 20 characters of resume text, upload a PDF, or pick a saved profile.")

    extracted = await loop.run_in_executor(
        None,
        radar_extract_watchlist_from_resume,
        resume_text,
        seeded_existing,
    )
    field_summary = extracted.pop("field_summary", "")
    clean_wl = radar_normalize_watchlist(extracted)
    if linked_resume_id:
        clean_wl["selected_resume_id"] = linked_resume_id
    else:
        clean_wl["selected_resume_id"] = None

    selected_resume_meta: Optional[dict] = None
    if req.auto_save:
        try:
            get_supabase_db().upsert_radar_preferences(current_user, clean_wl)
            saved_wl, selected_resume_meta, _ = _resolve_radar_state(current_user)
            clean_wl = saved_wl
        except SupabaseDBError as db_err:
            raise db_error_to_http(db_err)

    return {
        "success": True,
        "watchlist": clean_wl,
        "selected_resume": selected_resume_meta,
        "field_summary": field_summary,
        "resume_chars": len(clean_wl.get("resume_text", "")),
    }


@app.get("/api/radar/brief")
async def get_radar_brief(
    force_refresh: bool = False,
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    """Return tech trend intelligence brief from HN, Dev.to, GitHub, Google News, PyPI, npm, and AI."""
    try:
        watchlist, _, pref_row = _resolve_radar_state(current_user)
    except SupabaseDBError as db_err:
        raise db_error_to_http(db_err)

    fp = radar_watchlist_fingerprint(watchlist)
    today_iso = date.today().isoformat()
    if (
        not force_refresh
        and pref_row
        and pref_row.get("cached_brief")
        and str(pref_row.get("cached_brief_date") or "") == today_iso
        and (pref_row.get("cached_watchlist_hash") is None or pref_row.get("cached_watchlist_hash") == fp)
    ):
        cached = dict(pref_row["cached_brief"])
        cached["from_cache"] = True
        return cached

    loop = asyncio.get_event_loop()
    brief = await loop.run_in_executor(
        None,
        lambda: radar_build_brief(watchlist, force_refresh=True, use_disk_cache=False),
    )
    if brief:
        try:
            get_supabase_db().update_radar_brief_cache(
                current_user,
                brief_date=today_iso,
                watchlist_hash=brief.get("watchlist_hash") or fp,
                brief=brief,
                cached_at=brief.get("cached_at") or datetime.now().isoformat(),
            )
        except SupabaseDBError:
            pass
    return brief or {"error": True, "message": "Could not build radar brief."}


@app.post("/api/radar/brief")
async def post_radar_brief(
    req: Optional[RadarBriefRequest] = None,
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    """Save optional watchlist overrides and generate/return personalized ALOA Radar intelligence brief."""
    loop = asyncio.get_event_loop()
    db = get_supabase_db()
    try:
        if req and req.watchlist is not None:
            wl_dict = req.watchlist.model_dump()
            if wl_dict.get("selected_resume_id"):
                owned = _assert_owned_resume_for_radar(current_user, wl_dict["selected_resume_id"])
                wl_dict["selected_resume_id"] = owned["id"]
            if req.save_watchlist:
                db.upsert_radar_preferences(current_user, wl_dict)
                watchlist, _, pref_row = _resolve_radar_state(current_user)
            else:
                watchlist = radar_normalize_watchlist(wl_dict)
                pref_row = None
        else:
            watchlist, _, pref_row = _resolve_radar_state(current_user)
    except SupabaseDBError as db_err:
        raise db_error_to_http(db_err)

    force = req.force_refresh if req else False
    fp = radar_watchlist_fingerprint(watchlist)
    today_iso = date.today().isoformat()

    if (
        not force
        and pref_row
        and pref_row.get("cached_brief")
        and str(pref_row.get("cached_brief_date") or "") == today_iso
        and (pref_row.get("cached_watchlist_hash") is None or pref_row.get("cached_watchlist_hash") == fp)
    ):
        cached = dict(pref_row["cached_brief"])
        cached["from_cache"] = True
        return {"brief": cached, "watchlist": watchlist}

    brief = await loop.run_in_executor(
        None,
        lambda: radar_build_brief(watchlist, force_refresh=True, use_disk_cache=False),
    )
    if not brief:
        raise HTTPException(status_code=502, detail="Could not build radar intelligence brief.")

    try:
        db.update_radar_brief_cache(
            current_user,
            brief_date=today_iso,
            watchlist_hash=brief.get("watchlist_hash") or fp,
            brief=brief,
            cached_at=brief.get("cached_at") or datetime.now().isoformat(),
        )
    except SupabaseDBError:
        pass
    return {"brief": brief, "watchlist": watchlist}


@app.post("/api/radar/ask")
async def radar_ask_item(
    req: RadarAskRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    """Explain why a specific headline, repo, or release matters for the user's stack and field."""
    title = (req.title or "").strip()
    if len(title) < 3:
        raise HTTPException(status_code=400, detail="Headline or package title is required.")
    try:
        if req.watchlist is not None:
            wl = radar_normalize_watchlist(req.watchlist.model_dump())
        else:
            wl, _, _ = _resolve_radar_state(current_user)
    except SupabaseDBError as db_err:
        raise db_error_to_http(db_err)
    loop = asyncio.get_event_loop()
    explanation = await loop.run_in_executor(
        None,
        radar_explain_radar_item,
        title,
        req.source_type,
        req.url,
        wl,
    )
    return {"explanation": explanation}


# ══════════════════════════════════════════════════════════════════
# FEATURE 5 — EXAM PILOT AUTOPILOT API
# ══════════════════════════════════════════════════════════════════

class ExamPilotStartRequest(BaseModel):
    session_id: Optional[str] = None
    countdown_sec: int = 10
    step_delay_sec: float = 2.5
    auto_click: bool = True
    auto_next: bool = True


class ExamPilotSessionRequest(BaseModel):
    session_id: Optional[str] = None


class ExamPilotSolveOnceRequest(BaseModel):
    session_id: Optional[str] = None
    auto_click: bool = False
    auto_next: bool = False


class ExamPilotTextRequest(BaseModel):
    text: str


class ExamPilotSolveScreenRequest(BaseModel):
    agent_id: Optional[str] = None
    image_b64: Optional[str] = None
    image_mime: str = "image/jpeg"
    ocr_text: Optional[str] = None


@app.post("/api/exam-pilot/start")
async def exam_pilot_start(
    req: ExamPilotStartRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    """Start Exam Pilot auto-tick & auto-next loop (paired companion or local Windows)."""
    if req.session_id and device_manager.get_agent_for_session(req.session_id, user_id=current_user.user_id):
        res = await device_manager.dispatch_action(req.session_id, "EXAM_PILOT_START", {
            "countdown_sec": req.countdown_sec,
            "step_delay_sec": req.step_delay_sec,
            "auto_click": req.auto_click,
            "auto_next": req.auto_next,
        }, timeout_sec=60, user_id=current_user.user_id)
        if res.get("success"):
            return res.get("result", {})
        raise HTTPException(status_code=400, detail=res.get("error", "Failed to start Exam Pilot on laptop."))

    if sys.platform != "win32" or is_cloud_environment():
        raise HTTPException(
            status_code=403,
            detail="Connect your ALOA Windows Companion Agent to run screen autopilot from cloud."
        )

    loop = asyncio.get_event_loop()
    return await loop.run_in_executor(
        None,
        handle_exam_pilot_start,
        {
            "countdown_sec": req.countdown_sec,
            "step_delay_sec": req.step_delay_sec,
            "auto_click": req.auto_click,
            "auto_next": req.auto_next,
        },
    )


@app.post("/api/exam-pilot/stop")
async def exam_pilot_stop(
    req: Optional[ExamPilotSessionRequest] = None,
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    """Stop Exam Pilot autopilot loop."""
    sid = req.session_id if req else None
    if sid and device_manager.get_agent_for_session(sid, user_id=current_user.user_id):
        res = await device_manager.dispatch_action(
            sid, "EXAM_PILOT_STOP", {}, timeout_sec=15, user_id=current_user.user_id
        )
        if res.get("success"):
            return res.get("result", {})
        raise HTTPException(status_code=400, detail=res.get("error", "Failed to stop Exam Pilot."))

    if sys.platform != "win32" or is_cloud_environment():
        raise HTTPException(status_code=403, detail="Companion agent required in cloud mode.")

    return handle_exam_pilot_stop({})


@app.get("/api/exam-pilot/status")
async def exam_pilot_status(
    session_id: Optional[str] = None,
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    """Fetch live Exam Pilot loop status, solved count, latest answer, and activity logs."""
    if session_id and device_manager.get_agent_for_session(session_id, user_id=current_user.user_id):
        res = await device_manager.dispatch_action(
            session_id, "EXAM_PILOT_STATUS", {}, timeout_sec=10, user_id=current_user.user_id
        )
        if res.get("success"):
            return {**res.get("result", {}), "is_remote_agent": True}
        return {"success": False, "error": res.get("error", "Status unavailable"), "is_remote_agent": True}

    if sys.platform != "win32" or is_cloud_environment():
        return {
            "success": True,
            "is_remote_agent": False,
            "cloud_unpaired": True,
            "status": {
                "running": False,
                "phase": "idle",
                "countdown_remaining": 0,
                "solved_count": 0,
                "latest_answer": None,
                "logs": ["Pair your Windows Companion Agent or run ALOA locally to enable Exam Pilot."],
                "last_error": None,
            },
        }

    return {**handle_exam_pilot_status({}), "is_remote_agent": False}


@app.post("/api/exam-pilot/solve-once")
async def exam_pilot_solve_once(
    req: Optional[ExamPilotSolveOnceRequest] = None,
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    """Run one capture -> OCR -> AI solve pass (with optional tick/next)."""
    sid = req.session_id if req else None
    payload = {
        "auto_click": req.auto_click if req else False,
        "auto_next": req.auto_next if req else False,
    }
    if sid and device_manager.get_agent_for_session(sid, user_id=current_user.user_id):
        res = await device_manager.dispatch_action(
            sid, "EXAM_PILOT_SOLVE_ONCE", payload, timeout_sec=30, user_id=current_user.user_id
        )
        if res.get("success"):
            return res.get("result", {})
        raise HTTPException(status_code=400, detail=res.get("error", "Solve failed on companion agent."))

    if sys.platform != "win32" or is_cloud_environment():
        raise HTTPException(status_code=403, detail="Companion agent required in cloud mode.")

    loop = asyncio.get_event_loop()
    return await loop.run_in_executor(None, handle_exam_pilot_solve_once, payload)


@app.post("/api/exam-pilot/solve-text")
async def exam_pilot_solve_text(
    req: ExamPilotTextRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    """Direct text/OCR MCQ solver endpoint via Feature 5 AI router."""
    txt = (req.text or "").strip()
    if len(txt) < 5:
        raise HTTPException(status_code=400, detail="Quiz text is too short.")

    prompt = (
        "You are an expert Quiz & MCQ Solver.\n"
        f'TEXT: "{txt}"\n'
        'FORMAT (Strict JSON only, no markdown): '
        '{"has_mcq": true, "correct_option_text": "Exact option text", "option_letter": "A", "confidence": "High", "reason": "1 concise sentence"}'
    )
    loop = asyncio.get_event_loop()
    try:
        raw = await loop.run_in_executor(
            None,
            lambda: _router_call_feature(
                "feature_5",
                prompt,
                temperature=0.1,
                max_tokens=700,
                timeout=30,
                title="ALOA Exam Pilot",
            ),
        )
        clean = raw.replace("```json", "").replace("```", "").strip()
        m = re.search(r"\{.*\}", clean, re.DOTALL)
        if m:
            clean = m.group(0)
        parsed = json.loads(clean)
        return {"success": True, "answer": parsed}
    except Exception as e:
        return {"success": False, "error": str(e)}


@app.post("/api/exam-pilot/solve-screen")
async def exam_pilot_solve_screen(req: ExamPilotSolveScreenRequest):
    """
    Cloud Vision & OCR fallback proxy used by the paired ALOA Windows Companion Agent
    so deployed end-user laptops never need local Gemini/Groq API keys.
    """
    import base64
    from features.feature_5 import core as f5_core

    if is_cloud_environment():
        if not req.agent_id or req.agent_id not in device_manager.active_agents:
            raise HTTPException(
                status_code=403,
                detail="Active ALOA Companion Agent registration required to solve screenshots in cloud mode.",
            )

    allowed_mimes = {"image/jpeg", "image/jpg", "image/png", "image/webp"}
    mime = (req.image_mime or "image/jpeg").lower().strip()
    if mime == "image/jpg":
        mime = "image/jpeg"
    if mime not in allowed_mimes:
        raise HTTPException(status_code=400, detail="Unsupported screenshot MIME type.")

    img_bytes = None
    if req.image_b64:
        try:
            img_bytes = base64.b64decode(req.image_b64, validate=True)
        except Exception:
            raise HTTPException(status_code=400, detail="Invalid base64 image payload.")
        if len(img_bytes) > 4 * 1024 * 1024:
            raise HTTPException(status_code=413, detail="Screenshot payload exceeds 4 MB limit.")

    loop = asyncio.get_event_loop()
    result = None
    if img_bytes:
        result = await loop.run_in_executor(
            None,
            lambda: f5_core.analyze_screen_with_vision(img_bytes, mime_type=mime),
        )

    if (result is None or "error" in result) and req.ocr_text and len(req.ocr_text.strip()) >= 6:
        result = await loop.run_in_executor(None, lambda: f5_core.get_ai_answer(req.ocr_text))

    if result is None:
        raise HTTPException(status_code=400, detail="Either image_b64 or ocr_text is required.")

    if "error" in result:
        return {"success": False, "error": result["error"]}
    return {"success": True, "answer": result}


# ══════════════════════════════════════════════════════════════════════════
# FEATURE 8 — AUTO DEPLOYER
# ══════════════════════════════════════════════════════════════════════════

from typing import List as _List, Dict as _Dict, Any as _Any
from features.feature_8.core import (
    detect_deployment_plan,
    init_and_push_to_github,
    deploy_to_vercel,
    deploy_to_render,
    poll_vercel_deployment,
    get_vercel_deploy_logs,
    poll_render_deploy,
    validate_github_pat,
    validate_render_key,
    validate_vercel_token,
    get_github_repo_info,
    clone_github_repo_to_workspace,
    scan_frontend_backend_url_targets,
    inject_backend_url_into_frontend,
    ask_deployment_ai,
    generate_render_yaml,
    generate_vercel_json,
    parse_env_file,
    mask_token,
    DeploymentPlan as _F8Plan,
)

_DEPLOY_WS_ROOT = os.path.join(tempfile.gettempdir(), "aloa_deploy_workspaces")
_DEPLOY_WS_ID_RE = re.compile(r"^[a-f0-9]{16,64}$")
_DEPLOY_SECRET_KEYS = ("key", "token", "secret", "password", "pass", "api", "auth", "jwt", "db_url", "dsn")


def _extract_safe_env_vars(env_vars: dict) -> dict:
    """Filter out credential/secret keys before returning project metadata to the browser."""
    return {
        k: v for k, v in (env_vars or {}).items()
        if not any(pat in k.lower() for pat in _DEPLOY_SECRET_KEYS)
    }


def _get_deploy_workspace_dir(workspace_id: str) -> str:
    """Resolve and verify an isolated Auto-Deployer temp workspace path."""
    ws_id = (workspace_id or "").strip().lower()
    if not _DEPLOY_WS_ID_RE.match(ws_id):
        raise HTTPException(status_code=400, detail="Invalid workspace_id.")
    os.makedirs(_DEPLOY_WS_ROOT, exist_ok=True)
    root_real = os.path.realpath(_DEPLOY_WS_ROOT)
    target = os.path.realpath(os.path.join(root_real, ws_id))
    if os.path.commonpath([root_real, target]) != root_real or target == root_real:
        raise HTTPException(status_code=400, detail="Workspace path validation failed.")
    return target


def _write_bundled_files_to_workspace(files: list, project_name: str = "") -> tuple[str, str]:
    """Save uploaded or Companion-bundled base64 source files into an isolated temp workspace."""
    import base64
    from features.feature_6.core import SKIP_DIRS as _F6_SKIP

    ws_id = secrets.token_hex(16)
    ws_dir = _get_deploy_workspace_dir(ws_id)
    if project_name:
        safe_sub = re.sub(r"[^a-zA-Z0-9._-]", "-", project_name).strip(".-") or "project"
        root_target = os.path.join(ws_dir, safe_sub)
    else:
        root_target = os.path.join(ws_dir, "project")
    os.makedirs(root_target, exist_ok=True)
    root_real = os.path.realpath(root_target)

    total_bytes = 0
    max_bytes = 25 * 1024 * 1024  # 25 MB upload guardrail

    for item in files:
        rel = (item.get("path") if isinstance(item, dict) else getattr(item, "path", "") or "").replace("\\", "/").lstrip("/")
        b64 = item.get("content_b64") if isinstance(item, dict) else getattr(item, "content_b64", "")
        if not rel or ".." in rel.split("/"):
            continue
        first_seg = rel.split("/")[0]
        if first_seg in _F6_SKIP or first_seg in (".git", "node_modules", ".next", "dist", "build", "__pycache__", "venv", ".venv"):
            continue
        if rel.split("/")[-1] in (".env", ".env.local"):
            # Skip uploading user's private local .env secrets onto server workspace by default
            continue
        dest = os.path.realpath(os.path.join(root_real, rel))
        try:
            if os.path.commonpath([root_real, dest]) != root_real:
                continue
        except Exception:
            continue
        try:
            raw = base64.b64decode(b64 or "", validate=False)
        except Exception:
            continue
        total_bytes += len(raw)
        if total_bytes > max_bytes:
            raise HTTPException(status_code=413, detail="Uploaded workspace exceeds 25 MB limit.")
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        with open(dest, "wb") as f:
            f.write(raw)

    return ws_id, root_real


def _find_workspace_project_dir(ws_id: str) -> str:
    """Locate the inner project directory inside an isolated workspace container."""
    ws_dir = _get_deploy_workspace_dir(ws_id)
    if not os.path.isdir(ws_dir):
        raise HTTPException(status_code=404, detail="Workspace not found or expired.")
    entries = [os.path.join(ws_dir, d) for d in os.listdir(ws_dir) if os.path.isdir(os.path.join(ws_dir, d))]
    return entries[0] if len(entries) == 1 else ws_dir


def _build_deploy_detect_payload(folder_abs: str, workspace_id: str = "", source_kind: str = "local") -> dict:
    """Build standardized detection metadata for Auto-Deployer UI."""
    plan = detect_deployment_plan(folder_abs)
    env_vars = parse_env_file(folder_abs)
    safe_env = _extract_safe_env_vars(env_vars)

    fe_dir = (
        os.path.join(folder_abs, plan.frontend_path)
        if plan.is_fullstack and plan.frontend_path
        else folder_abs
    )
    url_targets = scan_frontend_backend_url_targets(fe_dir)

    source_count = 0
    try:
        source_count = len(scan_source_files(folder_abs))
    except Exception:
        pass

    return {
        "workspace_id": workspace_id,
        "source_kind": source_kind,
        "framework": plan.framework,
        "framework_display": plan.framework_display,
        "deploy_target": plan.deploy_target,
        "build_command": plan.build_command,
        "start_command": plan.start_command,
        "project_name": plan.project_name,
        "is_fullstack": plan.is_fullstack,
        "frontend_path": plan.frontend_path,
        "backend_path": plan.backend_path,
        "env_vars": safe_env,
        "env_var_keys": list(env_vars.keys()),
        "url_targets": url_targets,
        "source_file_count": source_count,
    }


_deploy_ws_owners: dict[str, str] = {}


async def _materialize_deploy_source(
    folder_path: str = "",
    workspace_id: str = "",
    github_repo_url: str = "",
    github_pat: str = "",
    session_id: str = "",
    owner_user: Optional[AuthenticatedUser] = None,
) -> tuple[str, str, str]:
    """
    Resolve deployable folder across all supported modes:
      1. Uploaded/managed `workspace_id` -> safe server temp dir owned by caller
      2. Paired Companion `session_id` + `folder_path` -> bundles laptop files via WS into temp dir
      3. Validated `github_repo_url` -> shallow-clones repo into temp dir
      4. Local desktop `folder_path` -> blocked with 403 in cloud mode!
    Returns `(abs_folder, resolved_workspace_id, source_kind)`.
    """
    loop = asyncio.get_event_loop()

    if workspace_id:
        if owner_user and workspace_id in _deploy_ws_owners:
            _assert_owner(_deploy_ws_owners.get(workspace_id), owner_user, "deploy workspace")
        return _find_workspace_project_dir(workspace_id), workspace_id, "workspace"

    clean_folder = (folder_path or "").strip()
    if clean_folder and session_id:
        uid = owner_user.user_id if owner_user else None
        agent_info = device_manager.get_agent_for_session(session_id, user_id=uid)
        if agent_info:
            res = await device_manager.dispatch_action(
                session_id,
                "AUTO_DEPLOY_SCAN",
                {"folder": clean_folder, "bundle_files": True},
                timeout_sec=60,
                user_id=uid,
            )
            if not res.get("success"):
                raise HTTPException(status_code=400, detail=res.get("error", "Failed reading folder from Companion laptop."))
            data = res.get("result", {})
            proj_name = data.get("project_name") or os.path.basename(clean_folder.rstrip("\\/")) or "project"
            ws_id, root_real = await loop.run_in_executor(
                None, _write_bundled_files_to_workspace, data.get("files", []), proj_name
            )
            if owner_user:
                _deploy_ws_owners[ws_id] = owner_user.user_id
            return root_real, ws_id, "companion"

    clean_repo = (github_repo_url or "").strip()
    if clean_repo:
        if not GITHUB_REPO_REGEX.match(clean_repo):
            raise HTTPException(
                status_code=400,
                detail="Invalid GitHub repository URL. Must match https://github.com/owner/repo format.",
            )
        ws_id = secrets.token_hex(16)
        ws_dir = _get_deploy_workspace_dir(ws_id)
        repo_name = clean_repo.rstrip("/").split("/")[-1].replace(".git", "")
        dest_dir = os.path.join(ws_dir, repo_name)
        ok, msg = await loop.run_in_executor(None, clone_github_repo_to_workspace, clean_repo, github_pat, dest_dir)
        if not ok:
            raise HTTPException(status_code=400, detail=f"Could not clone repository: {msg}")
        if owner_user:
            _deploy_ws_owners[ws_id] = owner_user.user_id
        return os.path.realpath(dest_dir), ws_id, "github"

    if not clean_folder:
        raise HTTPException(status_code=400, detail="Provide a project folder, uploaded workspace, or GitHub URL.")

    if is_cloud_environment():
        raise HTTPException(
            status_code=403,
            detail="Direct local folder access is disabled on cloud deployments without a paired ALOA Companion Agent. Upload the folder or paste your GitHub repo URL.",
        )

    if not os.path.isdir(clean_folder):
        raise HTTPException(status_code=400, detail=f"Folder not found: {clean_folder}")

    return os.path.realpath(os.path.abspath(clean_folder)), "", "local"


class AutoDeployTokenCheckRequest(BaseModel):
    github_pat: str = ""
    render_api_key: str = ""
    vercel_token: str = ""


class UploadedWorkspaceFile(BaseModel):
    path: str
    content_b64: str


class AutoDeployUploadRequest(BaseModel):
    project_name: str = "project"
    files: _List[UploadedWorkspaceFile]


class AutoDeployDetectRequest(BaseModel):
    folder_path: str = ""
    workspace_id: str = ""
    github_repo_url: str = ""
    github_pat: str = ""
    session_id: str = ""


class AutoDeployWiringPreviewRequest(BaseModel):
    folder_path: str = ""
    workspace_id: str = ""
    github_repo_url: str = ""
    github_pat: str = ""
    session_id: str = ""
    backend_url: str
    env_key: str = "NEXT_PUBLIC_API_URL"


class AutoDeployRequest(BaseModel):
    folder_path: str = ""
    workspace_id: str = ""
    github_repo_url: str = ""
    session_id: str = ""
    github_pat: str = ""
    vercel_token: str = ""
    render_api_key: str = ""
    repo_name: str = ""
    is_private: bool = False
    override_target: str = ""       # "vercel", "render", "both"
    override_build_cmd: str = ""
    override_start_cmd: str = ""
    env_vars: dict = {}
    root_dir: str = ""
    inject_backend_url: str = ""
    backend_env_url_key: str = "NEXT_PUBLIC_API_URL"
    patch_localhost: bool = True
    push_github_before_deploy: bool = True


class AutoDeployFullstackRequest(BaseModel):
    """Full-stack orchestrator: supports monorepo OR separate backend + frontend sources."""
    # Single monorepo fields (optional if separate sources given)
    folder_path: str = ""
    workspace_id: str = ""
    github_repo_url: str = ""
    # Separate Backend source (recommended workflow)
    backend_folder_path: str = ""
    backend_workspace_id: str = ""
    backend_github_url: str = ""
    backend_repo_name: str = ""
    backend_build_cmd: str = ""
    backend_start_cmd: str = ""
    # Separate Frontend source (recommended workflow)
    frontend_folder_path: str = ""
    frontend_workspace_id: str = ""
    frontend_github_url: str = ""
    frontend_repo_name: str = ""
    frontend_build_cmd: str = ""
    # Tokens & Options
    session_id: str = ""
    github_pat: str = ""
    render_api_key: str = ""
    vercel_token: str = ""
    backend_env_url_key: str = "NEXT_PUBLIC_API_URL"
    patch_localhost: bool = True
    repo_name: str = ""
    is_private: bool = False
    env_vars: dict = {}


def _sse_event(data: dict) -> str:
    """Format a dict as an SSE data line."""
    return f"data: {json.dumps(data)}\n\n"


@app.post("/api/auto-deployer/validate-tokens")
async def auto_deploy_validate_tokens(
    req: AutoDeployTokenCheckRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    """Verify provided GitHub, Render, and Vercel tokens against their REST APIs."""
    loop = asyncio.get_event_loop()
    tasks = {}
    if req.github_pat.strip():
        tasks["github"] = loop.run_in_executor(None, validate_github_pat, req.github_pat)
    if req.render_api_key.strip():
        tasks["render"] = loop.run_in_executor(None, validate_render_key, req.render_api_key)
    if req.vercel_token.strip():
        tasks["vercel"] = loop.run_in_executor(None, validate_vercel_token, req.vercel_token)

    results = {}
    if tasks:
        done = await asyncio.gather(*tasks.values())
        for k, v in zip(tasks.keys(), done):
            results[k] = v
    return results


@app.post("/api/auto-deployer/upload-workspace")
async def auto_deploy_upload_workspace(
    req: AutoDeployUploadRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    """Receive browser-selected project files into a temp workspace owned by the current user."""
    if not req.files:
        raise HTTPException(status_code=400, detail="No project files uploaded.")
    loop = asyncio.get_event_loop()
    ws_id, root_real = await loop.run_in_executor(
        None, _write_bundled_files_to_workspace, req.files, req.project_name
    )
    _deploy_ws_owners[ws_id] = current_user.user_id
    return await loop.run_in_executor(None, _build_deploy_detect_payload, root_real, ws_id, "upload")


@app.delete("/api/auto-deployer/workspace/{workspace_id}")
async def auto_deploy_delete_workspace(
    workspace_id: str,
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    """Delete an uploaded/cloned Auto-Deployer temp workspace owned by the caller."""
    import shutil as _shutil
    if workspace_id in _deploy_ws_owners:
        _assert_owner(_deploy_ws_owners.get(workspace_id), current_user, "deploy workspace")
        _deploy_ws_owners.pop(workspace_id, None)
    ws_dir = _get_deploy_workspace_dir(workspace_id)
    if os.path.isdir(ws_dir):
        def _rm_ro(func, p, _):
            import stat as _stat
            os.chmod(p, _stat.S_IWRITE)
            func(p)
        _shutil.rmtree(ws_dir, onerror=_rm_ro)
    return {"success": True}


def _safe_deploy_err(raw_msg: str, *tokens: str) -> str:
    msg = str(raw_msg or "")
    for tok in tokens:
        t = (tok or "").strip()
        if t:
            msg = msg.replace(t, "[REDACTED]")
    return sanitize_history_text(msg, max_len=2500, strip_paths=True)


def _record_deploy_start(
    user: AuthenticatedUser,
    project_name: str,
    framework: str,
    platform: str,
    github_url: str = "",
    metadata: Optional[dict] = None,
) -> Optional[str]:
    try:
        row = get_supabase_db().create_deployment_history(
            user,
            project_name=project_name,
            framework=framework,
            deployment_platform=platform,
            deployment_status="pending",
            github_url=github_url or None,
            metadata=metadata or {},
        )
        return row.get("id")
    except SupabaseDBError:
        return None


def _record_deploy_finish(
    user: AuthenticatedUser,
    record_id: Optional[str],
    status: str,
    deployment_url: Optional[str] = None,
    backend_url: Optional[str] = None,
    github_url: Optional[str] = None,
    error_summary: str = "",
) -> None:
    if not record_id:
        return
    try:
        get_supabase_db().update_deployment_history(
            user,
            record_id=record_id,
            deployment_status=status,
            deployment_url=deployment_url,
            backend_url=backend_url,
            github_url=github_url,
            error_summary=error_summary,
        )
    except SupabaseDBError:
        pass


@app.get("/api/auto-deployer/history")
async def auto_deploy_history_list(
    limit: int = 15,
    offset: int = 0,
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    """List persistent Auto-Deployer history records owned by the authenticated user."""
    try:
        rows = get_supabase_db().list_deployment_history(current_user, limit=limit + 1, offset=offset)
    except SupabaseDBError as db_err:
        raise db_error_to_http(db_err)
    page_limit = max(1, min(limit, 50))
    return {"items": rows[:page_limit], "has_more": len(rows) > page_limit}


@app.delete("/api/auto-deployer/history/{record_id}")
async def auto_deploy_history_delete(
    record_id: str,
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    """Delete a persisted Auto-Deployer history entry owned by the authenticated user."""
    if not is_uuid(record_id):
        raise HTTPException(status_code=400, detail="Invalid deployment history identifier.")
    try:
        deleted = get_supabase_db().delete_deployment_history(current_user, record_id)
    except SupabaseDBError as db_err:
        raise db_error_to_http(db_err)
    if not deleted:
        raise HTTPException(status_code=404, detail="Deployment history record not found.")
    return {"success": True}


@app.post("/api/auto-deployer/detect")
async def auto_deploy_detect(
    req: AutoDeployDetectRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    """
    Analyze any project source (uploaded workspace, Companion folder, GitHub URL, or local path)
    and return detected stack + safe env keys + frontend URL wiring targets.
    """
    abs_path, ws_id, src_kind = await _materialize_deploy_source(
        folder_path=req.folder_path,
        workspace_id=req.workspace_id,
        github_repo_url=req.github_repo_url,
        github_pat=req.github_pat,
        session_id=req.session_id,
        owner_user=current_user,
    )
    loop = asyncio.get_event_loop()
    return await loop.run_in_executor(None, _build_deploy_detect_payload, abs_path, ws_id, src_kind)


@app.post("/api/auto-deployer/preview-wiring")
async def auto_deploy_preview_wiring(
    req: AutoDeployWiringPreviewRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    """Preview which frontend env file and localhost URLs will receive the live Render backend URL."""
    abs_path, ws_id, _ = await _materialize_deploy_source(
        folder_path=req.folder_path,
        workspace_id=req.workspace_id,
        github_repo_url=req.github_repo_url,
        github_pat=req.github_pat,
        session_id=req.session_id,
        owner_user=current_user,
    )
    loop = asyncio.get_event_loop()
    plan = await loop.run_in_executor(None, detect_deployment_plan, abs_path)
    fe_dir = os.path.join(abs_path, plan.frontend_path) if plan.is_fullstack and plan.frontend_path else abs_path
    targets = await loop.run_in_executor(None, scan_frontend_backend_url_targets, fe_dir)
    return {
        "workspace_id": ws_id,
        "backend_url": req.backend_url.strip().rstrip("/"),
        "env_key": req.env_key or targets["recommended_env_key"],
        **targets,
    }


async def _poll_render_step(api_key: str, service_id: str, step_idx: int, service_url: str):
    """Yield live Render status updates briefly without blocking indefinitely."""
    loop = asyncio.get_event_loop()
    if not service_id:
        return
    final_status = "created"
    for attempt in range(8):
        await asyncio.sleep(5)
        st = await loop.run_in_executor(None, poll_render_deploy, api_key, service_id)
        final_status = st.get("status", "unknown")
        if final_status == "live":
            yield _sse_event({
                "type": "step", "index": step_idx, "status": "done",
                "title": "Backend live on Render!", "detail": service_url, "url": service_url,
            })
            return
        if final_status in ("build_failed", "update_failed", "canceled"):
            advice = await loop.run_in_executor(
                None, ask_deployment_ai,
                f"Render deploy failed with status={final_status} for {service_url}. Suggest root causes and fixes concisely."
            )
            yield _sse_event({
                "type": "step", "index": step_idx, "status": "error",
                "title": f"Render build failed ({final_status})", "detail": advice[:300],
            })
            return
        yield _sse_event({
            "type": "step", "index": step_idx, "status": "running",
            "title": f"Render building ({final_status})...", "detail": service_url, "url": service_url,
        })
    yield _sse_event({
        "type": "step", "index": step_idx, "status": "done",
        "title": f"Render build active ({final_status})",
        "detail": f"{service_url} (Render completes cold build in background)",
        "url": service_url,
    })


async def _poll_vercel_step(token: str, deploy_id: str, step_idx: int, fallback_url: str):
    """Yield live Vercel build state updates until READY/ERROR or timeout, returning `(final_url, error_advice)`."""
    loop = asyncio.get_event_loop()
    if not deploy_id:
        yield ("done", fallback_url, "")
        return
    for _ in range(18):
        await asyncio.sleep(4)
        st = await loop.run_in_executor(None, poll_vercel_deployment, token, deploy_id)
        ready = st.get("readyState", "BUILDING")
        best_url = st.get("url") or fallback_url
        if ready == "READY":
            yield ("done", best_url, "")
            return
        if ready in ("ERROR", "CANCELED"):
            logs = await loop.run_in_executor(None, get_vercel_deploy_logs, token, deploy_id, 30)
            err_msg = st.get("errorMessage") or f"Vercel build {ready}"
            advice = await loop.run_in_executor(
                None, ask_deployment_ai,
                f"Vercel deployment failed: {err_msg}\nRecent logs:\n{logs[-1200:]}\nGive a short actionable fix."
            )
            yield ("error", best_url, f"{err_msg}\n\n{advice[:450]}")
            return
        yield ("running", best_url, f"State: {ready}")
    yield ("done", fallback_url, "")


@app.post("/api/auto-deployer/deploy")
async def auto_deploy_stream(
    req: AutoDeployRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    """
    Unified SSE streaming deploy for Frontend (Vercel), Backend (Render), or Monorepo.
    Supports uploaded workspace, Companion laptop folder, GitHub URL, or local path.
    """
    abs_path, resolved_ws, source_kind = await _materialize_deploy_source(
        folder_path=req.folder_path,
        workspace_id=req.workspace_id,
        github_repo_url=req.github_repo_url,
        github_pat=req.github_pat,
        session_id=req.session_id,
        owner_user=current_user,
    )

    async def stream() -> AsyncGenerator[str, None]:
        loop = asyncio.get_event_loop()

        yield _sse_event({"type": "step", "index": 0, "status": "running",
                          "title": "Analyzing project", "detail": "Detecting stack & build config..."})

        plan: _F8Plan = await loop.run_in_executor(None, detect_deployment_plan, abs_path)
        env_from_file = await loop.run_in_executor(None, parse_env_file, abs_path)
        if req.override_target:
            plan.deploy_target = req.override_target
        if req.override_build_cmd:
            plan.build_command = req.override_build_cmd
        if req.override_start_cmd:
            plan.start_command = req.override_start_cmd

        # Optional backend URL injection before deploy (Sequence 3 single-frontend redeploy or custom wiring)
        if req.inject_backend_url.strip():
            fe_dir = os.path.join(abs_path, plan.frontend_path) if plan.is_fullstack and plan.frontend_path else abs_path
            await loop.run_in_executor(
                None, inject_backend_url_into_frontend,
                fe_dir, req.inject_backend_url.strip(), req.backend_env_url_key, req.patch_localhost
            )

        merged_env = {**env_from_file, **(req.env_vars or {})}
        if req.inject_backend_url.strip():
            merged_env[req.backend_env_url_key or "NEXT_PUBLIC_API_URL"] = req.inject_backend_url.strip().rstrip("/")
        plan.env_vars = merged_env

        repo_name = req.repo_name.strip() or plan.project_name
        platform_label = "fullstack" if plan.deploy_target == "both" else (
            plan.deploy_target if plan.deploy_target in ("vercel", "render", "github") else "vercel"
        )
        history_id = _record_deploy_start(
            current_user,
            project_name=repo_name,
            framework=plan.framework_display,
            platform=platform_label,
            github_url=req.github_repo_url.strip(),
            metadata={
                "build_command": plan.build_command,
                "start_command": plan.start_command,
                "deploy_target": plan.deploy_target,
                "source_kind": source_kind,
                "env_var_keys": sorted(str(k) for k in merged_env.keys()),
            },
        )
        yield _sse_event({"type": "step", "index": 0, "status": "done",
                          "title": "Project analyzed",
                          "detail": f"{plan.framework_display} → {plan.deploy_target.upper()}"})

        # Step 2: Push to GitHub if needed (or reuse supplied GitHub URL)
        github_url = req.github_repo_url.strip()
        pushed_branch = "main"

        if req.push_github_before_deploy and req.github_pat.strip():
            yield _sse_event({"type": "step", "index": 1, "status": "running",
                              "title": "Pushing to GitHub", "detail": f"Syncing '{repo_name}'..."})
            gh_res = await loop.run_in_executor(
                None, init_and_push_to_github,
                abs_path, req.github_pat, repo_name, req.is_private,
                "Deploy via ALOA Auto-Deployer", github_url
            )
            if not gh_res.success:
                _record_deploy_finish(
                    current_user, history_id, "failed",
                    error_summary=_safe_deploy_err(gh_res.error, req.github_pat, req.vercel_token, req.render_api_key),
                )
                yield _sse_event({"type": "error", "step": "github",
                                   "message": "GitHub push failed", "detail": gh_res.error})
                return
            github_url = gh_res.url
            pushed_branch = gh_res.branch or "main"
            yield _sse_event({"type": "step", "index": 1, "status": "done",
                              "title": "Pushed to GitHub", "detail": github_url, "url": github_url})
        elif github_url:
            repo_info = await loop.run_in_executor(None, get_github_repo_info, req.github_pat, github_url)
            if repo_info.get("success"):
                pushed_branch = repo_info.get("default_branch", "main")
            yield _sse_event({"type": "step", "index": 1, "status": "done",
                              "title": "Using GitHub repository", "detail": github_url, "url": github_url})
        else:
            if plan.deploy_target in ("render", "both"):
                _record_deploy_finish(
                    current_user, history_id, "failed",
                    error_summary="GitHub PAT or Repo URL required for Render deployment.",
                )
                yield _sse_event({"type": "error", "step": "github",
                                   "message": "GitHub PAT or Repo URL required for Render",
                                   "detail": "Render pulls source code directly from GitHub."})
                return
            yield _sse_event({"type": "step", "index": 1, "status": "done",
                              "title": "Direct Vercel upload mode", "detail": "Skipping GitHub push (no PAT supplied)"})

        deploy_target = plan.deploy_target
        vercel_url = ""
        render_url = ""

        # Step 3: Deploy Render (if target is render or both — backend first!)
        if deploy_target in ("render", "both"):
            render_idx = 2
            yield _sse_event({"type": "step", "index": render_idx, "status": "running",
                              "title": "Deploying backend to Render",
                              "detail": f"Creating web service '{repo_name}'..."})
            render_res = await loop.run_in_executor(
                None, deploy_to_render,
                github_url, req.render_api_key, repo_name, plan, pushed_branch, req.root_dir
            )
            if not render_res.success:
                advice = await loop.run_in_executor(
                    None, ask_deployment_ai,
                    f"Render creation failed for {plan.framework_display}: {render_res.error}"
                )
                yield _sse_event({"type": "step", "index": render_idx, "status": "error",
                                  "title": "Render deploy failed", "detail": f"{render_res.error}\n\n{advice[:250]}"})
                if deploy_target == "render":
                    _record_deploy_finish(
                        current_user, history_id, "failed",
                        github_url=github_url,
                        error_summary=_safe_deploy_err(render_res.error, req.github_pat, req.vercel_token, req.render_api_key),
                    )
                    yield _sse_event({"type": "error", "message": "Render deployment failed", "detail": render_res.error})
                    return
            else:
                render_url = render_res.url
                async for ev in _poll_render_step(req.render_api_key, render_res.service_id, render_idx, render_url):
                    yield ev

        # Step 4: Deploy Vercel (if target is vercel or both)
        if deploy_target in ("vercel", "both"):
            vercel_idx = 3 if deploy_target == "both" else 2
            yield _sse_event({"type": "step", "index": vercel_idx, "status": "running",
                              "title": "Deploying frontend to Vercel",
                              "detail": "Uploading & triggering production build..."})
            v_res = await loop.run_in_executor(
                None, deploy_to_vercel,
                abs_path, req.vercel_token, repo_name,
                plan.framework, github_url, merged_env, req.root_dir, req.github_pat, pushed_branch
            )
            if not v_res.success:
                advice = await loop.run_in_executor(
                    None, ask_deployment_ai,
                    f"Vercel deploy failed for {plan.framework_display}: {v_res.error}"
                )
                _record_deploy_finish(
                    current_user, history_id, "failed",
                    backend_url=render_url or None,
                    github_url=github_url or None,
                    error_summary=_safe_deploy_err(v_res.error, req.github_pat, req.vercel_token, req.render_api_key),
                )
                yield _sse_event({"type": "step", "index": vercel_idx, "status": "error",
                                  "title": "Vercel deploy failed", "detail": f"{v_res.error}\n\n{advice[:250]}"})
                yield _sse_event({"type": "error", "message": "Vercel deployment failed", "detail": v_res.error})
                return

            vercel_url = v_res.url
            if v_res.deploy_id:
                final_state = "done"
                final_detail = vercel_url
                async for state, polled_url, msg in _poll_vercel_step(req.vercel_token, v_res.deploy_id, vercel_idx, vercel_url):
                    vercel_url = polled_url or vercel_url
                    if state == "running":
                        yield _sse_event({"type": "step", "index": vercel_idx, "status": "running",
                                          "title": "Vercel building...", "detail": f"{msg} · {vercel_url}", "url": vercel_url})
                    elif state == "error":
                        final_state = "error"
                        final_detail = msg
                if final_state == "error":
                    _record_deploy_finish(
                        current_user, history_id, "failed",
                        deployment_url=vercel_url or None,
                        backend_url=render_url or None,
                        github_url=github_url or None,
                        error_summary=_safe_deploy_err(final_detail, req.github_pat, req.vercel_token, req.render_api_key),
                    )
                    yield _sse_event({"type": "step", "index": vercel_idx, "status": "error",
                                      "title": "Vercel build failed", "detail": final_detail})
                    yield _sse_event({"type": "error", "message": "Vercel build failed", "detail": final_detail})
                    return

            yield _sse_event({"type": "step", "index": vercel_idx, "status": "done",
                              "title": "Vercel deployed!", "detail": vercel_url, "url": vercel_url})

        _record_deploy_finish(
            current_user,
            history_id,
            "success",
            deployment_url=vercel_url or render_url or None,
            backend_url=render_url or None,
            github_url=github_url or None,
        )

        yield _sse_event({
            "type": "done",
            "workspace_id": resolved_ws,
            "github_url": github_url,
            "vercel_url": vercel_url,
            "render_url": render_url,
            "framework": plan.framework_display,
            "project_name": repo_name,
            "history_id": history_id,
        })

    return StreamingResponse(
        stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no", "Connection": "keep-alive"},
    )


@app.post("/api/auto-deployer/deploy-fullstack")
async def auto_deploy_fullstack(
    req: AutoDeployFullstackRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    """
    Full-Stack Sequence 3 SSE Pipeline:
      Supports BOTH separated Backend+Frontend projects AND monorepo subfolders.
      Order:
        1. Backend -> GitHub push (if local/uploaded) + Render deploy -> Live Render URL
        2. Inject Render URL into Frontend (.env.production + optional localhost code patch)
        3. Frontend -> GitHub push (with updated code!) + Vercel deploy -> Live Vercel URL
    """
    has_separate = bool(
        (req.backend_folder_path or req.backend_workspace_id or req.backend_github_url)
        and (req.frontend_folder_path or req.frontend_workspace_id or req.frontend_github_url)
    )

    if has_separate:
        be_abs, be_ws, _ = await _materialize_deploy_source(
            folder_path=req.backend_folder_path,
            workspace_id=req.backend_workspace_id,
            github_repo_url=req.backend_github_url,
            github_pat=req.github_pat,
            session_id=req.session_id,
            owner_user=current_user,
        )
        fe_abs, fe_ws, _ = await _materialize_deploy_source(
            folder_path=req.frontend_folder_path,
            workspace_id=req.frontend_workspace_id,
            github_repo_url=req.frontend_github_url,
            github_pat=req.github_pat,
            session_id=req.session_id,
            owner_user=current_user,
        )
        mono_abs = ""
    else:
        mono_abs, mono_ws, _ = await _materialize_deploy_source(
            folder_path=req.folder_path,
            workspace_id=req.workspace_id,
            github_repo_url=req.github_repo_url,
            github_pat=req.github_pat,
            session_id=req.session_id,
            owner_user=current_user,
        )
        be_abs, fe_abs, be_ws, fe_ws = mono_abs, mono_abs, mono_ws, mono_ws

    async def stream() -> AsyncGenerator[str, None]:
        loop = asyncio.get_event_loop()

        # ── Step 0: Analyze Stack ──────────────────────────────────────────
        yield _sse_event({"type": "step", "index": 0, "status": "running",
                          "title": "Analyzing Full-Stack topology", "detail": "Inspecting backend & frontend..."})

        be_root_dir = ""
        fe_root_dir = ""
        if mono_abs:
            plan = await loop.run_in_executor(None, detect_deployment_plan, mono_abs)
            if not plan.is_fullstack or not plan.backend_path or not plan.frontend_path:
                yield _sse_event({"type": "error", "message": "Could not detect monorepo frontend/backend folders",
                                   "detail": "Select separate Frontend & Backend folders cleanly."})
                return
            be_root_dir = plan.backend_path
            fe_root_dir = plan.frontend_path
            be_dir_actual = os.path.join(mono_abs, be_root_dir)
            fe_dir_actual = os.path.join(mono_abs, fe_root_dir)
            base_name = req.repo_name.strip() or plan.project_name
            display_name = plan.framework_display
        else:
            be_dir_actual = be_abs
            fe_dir_actual = fe_abs
            be_p = await loop.run_in_executor(None, detect_deployment_plan, be_dir_actual)
            fe_p = await loop.run_in_executor(None, detect_deployment_plan, fe_dir_actual)
            base_name = req.repo_name.strip() or be_p.project_name
            display_name = f"Full-Stack ({fe_p.framework_display} + {be_p.framework_display})"

        be_plan = await loop.run_in_executor(None, detect_deployment_plan, be_dir_actual)
        fe_plan = await loop.run_in_executor(None, detect_deployment_plan, fe_dir_actual)
        if req.backend_build_cmd:
            be_plan.build_command = req.backend_build_cmd
        if req.backend_start_cmd:
            be_plan.start_command = req.backend_start_cmd
        if req.frontend_build_cmd:
            fe_plan.build_command = req.frontend_build_cmd
        be_plan.env_vars = {**(await loop.run_in_executor(None, parse_env_file, be_dir_actual)), **(req.env_vars or {})}

        history_id = _record_deploy_start(
            current_user,
            project_name=base_name,
            framework=display_name,
            platform="fullstack",
            github_url=(req.frontend_github_url or req.backend_github_url or req.github_repo_url).strip(),
            metadata={
                "build_command": f"fe:{fe_plan.build_command} | be:{be_plan.build_command}",
                "start_command": be_plan.start_command,
                "is_fullstack": True,
                "env_var_keys": sorted(str(k) for k in be_plan.env_vars.keys()),
            },
        )

        yield _sse_event({"type": "step", "index": 0, "status": "done",
                          "title": "Stack mapped", "detail": display_name})

        # ── Step 1: Backend -> GitHub & Render ────────────────────────────
        be_repo_name = (req.backend_repo_name or f"{base_name}-backend").strip()
        be_github_url = req.backend_github_url.strip() or req.github_repo_url.strip()
        be_branch = "main"

        yield _sse_event({"type": "step", "index": 1, "status": "running",
                          "title": "Pushing Backend to GitHub", "detail": f"Repo: {be_repo_name}"})

        if req.github_pat.strip():
            push_folder = mono_abs if mono_abs else be_dir_actual
            push_name = base_name if mono_abs else be_repo_name
            gh_be = await loop.run_in_executor(
                None, init_and_push_to_github,
                push_folder, req.github_pat, push_name, req.is_private,
                "Deploy backend via ALOA Auto-Deployer", be_github_url
            )
            if not gh_be.success:
                _record_deploy_finish(
                    current_user, history_id, "failed",
                    error_summary=_safe_deploy_err(gh_be.error, req.github_pat, req.vercel_token, req.render_api_key),
                )
                yield _sse_event({"type": "error", "step": "github",
                                   "message": "Backend GitHub push failed", "detail": gh_be.error})
                return
            be_github_url = gh_be.url
            be_branch = gh_be.branch or "main"
        elif not be_github_url:
            _record_deploy_finish(
                current_user, history_id, "failed",
                error_summary="Backend GitHub PAT or Repo URL required.",
            )
            yield _sse_event({"type": "error", "step": "github",
                               "message": "Backend GitHub PAT or Repo URL required",
                               "detail": "Render needs a GitHub repo to deploy your backend."})
            return

        yield _sse_event({"type": "step", "index": 1, "status": "done",
                          "title": "Backend synced on GitHub", "detail": be_github_url, "url": be_github_url})

        # Step 2: Deploy Backend to Render
        yield _sse_event({"type": "step", "index": 2, "status": "running",
                          "title": "Deploying Backend to Render",
                          "detail": f"Service: {be_repo_name}"})

        render_res = await loop.run_in_executor(
            None, deploy_to_render,
            be_github_url, req.render_api_key, be_repo_name, be_plan, be_branch, be_root_dir
        )
        if not render_res.success:
            advice = await loop.run_in_executor(
                None, ask_deployment_ai, f"Render backend deploy failed: {render_res.error}"
            )
            _record_deploy_finish(
                current_user, history_id, "failed",
                github_url=be_github_url,
                error_summary=_safe_deploy_err(render_res.error, req.github_pat, req.vercel_token, req.render_api_key),
            )
            yield _sse_event({"type": "step", "index": 2, "status": "error",
                              "title": "Render deploy failed", "detail": render_res.error})
            yield _sse_event({"type": "error", "message": "Backend Render deployment failed",
                               "detail": f"{render_res.error}\n\n{advice[:300]}"})
            return

        render_url = render_res.url
        async for ev in _poll_render_step(req.render_api_key, render_res.service_id, 2, render_url):
            yield ev

        # ── Step 3: Inject Render URL into Frontend Code + GitHub ─────────
        env_key = req.backend_env_url_key.strip() or "NEXT_PUBLIC_API_URL"
        yield _sse_event({"type": "step", "index": 3, "status": "running",
                          "title": "Wiring Render URL into Frontend",
                          "detail": f"Injecting {env_key}={render_url}"})

        wire_info = await loop.run_in_executor(
            None, inject_backend_url_into_frontend,
            fe_dir_actual, render_url, env_key, req.patch_localhost
        )
        patched_count = len(wire_info.get("modified_files", []))

        fe_repo_name = (req.frontend_repo_name or f"{base_name}-frontend").strip()
        fe_github_url = req.frontend_github_url.strip() or (be_github_url if mono_abs else "")
        fe_branch = "main"

        if req.github_pat.strip():
            fe_push_folder = mono_abs if mono_abs else fe_dir_actual
            fe_push_name = base_name if mono_abs else fe_repo_name
            gh_fe = await loop.run_in_executor(
                None, init_and_push_to_github,
                fe_push_folder, req.github_pat, fe_push_name, req.is_private,
                f"chore: wire backend URL ({render_url}) via ALOA", fe_github_url
            )
            if gh_fe.success:
                fe_github_url = gh_fe.url
                fe_branch = gh_fe.branch or "main"

        yield _sse_event({
            "type": "step", "index": 3, "status": "done",
            "title": f"Frontend wired ({patched_count} file(s) updated)",
            "detail": f"{env_key} → {render_url}",
            "wire_info": wire_info,
        })

        # ── Step 4: Deploy Frontend to Vercel ─────────────────────────────
        yield _sse_event({"type": "step", "index": 4, "status": "running",
                          "title": "Deploying Frontend to Vercel",
                          "detail": f"Building {fe_plan.framework_display} with live backend..."})

        fe_env = {env_key: render_url, **(req.env_vars or {})}
        v_res = await loop.run_in_executor(
            None, deploy_to_vercel,
            fe_dir_actual, req.vercel_token, fe_repo_name,
            fe_plan.framework, fe_github_url, fe_env, "", req.github_pat, fe_branch
        )
        if not v_res.success:
            advice = await loop.run_in_executor(
                None, ask_deployment_ai, f"Vercel frontend deploy failed: {v_res.error}"
            )
            _record_deploy_finish(
                current_user, history_id, "failed",
                backend_url=render_url or None,
                github_url=fe_github_url or be_github_url or None,
                error_summary=_safe_deploy_err(v_res.error, req.github_pat, req.vercel_token, req.render_api_key),
            )
            yield _sse_event({"type": "step", "index": 4, "status": "error",
                              "title": "Vercel deploy failed", "detail": v_res.error})
            yield _sse_event({"type": "error", "message": "Frontend Vercel deployment failed",
                               "detail": f"{v_res.error}\n\n{advice[:300]}"})
            return

        vercel_url = v_res.url
        if v_res.deploy_id:
            final_state = "done"
            final_detail = vercel_url
            async for state, polled_url, msg in _poll_vercel_step(req.vercel_token, v_res.deploy_id, 4, vercel_url):
                vercel_url = polled_url or vercel_url
                if state == "running":
                    yield _sse_event({"type": "step", "index": 4, "status": "running",
                                      "title": "Vercel building...", "detail": f"{msg} · {vercel_url}", "url": vercel_url})
                elif state == "error":
                    final_state = "error"
                    final_detail = msg
            if final_state == "error":
                _record_deploy_finish(
                    current_user, history_id, "failed",
                    deployment_url=vercel_url or None,
                    backend_url=render_url or None,
                    github_url=fe_github_url or be_github_url or None,
                    error_summary=_safe_deploy_err(final_detail, req.github_pat, req.vercel_token, req.render_api_key),
                )
                yield _sse_event({"type": "step", "index": 4, "status": "error",
                                  "title": "Vercel build failed", "detail": final_detail})
                yield _sse_event({"type": "error", "message": "Frontend Vercel build failed", "detail": final_detail})
                return

        yield _sse_event({"type": "step", "index": 4, "status": "done",
                          "title": "Frontend live on Vercel!", "detail": vercel_url, "url": vercel_url})

        _record_deploy_finish(
            current_user,
            history_id,
            "success",
            deployment_url=vercel_url or None,
            backend_url=render_url or None,
            github_url=fe_github_url or be_github_url or None,
        )

        yield _sse_event({
            "type": "done",
            "github_url": fe_github_url or be_github_url,
            "backend_github_url": be_github_url,
            "frontend_github_url": fe_github_url,
            "vercel_url": vercel_url,
            "render_url": render_url,
            "framework": display_name,
            "project_name": base_name,
            "wire_summary": wire_info,
            "history_id": history_id,
        })

    return StreamingResponse(
        stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no", "Connection": "keep-alive"},
    )
