"use client";

import { useState, useEffect, useCallback, useRef } from "react";
import { createPortal } from "react-dom";
import Link from "next/link";
import Navbar from "@/components/Navbar";
import Footer from "@/components/Footer";
import DeviceStatusBadge from "@/components/DeviceStatusBadge";
import { useAuth } from "@/components/auth/AuthProvider";
import { API_BASE_URL } from "@/lib/api";

const API = API_BASE_URL;

interface LatestAnswer {
  question_num: number;
  question_progress?: string | null;
  is_last_question?: boolean;
  option_letter?: string;
  correct_option_text: string;
  confidence: string;
  reason?: string;
  clicked_coords?: number[] | null;
  next_clicked?: boolean;
}

interface PilotStatus {
  running: boolean;
  phase: string;
  countdown_remaining: number;
  solved_count: number;
  latest_answer: LatestAnswer | null;
  logs: string[];
  last_error: string | null;
}

type BackendHealth = "checking" | "ready" | "offline" | "wrong_server" | "isolated";

interface DocumentPictureInPictureApi {
  requestWindow: (opts?: { width?: number; height?: number }) => Promise<Window>;
  window?: Window | null;
}

const PHASE_META: Record<string, { label: string; color: string }> = {
  idle:      { label: "Idle · Ready to Start",                    color: "text-neutral-400" },
  countdown: { label: "Switch to MCQ Tab Now!",                   color: "text-amber-400" },
  scanning:  { label: "Scanning Exam Screen (Vision + OCR)...",   color: "text-sky-400" },
  solving:   { label: "AI Solving Question...",                   color: "text-sky-400" },
  clicking:  { label: "Ticking Correct Option...",                color: "text-emerald-400" },
  next:      { label: "Auto-Clicking Next...",                    color: "text-emerald-400" },
  completed: { label: "Completed · Quiz Finished",                color: "text-emerald-400" },
  stopped:   { label: "Stopped by User",                          color: "text-amber-300" },
  error:     { label: "Error — Check Backend / Companion",        color: "text-red-400" },
};

export default function ExamPilotPage() {
  const { user } = useAuth();
  const [status, setStatus] = useState<PilotStatus>({
    running: false,
    phase: "idle",
    countdown_remaining: 0,
    solved_count: 0,
    latest_answer: null,
    logs: ["Press Start Pilot, then switch to your MCQ tab."],
    last_error: null,
  });

  useEffect(() => {
    setStatus({
      running: false,
      phase: "idle",
      countdown_remaining: 0,
      solved_count: 0,
      latest_answer: null,
      logs: ["Press Start Pilot, then switch to your MCQ tab."],
      last_error: null,
    });
  }, [user?.id]);
  const [countdownSec, setCountdownSec] = useState(10);
  const [stepDelaySec, setStepDelaySec] = useState(2.2);
  const [autoClick, setAutoClick] = useState(true);
  const [autoNext, setAutoNext] = useState(true);
  const [busy, setBusy] = useState(false);
  const [stopping, setStopping] = useState(false);
  const [isRemoteAgent, setIsRemoteAgent] = useState(false);
  const [cloudUnpaired, setCloudUnpaired] = useState(false);
  const [backendHealth, setBackendHealth] = useState<BackendHealth>("checking");
  const [isHudPopout, setIsHudPopout] = useState(false);
  const [errorBanner, setErrorBanner] = useState<string | null>(null);
  const [pipContainer, setPipContainer] = useState<HTMLElement | null>(null);
  const pipWindowRef = useRef<Window | null>(null);

  const getSessionId = () =>
    typeof window !== "undefined" ? localStorage.getItem("aloa_session_id") : null;

  useEffect(() => {
    if (typeof window !== "undefined") {
      const params = new URLSearchParams(window.location.search);
      setIsHudPopout(params.get("hud") === "1");
    }
    return () => {
      if (pipWindowRef.current && !pipWindowRef.current.closed) {
        pipWindowRef.current.close();
      }
    };
  }, []);

  const fetchStatus = useCallback(async () => {
    try {
      const sid = getSessionId();
      const qs = sid ? `?session_id=${encodeURIComponent(sid)}` : "";
      const res = await fetch(`${API}/api/exam-pilot/status${qs}`);
      if (res.status === 404) {
        setBackendHealth("wrong_server");
        return;
      }
      if (!res.ok) {
        setBackendHealth("offline");
        return;
      }
      const contentType = res.headers.get("content-type") || "";
      if (!contentType.includes("application/json")) {
        setBackendHealth("offline");
        return;
      }
      const data = await res.json();
      setIsRemoteAgent(Boolean(data.is_remote_agent));
      setCloudUnpaired(Boolean(data.cloud_unpaired));
      setErrorBanner(null);

      if (data.status) {
        setStatus(data.status);
        const lastErr: string = data.status.last_error || "";
        if (lastErr.toLowerCase().includes("blank desktop capture")) {
          setBackendHealth("isolated");
        } else {
          setBackendHealth("ready");
        }
      } else {
        setBackendHealth("ready");
      }
    } catch {
      setBackendHealth("offline");
    }
  }, []);

  useEffect(() => {
    fetchStatus();
    if (typeof window === "undefined") return;
    const onDeviceChanged = () => {
      fetchStatus();
    };
    window.addEventListener("aloa-device-status-changed", onDeviceChanged);
    return () => window.removeEventListener("aloa-device-status-changed", onDeviceChanged);
  }, [fetchStatus]);

  // Sequential non-overlapping live polling while autopilot is active
  useEffect(() => {
    if (!status.running) return;
    let cancelled = false;
    let timer: ReturnType<typeof setTimeout> | null = null;
    const pollDelay = isRemoteAgent ? 750 : 450;

    const tick = async () => {
      await fetchStatus();
      if (!cancelled) {
        timer = setTimeout(tick, pollDelay);
      }
    };
    timer = setTimeout(tick, pollDelay);

    return () => {
      cancelled = true;
      if (timer) clearTimeout(timer);
    };
  }, [status.running, isRemoteAgent, fetchStatus]);

  // Background reconnect check when offline, wrong server, or awaiting laptop pairing
  useEffect(() => {
    if (status.running || (backendHealth === "ready" && !cloudUnpaired)) return;
    const id = setInterval(fetchStatus, 2500);
    return () => clearInterval(id);
  }, [status.running, backendHealth, cloudUnpaired, fetchStatus]);

  async function handleStart() {
    setBusy(true);
    setErrorBanner(null);
    try {
      const sid = getSessionId();
      const res = await fetch(`${API}/api/exam-pilot/start`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          session_id: sid || undefined,
          countdown_sec: countdownSec,
          step_delay_sec: stepDelaySec,
          auto_click: autoClick,
          auto_next: autoNext,
        }),
      });
      if (res.status === 404) {
        setBackendHealth("wrong_server");
        setErrorBanner(
          "Port 8000 is running an outdated backend without Exam Pilot. Double-click start-backend.bat in ALOA-V3-GitHub."
        );
        return;
      }
      const contentType = res.headers.get("content-type") || "";
      if (!contentType.includes("application/json")) {
        setBackendHealth("offline");
        return;
      }
      const data = await res.json();
      if (!res.ok) {
        setErrorBanner(data.detail || "Could not start Exam Pilot.");
      } else if (data.status) {
        setBackendHealth("ready");
        setStatus(data.status);
      }
      await fetchStatus();
    } catch {
      setBackendHealth("offline");
    } finally {
      setBusy(false);
    }
  }

  async function handleStop() {
    setStopping(true);
    setErrorBanner(null);
    // Immediate UI feedback so Stop feels instant while request is in flight
    setStatus((prev) => ({
      ...prev,
      running: false,
      countdown_remaining: 0,
      phase: prev.phase === "completed" ? "completed" : "stopped",
    }));
    try {
      const sid = getSessionId();
      const res = await fetch(`${API}/api/exam-pilot/stop`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ session_id: sid || undefined }),
      });
      const contentType = res.headers.get("content-type") || "";
      if (contentType.includes("application/json")) {
        const data = await res.json();
        if (data.status) {
          setStatus(data.status);
        }
      }
    } catch {
      setBackendHealth("offline");
    } finally {
      setStopping(false);
    }
  }

  async function handleSolveOnce() {
    setBusy(true);
    setErrorBanner(null);
    try {
      const sid = getSessionId();
      const res = await fetch(`${API}/api/exam-pilot/solve-once`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          session_id: sid || undefined,
          auto_click: autoClick,
          auto_next: false,
        }),
      });
      if (res.status === 404) {
        setBackendHealth("wrong_server");
        return;
      }
      const contentType = res.headers.get("content-type") || "";
      if (!contentType.includes("application/json")) {
        setBackendHealth("offline");
        return;
      }
      const data = await res.json();
      if (!res.ok || data.success === false) {
        const msg = data.detail || data.error || "Scan failed.";
        if (String(msg).toLowerCase().includes("blank desktop capture")) {
          setBackendHealth("isolated");
        }
        setErrorBanner(msg);
      } else {
        await fetchStatus();
      }
    } catch {
      setBackendHealth("offline");
    } finally {
      setBusy(false);
    }
  }

  async function handleOpenFloatingSlider() {
    if (typeof window === "undefined") return;

    // Prefer Chrome/Edge Document Picture-in-Picture for a true Always-On-Top floating slider
    const docPip = (window as unknown as { documentPictureInPicture?: DocumentPictureInPictureApi })
      .documentPictureInPicture;

    if (docPip && typeof docPip.requestWindow === "function") {
      try {
        if (pipWindowRef.current && !pipWindowRef.current.closed) {
          pipWindowRef.current.focus();
          return;
        }
        const pipWin = await docPip.requestWindow({ width: 360, height: 390 });
        pipWindowRef.current = pipWin;
        pipWin.document.title = "ALOA Pilot";

        // Copy styles from parent document so Tailwind utility classes render crisply
        Array.from(document.styleSheets).forEach((sheet) => {
          try {
            if (sheet.cssRules) {
              const style = pipWin.document.createElement("style");
              style.textContent = Array.from(sheet.cssRules)
                .map((rule) => rule.cssText)
                .join("\n");
              pipWin.document.head.appendChild(style);
            }
          } catch {
            if (sheet.href) {
              const link = pipWin.document.createElement("link");
              link.rel = "stylesheet";
              link.href = sheet.href;
              pipWin.document.head.appendChild(link);
            }
          }
        });

        pipWin.document.body.style.margin = "0";
        pipWin.document.body.style.backgroundColor = "#0A0A0A";
        pipWin.document.body.style.color = "#ffffff";

        const mount = pipWin.document.createElement("div");
        pipWin.document.body.appendChild(mount);
        setPipContainer(mount);

        pipWin.addEventListener("pagehide", () => {
          setPipContainer(null);
          pipWindowRef.current = null;
        });
        return;
      } catch {
        // Fall back to regular popup window below
      }
    }

    const left = Math.max(window.screen.availWidth - 440, 0);
    window.open(
      "/get-started/exam-pilot?hud=1",
      "ALOAExamPilotSlider",
      `width=420,height=680,left=${left},top=60,resizable=yes,scrollbars=yes`
    );
  }

  const phaseInfo = PHASE_META[status.phase] || PHASE_META.idle;
  const ans = status.latest_answer;
  const canStart = backendHealth !== "offline" && backendHealth !== "wrong_server" && !cloudUnpaired;

  return (
    <main className="min-h-screen bg-[#0A0A0A] text-white">
      {!isHudPopout && <Navbar variant="dark" />}

      <div className={`${isHudPopout ? "max-w-md px-4 py-5" : "max-w-xl px-6 py-12 pb-24"} mx-auto`}>
        {!isHudPopout && (
          <>
            <Link
              href="/get-started"
              className="inline-flex items-center gap-2 text-sm text-neutral-500 hover:text-white transition-colors mb-8"
            >
              <span>←</span>
              <span>Back to modules</span>
            </Link>

            <div className="flex items-center gap-3 mb-2">
              <span className="text-xs font-mono text-neutral-500">05 / 10</span>
              <span className="text-xs text-neutral-400 bg-white/[0.04] border border-white/10 px-2.5 py-0.5 rounded-full">
                Productivity
              </span>
            </div>

            <div className="flex items-center justify-between gap-4 mb-8">
              <div className="flex items-center gap-4">
                <div className="w-12 h-12 rounded-2xl bg-sky-400/10 border border-sky-400/20 flex items-center justify-center text-2xl shrink-0">
                  🤖
                </div>
                <div>
                  <h1 className="text-3xl font-light tracking-tight">Exam Pilot</h1>
                  <p className="text-neutral-500 text-sm mt-0.5">
                    Vision AI slider — ticks MCQs, clicks Next &amp; stops when test ends
                  </p>
                </div>
              </div>
              <button
                onClick={handleOpenFloatingSlider}
                className="text-xs text-sky-400 border border-sky-400/25 bg-sky-400/[0.06] hover:bg-sky-400/15 rounded-xl px-3.5 py-2 transition-colors shrink-0"
              >
                {pipContainer ? "Floating Active ✓" : "Float HUD ↗"}
              </button>
            </div>
          </>
        )}

        {/* Backend / Desktop Access Diagnostics */}
        {backendHealth === "offline" && (
          <div className="mb-5 flex items-start gap-3 p-4 rounded-xl bg-red-500/5 border border-red-500/20">
            <span className="text-red-400 text-lg shrink-0">⚠</span>
            <div className="flex-1 min-w-0">
              <p className="text-sm text-white font-medium">Local Windows Backend Not Running</p>
              <p className="text-xs text-neutral-400 mt-1.5 leading-relaxed">
                Exam Pilot needs the ALOA backend running in your Windows desktop session so it can see the exam tab and click options.
              </p>
              <p className="text-xs text-neutral-300 mt-2">
                Double-click{" "}
                <code className="text-sky-400 bg-white/[0.06] px-1.5 py-0.5 rounded">start-backend.bat</code>{" "}
                in <code className="text-neutral-300">ALOA-V3-GitHub</code> — this page will auto-connect.
              </p>
            </div>
          </div>
        )}

        {backendHealth === "wrong_server" && (
          <div className="mb-5 flex items-start gap-3 p-4 rounded-xl bg-red-500/5 border border-red-500/25">
            <span className="text-red-400 text-lg shrink-0">⚠</span>
            <div className="flex-1 min-w-0">
              <p className="text-sm text-white font-medium">Older ALOA Server Running on Port 8000</p>
              <p className="text-xs text-neutral-400 mt-1 leading-relaxed">
                Port 8000 responded with 404 (missing Exam Pilot routes). Double-click{" "}
                <code className="text-sky-400 bg-white/[0.06] px-1.5 py-0.5 rounded">start-backend.bat</code>{" "}
                in <code className="text-neutral-300">ALOA-V3-GitHub</code> to replace it with the updated backend.
              </p>
            </div>
          </div>
        )}

        {backendHealth === "isolated" && (
          <div className="mb-5 flex items-start gap-3 p-4 rounded-xl bg-amber-500/5 border border-amber-500/25">
            <span className="text-amber-400 text-lg shrink-0">🖥</span>
            <div className="flex-1 min-w-0">
              <p className="text-sm text-white font-medium">Screen Access Blocked (Isolated Shell)</p>
              <p className="text-xs text-neutral-400 mt-1 leading-relaxed">
                Backend was launched inside a background IDE sandbox that cannot see your display or move your cursor. Double-click{" "}
                <code className="text-sky-400 bg-white/[0.06] px-1.5 py-0.5 rounded">start-backend.bat</code>{" "}
                from Windows Explorer to launch it on your real desktop.
              </p>
            </div>
          </div>
        )}

        {cloudUnpaired && (
          <div className="mb-5 flex flex-col sm:flex-row sm:items-center justify-between gap-3 p-4 rounded-xl bg-amber-500/5 border border-amber-500/20">
            <div className="flex items-start gap-3">
              <span className="text-amber-400 text-lg shrink-0">💻</span>
              <div>
                <p className="text-sm text-white font-medium">Connect Windows Companion Agent</p>
                <p className="text-xs text-neutral-400 mt-1">
                  In cloud mode, click <span className="text-white">Connect Laptop</span> and enter the 6-character pairing code from your ALOA Companion app.
                </p>
              </div>
            </div>
            <div className="shrink-0">
              <DeviceStatusBadge variant="dark" />
            </div>
          </div>
        )}

        {errorBanner && (
          <div className="mb-5 p-3.5 rounded-xl bg-red-500/10 border border-red-500/25 text-xs text-red-300">
            {errorBanner}
          </div>
        )}

        {/* ── CHROME EXTENSION SLIDER HUD CARD ── */}
        <div className="rounded-2xl border border-white/[0.1] bg-white/[0.03] overflow-hidden shadow-2xl">
          {/* Header Bar */}
          <div className="px-5 py-4 border-b border-white/[0.07] bg-white/[0.02] flex items-center justify-between gap-3">
            <div className="flex items-center gap-3 min-w-0">
              <div className="w-8 h-8 rounded-xl bg-sky-400 text-black flex items-center justify-center text-sm font-bold shrink-0">
                A
              </div>
              <div className="min-w-0">
                <p className="text-sm font-medium truncate">Exam Pilot Slider</p>
                <p className="text-[11px] text-neutral-400 truncate">
                  {isRemoteAgent
                    ? "Paired Laptop · Screen-Lock Safe"
                    : backendHealth === "ready"
                      ? "Local Windows Agent · Ready"
                      : "Waiting for Local Desktop Backend..."}
                </p>
              </div>
            </div>

            {status.running ? (
              <button
                onClick={handleStop}
                disabled={stopping}
                className="bg-red-500 text-white text-xs font-semibold rounded-full px-4 py-2 hover:bg-red-400 transition-colors shrink-0 disabled:opacity-60"
              >
                ■ Stop Pilot
              </button>
            ) : (
              <button
                onClick={handleStart}
                disabled={busy || !canStart}
                className="bg-sky-400 text-black text-xs font-semibold rounded-full px-4 py-2 hover:bg-sky-300 transition-colors shrink-0 disabled:opacity-45"
              >
                {busy ? "Starting..." : "▶ Start Pilot"}
              </button>
            )}
          </div>

          <div className="p-5 space-y-4">
            {/* Autopilot Settings */}
            <div className="rounded-xl border border-white/[0.07] bg-black/40 p-4 space-y-3 text-xs">
              <div className="flex items-center justify-between gap-3">
                <span className="text-neutral-400">Tab Switch Countdown</span>
                <select
                  value={countdownSec}
                  onChange={(e) => setCountdownSec(Number(e.target.value))}
                  disabled={status.running}
                  className="bg-[#141414] border border-white/10 rounded-lg px-2.5 py-1 text-white font-mono outline-none disabled:opacity-50"
                >
                  <option value={5}>5 sec</option>
                  <option value={10}>10 sec</option>
                  <option value={15}>15 sec</option>
                </select>
              </div>

              <div className="flex items-center justify-between gap-3">
                <span className="text-neutral-400">Delay Between MCQs</span>
                <select
                  value={stepDelaySec}
                  onChange={(e) => setStepDelaySec(Number(e.target.value))}
                  disabled={status.running}
                  className="bg-[#141414] border border-white/10 rounded-lg px-2.5 py-1 text-white font-mono outline-none disabled:opacity-50"
                >
                  <option value={1.5}>1.5 sec</option>
                  <option value={2.2}>2.2 sec</option>
                  <option value={3.5}>3.5 sec</option>
                </select>
              </div>

              <label className="flex items-center justify-between gap-3 cursor-pointer">
                <span className="text-neutral-400">Auto-Tick Correct Option</span>
                <input
                  type="checkbox"
                  checked={autoClick}
                  onChange={(e) => setAutoClick(e.target.checked)}
                  disabled={status.running}
                  className="accent-sky-400 w-4 h-4"
                />
              </label>

              <label className="flex items-center justify-between gap-3 cursor-pointer">
                <span className="text-neutral-400">Auto-Click Next Until Test Ends</span>
                <input
                  type="checkbox"
                  checked={autoNext}
                  onChange={(e) => setAutoNext(e.target.checked)}
                  disabled={status.running}
                  className="accent-sky-400 w-4 h-4"
                />
              </label>
            </div>

            {/* Live Status Strip */}
            <div className="px-4 py-3 rounded-xl border border-white/[0.07] bg-white/[0.03] flex items-center justify-between gap-2 text-xs">
              <div className="flex items-center gap-2 min-w-0">
                <span
                  className={`w-2 h-2 rounded-full shrink-0 ${
                    status.running
                      ? "bg-sky-400 animate-pulse"
                      : status.phase === "completed"
                        ? "bg-emerald-400"
                        : "bg-neutral-500"
                  }`}
                />
                <span className={`font-medium truncate ${phaseInfo.color}`}>
                  {status.phase === "countdown"
                    ? `Switch to MCQ tab in ${status.countdown_remaining}s...`
                    : phaseInfo.label}
                </span>
              </div>
              <span className="font-mono text-neutral-400 shrink-0">
                Solved: {status.solved_count}
              </span>
            </div>

            {/* Answer Output Box (NO MCQs shown here — Answer ONLY) */}
            <div className="rounded-xl border border-sky-400/30 bg-sky-400/[0.04] p-4 space-y-2">
              <div className="flex items-center justify-between text-[11px]">
                <span className="font-mono tracking-widest uppercase text-sky-400">
                  Latest Answer
                </span>
                <span className="font-mono text-neutral-400">
                  {ans
                    ? `Q #${ans.question_num}${ans.question_progress ? ` (${ans.question_progress})` : ""} · ${ans.confidence}`
                    : "Waiting"}
                </span>
              </div>

              <div className="text-lg font-medium text-white leading-snug">
                {ans
                  ? `${ans.option_letter ? `${ans.option_letter}) ` : ""}${ans.correct_option_text}`
                  : "— Waiting for exam screen —"}
              </div>

              <p className="text-xs text-neutral-400 leading-relaxed">
                {ans?.reason
                  ? ans.reason
                  : "Start Pilot dabate hi countdown shuru hoga. Apni MCQ tab open karein — ALOA khud option tick karke Next dabata rahega."}
              </p>

              {ans && (
                <div className="pt-1 flex flex-wrap items-center gap-3 text-[11px] text-neutral-500 font-mono">
                  <span>
                    {ans.clicked_coords
                      ? `✓ Option clicked (${ans.clicked_coords[0]}, ${ans.clicked_coords[1]})`
                      : "• Option not clicked"}
                  </span>
                  <span>
                    {ans.next_clicked
                      ? "✓ Next clicked"
                      : ans.is_last_question
                        ? "🏁 Final Q (Submit manually)"
                        : "• Next not clicked"}
                  </span>
                </div>
              )}
            </div>

            {/* Activity Logs */}
            <div className="rounded-xl border border-white/[0.06] bg-black/50 p-3.5 text-xs space-y-1.5">
              <div className="flex items-center justify-between">
                <span className="font-mono text-[10px] tracking-widest uppercase text-neutral-500">
                  Activity Log
                </span>
                {!status.running && (
                  <button
                    onClick={handleSolveOnce}
                    disabled={busy || !canStart}
                    className="text-[11px] text-sky-400 hover:text-sky-300 transition-colors disabled:opacity-40"
                  >
                    Scan Screen Once →
                  </button>
                )}
              </div>
              <div className="max-h-36 overflow-y-auto space-y-1 font-mono text-[11px] text-neutral-400">
                {status.logs.map((entry, idx) => (
                  <div key={idx}>{entry}</div>
                ))}
              </div>
            </div>
          </div>

          {/* Bottom Safety Strip */}
          <div className="px-5 py-3 border-t border-white/[0.06] bg-white/[0.02] flex flex-wrap items-center justify-between gap-2 text-[11px] text-neutral-500">
            <span>
              Mid-Run Stop: <code className="text-neutral-300">F8</code> ·{" "}
              <code className="text-neutral-300">2× Esc</code> ·{" "}
              <code className="text-neutral-300">Ctrl+Alt+S</code> · top-left corner
            </span>
            <span>Gemini Vision + OCR Fallback</span>
          </div>
        </div>
      </div>

      {/* Always-On-Top Document Picture-in-Picture Floating Slider Portal */}
      {pipContainer &&
        createPortal(
          <div className="p-3.5 bg-[#0A0A0A] text-white min-h-screen font-sans space-y-3 select-none">
            <div className="flex items-center justify-between gap-2 pb-2.5 border-b border-white/10">
              <div className="flex items-center gap-2 min-w-0">
                <span className="w-6 h-6 rounded-lg bg-sky-400 text-black text-xs font-bold flex items-center justify-center shrink-0">
                  A
                </span>
                <div className="min-w-0">
                  <p className="text-xs font-semibold truncate">ALOA Pilot</p>
                  <p className={`text-[10px] truncate ${phaseInfo.color}`}>
                    {status.phase === "countdown"
                      ? `Switch to MCQ in ${status.countdown_remaining}s`
                      : phaseInfo.label}
                  </p>
                </div>
              </div>

              {status.running ? (
                <button
                  onClick={handleStop}
                  disabled={stopping}
                  className="bg-red-500 hover:bg-red-400 text-white text-xs font-semibold rounded-full px-3.5 py-1.5 shrink-0"
                >
                  ■ Stop
                </button>
              ) : (
                <button
                  onClick={handleStart}
                  disabled={busy || !canStart}
                  className="bg-sky-400 hover:bg-sky-300 text-black text-xs font-semibold rounded-full px-3.5 py-1.5 shrink-0 disabled:opacity-40"
                >
                  ▶ Start
                </button>
              )}
            </div>

            <div className="rounded-xl border border-sky-400/30 bg-sky-400/[0.05] p-3 space-y-1.5">
              <div className="flex items-center justify-between text-[10px] font-mono text-sky-400">
                <span>LATEST ANSWER</span>
                <span className="text-neutral-400">
                  Solved: {status.solved_count}
                  {ans?.question_progress ? ` (${ans.question_progress})` : ""}
                </span>
              </div>
              <p className="text-sm font-medium text-white leading-snug">
                {ans
                  ? `${ans.option_letter ? `${ans.option_letter}) ` : ""}${ans.correct_option_text}`
                  : "Waiting for MCQ screen..."}
              </p>
              {ans?.reason && (
                <p className="text-[11px] text-neutral-400 leading-snug">{ans.reason}</p>
              )}
            </div>

            <div className="text-[10px] font-mono text-neutral-500 flex items-center justify-between pt-1">
              <span>Stop: F8 · 2× Esc · Ctrl+Alt+S</span>
              <span>{status.phase}</span>
            </div>
          </div>,
          pipContainer
        )}

      {!isHudPopout && <Footer />}
    </main>
  );
}
