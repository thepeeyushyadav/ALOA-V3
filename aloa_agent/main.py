"""
THE ALOA V3 — Windows Companion Application Entry Point
Usage:
  python -m aloa_agent.main [--server wss://aloa-v3.onrender.com/ws/agent]
"""

import os
import sys
import argparse
import asyncio
import threading
from aloa_agent.ui import AgentAppUI
from aloa_agent.client import AgentClient

DEFAULT_PROD_URL = "wss://aloa-v3.onrender.com/ws/agent"
DEFAULT_DEV_URL = "ws://localhost:8000/ws/agent"


def main():
    default_ws = DEFAULT_PROD_URL if getattr(sys, "frozen", False) else DEFAULT_DEV_URL
    parser = argparse.ArgumentParser(description="ALOA V3 Windows Companion Agent")
    parser.add_argument(
        "--server",
        type=str,
        default=os.environ.get("ALOA_SERVER_URL", default_ws),
        help=f"Backend WebSocket URL (default: {default_ws})",
    )
    parser.add_argument(
        "--cloud",
        action="store_true",
        help=f"Connect directly to production Render backend ({DEFAULT_PROD_URL})",
    )
    parser.add_argument(
        "--no-ui",
        action="store_true",
        help="Run without graphical window (terminal logging only)",
    )
    args = parser.parse_args()
    target_ws = DEFAULT_PROD_URL if args.cloud else args.server

    ui = None
    if not args.no_ui:
        ui = AgentAppUI(
            prod_url=DEFAULT_PROD_URL,
            dev_url=DEFAULT_DEV_URL,
            initial_server=target_ws,
        )

    client = AgentClient(server_url=target_ws, ui=ui)
    if ui:
        ui.set_callbacks(
            on_renew_code=client.request_new_code,
            on_switch_server=client.switch_server,
            on_close=client.stop,
        )

    def run_async_loop():
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        try:
            loop.run_until_complete(client.run())
        finally:
            loop.close()

    # Start WebSocket client in dedicated worker thread
    t = threading.Thread(target=run_async_loop, daemon=True)
    t.start()

    if ui:
        ui.start()
    else:
        print(f"[ALOA] Windows Agent running headlessly connecting to {args.server}. Press Ctrl+C to exit.")
        try:
            while True:
                threading.Event().wait(1)
        except KeyboardInterrupt:
            client.stop()
            print("[ALOA] Agent shutting down.")

if __name__ == "__main__":
    main()
