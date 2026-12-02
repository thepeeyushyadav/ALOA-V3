"""
ALOA V3 Companion Agent — WebSocket Client
Maintains an encrypted, outbound WebSocket tunnel to the ALOA cloud backend.
Bypasses firewalls and NAT without router port forwarding.
"""

import os
import sys
import json
import time
import socket
import asyncio
import logging
import platform
import websockets
from urllib.parse import urlparse
from typing import Optional, Callable, Set
from aloa_agent.actions import (
    handle_app_install,
    handle_app_uninstall,
    handle_app_launch,
    handle_app_close,
    handle_system_metrics,
    handle_system_cleanup,
    handle_process_kill,
    handle_browse_folder,
    handle_code_healer_scan,
    handle_code_healer_run,
    handle_code_healer_apply,
    handle_code_healer_read_file,
    handle_exam_pilot_start,
    handle_exam_pilot_stop,
    handle_exam_pilot_status,
    handle_exam_pilot_solve_once,
    handle_auto_deploy_scan,
    handle_auto_deploy_push_local,
)

logger = logging.getLogger("aloa.agent_client")
logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")

def _ws_url_to_http_base(ws_url: str) -> str:
    """Convert Companion WebSocket URL (ws/wss) to backend HTTP(S) base URL."""
    parsed = urlparse((ws_url or "").strip())
    if not parsed.netloc:
        return ""
    scheme = "https" if parsed.scheme == "wss" else "http"
    return f"{scheme}://{parsed.netloc}"


class AgentClient:
    def __init__(self, server_url: str, ui=None):
        self.server_url = server_url
        self.api_base_url = _ws_url_to_http_base(server_url)
        self.ui = ui
        self.running = True
        self.agent_id: Optional[str] = None
        self.pairing_code: Optional[str] = None
        self.ws = None
        self._loop: Optional[asyncio.AbstractEventLoop] = None
        self._reconnect_requested = False
        self._tasks: Set[asyncio.Task] = set()

    def stop(self):
        self.running = False
        for t in list(self._tasks):
            t.cancel()
        if self._loop and self.ws:
            try:
                asyncio.run_coroutine_threadsafe(self.ws.close(), self._loop)
            except Exception:
                pass

    def request_new_code(self):
        """Request a fresh 6-character pairing code from the connected cloud backend."""
        if not self._loop or not self.ws:
            return
        try:
            asyncio.run_coroutine_threadsafe(
                self.ws.send(json.dumps({"type": "RENEW_CODE"})),
                self._loop,
            )
        except Exception as exc:
            logger.warning(f"Failed requesting new pairing code: {exc}")

    def switch_server(self, new_server_url: str):
        """Switch backend WebSocket URL live and reconnect immediately."""
        clean = (new_server_url or "").strip()
        if not clean:
            return
        self.server_url = clean
        self.api_base_url = _ws_url_to_http_base(clean)
        self._reconnect_requested = True
        if self._loop and self.ws:
            try:
                asyncio.run_coroutine_threadsafe(self.ws.close(), self._loop)
            except Exception:
                pass

    async def run(self):
        """Persistent connection loop with exponential backoff and Render cold-start tolerance."""
        self._loop = asyncio.get_running_loop()
        if self.ui and hasattr(self.ui, "wait_ready"):
            await self._loop.run_in_executor(None, self.ui.wait_ready, 5.0)

        delay = 2
        while self.running:
            self._reconnect_requested = False
            host_name = _ws_url_to_http_base(self.server_url).replace("https://", "").replace("http://", "")
            try:
                if self.ui:
                    hint = f"Waking {host_name}..." if "onrender.com" in host_name else f"Connecting to {host_name}..."
                    self.ui.set_connected(False, host_name, status_hint=hint)
                    self.ui.log(f"Connecting to {self.server_url}...")

                async with websockets.connect(
                    self.server_url,
                    open_timeout=60,
                    ping_interval=20,
                    ping_timeout=15,
                ) as ws:
                    self.ws = ws
                    delay = 2  # reset backoff on success

                    # 1. Send handshake metadata
                    metadata = {
                        "type": "HANDSHAKE",
                        "hostname": socket.gethostname(),
                        "os": f"{platform.system()} {platform.release()}",
                        "version": "3.0.0",
                        "timestamp": time.time(),
                    }
                    await ws.send(json.dumps(metadata))

                    # 2. Receive welcome / pairing code
                    msg_raw = await ws.recv()
                    data = json.loads(msg_raw)
                    if data.get("type") in ("REGISTERED", "PAIRING_CODE"):
                        self.agent_id = data.get("agent_id")
                        self.pairing_code = data.get("pairing_code")
                        ttl = int(data.get("ttl") or 300)
                        logger.info(f"Registered as {self.agent_id}. Pairing Code: {self.pairing_code}")
                        if self.ui:
                            self.ui.set_connected(True, host_name)
                            self.ui.set_pairing_code(self.pairing_code, ttl_sec=ttl)
                            self.ui.log(f"Connected to {host_name}. Pairing Code: {self.pairing_code}")

                    # 3. Message loop (concurrent dispatch so STOP/STATUS never block behind long actions)
                    async for message in ws:
                        if not self.running:
                            break
                        task = asyncio.create_task(self._process_message_safe(message))
                        self._tasks.add(task)
                        task.add_done_callback(self._tasks.discard)

            except (websockets.ConnectionClosed, ConnectionRefusedError, TimeoutError, socket.gaierror) as e:
                self.ws = None
                if self._reconnect_requested:
                    delay = 1
                    continue
                logger.warning(f"Connection lost: {e}. Reconnecting in {delay}s...")
                if self.ui:
                    self.ui.set_connected(False, host_name)
                    self.ui.log(f"Connection dropped ({type(e).__name__}). Retrying in {int(delay)}s...")
                await asyncio.sleep(delay)
                delay = min(delay * 1.5, 30)
            except Exception as e:
                self.ws = None
                if self._reconnect_requested:
                    delay = 1
                    continue
                logger.error(f"Unexpected client error: {e}")
                if self.ui:
                    self.ui.set_connected(False, host_name)
                    self.ui.log(f"Error: {e}. Retrying in {int(delay)}s...")
                await asyncio.sleep(delay)
                delay = min(delay * 1.5, 30)

    async def _process_message_safe(self, raw_message: str):
        try:
            await self._process_message(json.loads(raw_message))
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            logger.exception(f"Failed processing agent message: {exc}")

    async def _process_message(self, data: dict):
        """Handle incoming command or control messages from cloud."""
        msg_type = data.get("type")
        request_id = data.get("request_id")
        action = data.get("action")
        payload = data.get("payload", {})

        if msg_type == "PAIRING_CODE":
            self.pairing_code = data.get("pairing_code")
            ttl = int(data.get("ttl") or 300)
            logger.info(f"Renewed pairing code: {self.pairing_code}")
            if self.ui and self.pairing_code:
                self.ui.set_pairing_code(self.pairing_code, ttl_sec=ttl)
                self.ui.log(f"Fresh pairing code generated: {self.pairing_code}")
            return

        if msg_type == "PAIRED":
            logger.info("Browser session paired successfully.")
            if self.ui:
                self.ui.set_paired(True)
                self.ui.log("Browser session paired! Laptop ready for remote commands.")
            return

        if msg_type == "ACTION_DISPATCH":
            logger.info(f"Received action: {action} (request_id={request_id})")
            if self.ui:
                self.ui.log(f"Action received: {action}")

            # Run action handler (with user approval if system-changing)
            loop = asyncio.get_event_loop()
            result = await loop.run_in_executor(None, self._execute_action_with_consent, action, payload)

            # Send response back to cloud
            response = {
                "type": "ACTION_RESULT" if result.get("success", False) else "ACTION_ERROR",
                "request_id": request_id,
                "data": result,
                "error": result.get("error") if not result.get("success") else None
            }
            if self.ws:
                await self.ws.send(json.dumps(response))
                if self.ui:
                    self.ui.log(f"Action {action} completed: {'Success' if result.get('success') else 'Failed'}")

    def _execute_action_with_consent(self, action: str, payload: dict) -> dict:
        """Enforces mandatory local user approval for destructive/system operations."""
        try:
            # 1. System Insights & Metrics (Read-only -> no destructive confirmation needed)
            if action in ("SYSTEM_METRICS", "GET_SYSTEM_METRICS"):
                return handle_system_metrics(payload)

            # 2. Browse Folder Dialog (Opens native picker -> user selects explicitly)
            elif action == "BROWSE_FOLDER":
                return handle_browse_folder(payload)

            # 3. App Installation / Launch
            elif action in ("APP_MANAGER_EXECUTE", "APP_INSTALL"):
                app_name = payload.get("app_name", "Application")
                action_type = payload.get("action", "install")

                if action_type == "open":
                    return handle_app_launch(payload)

                # Require desktop approval
                if self.ui:
                    approved = self.ui.ask_approval(
                        "Application Management",
                        f"ALOA Web requested to {action_type.upper()}: '{app_name}' via Winget."
                    )
                    if not approved:
                        return {"success": False, "error": f"Operation '{action_type} {app_name}' was denied by the local user."}

                if action_type == "install":
                    return handle_app_install(payload)
                elif action_type == "uninstall":
                    return handle_app_uninstall(payload)
                elif action_type == "close":
                    return handle_app_close(payload)
                return {"success": False, "error": f"Unsupported app action: {action_type}"}

            # 4. System Cleanup (Clearing temp / recycle bin)
            elif action in ("SYSTEM_CLEANUP", "CLEANUP"):
                if self.ui:
                    approved = self.ui.ask_approval(
                        "Disk Cleanup",
                        "ALOA Web requested to clean Windows Temp files and empty the Recycle Bin."
                    )
                    if not approved:
                        return {"success": False, "error": "Disk cleanup was denied by the local user."}
                return handle_system_cleanup(payload)

            # 5. Process Termination
            elif action in ("KILL_PROCESS", "PROCESS_KILL"):
                proc_name = payload.get("process_name") or payload.get("pid")
                if self.ui:
                    approved = self.ui.ask_approval(
                        "Process Termination",
                        f"ALOA Web requested to terminate process: '{proc_name}'."
                    )
                    if not approved:
                        return {"success": False, "error": f"Termination of {proc_name} was denied by the local user."}
                return handle_process_kill(payload)

            # 6. Code Healer - Project Scan
            elif action in ("CODE_HEALER_SCAN", "CH_SCAN"):
                return handle_code_healer_scan(payload)

            # 7. Code Healer - Project Run (Requires local user consent)
            elif action in ("CODE_HEALER_RUN", "CH_RUN"):
                cmd = payload.get("run_command", "")
                folder = payload.get("folder", "")
                if self.ui:
                    approved = self.ui.ask_approval(
                        "Code Execution",
                        f"ALOA Web requested to run project:\n'{cmd}'\nin folder:\n'{folder}'"
                    )
                    if not approved:
                        return {"success": False, "error": "Project execution was denied by the local user."}
                return handle_code_healer_run(payload)

            # 8. Code Healer - Apply Patch (Requires local user consent)
            elif action in ("CODE_HEALER_APPLY", "CH_APPLY"):
                fix_file = payload.get("fix_file", "")
                if self.ui:
                    approved = self.ui.ask_approval(
                        "Code Healer Patch",
                        f"ALOA Web requested to apply code fix to file:\n'{fix_file}'"
                    )
                    if not approved:
                        return {"success": False, "error": f"Patch application to {fix_file} was denied by the local user."}
                return handle_code_healer_apply(payload)

            # 9. Code Healer - Read File for Diff
            elif action in ("CODE_HEALER_READ_FILE", "CH_READ_FILE"):
                return handle_code_healer_read_file(payload)

            # 10. Exam Pilot - Autonomous Quiz Solver
            elif action == "EXAM_PILOT_START":
                if self.ui:
                    approved = self.ui.ask_approval(
                        "Exam Pilot Autopilot",
                        "ALOA Web requested to start Exam Pilot screen scan & auto-click loop."
                    )
                    if not approved:
                        return {"success": False, "error": "Exam Pilot start denied by local user."}
                enriched = {
                    **payload,
                    "api_base_url": payload.get("api_base_url") or self.api_base_url,
                    "agent_id": payload.get("agent_id") or self.agent_id,
                }
                return handle_exam_pilot_start(enriched)

            elif action == "EXAM_PILOT_STOP":
                return handle_exam_pilot_stop(payload)

            elif action == "EXAM_PILOT_STATUS":
                return handle_exam_pilot_status(payload)

            elif action == "EXAM_PILOT_SOLVE_ONCE":
                enriched = {
                    **payload,
                    "api_base_url": payload.get("api_base_url") or self.api_base_url,
                    "agent_id": payload.get("agent_id") or self.agent_id,
                }
                return handle_exam_pilot_solve_once(enriched)

            # 11. Auto Deployer — Scan & Push (Requires local consent before Git push)
            elif action in ("AUTO_DEPLOY_SCAN", "AUTO_DEPLOYER_SCAN"):
                return handle_auto_deploy_scan(payload)

            elif action in ("AUTO_DEPLOY_PUSH", "AUTO_DEPLOYER_PUSH"):
                repo_name = payload.get("repo_name", "")
                folder = payload.get("folder", "")
                if self.ui:
                    approved = self.ui.ask_approval(
                        "Auto Deployer Git Push",
                        f"ALOA Web requested to push folder:\n'{folder}'\nto GitHub repository '{repo_name}'."
                    )
                    if not approved:
                        return {"success": False, "error": "Auto Deployer push was denied by the local user."}
                return handle_auto_deploy_push_local(payload)

            else:
                return {"success": False, "error": f"Unknown or unsupported local action: {action}"}

        except Exception as e:
            logger.exception("Error executing local action")
            return {"success": False, "error": str(e)}
