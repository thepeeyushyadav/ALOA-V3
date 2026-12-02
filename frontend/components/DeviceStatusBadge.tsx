"use client";

import { useState, useEffect, useCallback } from "react";
import { createPortal } from "react-dom";
import { Laptop, CheckCircle2, AlertCircle, X, Download, Copy, Check } from "lucide-react";
import { API_BASE_URL, authorizedFetch, getWsUrl } from "@/lib/api";
import { useAuth } from "@/components/auth/AuthProvider";

export interface DeviceStatusBadgeProps {
  variant?: "light" | "dark";
}

export default function DeviceStatusBadge({ variant = "dark" }: DeviceStatusBadgeProps) {
  const { user, loading: authLoading } = useAuth();
  const [isOpen, setIsOpen] = useState(false);
  const [isPaired, setIsPaired] = useState(false);
  const [hostname, setHostname] = useState<string>("");
  const [pairingCode, setPairingCode] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [copiedCmd, setCopiedCmd] = useState(false);
  const [mounted, setMounted] = useState(false);

  useEffect(() => {
    setMounted(true);
  }, []);

  useEffect(() => {
    if (!isOpen) return;
    const prevOverflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") setIsOpen(false);
    };
    window.addEventListener("keydown", onKeyDown);
    return () => {
      document.body.style.overflow = prevOverflow;
      window.removeEventListener("keydown", onKeyDown);
    };
  }, [isOpen]);

  const companionWsUrl = getWsUrl("/ws/agent");
  const isLocalBackend =
    API_BASE_URL.includes("localhost") || API_BASE_URL.includes("127.0.0.1");
  const companionCliCommand = isLocalBackend
    ? "python -m aloa_agent.main"
    : `python -m aloa_agent.main --server ${companionWsUrl}`;

  // Initialize or retrieve user-isolated browser session ID
  const getSessionId = useCallback(() => {
    if (typeof window === "undefined" || !user) return "";
    let sid = localStorage.getItem("aloa_session_id");
    const owner = localStorage.getItem("aloa_session_owner");
    if (!sid || (owner && owner !== user.id)) {
      sid = `sess_${user.id.slice(0, 8)}_${Math.random().toString(36).substring(2, 10)}`;
      localStorage.setItem("aloa_session_id", sid);
      localStorage.setItem("aloa_session_owner", user.id);
      localStorage.setItem(`aloa_session_id_${user.id}`, sid);
    }
    return sid;
  }, [user]);

  // Poll device connection status
  const checkStatus = useCallback(async () => {
    if (authLoading || !user) {
      setIsPaired(false);
      setHostname("");
      setPairingCode("");
      setError(null);
      return;
    }
    const sid = getSessionId();
    if (!sid) return;
    try {
      const res = await authorizedFetch(`${API_BASE_URL}/api/device/status?session_id=${encodeURIComponent(sid)}`);
      if (res.ok) {
        const data = await res.json();
        if (data.online) {
          setIsPaired(true);
          setHostname(data.hostname || "Windows PC");
        } else {
          setIsPaired(false);
          setHostname("");
        }
      }
    } catch {
      // offline / unreachable
    }
  }, [authLoading, user, getSessionId]);

  useEffect(() => {
    if (!user && !authLoading) {
      setIsOpen(false);
      setIsPaired(false);
      setHostname("");
      setPairingCode("");
      setError(null);
    }
  }, [user, authLoading]);

  useEffect(() => {
    checkStatus();
    const interval = setInterval(checkStatus, 10000);
    if (typeof window !== "undefined") {
      window.addEventListener("aloa-device-status-changed", checkStatus);
    }
    return () => {
      clearInterval(interval);
      if (typeof window !== "undefined") {
        window.removeEventListener("aloa-device-status-changed", checkStatus);
      }
    };
  }, [checkStatus]);

  const handlePair = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!pairingCode.trim() || !user) return;
    setError(null);
    setLoading(true);

    const sid = getSessionId();
    try {
      const res = await authorizedFetch(`${API_BASE_URL}/api/device/pair`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ session_id: sid, code: pairingCode.trim() }),
      });
      const data = await res.json();
      if (res.ok && data.success) {
        setIsPaired(true);
        setHostname(data.hostname || "Windows PC");
        setIsOpen(false);
        setPairingCode("");
        if (typeof window !== "undefined") {
          window.dispatchEvent(new Event("aloa-device-status-changed"));
        }
      } else {
        setError(data.detail || data.error || "Invalid or expired pairing code.");
      }
    } catch {
      setError("Failed to connect to backend server. Please try again.");
    } finally {
      setLoading(false);
    }
  };

  const handleDisconnect = async () => {
    const sid = localStorage.getItem("aloa_session_id");
    if (sid && user) {
      try {
        await authorizedFetch(`${API_BASE_URL}/api/device/unpair`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ session_id: sid }),
        });
      } catch {
        // Ignore network errors while disconnecting locally.
      }
    }
    localStorage.removeItem("aloa_session_id");
    localStorage.removeItem("aloa_session_owner");
    if (user) {
      localStorage.removeItem(`aloa_session_id_${user.id}`);
    }
    setIsPaired(false);
    setHostname("");
    setPairingCode("");
    setError(null);
    setIsOpen(false);
    if (typeof window !== "undefined") {
      window.dispatchEvent(new Event("aloa-device-status-changed"));
    }
  };

  return (
    <>
      {/* Navbar Pill */}
      <button
        onClick={() => setIsOpen(true)}
        className={`flex items-center gap-2 px-3 py-1.5 rounded-full text-xs font-medium transition-all ${
          isPaired
            ? variant === "light"
              ? "bg-emerald-50 text-emerald-700 border border-emerald-300 hover:bg-emerald-100"
              : "bg-emerald-500/10 text-emerald-400 border border-emerald-500/30 hover:bg-emerald-500/20"
            : variant === "light"
              ? "bg-neutral-100 text-neutral-700 border border-neutral-300 hover:bg-neutral-200 hover:text-neutral-900"
              : "bg-white/[0.05] text-neutral-300 border border-white/10 hover:border-white/20"
        }`}
        title="ALOA Windows Companion Connection Status"
      >
        <span
          className={`h-2 w-2 rounded-full ${
            isPaired
              ? "bg-emerald-500 animate-pulse"
              : variant === "light"
                ? "bg-neutral-400"
                : "bg-neutral-500"
          }`}
        />
        <Laptop size={14} />
        <span>{isPaired ? hostname : "Connect Laptop"}</span>
      </button>

      {/* Modal Dialog (Portaled to document.body so ancestor transforms/blur never trap fixed positioning) */}
      {isOpen &&
        mounted &&
        createPortal(
          <div
            data-lenis-prevent
            onClick={() => setIsOpen(false)}
            className="fixed inset-0 z-[9999] flex items-center justify-center p-4 bg-black/75 backdrop-blur-sm text-left"
          >
            <div
              role="dialog"
              aria-modal="true"
              aria-label={isPaired ? "Connected Windows Laptop" : "Connect Your Laptop"}
              onClick={(e) => e.stopPropagation()}
              className="relative w-full max-w-md max-h-[90vh] overflow-y-auto bg-[#0F172A] border border-slate-700 rounded-2xl shadow-2xl p-5 text-slate-100"
            >
              {/* Close button */}
              <button
                type="button"
                onClick={() => setIsOpen(false)}
                aria-label="Close modal"
                className="absolute top-4 right-4 text-slate-400 hover:text-white transition-colors"
              >
                <X size={20} />
              </button>

              {/* Header */}
              <div className="flex items-center gap-3 mb-4 pr-7">
                <div
                  className={`p-2 rounded-xl ${
                    isPaired ? "bg-emerald-500/20 text-emerald-400" : "bg-sky-500/20 text-sky-400"
                  }`}
                >
                  <Laptop size={22} />
                </div>
                <div>
                  <h3 className="text-base font-semibold text-white">
                    {isPaired ? "Connected Windows Laptop" : "Connect Your Laptop"}
                  </h3>
                  <p className="text-xs text-slate-400">
                    {isPaired
                      ? "Your computer is ready for local operations"
                      : "Link your PC to execute local features"}
                  </p>
                </div>
              </div>

              {isPaired ? (
                <div className="space-y-4">
                  <div className="p-4 rounded-xl bg-slate-800/60 border border-slate-700/80 space-y-2">
                    <div className="flex items-center gap-2 text-emerald-400 text-sm font-medium">
                      <CheckCircle2 size={16} />
                      <span>Active Connection Verified</span>
                    </div>
                    <p className="text-xs text-slate-300">
                      Device: <strong className="text-white">{hostname}</strong>
                    </p>
                    <p className="text-xs text-slate-400">
                      Operating system actions like App Manager, System Doctor, and Local Code Healing will execute safely on this machine.
                    </p>
                  </div>

                  <button
                    type="button"
                    onClick={handleDisconnect}
                    className="w-full py-2.5 rounded-xl border border-red-500/30 text-red-400 hover:bg-red-500/10 text-xs font-semibold transition-colors"
                  >
                    Disconnect Laptop
                  </button>
                </div>
              ) : (
                <form onSubmit={handlePair} className="space-y-3.5">
                  <div className="p-3 rounded-xl bg-slate-800/50 border border-slate-700 text-xs text-slate-300 space-y-1">
                    <p className="font-semibold text-white">Where to get the pairing code:</p>
                    <ol className="list-decimal pl-4 space-y-0.5 text-slate-300">
                      <li>
                        Download &amp; open <strong>ALOA Windows Companion</strong> (<code>aloa-agent.exe</code>).
                      </li>
                      <li>
                        Wait for the green dot (<code className="text-sky-300">{isLocalBackend ? "localhost:8000" : "aloa-v3.onrender.com"}</code>) to show a <strong>6-character code</strong>.
                      </li>
                      <li>
                        Enter the code below within 5 minutes (use <strong>New Code</strong> if expired).
                      </li>
                    </ol>
                  </div>

                  <div>
                    <label className="block text-xs font-medium text-slate-300 mb-1.5">
                      6-Character Pairing Code
                    </label>
                    <input
                      type="text"
                      maxLength={6}
                      placeholder="e.g. A7B2X9"
                      value={pairingCode}
                      onChange={(e) =>
                        setPairingCode(e.target.value.replace(/[^a-zA-Z0-9]/g, "").toUpperCase())
                      }
                      className="w-full text-center tracking-widest text-lg font-mono py-2 px-4 rounded-xl bg-slate-900 border border-slate-700 text-white placeholder-slate-600 focus:outline-none focus:border-sky-500 transition-colors uppercase"
                    />
                  </div>

                  {error && (
                    <div className="flex items-start gap-2 p-2.5 rounded-lg bg-red-500/10 border border-red-500/30 text-red-400 text-xs">
                      <AlertCircle size={14} className="shrink-0 mt-0.5" />
                      <span>
                        {error} Ensure the Companion window shows a green dot and click &ldquo;New
                        Code&rdquo; if 5 minutes elapsed.
                      </span>
                    </div>
                  )}

                  <button
                    type="submit"
                    disabled={loading || pairingCode.trim().length < 6}
                    className="w-full py-2.5 rounded-xl bg-sky-500 hover:bg-sky-400 disabled:opacity-50 disabled:pointer-events-none text-slate-950 font-semibold text-xs transition-all shadow-md shadow-sky-500/20"
                  >
                    {loading ? "Verifying..." : "Pair Laptop"}
                  </button>

                  <div className="text-center pt-0.5 space-y-1">
                    <a
                      href="https://github.com/thepeeyushyadav/ALOA-V3/releases/latest/download/aloa-agent.exe"
                      target="_blank"
                      rel="noreferrer"
                      className="inline-flex items-center gap-1.5 text-xs font-medium text-sky-400 hover:text-sky-300 hover:underline"
                    >
                      <Download size={13} />
                      <span>Download ALOA Companion Agent (.exe)</span>
                    </a>
                    <p className="text-[10px] text-slate-500">
                      If Windows SmartScreen warns on first launch, choose More info → Run anyway.
                    </p>
                  </div>

                  <details className="rounded-xl bg-slate-900/90 border border-slate-800 px-3 py-2 text-left">
                    <summary className="cursor-pointer text-[11px] font-medium text-slate-400 hover:text-slate-200 select-none">
                      Developer terminal fallback command
                    </summary>
                    <div className="mt-2 space-y-1.5">
                      <div className="flex justify-end">
                        <button
                          type="button"
                          onClick={() => {
                            void navigator.clipboard.writeText(companionCliCommand);
                            setCopiedCmd(true);
                            setTimeout(() => setCopiedCmd(false), 1800);
                          }}
                          className="inline-flex items-center gap-1 text-[11px] text-sky-400 hover:text-sky-300"
                        >
                          {copiedCmd ? <Check size={12} /> : <Copy size={12} />}
                          <span>{copiedCmd ? "Copied" : "Copy"}</span>
                        </button>
                      </div>
                      <code className="block text-[11px] font-mono text-slate-200 break-all bg-black/40 rounded-lg px-2.5 py-1.5 border border-slate-800">
                        {companionCliCommand}
                      </code>
                    </div>
                  </details>
                </form>
              )}
            </div>
          </div>,
          document.body
        )}
    </>
  );
}
