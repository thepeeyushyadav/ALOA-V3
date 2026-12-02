"""
ALOA V3 Companion Agent — Desktop User Interface
Provides visual connection status, pairing code display + TTL countdown,
one-click Cloud vs Local server switching, and approval confirmation modals.
"""

import time
import tkinter as tk
from tkinter import ttk, messagebox
import threading
from typing import Callable, Optional


class AgentAppUI:
    def __init__(
        self,
        on_close: Optional[Callable] = None,
        prod_url: str = "wss://aloa-v3.onrender.com/ws/agent",
        dev_url: str = "ws://localhost:8000/ws/agent",
        initial_server: str = "",
    ):
        self.on_close = on_close
        self.on_renew_code: Optional[Callable] = None
        self.on_switch_server: Optional[Callable[[str], None]] = None
        self.prod_url = prod_url
        self.dev_url = dev_url
        self.current_server = initial_server or prod_url

        self.root = None
        self.code_label = None
        self.ttl_label = None
        self.status_label = None
        self.status_dot = None
        self.server_btn = None
        self.renew_btn = None
        self.log_box = None

        self.current_code = "------"
        self._is_connected = False
        self._is_paired = False
        self._endpoint_name = self._host_label(self.current_server)
        self._expires_at = 0.0
        self._is_ready = threading.Event()

    @staticmethod
    def _host_label(ws_url: str) -> str:
        raw = (ws_url or "").split("//")[-1].split("/")[0]
        return raw or "backend"

    def set_callbacks(
        self,
        on_renew_code: Optional[Callable] = None,
        on_switch_server: Optional[Callable[[str], None]] = None,
        on_close: Optional[Callable] = None,
    ):
        if on_renew_code is not None:
            self.on_renew_code = on_renew_code
        if on_switch_server is not None:
            self.on_switch_server = on_switch_server
        if on_close is not None:
            self.on_close = on_close

    def wait_ready(self, timeout: float = 5.0) -> bool:
        return self._is_ready.wait(timeout=timeout)

    def start(self):
        """Run the Tkinter main loop in the current thread."""
        self.root = tk.Tk()
        self.root.title("THE ALOA V3 — Windows Companion")
        self.root.geometry("475x595")
        self.root.resizable(False, False)
        self.root.configure(bg="#0f172a")
        self.root.protocol("WM_DELETE_WINDOW", self._handle_close)

        style = ttk.Style()
        style.theme_use("clam")

        header = tk.Frame(self.root, bg="#1e293b", padx=16, pady=12)
        header.pack(fill="x")

        tk.Label(
            header,
            text="THE ALOA V3",
            font=("Segoe UI", 14, "bold"),
            fg="#f8fafc",
            bg="#1e293b",
        ).pack(anchor="w")

        tk.Label(
            header,
            text="Autonomous Laptop Operating Agent • Windows Companion",
            font=("Segoe UI", 8),
            fg="#94a3b8",
            bg="#1e293b",
        ).pack(anchor="w")

        # Connection + Server Switcher Bar
        status_bar = tk.Frame(self.root, bg="#0f172a", padx=16, pady=8)
        status_bar.pack(fill="x")

        left_stat = tk.Frame(status_bar, bg="#0f172a")
        left_stat.pack(side="left", fill="x", expand=True)

        self.status_dot = tk.Label(left_stat, text="●", font=("Segoe UI", 12), fg="#f59e0b", bg="#0f172a")
        self.status_dot.pack(side="left", padx=(0, 6))

        self.status_label = tk.Label(
            left_stat,
            text=f"Connecting to {self._endpoint_name}...",
            font=("Segoe UI", 9),
            fg="#cbd5e1",
            bg="#0f172a",
            anchor="w",
        )
        self.status_label.pack(side="left", fill="x", expand=True)

        self.server_btn = tk.Button(
            status_bar,
            text=self._switch_btn_label(),
            font=("Segoe UI", 8, "bold"),
            bg="#1e293b",
            fg="#38bdf8",
            activebackground="#334155",
            activeforeground="#f8fafc",
            relief="flat",
            padx=9,
            pady=4,
            cursor="hand2",
            command=self._handle_switch_server,
        )
        self.server_btn.pack(side="right")

        # Pairing Card
        card = tk.Frame(
            self.root,
            bg="#1e293b",
            padx=20,
            pady=14,
            relief="flat",
            highlightbackground="#334155",
            highlightthickness=1,
        )
        card.pack(fill="x", padx=16, pady=8)

        tk.Label(
            card,
            text="YOUR 6-CHARACTER PAIRING CODE",
            font=("Segoe UI", 8, "bold"),
            fg="#38bdf8",
            bg="#1e293b",
        ).pack()

        self.code_label = tk.Label(
            card,
            text=self.current_code,
            font=("Consolas", 26, "bold"),
            fg="#f8fafc",
            bg="#1e293b",
            pady=6,
        )
        self.code_label.pack()

        self.ttl_label = tk.Label(
            card,
            text="Waiting for cloud handshake...",
            font=("Segoe UI", 8),
            fg="#94a3b8",
            bg="#1e293b",
        )
        self.ttl_label.pack(pady=(0, 6))

        tk.Label(
            card,
            text="Paste this code into 'Connect Laptop' on aloav3.com (or localhost:3000).",
            font=("Segoe UI", 8),
            fg="#cbd5e1",
            bg="#1e293b",
        ).pack(pady=(0, 10))

        btn_row = tk.Frame(card, bg="#1e293b")
        btn_row.pack()

        tk.Button(
            btn_row,
            text="Copy Code",
            font=("Segoe UI", 9, "bold"),
            bg="#0284c7",
            fg="#ffffff",
            activebackground="#0369a1",
            activeforeground="#ffffff",
            relief="flat",
            padx=12,
            pady=4,
            cursor="hand2",
            command=self._copy_code,
        ).pack(side="left", padx=(0, 8))

        self.renew_btn = tk.Button(
            btn_row,
            text="New Code",
            font=("Segoe UI", 9, "bold"),
            bg="#334155",
            fg="#f8fafc",
            activebackground="#475569",
            activeforeground="#ffffff",
            relief="flat",
            padx=12,
            pady=4,
            cursor="hand2",
            command=self._handle_renew_code,
        )
        self.renew_btn.pack(side="left")

        # Activity Log Section
        log_frame = tk.Frame(self.root, bg="#0f172a", padx=16, pady=6)
        log_frame.pack(fill="both", expand=True)

        tk.Label(
            log_frame,
            text="Activity & Operation Log",
            font=("Segoe UI", 8, "bold"),
            fg="#64748b",
            bg="#0f172a",
        ).pack(anchor="w", pady=(0, 4))

        self.log_box = tk.Text(
            log_frame,
            font=("Consolas", 8),
            bg="#090d16",
            fg="#94a3b8",
            relief="flat",
            height=9,
            padx=8,
            pady=8,
            highlightbackground="#1e293b",
            highlightthickness=1,
        )
        self.log_box.pack(fill="both", expand=True)
        self.log_box.insert("end", f"[ALOA] Companion initialized -> {self.current_server}\n")
        self.log_box.configure(state="disabled")

        self._apply_connection_state()
        self._tick_ttl()
        self._is_ready.set()
        self.root.mainloop()

    def _switch_btn_label(self) -> str:
        is_local = "localhost" in self.current_server or "127.0.0.1" in self.current_server
        return "Use Cloud (aloav3.com)" if is_local else "Use Local (:8000)"

    def _handle_switch_server(self):
        is_local = "localhost" in self.current_server or "127.0.0.1" in self.current_server
        next_url = self.prod_url if is_local else self.dev_url
        self.current_server = next_url
        self.current_code = "------"
        self._is_paired = False
        self._expires_at = 0.0
        if self.server_btn:
            self.server_btn.config(text=self._switch_btn_label())
        if self.code_label:
            self.code_label.config(text=self.current_code)
        self.log(f"Switching target server to {next_url}...")
        if self.on_switch_server:
            self.on_switch_server(next_url)

    def _handle_renew_code(self):
        self._is_paired = False
        self.log("Requesting a fresh pairing code...")
        if self.on_renew_code:
            self.on_renew_code()

    def _tick_ttl(self):
        if self.root and self.ttl_label:
            if self._is_paired:
                self.ttl_label.config(text="Browser session paired & active", fg="#4ade80")
            elif self._is_connected and self._expires_at > 0:
                rem = int(self._expires_at - time.time())
                if rem > 0:
                    mins, secs = divmod(rem, 60)
                    self.ttl_label.config(text=f"Code valid for {mins:02d}:{secs:02d}", fg="#94a3b8")
                else:
                    self.ttl_label.config(text="Code expired — click 'New Code'", fg="#f59e0b")
            elif not self._is_connected:
                self.ttl_label.config(text="Connecting / waking backend...", fg="#94a3b8")
            self.root.after(1000, self._tick_ttl)

    def _copy_code(self):
        """Copy current pairing code to clipboard."""
        if self.root and self.current_code and self.current_code != "------":
            self.root.clipboard_clear()
            self.root.clipboard_append(self.current_code)
            self.log("Pairing code copied to clipboard.")

    def set_pairing_code(self, code: str, ttl_sec: int = 300):
        """Update pairing code and expiry countdown on the UI thread."""
        self.current_code = code or "------"
        self._is_paired = False
        self._expires_at = time.time() + max(30, int(ttl_sec or 300))
        if self.root and self.code_label:
            self.root.after(0, lambda c=self.current_code: self.code_label.config(text=c))

    def set_paired(self, paired: bool = True):
        """Mark companion UI cleanly when browser successfully pairs."""
        self._is_paired = paired
        self._apply_connection_state()

    def set_connected(self, is_connected: bool, endpoint_name: str = "aloa-v3.onrender.com", status_hint: str = ""):
        """Update connection dot and status label."""
        self._is_connected = is_connected
        self._endpoint_name = endpoint_name or self._endpoint_name
        if not is_connected:
            self._is_paired = False
        self._status_hint = status_hint
        self._apply_connection_state()

    def _apply_connection_state(self):
        if not self.root or not self.status_dot or not self.status_label:
            return

        def _update():
            if self._is_connected:
                self.status_dot.config(text="●", fg="#22c55e")
                suffix = " (Paired)" if self._is_paired else ""
                self.status_label.config(text=f"Connected to {self._endpoint_name}{suffix}")
            else:
                self.status_dot.config(text="●", fg="#f59e0b" if getattr(self, "_status_hint", "") else "#ef4444")
                msg = getattr(self, "_status_hint", "") or "Disconnected — Reconnecting..."
                self.status_label.config(text=msg)

        self.root.after(0, _update)

    def log(self, message: str):
        """Append a message to the UI activity box."""
        if not self.root or not self.log_box:
            return

        def _append():
            self.log_box.configure(state="normal")
            self.log_box.insert("end", f"> {message}\n")
            self.log_box.see("end")
            self.log_box.configure(state="disabled")

        self.root.after(0, _append)

    def ask_approval(self, title: str, message: str) -> bool:
        """
        Pop up an explicit user confirmation dialog on the desktop.
        Must be approved by the local user before executing system changes.
        """
        result = [False]
        event = threading.Event()

        def _ask():
            if self.root:
                try:
                    self.root.deiconify()
                    self.root.lift()
                    self.root.attributes("-topmost", True)
                except Exception:
                    pass
            res = messagebox.askyesno(
                f"ALOA Security Approval — {title}",
                f"{message}\n\nDo you want to allow this operation on your laptop?",
                parent=self.root,
            )
            if self.root:
                try:
                    self.root.attributes("-topmost", False)
                except Exception:
                    pass
            result[0] = res
            event.set()

        if self.root:
            self.root.after(0, _ask)
            event.wait()
            return result[0]
        return False

    def _handle_close(self):
        if self.on_close:
            self.on_close()
        if self.root:
            self.root.destroy()
            self.root = None
