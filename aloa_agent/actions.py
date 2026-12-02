"""
ALOA V3 Companion Agent — Local Actions Engine
Executes approved system operations directly on the user's Windows laptop.
Never executes arbitrary shell strings. Uses parameterized command arrays.
"""

import os
import sys
import re
import time
import psutil
import subprocess
import shutil
from typing import Callable, Dict, Any, List, Optional, Tuple

NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
DETACHED = getattr(subprocess, "DETACHED_PROCESS", 0)

# Canonical Winget IDs for common apps so friendly names don't fail or match wrong packages
WINGET_KNOWN_IDS: Dict[str, Tuple[str, Optional[str]]] = {
    "spotify": ("Spotify.Spotify", None),
    "vs code": ("Microsoft.VisualStudioCode", None),
    "vscode": ("Microsoft.VisualStudioCode", None),
    "visual studio code": ("Microsoft.VisualStudioCode", None),
    "microsoft visual studio code": ("Microsoft.VisualStudioCode", None),
    "chrome": ("Google.Chrome", None),
    "google chrome": ("Google.Chrome", None),
    "vlc": ("VideoLAN.VLC", None),
    "vlc media player": ("VideoLAN.VLC", None),
    "whatsapp": ("9NKSQGP7F2NH", "msstore"),
    "whatsapp desktop": ("9NKSQGP7F2NH", "msstore"),
    "instagram": ("9NBLGGH5L9XT", "msstore"),
    "discord": ("Discord.Discord", None),
    "slack": ("SlackTechnologies.Slack", None),
    "zoom": ("Zoom.Zoom", None),
    "telegram": ("Telegram.TelegramDesktop", None),
    "telegram desktop": ("Telegram.TelegramDesktop", None),
    "notepad++": ("Notepad++.Notepad++", None),
    "7zip": ("7zip.7zip", None),
    "7-zip": ("7zip.7zip", None),
    "winrar": ("RARLab.WinRAR", None),
    "git": ("Git.Git", None),
    "python": ("Python.Python.3.12", None),
    "node": ("OpenJS.NodeJS.LTS", None),
    "nodejs": ("OpenJS.NodeJS.LTS", None),
    "node.js": ("OpenJS.NodeJS.LTS", None),
    "postman": ("Postman.Postman", None),
    "obs": ("OBSProject.OBSStudio", None),
    "obs studio": ("OBSProject.OBSStudio", None),
    "steam": ("Valve.Steam", None),
    "firefox": ("Mozilla.Firefox", None),
    "mozilla firefox": ("Mozilla.Firefox", None),
    "brave": ("Brave.Brave", None),
    "cursor": ("Anysphere.Cursor", None),
    "cursor ai": ("Anysphere.Cursor", None),
    "figma": ("Figma.Figma", None),
    "notion": ("Notion.Notion", None),
}

WINGET_RC_NO_PACKAGE = -1978335212          # 0x8A150014: No package found matching input criteria
WINGET_RC_MULTIPLE = -1978335210            # 0x8A150016: Multiple packages found
WINGET_RC_ALREADY_INSTALLED = {-1978335189, -1978335135}  # No applicable upgrade / already installed

APP_ALIASES = {
    "code": "code",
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
    "vlc": "vlc",
    "calc": "calc",
    "calculator": "calc",
    "paint": "mspaint",
}


def sanitize_id(app_id: str) -> str:
    """Validate and clean winget package ID."""
    clean = app_id.strip()
    if not re.match(r"^[A-Za-z0-9_\.\-]{2,100}$", clean):
        raise ValueError(f"Invalid application package ID: {clean}")
    return clean


def sanitize_app_query(app_name: str) -> str:
    """Validate a human-friendly application name (allows spaces and '+') against injection."""
    clean = " ".join((app_name or "").strip().split())
    if not clean or ".." in clean or not re.match(r"^[A-Za-z0-9 _\.\+\-]{1,100}$", clean):
        raise ValueError(f"Invalid application name: {app_name}")
    return clean


def _looks_like_winget_id(val: str) -> bool:
    """True when `val` matches Publisher.Package or an alphanumeric Microsoft Store ID."""
    v = (val or "").strip()
    if not v or " " in v:
        return False
    if "." in v and re.match(r"^[A-Za-z0-9_\-]+\.[A-Za-z0-9_\.\-]+$", v):
        return True
    if re.match(r"^9[A-Za-z0-9]{11}$", v):
        return True
    return False


def _parse_winget_search_id(stdout: str, query: str) -> Optional[str]:
    """Extract the best matching package ID from `winget search` tabular output."""
    if not stdout:
        return None
    lines = stdout.splitlines()
    sep_idx = -1
    for i, line in enumerate(lines):
        if line.strip().startswith("---"):
            sep_idx = i
            break
    if sep_idx < 0 or sep_idx == 0:
        return None

    header = lines[sep_idx - 1]
    id_col = header.find("Id")
    ver_col = header.find("Version")
    if id_col < 0:
        return None

    candidates: List[Tuple[str, str]] = []
    q_low = query.strip().lower()
    for row in lines[sep_idx + 1:]:
        if not row.strip():
            continue
        name_part = row[:id_col].strip()
        tail = row[id_col:ver_col].strip() if ver_col > id_col else row[id_col:].strip()
        pkg_id = tail.split()[0] if tail else ""
        if pkg_id and re.match(r"^[A-Za-z0-9_\.\-]{2,100}$", pkg_id):
            candidates.append((name_part, pkg_id))

    if not candidates:
        return None

    # Prefer exact name match without Beta/Dev/Canary/Nightly suffixes
    for name_part, pkg_id in candidates:
        if name_part.lower() == q_low and not any(
            tag in name_part.lower() for tag in ("beta", "dev", "canary", "nightly")
        ):
            return pkg_id
    for name_part, pkg_id in candidates:
        if q_low in name_part.lower() and not any(
            tag in name_part.lower() for tag in ("beta", "dev", "canary", "nightly")
        ):
            return pkg_id
    return candidates[0][1]


def _lookup_winget_id_via_search(query: str, source: Optional[str] = None) -> Optional[str]:
    """Query `winget search` safely (shell=False) to resolve a friendly app name to an ID."""
    cmd = ["winget", "search", "--name", query, "-e", "--accept-source-agreements", "--disable-interactivity"]
    if source:
        cmd.extend(["--source", source])
    try:
        res = subprocess.run(
            cmd, shell=False, stdin=subprocess.DEVNULL, capture_output=True, text=True,
            encoding="utf-8", errors="replace", timeout=25, creationflags=NO_WINDOW,
        )
        found = _parse_winget_search_id(res.stdout, query)
        if found:
            return found

        # Fallback non-exact search
        cmd2 = ["winget", "search", query, "--accept-source-agreements", "--disable-interactivity"]
        if source:
            cmd2.extend(["--source", source])
        res2 = subprocess.run(
            cmd2, shell=False, stdin=subprocess.DEVNULL, capture_output=True, text=True,
            encoding="utf-8", errors="replace", timeout=25, creationflags=NO_WINDOW,
        )
        return _parse_winget_search_id(res2.stdout, query)
    except Exception:
        return None


def _is_package_installed_via_list(
    sel_flag: str,
    sel_val: str,
    source: Optional[str] = None,
) -> bool:
    """Fast pre-check (~1.8s) via `winget list` so already-installed apps don't hang downloading upgrades."""
    cmd = ["winget", "list", sel_flag, sel_val, "-e", "--accept-source-agreements", "--disable-interactivity"]
    if source:
        cmd.extend(["--source", source])
    try:
        res = subprocess.run(
            cmd, shell=False, stdin=subprocess.DEVNULL, capture_output=True, text=True,
            encoding="utf-8", errors="replace", timeout=20, creationflags=NO_WINDOW,
        )
        if res.returncode != 0 or not res.stdout:
            return False
        lines = res.stdout.splitlines()
        for i, line in enumerate(lines):
            if line.strip().startswith("---") and i + 1 < len(lines):
                return any(ln.strip() for ln in lines[i + 1:])
        return False
    except Exception:
        return False


def _clean_winget_progress_line(line: str) -> str:
    """Strip progress spinner glyphs and ANSI codes from live Winget stdout chunks."""
    no_ansi = re.sub(r"\x1b\[[0-9;]*[A-Za-z]", "", line or "")
    s = no_ansi.strip()
    if not s or all(ch in "-\\|/█▒▓░ " for ch in s):
        return ""
    # Skip boilerplate license disclaimer lines
    low = s.lower()
    if low.startswith(("this application is licensed", "microsoft is not responsible", "the following packages require")):
        return ""
    return s[:140]


def _run_winget_cmd(
    cmd: List[str],
    timeout: int,
    progress_cb: Optional[Callable[[str], None]] = None,
) -> subprocess.CompletedProcess:
    """Run Winget command with non-interactive flags; stream progress chunks if progress_cb is supplied."""
    if progress_cb is None:
        return subprocess.run(
            cmd, shell=False, stdin=subprocess.DEVNULL, capture_output=True, text=True,
            encoding="utf-8", errors="replace", timeout=timeout, creationflags=NO_WINDOW,
        )

    proc = subprocess.Popen(
        cmd,
        shell=False,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        bufsize=0,
        creationflags=NO_WINDOW,
    )
    chunks: List[str] = []
    last_emit = ""
    deadline = time.monotonic() + timeout
    buf = ""
    try:
        assert proc.stdout is not None
        while True:
            if time.monotonic() > deadline:
                proc.kill()
                raise subprocess.TimeoutExpired(cmd=cmd, timeout=timeout)
            raw = proc.stdout.read1(256) if hasattr(proc.stdout, "read1") else proc.stdout.read(256)
            if not raw:
                if proc.poll() is not None:
                    break
                time.sleep(0.1)
                continue
            text = raw.decode("utf-8", errors="replace")
            chunks.append(text)
            buf += text
            while "\r" in buf or "\n" in buf:
                pos_r = buf.find("\r")
                pos_n = buf.find("\n")
                split_at = min(p for p in (pos_r, pos_n) if p >= 0)
                line = buf[:split_at]
                buf = buf[split_at + 1:]
                cleaned = _clean_winget_progress_line(line)
                if cleaned and cleaned != last_emit:
                    last_emit = cleaned
                    try:
                        progress_cb(cleaned)
                    except Exception:
                        pass
        if buf:
            cleaned = _clean_winget_progress_line(buf)
            if cleaned and cleaned != last_emit:
                try:
                    progress_cb(cleaned)
                except Exception:
                    pass
        rc = proc.wait(timeout=10)
        return subprocess.CompletedProcess(args=cmd, returncode=rc, stdout="".join(chunks), stderr="")
    finally:
        if proc.poll() is None:
            try:
                proc.kill()
            except Exception:
                pass


def resolve_winget_package(
    app_name: str,
    app_id: Optional[str] = None,
    source: Optional[str] = None,
) -> Tuple[str, str, Optional[str]]:
    """
    Resolve user app request into safe Winget selector `(flag, value, source)`.
    `flag` is either `"--id"` or `"--name"`. Rejects shell injection payloads.
    """
    clean_source: Optional[str] = None
    if source:
        src = source.strip().lower()
        if not re.match(r"^[a-z0-9_\-]{2,30}$", src):
            raise ValueError(f"Invalid winget source: {source}")
        clean_source = src

    if app_id and _looks_like_winget_id(app_id):
        return "--id", sanitize_id(app_id), clean_source

    clean_query = sanitize_app_query(app_name)
    known = WINGET_KNOWN_IDS.get(clean_query.lower())
    if known:
        known_id, known_src = known
        return "--id", known_id, clean_source or known_src

    if _looks_like_winget_id(clean_query):
        return "--id", sanitize_id(clean_query), clean_source

    return "--name", clean_query, clean_source


def _is_already_installed(stdout: str, stderr: str, returncode: int) -> bool:
    combined = f"{stdout or ''}\n{stderr or ''}".lower()
    if returncode in WINGET_RC_ALREADY_INSTALLED:
        return True
    phrases = (
        "already installed",
        "no applicable update found",
        "no available upgrade found",
        "no newer package versions are available",
    )
    return any(p in combined for p in phrases)


def _extract_winget_error(stdout: str, stderr: str, returncode: int) -> str:
    if returncode == WINGET_RC_NO_PACKAGE:
        return "No matching application package found in Winget."
    if returncode == WINGET_RC_MULTIPLE:
        return "Multiple packages matched; please specify a more exact app name."
    combined = f"{stderr or ''}\n{stdout or ''}"
    for line in reversed(combined.splitlines()):
        s = line.strip()
        if s and not all(ch in "-\\|/" for ch in s):
            return s[:200]
    return f"Winget exited with code {returncode}."


def run_winget_action(
    mode: str,
    app_name: str,
    app_id: Optional[str] = None,
    source: Optional[str] = None,
    timeout: int = 180,
    progress_cb: Optional[Callable[[str], None]] = None,
) -> Dict[str, Any]:
    """
    Execute `winget install` or `winget uninstall` safely (`shell=False`) with smart
    friendly-name resolution, already-installed pre-check, non-interactive flags,
    optional progress streaming, and honest exit-code verification.
    """
    if mode not in ("install", "uninstall"):
        raise ValueError(f"Unsupported winget mode: {mode}")

    flag, target_val, resolved_source = resolve_winget_package(app_name, app_id=app_id, source=source)

    # Fast check so installing an already-present app (e.g. VS Code / Chrome) finishes in ~2s
    if mode == "install" and _is_package_installed_via_list(flag, target_val, source=resolved_source):
        return {
            "success": True,
            "already_installed": True,
            "return_code": 0,
            "resolved_target": target_val,
            "error": "",
            "stdout": f"{target_val} is already installed.",
            "stderr": "",
        }

    def _build_cmd(sel_flag: str, sel_val: str, exact: bool, src: Optional[str]) -> List[str]:
        cmd = ["winget", mode, sel_flag, sel_val]
        if exact:
            cmd.append("-e")
        if src:
            cmd.extend(["--source", src])
        cmd.extend(["--silent", "--disable-interactivity"])
        if mode == "install":
            cmd.extend(["--accept-package-agreements", "--accept-source-agreements"])
        return cmd

    try:
        cmd = _build_cmd(flag, target_val, exact=True, src=resolved_source)
        res = _run_winget_cmd(cmd, timeout=timeout, progress_cb=progress_cb)

        # If --name exact failed (not found or multiple matches), look up unambiguous ID via winget search
        if (
            res.returncode in (WINGET_RC_NO_PACKAGE, WINGET_RC_MULTIPLE)
            and flag == "--name"
        ):
            if progress_cb:
                progress_cb(f"Searching Winget catalog for {target_val}...")
            searched_id = _lookup_winget_id_via_search(target_val, source=resolved_source)
            if searched_id:
                if mode == "install" and _is_package_installed_via_list("--id", searched_id, source=resolved_source):
                    return {
                        "success": True,
                        "already_installed": True,
                        "return_code": 0,
                        "resolved_target": searched_id,
                        "error": "",
                        "stdout": f"{searched_id} is already installed.",
                        "stderr": "",
                    }
                cmd = _build_cmd("--id", searched_id, exact=True, src=resolved_source)
                res = _run_winget_cmd(cmd, timeout=timeout, progress_cb=progress_cb)
            elif res.returncode == WINGET_RC_NO_PACKAGE:
                # Final fallback: non-exact query match
                cmd = ["winget", mode, target_val, "--silent", "--disable-interactivity"]
                if resolved_source:
                    cmd.extend(["--source", resolved_source])
                if mode == "install":
                    cmd.extend(["--accept-package-agreements", "--accept-source-agreements"])
                res = _run_winget_cmd(cmd, timeout=timeout, progress_cb=progress_cb)

        already = (mode == "install") and _is_already_installed(res.stdout, res.stderr, res.returncode)
        success = (res.returncode == 0) or already
        error_detail = "" if success else _extract_winget_error(res.stdout, res.stderr, res.returncode)

        return {
            "success": success,
            "already_installed": already,
            "return_code": res.returncode,
            "resolved_target": target_val,
            "error": error_detail,
            "stdout": res.stdout or "",
            "stderr": res.stderr or "",
        }
    except subprocess.TimeoutExpired:
        return {
            "success": False,
            "already_installed": False,
            "return_code": -1,
            "resolved_target": target_val,
            "error": f"Installation of {app_name} timed out after {timeout}s (may require manual UAC elevation prompt).",
            "stdout": "",
            "stderr": "TimeoutExpired",
        }


def handle_app_install(payload: Dict[str, Any]) -> Dict[str, Any]:
    """Execute silent Winget installation for approved app."""
    raw_app_id = payload.get("app_id")
    raw_app_name = payload.get("app_name") or raw_app_id or ""
    raw_source = payload.get("source")

    # Enforce strict ID check if caller explicitly supplied an explicit non-friendly app_id
    if raw_app_id and raw_app_id != raw_app_name and _looks_like_winget_id(str(raw_app_id)):
        sanitize_id(str(raw_app_id))

    outcome = run_winget_action(
        "install",
        app_name=str(raw_app_name),
        app_id=str(raw_app_id) if raw_app_id and raw_app_id != raw_app_name else None,
        source=str(raw_source) if raw_source else None,
        timeout=300,
    )

    display_name = str(raw_app_name or outcome["resolved_target"])
    if outcome["success"]:
        handle_app_launch({"app_name": display_name})

    msg = (
        f"{display_name} is already installed!"
        if outcome["already_installed"]
        else (
            f"{display_name} installed successfully!"
            if outcome["success"]
            else f"Installation failed: {outcome['error']}"
        )
    )
    return {
        "success": outcome["success"],
        "already_installed": outcome["already_installed"],
        "app_name": display_name,
        "return_code": outcome["return_code"],
        "error": outcome["error"] if not outcome["success"] else None,
        "message": msg,
    }


def handle_app_uninstall(payload: Dict[str, Any]) -> Dict[str, Any]:
    """Execute silent Winget uninstall for approved app."""
    raw_app_id = payload.get("app_id")
    raw_app_name = payload.get("app_name") or raw_app_id or ""
    raw_source = payload.get("source")

    outcome = run_winget_action(
        "uninstall",
        app_name=str(raw_app_name),
        app_id=str(raw_app_id) if raw_app_id and raw_app_id != raw_app_name else None,
        source=str(raw_source) if raw_source else None,
        timeout=180,
    )
    display_name = str(raw_app_name or outcome["resolved_target"])
    return {
        "success": outcome["success"],
        "app_name": display_name,
        "return_code": outcome["return_code"],
        "error": outcome["error"] if not outcome["success"] else None,
        "message": (
            f"{display_name} uninstalled successfully."
            if outcome["success"]
            else f"Uninstall failed: {outcome['error']}"
        ),
    }


def handle_app_close(payload: Dict[str, Any]) -> Dict[str, Any]:
    """Safely terminate a user-approved desktop application by name."""
    raw_name = str(payload.get("app_name") or "").strip()
    clean_name = re.sub(r"[^A-Za-z0-9_\-]", "", raw_name)
    if not clean_name:
        return {"success": False, "error": "Invalid application process name."}
    return handle_process_kill({"process_name": f"{clean_name}.exe"})

def handle_app_launch(payload: Dict[str, Any]) -> Dict[str, Any]:
    """Launch an application on Windows without terminal flicker."""
    name = payload.get("app_name", "").strip().strip('"').strip("'")
    alias = APP_ALIASES.get(name.lower(), name)

    # Strategy 1: PowerShell Start-Process
    try:
        subprocess.Popen(
            ["powershell", "-NoProfile", "-NonInteractive", "-WindowStyle", "Hidden", "-Command", f'Start-Process "{alias}"'],
            creationflags=NO_WINDOW | DETACHED,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            stdin=subprocess.DEVNULL
        )
        return {"success": True, "message": f"{name} launched."}
    except Exception:
        pass

    # Strategy 2: os.startfile
    try:
        if sys.platform == "win32":
            os.startfile(alias)
            return {"success": True, "message": f"{name} launched."}
    except Exception:
        pass

    return {"success": False, "message": f"Could not launch {name}."}

def _measure_temp_junk_bytes() -> int:
    """Safely measure Windows Temp / User Temp junk size in bytes."""
    dirs = []
    for env_key in ("TEMP", "TMP"):
        p = os.environ.get(env_key, "")
        if p and os.path.isdir(p) and p not in dirs:
            dirs.append(p)
    win_temp = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "Temp")
    if sys.platform == "win32" and os.path.isdir(win_temp) and win_temp not in dirs:
        dirs.append(win_temp)

    total = 0
    for d in dirs:
        try:
            for root, _subdirs, files in os.walk(d):
                for fname in files:
                    fpath = os.path.join(root, fname)
                    try:
                        total += os.path.getsize(fpath)
                    except OSError:
                        continue
        except OSError:
            continue
    return total


def _format_size_label(num_bytes: float) -> str:
    mb = num_bytes / (1024 * 1024)
    return f"{round(mb, 1)} MB" if mb < 1024 else f"{round(mb / 1024, 1)} GB"


def handle_system_metrics(payload: Dict[str, Any] = None) -> Dict[str, Any]:
    """Gather real hardware telemetry from user's Windows laptop."""
    total_ram = psutil.virtual_memory().total
    ram_used_pct = psutil.virtual_memory().percent
    cpu_pct = psutil.cpu_percent(interval=0.3)

    # Disk
    root = "C:\\" if sys.platform == "win32" else "/"
    disk = psutil.disk_usage(root)

    # Battery
    battery = psutil.sensors_battery()
    battery_info = {
        "percent": battery.percent if battery else 100,
        "power_plugged": battery.power_plugged if battery else True
    } if battery else None

    # Aggregate memory by normalized process name so multi-process apps (Chrome/Code) don't repeat
    skip_names = {"system idle process", "system", "registry", "memcompression", "idle"}
    grouped: Dict[str, Dict[str, Any]] = {}
    for proc in psutil.process_iter(['pid', 'name', 'memory_percent']):
        try:
            info = proc.info
            raw_name = info.get('name') or ''
            mem_pct = info.get('memory_percent') or 0.0
            if not raw_name or mem_pct <= 0:
                continue
            clean = raw_name.replace(".exe", "").strip()
            if clean.lower() in skip_names:
                continue
            display = clean.capitalize()
            mem_bytes = (mem_pct / 100.0) * total_ram
            entry = grouped.get(display)
            if entry is None:
                grouped[display] = {
                    "pid": info['pid'],
                    "name": display,
                    "mem_bytes": mem_bytes,
                    "mem_pct": mem_pct,
                    "max_single_bytes": mem_bytes,
                }
            else:
                entry["mem_bytes"] += mem_bytes
                entry["mem_pct"] += mem_pct
                if mem_bytes > entry["max_single_bytes"]:
                    entry["max_single_bytes"] = mem_bytes
                    entry["pid"] = info['pid']
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            continue

    top_processes = []
    for item in sorted(grouped.values(), key=lambda x: x["mem_bytes"], reverse=True)[:5]:
        top_processes.append({
            "pid": item["pid"],
            "name": item["name"],
            "mem_bytes": item["mem_bytes"],
            "mem_mb": round(item["mem_bytes"] / (1024 * 1024), 1),
            "mem_pct": round(item["mem_pct"], 1),
        })

    junk_bytes = _measure_temp_junk_bytes()

    return {
        "success": True,
        "cpu_pct": cpu_pct,
        "ram_pct": ram_used_pct,
        "ram_total_gb": round(total_ram / (1024**3), 1),
        "ram_used_gb": round((total_ram * (ram_used_pct / 100)) / (1024**3), 1),
        "disk_pct": disk.percent,
        "disk_free_gb": round(disk.free / (1024**3), 1),
        "disk_total_gb": round(disk.total / (1024**3), 1),
        "junk_bytes": junk_bytes,
        "junk_label": _format_size_label(junk_bytes),
        "battery": battery_info,
        "top_processes": top_processes
    }

def handle_system_cleanup(payload: Dict[str, Any] = None) -> Dict[str, Any]:
    """Safely clear user temp files and recycle bin."""
    freed_bytes = 0
    temp_dir = os.environ.get("TEMP", "")
    if temp_dir and os.path.exists(temp_dir):
        for item in os.listdir(temp_dir):
            p = os.path.join(temp_dir, item)
            try:
                if os.path.isfile(p) or os.path.islink(p):
                    sz = os.path.getsize(p)
                    os.unlink(p)
                    freed_bytes += sz
                elif os.path.isdir(p):
                    shutil.rmtree(p, ignore_errors=True)
            except Exception:
                continue

    # Clear recycle bin on Windows
    if sys.platform == "win32":
        try:
            subprocess.run(["powershell", "-NoProfile", "Clear-RecycleBin -Force -ErrorAction SilentlyContinue"], creationflags=NO_WINDOW)
        except Exception:
            pass

    freed_mb = round(freed_bytes / (1024 * 1024), 1)
    return {"success": True, "freed_mb": freed_mb, "message": f"Cleaned {freed_mb} MB of junk files."}

def handle_process_kill(payload: Dict[str, Any]) -> Dict[str, Any]:
    """Terminate a specific process by name or PID on user's laptop."""
    p_name = payload.get("process_name", "")
    pid = payload.get("pid")

    killed = False
    if pid:
        try:
            proc = psutil.Process(pid)
            proc.terminate()
            killed = True
        except Exception:
            pass

    if not killed and p_name:
        for proc in psutil.process_iter(['pid', 'name']):
            try:
                if proc.info['name'] and p_name.lower() in proc.info['name'].lower():
                    proc.terminate()
                    killed = True
            except Exception:
                continue

    return {
        "success": killed,
        "message": f"Terminated {p_name or pid}" if killed else f"Could not find or terminate {p_name or pid}"
    }

def handle_browse_folder(payload: Dict[str, Any] = None) -> Dict[str, Any]:
    """Open desktop folder selection dialog on the user's laptop."""
    try:
        import tkinter as tk
        from tkinter import filedialog
        root = tk.Tk()
        root.withdraw()
        root.wm_attributes("-topmost", True)
        folder = filedialog.askdirectory(title="ALOA — Select Project Folder", parent=root)
        root.destroy()
        return {"success": True, "path": folder or ""}
    except Exception as e:
        return {"success": False, "error": str(e), "path": ""}


def is_safe_path(base_dir: str, target_path: str) -> bool:
    """Ensure target_path resolves strictly within base_dir (prevents traversal, sibling-prefix, and symlink escapes)."""
    try:
        canonical_base = os.path.realpath(os.path.abspath(base_dir))
        canonical_target = os.path.realpath(os.path.abspath(target_path))
        return os.path.commonpath([canonical_base, canonical_target]) == canonical_base
    except Exception:
        return False


def handle_code_healer_scan(payload: Dict[str, Any]) -> Dict[str, Any]:
    """Scans user's local project folder via Companion Agent."""
    from features.feature_6.core import (
        scan_source_files,
        detect_project_type,
        auto_detect_run_command,
        SKIP_DIRS,
        SOURCE_EXTENSIONS,
    )
    folder = payload.get("folder", "").strip()
    if not folder or not os.path.isdir(folder):
        return {"success": False, "error": f"Folder not found: {folder}"}

    canonical_folder = os.path.realpath(os.path.abspath(folder))

    source_files = scan_source_files(canonical_folder)
    proj_type, default_cmd = detect_project_type(canonical_folder)
    run_command, entry = auto_detect_run_command(canonical_folder, source_files, proj_type, default_cmd)

    # Build simplified file tree
    tree = []
    folder_name = os.path.basename(canonical_folder)
    tree.append({"name": folder_name, "type": "dir", "depth": 0, "path": ""})
    for root, dirs, files in os.walk(canonical_folder):
        dirs[:] = sorted([d for d in dirs if d not in SKIP_DIRS])
        depth = os.path.relpath(root, canonical_folder).count(os.sep) + 1
        if depth > 3:
            continue
        for d in dirs:
            rel = os.path.relpath(os.path.join(root, d), canonical_folder)
            tree.append({"name": d, "type": "dir", "depth": depth, "path": rel})
        for f in sorted(files):
            ext = os.path.splitext(f)[1].lower()
            if ext in SOURCE_EXTENSIONS:
                rel = os.path.relpath(os.path.join(root, f), canonical_folder)
                tree.append({"name": f, "type": "file", "depth": depth, "path": rel, "ext": ext})

    rel_sources = [os.path.relpath(f, canonical_folder) for f in source_files[:100]]

    # Bundle source snippets (capped at ~70 KB) so paired Cloud AI has real file context
    file_contents: Dict[str, str] = {}
    total_chars = 0
    for f_abs, rel in zip(source_files[:100], rel_sources):
        if total_chars >= 70000:
            break
        try:
            with open(f_abs, "r", encoding="utf-8", errors="ignore") as fh:
                snippet = fh.read(8000)
            if snippet:
                file_contents[rel] = snippet
                total_chars += len(snippet)
        except Exception:
            continue

    return {
        "success": True,
        "folder": canonical_folder,
        "project_type": proj_type,
        "file_count": len(source_files),
        "run_command": run_command or "",
        "entry_point": os.path.relpath(entry, canonical_folder) if entry else "",
        "file_tree": tree[:60],
        "source_files": rel_sources,
        "file_contents": file_contents,
    }


def handle_code_healer_run(payload: Dict[str, Any]) -> Dict[str, Any]:
    """Executes the local project using execute_project."""
    from features.feature_6.core import execute_project

    folder = payload.get("folder", "").strip()
    run_command = payload.get("run_command", "").strip()
    if not folder or not os.path.isdir(folder):
        return {"success": False, "error": f"Folder not found: {folder}"}
    if not run_command:
        return {"success": False, "error": "run_command is required"}

    canonical_folder = os.path.realpath(os.path.abspath(folder))

    try:
        success, stdout, stderr, is_server = execute_project(canonical_folder, run_command)
        combined_output = (stdout + "\n" + stderr).strip()
        return {
            "success": True,
            "project_success": success,
            "output": combined_output,
            "stdout": stdout,
            "stderr": stderr,
            "is_server": is_server,
        }
    except Exception as e:
        return {"success": False, "error": str(e)}


def handle_code_healer_apply(payload: Dict[str, Any]) -> Dict[str, Any]:
    """Applies patch to local file with strict canonical path containment."""
    folder = payload.get("folder", "").strip()
    fix_file = payload.get("fix_file", "").strip()
    fixed_code = payload.get("fixed_code", "")

    if not folder or not os.path.isdir(folder):
        return {"success": False, "error": f"Invalid project folder: {folder}"}
    if not fix_file:
        return {"success": False, "error": "fix_file is required"}

    canonical_folder = os.path.realpath(os.path.abspath(folder))
    clean_rel = os.path.normpath(fix_file)
    if clean_rel.startswith("..") or os.path.isabs(clean_rel):
        return {"success": False, "error": "Path traversal rejected."}

    target_abs = os.path.abspath(os.path.join(canonical_folder, clean_rel))
    if not is_safe_path(canonical_folder, target_abs):
        return {"success": False, "error": "Path traversal or symlink escape detected."}

    # Ensure parent directory exists
    parent = os.path.dirname(target_abs)
    if parent and not os.path.isdir(parent):
        os.makedirs(parent, exist_ok=True)

    # Backup existing file if present
    backup_file = clean_rel + ".bak"
    if os.path.isfile(target_abs):
        try:
            backup_abs = target_abs + ".bak"
            if not os.path.exists(backup_abs):
                shutil.copy2(target_abs, backup_abs)
        except Exception:
            pass

    try:
        with open(target_abs, "w", encoding="utf-8") as f:
            f.write(fixed_code)
        return {
            "success": True,
            "message": f"Successfully applied fix to {fix_file}",
            "fix_file": fix_file,
            "backup_file": backup_file,
        }
    except Exception as e:
        return {"success": False, "error": str(e)}


def handle_code_healer_read_file(payload: Dict[str, Any]) -> Dict[str, Any]:
    """Safely reads file content within project directory for diff computation."""
    folder = payload.get("folder", "").strip()
    file_path = payload.get("file_path", "").strip()

    if not folder or not os.path.isdir(folder):
        return {"success": False, "error": "Invalid project folder"}
    if not file_path:
        return {"success": False, "error": "file_path is required"}

    canonical_folder = os.path.realpath(os.path.abspath(folder))
    clean_rel = os.path.normpath(file_path)
    if clean_rel.startswith("..") or os.path.isabs(clean_rel):
        return {"success": False, "error": "Path traversal detected."}

    target_abs = os.path.abspath(os.path.join(canonical_folder, clean_rel))
    if not is_safe_path(canonical_folder, target_abs):
        return {"success": False, "error": "Path traversal detected."}

    if not os.path.isfile(target_abs):
        return {"success": True, "content": ""}

    try:
        # Limit read size to 1MB
        with open(target_abs, "r", encoding="utf-8", errors="ignore") as f:
            content = f.read(1024 * 1024)
        return {"success": True, "content": content}
    except Exception as e:
        return {"success": False, "error": str(e)}


# ══════════════════════════════════════════════════════════════════
# FEATURE 8 — AUTO DEPLOYER COMPANION HANDLERS
# ══════════════════════════════════════════════════════════════════

_DEPLOY_SECRET_KEY_WORDS = ("key", "token", "secret", "password", "pass", "auth", "jwt", "db_url", "dsn")


def handle_auto_deploy_scan(payload: Dict[str, Any]) -> Dict[str, Any]:
    """Scan local project folder for Auto Deployer and optionally bundle source files for cloud deploy."""
    import base64
    from features.feature_6.core import scan_source_files, SKIP_DIRS
    from features.feature_8.core import (
        detect_deployment_plan,
        parse_env_file,
        scan_frontend_backend_url_targets,
    )

    folder = (payload or {}).get("folder", "").strip()
    bundle_files = bool((payload or {}).get("bundle_files", False))
    if not folder or not os.path.isdir(folder):
        return {"success": False, "error": f"Folder not found: {folder}"}

    canonical_folder = os.path.realpath(os.path.abspath(folder))
    plan = detect_deployment_plan(canonical_folder)
    env_vars = parse_env_file(canonical_folder)
    safe_env_keys = [
        k for k in env_vars.keys()
        if not any(p in k.lower() for p in _DEPLOY_SECRET_KEY_WORDS)
    ]

    # Scan URL wiring targets for frontend (either root or frontend sub-folder)
    fe_scan_dir = (
        os.path.join(canonical_folder, plan.frontend_path)
        if plan.is_fullstack and plan.frontend_path
        else canonical_folder
    )
    url_targets = scan_frontend_backend_url_targets(fe_scan_dir)

    try:
        src_count = len(scan_source_files(canonical_folder))
    except Exception:
        src_count = 0

    bundled: List[Dict[str, Any]] = []
    if bundle_files:
        skip_dirs = SKIP_DIRS | {".next", "dist", "build", "out", ".vercel", ".turbo"}
        skip_files = {".env", ".env.local", ".env.development", ".DS_Store", "Thumbs.db"}
        max_total = 15 * 1024 * 1024
        running = 0
        for root, dirs, files in os.walk(canonical_folder):
            dirs[:] = sorted([d for d in dirs if d not in skip_dirs])
            for fname in sorted(files):
                if fname in skip_files:
                    continue
                full_p = os.path.join(root, fname)
                if not is_safe_path(canonical_folder, full_p):
                    continue
                try:
                    sz = os.path.getsize(full_p)
                    if sz > 2 * 1024 * 1024 or running + sz > max_total:
                        continue
                    with open(full_p, "rb") as f:
                        raw = f.read()
                    running += len(raw)
                    rel = os.path.relpath(full_p, canonical_folder).replace("\\", "/")
                    bundled.append({"path": rel, "content_b64": base64.b64encode(raw).decode("ascii")})
                except Exception:
                    continue

    return {
        "success": True,
        "folder": canonical_folder,
        "framework": plan.framework,
        "framework_display": plan.framework_display,
        "deploy_target": plan.deploy_target,
        "build_command": plan.build_command,
        "start_command": plan.start_command,
        "project_name": plan.project_name,
        "is_fullstack": plan.is_fullstack,
        "frontend_path": plan.frontend_path,
        "backend_path": plan.backend_path,
        "env_var_keys": list(env_vars.keys()),
        "safe_env_vars": {k: env_vars[k] for k in safe_env_keys},
        "source_file_count": src_count,
        "url_targets": url_targets,
        "files": bundled,
    }


def handle_auto_deploy_push_local(payload: Dict[str, Any]) -> Dict[str, Any]:
    """Optional Companion push: wire backend URL (if given) and push local repo to GitHub."""
    from features.feature_8.core import inject_backend_url_into_frontend, init_and_push_to_github

    p = payload or {}
    folder = p.get("folder", "").strip()
    pat = p.get("github_pat", "").strip()
    repo_name = p.get("repo_name", "").strip()
    if not folder or not os.path.isdir(folder):
        return {"success": False, "error": f"Invalid folder: {folder}"}
    if not pat or not repo_name:
        return {"success": False, "error": "github_pat and repo_name are required"}

    canonical = os.path.realpath(os.path.abspath(folder))
    wire_url = (p.get("inject_backend_url") or "").strip()
    wire_summary = None
    if wire_url:
        fe_sub = (p.get("frontend_path") or "").strip()
        target_fe = os.path.join(canonical, fe_sub) if fe_sub else canonical
        if is_safe_path(canonical, target_fe) and os.path.isdir(target_fe):
            wire_summary = inject_backend_url_into_frontend(
                target_fe,
                wire_url,
                env_key=p.get("backend_env_url_key", "NEXT_PUBLIC_API_URL"),
                patch_localhost=bool(p.get("patch_localhost", True)),
            )

    res = init_and_push_to_github(
        folder_path=canonical,
        pat=pat,
        repo_name=repo_name,
        is_private=bool(p.get("is_private", False)),
        commit_message=p.get("commit_message", "Deploy via ALOA Auto-Deployer"),
        existing_repo_url=p.get("existing_repo_url", ""),
    )
    return {
        "success": res.success,
        "url": res.url,
        "branch": res.branch,
        "message": res.message,
        "error": res.error,
        "wire_summary": wire_summary,
    }


# ══════════════════════════════════════════════════════════════════
# FEATURE 5 — EXAM PILOT AUTONOMOUS SOLVER ENGINE
# ══════════════════════════════════════════════════════════════════

class _ExamPilotController:
    """Thread-safe background controller for autonomous MCQ solving & Auto-Next."""

    def __init__(self):
        import threading
        self._lock = threading.Lock()
        self._stop_event = threading.Event()
        self._thread = None
        self._run_token = 0
        self.state: Dict[str, Any] = {
            "running": False,
            "phase": "idle",
            "countdown_remaining": 0,
            "solved_count": 0,
            "latest_answer": None,
            "logs": ["Exam Pilot ready. Click Start & switch to your MCQ tab."],
            "last_error": None,
            "auto_click": True,
            "auto_next": True,
        }

    def _log(self, msg: str):
        import datetime
        ts = datetime.datetime.now().strftime("%H:%M:%S")
        with self._lock:
            logs = list(self.state.get("logs", []))
            logs.append(f"[{ts}] {msg}")
            self.state["logs"] = logs[-25:]

    def snapshot(self) -> Dict[str, Any]:
        with self._lock:
            return {
                **self.state,
                "logs": list(self.state.get("logs", [])),
                "latest_answer": dict(self.state["latest_answer"]) if self.state.get("latest_answer") else None,
            }

    def start(
        self,
        countdown_sec: int = 10,
        step_delay_sec: float = 2.5,
        auto_click: bool = True,
        auto_next: bool = True,
        api_base_url: Optional[str] = None,
        agent_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        import threading
        old_thread = None
        with self._lock:
            if self.state.get("running") and self._thread and self._thread.is_alive():
                return {"success": True, "already_running": True, "status": self.snapshot()}
            old_thread = self._thread if (self._thread and self._thread.is_alive()) else None
        if old_thread is not None:
            # Previous thread is still winding down after stop(); don't reuse stale token
            old_thread.join(timeout=0.4)

        remote_cfg = {"api_base_url": api_base_url.rstrip("/"), "agent_id": agent_id} if api_base_url else None

        with self._lock:
            self._stop_event.clear()
            self._run_token += 1
            run_token = self._run_token
            self.state.update({
                "running": True,
                "phase": "countdown" if countdown_sec > 0 else "scanning",
                "countdown_remaining": max(0, int(countdown_sec)),
                "solved_count": 0,
                "latest_answer": None,
                "logs": [],
                "last_error": None,
                "auto_click": bool(auto_click),
                "auto_next": bool(auto_next),
            })

        self._log(f"Started! Switch to your exam tab within {countdown_sec}s...")
        self._thread = threading.Thread(
            target=self._run_loop,
            args=(
                run_token,
                max(0, int(countdown_sec)),
                max(1.0, float(step_delay_sec)),
                bool(auto_click),
                bool(auto_next),
                remote_cfg,
            ),
            daemon=True,
        )
        self._thread.start()
        return {"success": True, "status": self.snapshot()}

    def stop(self, reason: str = "Stopped by user.") -> Dict[str, Any]:
        self._stop_event.set()
        with self._lock:
            self.state["running"] = False
            self.state["countdown_remaining"] = 0
            if self.state["phase"] not in ("completed", "error"):
                self.state["phase"] = "stopped"
        self._log(reason)
        return {"success": True, "status": self.snapshot()}

    def _start_win32_hotkey_watcher(self, run_token: int):
        """
        Monitor global Windows hotkeys (F8, Ctrl+Alt+S, or double-tap Esc)
        using native GetAsyncKeyState so the user can interrupt mid-run anytime.
        """
        if sys.platform != "win32":
            return None
        import ctypes
        import threading
        import time

        user32 = ctypes.windll.user32
        VK_F8 = 0x77
        VK_ESCAPE = 0x1B
        VK_CONTROL = 0x11
        VK_MENU = 0x12
        VK_S = 0x53

        def _is_down(vk: int) -> bool:
            return bool(user32.GetAsyncKeyState(vk) & 0x8000)

        def _watch():
            prev_f8 = _is_down(VK_F8)
            prev_esc = _is_down(VK_ESCAPE)
            prev_combo = _is_down(VK_CONTROL) and _is_down(VK_MENU) and _is_down(VK_S)
            last_esc_ts = 0.0

            while not self._stop_event.is_set():
                with self._lock:
                    if self._run_token != run_token or not self.state.get("running"):
                        break

                f8 = _is_down(VK_F8)
                esc = _is_down(VK_ESCAPE)
                combo = _is_down(VK_CONTROL) and _is_down(VK_MENU) and _is_down(VK_S)

                if f8 and not prev_f8:
                    self.stop("Stopped mid-run (F8 hotkey pressed).")
                    break
                if combo and not prev_combo:
                    self.stop("Stopped mid-run (Ctrl+Alt+S pressed).")
                    break
                if esc and not prev_esc:
                    now = time.monotonic()
                    if (now - last_esc_ts) <= 0.7:
                        self.stop("Stopped mid-run (Esc pressed twice).")
                        break
                    last_esc_ts = now

                prev_f8 = f8
                prev_esc = esc
                prev_combo = combo
                self._stop_event.wait(0.05)

        t = threading.Thread(target=_watch, daemon=True)
        t.start()
        return t

    def _solve_via_remote_api(
        self,
        remote_cfg: Dict[str, Any],
        img_bytes: Optional[bytes],
        image_mime: str = "image/jpeg",
        ocr_text: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Forward compressed screenshot / OCR text to paired ALOA Cloud backend for AI Vision solving."""
        import base64
        import json
        import urllib.error
        import urllib.request

        base_url = (remote_cfg.get("api_base_url") or "").rstrip("/")
        if not base_url:
            return {"error": "Cloud API base URL missing."}

        body: Dict[str, Any] = {
            "agent_id": remote_cfg.get("agent_id"),
            "image_mime": image_mime,
        }
        if img_bytes:
            body["image_b64"] = base64.b64encode(img_bytes).decode("ascii")
        if ocr_text:
            body["ocr_text"] = ocr_text

        data = json.dumps(body).encode("utf-8")
        req = urllib.request.Request(
            f"{base_url}/api/exam-pilot/solve-screen",
            data=data,
            headers={"Content-Type": "application/json", "User-Agent": "ALOA-Companion/3.0"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=35) as resp:
                parsed = json.loads(resp.read().decode("utf-8"))
                if parsed.get("success") and isinstance(parsed.get("answer"), dict):
                    return parsed["answer"]
                return {"error": parsed.get("error", "Cloud Vision solve failed.")}
        except urllib.error.HTTPError as exc:
            err_body = exc.read().decode("utf-8", errors="replace")
            return {"error": f"Cloud solve HTTP {exc.code}: {err_body[:180]}"}
        except Exception as exc:
            return {"error": f"Cloud solve error: {exc}"}

    def _analyze_frame(self, f5_core, frame, remote_cfg: Optional[Dict[str, Any]] = None):
        """
        Analyze captured screen frame via local Gemini Vision (when keys exist),
        remote ALOA Cloud Vision proxy (when running paired without local keys),
        or local OCR + text router fallback.
        """
        gray_img = frame["gray"]
        raw_img = frame.get("image_bytes") or frame.get("png_bytes") or frame.get("bgr")
        mime = frame.get("image_mime") or "image/png"
        ocr_data = None
        ai_res: Dict[str, Any] = {"error": "No solver executed."}

        has_keys_fn = getattr(f5_core, "has_local_ai_keys", None)
        has_local_keys = bool(has_keys_fn()) if callable(has_keys_fn) else True

        if has_local_keys:
            ai_res = f5_core.analyze_screen_with_vision(raw_img, mime_type=mime)

        if ("error" in ai_res or not has_local_keys) and remote_cfg and remote_cfg.get("api_base_url"):
            img_bytes = raw_img if isinstance(raw_img, (bytes, bytearray)) else None
            if img_bytes is None and raw_img is not None:
                try:
                    import cv2
                    ok, enc = cv2.imencode(".jpg", raw_img, [int(cv2.IMWRITE_JPEG_QUALITY), 85])
                    if ok:
                        img_bytes = enc.tobytes()
                        mime = "image/jpeg"
                except Exception:
                    img_bytes = None
            ai_res = self._solve_via_remote_api(remote_cfg, img_bytes, image_mime=mime)

        if "error" in ai_res:
            full_text, ocr_data = f5_core.extract_text_with_coords(gray_img)
            if not full_text or len(full_text.strip()) < 6:
                return {"empty": True}, ocr_data
            if has_local_keys:
                ai_res = f5_core.get_ai_answer(full_text)
            elif remote_cfg and remote_cfg.get("api_base_url"):
                ai_res = self._solve_via_remote_api(remote_cfg, None, ocr_text=full_text)

        return ai_res, ocr_data

    def _resolve_click_coords(self, f5_core, ai_res, frame, ocr_data):
        """Resolve (answer_coords, next_coords, updated_ocr_data) using Vision points + OCR fallback."""
        ans_text = ai_res.get("correct_option_text", "")
        letter = ai_res.get("option_letter", "")
        is_last = bool(ai_res.get("is_last_question", False))

        ans_coords = f5_core.map_norm_point_to_screen(ai_res.get("answer_point"), frame)
        next_coords = f5_core.map_norm_point_to_screen(ai_res.get("next_point"), frame)

        need_ocr_ans = ans_coords is None and bool(ans_text or letter)
        need_ocr_next = next_coords is None and not is_last

        if (need_ocr_ans or need_ocr_next) and ocr_data is None:
            _, ocr_data = f5_core.extract_text_with_coords(frame["gray"])

        if need_ocr_ans and ocr_data is not None:
            raw_coords = f5_core.find_coordinates_of_text(ans_text, ocr_data, option_letter=letter)
            ans_coords = f5_core.map_ocr_point_to_screen(raw_coords, frame)

        if need_ocr_next and ocr_data is not None:
            raw_nc = f5_core.find_next_button_coords(ocr_data)
            next_coords = f5_core.map_ocr_point_to_screen(raw_nc, frame)

        return ans_coords, next_coords, ocr_data

    def solve_once(
        self,
        auto_click: bool = False,
        auto_next: bool = False,
        api_base_url: Optional[str] = None,
        agent_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Single synchronous capture -> Vision/OCR -> AI solve pass (with optional tick/next)."""
        import time
        from features.feature_5 import core as f5_core
        import pyautogui

        remote_cfg = {"api_base_url": api_base_url.rstrip("/"), "agent_id": agent_id} if api_base_url else None
        frame = f5_core.capture_screen_frame()
        img = frame.get("gray")
        if img is None or int(img.max()) == 0:
            return {
                "success": False,
                "error": (
                    "Blank desktop capture (backend has no GUI desktop access). "
                    "Double-click start-backend.bat from your Windows desktop to run ALOA with screen access."
                ),
            }

        ai_res, ocr_data = self._analyze_frame(f5_core, frame, remote_cfg=remote_cfg)
        if ai_res.get("empty"):
            return {"success": False, "error": "Could not read text from screen."}
        if "error" in ai_res:
            return {"success": False, "error": ai_res["error"]}
        if not ai_res.get("has_mcq", True):
            return {
                "success": True,
                "has_mcq": False,
                "screen_type": ai_res.get("screen_type", "other"),
                "message": "No active MCQ detected on screen.",
            }

        ans_text = ai_res.get("correct_option_text", "")
        letter = ai_res.get("option_letter", "")
        ans_coords, next_coords, _ = self._resolve_click_coords(f5_core, ai_res, frame, ocr_data)
        clicked_coords = None
        clicked_next = None

        if auto_click and ans_coords:
            pyautogui.FAILSAFE = True
            pyautogui.moveTo(ans_coords[0], ans_coords[1], duration=0.22)
            pyautogui.click()
            clicked_coords = list(ans_coords)

        if auto_next and next_coords:
            time.sleep(0.4)
            pyautogui.FAILSAFE = True
            pyautogui.moveTo(next_coords[0], next_coords[1], duration=0.22)
            pyautogui.click()
            clicked_next = list(next_coords)

        result_entry = {
            "question_num": int(self.state.get("solved_count", 0)) + 1,
            "question_progress": ai_res.get("question_progress"),
            "option_letter": letter,
            "correct_option_text": ans_text,
            "confidence": ai_res.get("confidence", "High"),
            "reason": ai_res.get("reason", ""),
            "clicked_coords": clicked_coords,
            "next_clicked": bool(clicked_next),
            "next_coords": clicked_next,
        }
        with self._lock:
            self.state["latest_answer"] = result_entry
            self.state["solved_count"] = result_entry["question_num"]
        self._log(f"Solved Q#{result_entry['question_num']}: {letter}) {ans_text}")
        return {"success": True, "has_mcq": True, "answer": result_entry}

    def _run_loop(
        self,
        run_token: int,
        countdown_sec: int,
        step_delay_sec: float,
        auto_click: bool,
        auto_next: bool,
        remote_cfg: Optional[Dict[str, Any]] = None,
    ):
        try:
            from features.feature_5 import core as f5_core
            import pyautogui
            pyautogui.FAILSAFE = True
        except Exception as e:
            with self._lock:
                if self._run_token == run_token:
                    self.state["running"] = False
                    self.state["phase"] = "error"
                    self.state["last_error"] = f"Missing local dependencies (mss/cv2/pytesseract/pyautogui): {e}"
            self._log(f"Error: {self.state['last_error']}")
            return

        self._start_win32_hotkey_watcher(run_token)

        try:
            # 1. Countdown so user can switch to the exam tab
            rem = countdown_sec
            while rem > 0 and not self._stop_event.is_set():
                with self._lock:
                    if self._run_token != run_token:
                        return
                    self.state["phase"] = "countdown"
                    self.state["countdown_remaining"] = rem
                self._stop_event.wait(1.0)
                rem -= 1

            with self._lock:
                if self._run_token != run_token:
                    return
                self.state["countdown_remaining"] = 0

            no_mcq_streak = 0
            unchanged_streak = 0
            last_question_sig = ""
            last_visual_sig = ""
            pending_last_question = False

            while not self._stop_event.is_set():
                try:
                    with self._lock:
                        self.state["phase"] = "scanning"

                    frame = f5_core.capture_screen_frame()
                    img = frame.get("gray")
                    if img is None or int(img.max()) == 0:
                        msg = (
                            "Blank desktop capture (backend has no GUI desktop access). "
                            "Double-click start-backend.bat from your Windows desktop to run ALOA with screen access."
                        )
                        with self._lock:
                            self.state["phase"] = "error"
                            self.state["running"] = False
                            self.state["last_error"] = msg
                        self._log(msg)
                        break

                    if self._stop_event.is_set():
                        break

                    visual_sig = f5_core.compute_visual_signature(img)
                    if visual_sig and visual_sig == last_visual_sig:
                        unchanged_streak += 1
                        if pending_last_question or unchanged_streak >= 2:
                            with self._lock:
                                self.state["phase"] = "completed"
                                self.state["running"] = False
                            self._log(
                                "🏁 Quiz reached the end (screen unchanged — ready for manual Submit). Exam Pilot stopped."
                            )
                            break
                        self._log("Waiting for next question to load...")
                        self._stop_event.wait(min(step_delay_sec, 1.5))
                        continue

                    with self._lock:
                        self.state["phase"] = "solving"

                    ai_res, ocr_data = self._analyze_frame(f5_core, frame, remote_cfg=remote_cfg)

                    # Re-check stop IMMEDIATELY after AI call so mouse never moves after user clicks Stop
                    if self._stop_event.is_set():
                        break

                    if ai_res.get("empty"):
                        no_mcq_streak += 1
                        self._log("Screen empty/unreadable, checking once more...")
                        if no_mcq_streak >= 3:
                            with self._lock:
                                self.state["phase"] = "completed"
                                self.state["running"] = False
                            self._log("No active quiz screen detected. Exam Pilot stopped.")
                            break
                        self._stop_event.wait(1.5)
                        continue

                    if "error" in ai_res:
                        with self._lock:
                            self.state["last_error"] = ai_res["error"]
                        self._log(f"AI error: {ai_res['error']}")
                        self._stop_event.wait(2.0)
                        continue

                    screen_type = ai_res.get("screen_type", "mcq")
                    if not ai_res.get("has_mcq", True):
                        if screen_type in ("quiz_finished", "submit_confirmation"):
                            with self._lock:
                                self.state["phase"] = "completed"
                                self.state["running"] = False
                            self._log("🏁 Quiz finished / submit confirmation detected. Exam Pilot stopped cleanly.")
                            break
                        no_mcq_streak += 1
                        self._log("No MCQ found on current screen — verifying...")
                        if no_mcq_streak >= 2:
                            with self._lock:
                                self.state["phase"] = "completed"
                                self.state["running"] = False
                            self._log("🏁 Quiz finished (no more MCQs on screen). Autopilot stopped.")
                            break
                        self._stop_event.wait(1.2)
                        continue

                    no_mcq_streak = 0
                    q_sig = f5_core.normalize_question_signature(
                        ai_res.get("question_summary") or ai_res.get("correct_option_text")
                    )
                    if q_sig and q_sig == last_question_sig:
                        unchanged_streak += 1
                        if pending_last_question or unchanged_streak >= 2:
                            with self._lock:
                                self.state["phase"] = "completed"
                                self.state["running"] = False
                            self._log("🏁 Quiz finished / final question awaiting Submit. Stopped.")
                            break
                        self._log("Question unchanged, waiting briefly for Next transition...")
                        self._stop_event.wait(min(step_delay_sec, 1.5))
                        continue
                    unchanged_streak = 0

                    ans_text = ai_res.get("correct_option_text", "")
                    letter = ai_res.get("option_letter", "")
                    progress = ai_res.get("question_progress")
                    is_last = bool(ai_res.get("is_last_question", False))

                    ans_coords, next_coords, _ = self._resolve_click_coords(f5_core, ai_res, frame, ocr_data)
                    clicked_coords = None
                    clicked_next = None

                    if auto_click and ans_coords and not self._stop_event.is_set():
                        with self._lock:
                            self.state["phase"] = "clicking"
                        pyautogui.moveTo(ans_coords[0], ans_coords[1], duration=0.22)
                        if self._stop_event.is_set():
                            break
                        pyautogui.click()
                        clicked_coords = list(ans_coords)

                    if auto_next and next_coords and not self._stop_event.is_set():
                        self._stop_event.wait(0.4)
                        if not self._stop_event.is_set():
                            with self._lock:
                                self.state["phase"] = "next"
                            pyautogui.moveTo(next_coords[0], next_coords[1], duration=0.22)
                            if self._stop_event.is_set():
                                break
                            pyautogui.click()
                            clicked_next = list(next_coords)

                    # Re-capture hash only after clicking so visual_sig tracks current page cleanly
                    last_question_sig = q_sig
                    last_visual_sig = visual_sig if not clicked_next else ""
                    pending_last_question = is_last

                    with self._lock:
                        q_num = int(self.state.get("solved_count", 0)) + 1
                        self.state["solved_count"] = q_num
                        self.state["last_error"] = None
                        self.state["latest_answer"] = {
                            "question_num": q_num,
                            "question_progress": progress,
                            "is_last_question": is_last,
                            "option_letter": letter,
                            "correct_option_text": ans_text,
                            "confidence": ai_res.get("confidence", "High"),
                            "reason": ai_res.get("reason", ""),
                            "clicked_coords": clicked_coords,
                            "next_clicked": bool(clicked_next),
                            "next_coords": clicked_next,
                        }
                    tick_note = f"clicked {clicked_coords}" if clicked_coords else "option coords not found"
                    if clicked_next:
                        next_note = " -> Next clicked"
                    elif is_last:
                        next_note = " -> Final question!"
                    else:
                        next_note = " -> Next btn not found"
                    self._log(f"Q#{q_num}{f' ({progress})' if progress else ''}: {letter}) {ans_text} ({tick_note}{next_note})")

                    if is_last and not clicked_next:
                        with self._lock:
                            self.state["phase"] = "completed"
                            self.state["running"] = False
                        self._log("🏁 Final question answered (no Next button) — ready for manual Submit! Stopped cleanly.")
                        break

                    self._stop_event.wait(step_delay_sec)

                except pyautogui.FailSafeException:
                    self.stop("Stopped mid-run (mouse failsafe triggered at top-left corner).")
                    break
                except Exception as exc:
                    self._log(f"Loop error: {exc}")
                    self._stop_event.wait(1.5)
        finally:
            with self._lock:
                if self._run_token == run_token:
                    self.state["running"] = False
                    if self.state["phase"] not in ("completed", "error", "stopped"):
                        self.state["phase"] = "stopped"


exam_pilot_controller = _ExamPilotController()


def handle_exam_pilot_start(payload: Dict[str, Any] = None) -> Dict[str, Any]:
    p = payload or {}
    return exam_pilot_controller.start(
        countdown_sec=int(p.get("countdown_sec", 10)),
        step_delay_sec=float(p.get("step_delay_sec", 2.5)),
        auto_click=bool(p.get("auto_click", True)),
        auto_next=bool(p.get("auto_next", True)),
        api_base_url=p.get("api_base_url"),
        agent_id=p.get("agent_id"),
    )


def handle_exam_pilot_stop(payload: Dict[str, Any] = None) -> Dict[str, Any]:
    return exam_pilot_controller.stop("Stopped via ALOA Web controller.")


def handle_exam_pilot_status(payload: Dict[str, Any] = None) -> Dict[str, Any]:
    return {"success": True, "status": exam_pilot_controller.snapshot()}


def handle_exam_pilot_solve_once(payload: Dict[str, Any] = None) -> Dict[str, Any]:
    p = payload or {}
    return exam_pilot_controller.solve_once(
        auto_click=bool(p.get("auto_click", False)),
        auto_next=bool(p.get("auto_next", False)),
        api_base_url=p.get("api_base_url"),
        agent_id=p.get("agent_id"),
    )
