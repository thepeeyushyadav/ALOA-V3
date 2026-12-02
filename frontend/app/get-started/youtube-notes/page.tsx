"use client";

import { useState, useEffect, useCallback, useRef } from "react";
import Link from "next/link";
import Navbar from "@/components/Navbar";
import Footer from "@/components/Footer";
import { useAuth } from "@/components/auth/AuthProvider";

import { API_BASE_URL, authorizedFetch } from "@/lib/api";

const API = API_BASE_URL;

async function downloadProtectedNotesPdf(identifier: string, downloadFilename?: string | null) {
  const res = await authorizedFetch(`${API}/api/youtube-notes/download/${encodeURIComponent(identifier)}`);
  if (!res.ok) return;
  const blob = await res.blob();
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = downloadFilename || `${identifier}.pdf`;
  document.body.appendChild(link);
  link.click();
  link.remove();
  URL.revokeObjectURL(url);
}

// ── Types ─────────────────────────────────────────────────────────────────────
type UIState = "idle" | "generating" | "done" | "error";

interface Step {
  message: string;
  detail: string;
  status: "pending" | "active" | "done";
}

interface NoteResult {
  title: string;
  markdown: string;
  pdf_file: string | null;
  note_id: string;
}

interface HistoryItem {
  id: string;
  url: string;
  title: string;
  created_at: string;
  pdf_file: string | null;
  word_count: number;
}

// ── Simple markdown → HTML renderer (no extra libs) ───────────────────────────
function escapeHtml(str: string): string {
  return str
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;");
}

function formatInline(str: string): string {
  return escapeHtml(str)
    .replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>")
    .replace(/`([^`]+)`/g, '<code style="background:rgba(255,255,255,0.08);padding:1px 5px;border-radius:4px;font-size:0.75rem">$1</code>');
}

function renderMarkdown(md: string): string {
  const lines = md.split("\n");
  const html: string[] = [];
  let inCode = false;
  let codeBuf: string[] = [];

  for (const raw of lines) {
    const t = raw.trim();
    if (t.startsWith("```")) {
      if (inCode) {
        html.push(`<pre style="background:rgba(255,255,255,0.04);border:1px solid rgba(255,255,255,0.08);border-radius:10px;padding:12px;overflow-x:auto;font-size:0.76rem;line-height:1.6;margin:10px 0"><code>${escapeHtml(codeBuf.join("\n"))}</code></pre>`);
        codeBuf = [];
        inCode = false;
      } else {
        inCode = true;
      }
      continue;
    }
    if (inCode) {
      codeBuf.push(raw);
      continue;
    }
    if (t.startsWith("# "))    { html.push(`<h1>${formatInline(t.slice(2))}</h1>`); continue; }
    if (t.startsWith("## "))   { html.push(`<h2>${formatInline(t.slice(3))}</h2>`); continue; }
    if (t.startsWith("### "))  { html.push(`<h3>${formatInline(t.slice(4))}</h3>`); continue; }
    if (t.startsWith("#### ")) { html.push(`<h4 style="color:#7dd3fc;font-size:0.86rem;font-weight:600;margin:0.8rem 0 0.3rem">${formatInline(t.slice(5))}</h4>`); continue; }
    if (t === "---" || t === "***") { html.push('<hr style="border:none;border-top:1px solid rgba(255,255,255,0.08);margin:12px 0"/>'); continue; }
    if (t.startsWith("- ") || t.startsWith("* ")) { html.push(`<li>${formatInline(t.slice(2))}</li>`); continue; }
    const numMatch = t.match(/^\d+\.\s+(.+)$/);
    if (numMatch) { html.push(`<li>${formatInline(numMatch[1])}</li>`); continue; }
    if (t === "") { html.push("<br/>"); continue; }
    html.push(`<p>${formatInline(t)}</p>`);
  }
  return html.join("").replace(/(<li>.*?<\/li>)+/g, m => `<ul>${m}</ul>`);
}

function timeAgo(iso: string): string {
  const diff = Date.now() - new Date(iso).getTime();
  const mins = Math.floor(diff / 60000);
  if (mins < 1)  return "just now";
  if (mins < 60) return `${mins}m ago`;
  const hrs = Math.floor(mins / 60);
  if (hrs < 24)  return `${hrs}h ago`;
  return `${Math.floor(hrs / 24)}d ago`;
}

const INIT_STEPS: Step[] = [
  { message: "Reading video link",    detail: "Extracting video ID",           status: "pending" },
  { message: "Fetching captions",     detail: "Reading YouTube transcript",     status: "pending" },
  { message: "AI writing notes...",   detail: "Gemini structuring content",     status: "pending" },
  { message: "Saving files",          detail: "Creating PDF & Markdown",        status: "pending" },
];

// ── Page ──────────────────────────────────────────────────────────────────────
export default function YouTubeNotesPage() {
  const { user } = useAuth();
  const [ui, setUi]           = useState<UIState>("idle");
  const [url, setUrl]         = useState("");
  const [steps, setSteps]     = useState<Step[]>(INIT_STEPS);
  const [result, setResult]   = useState<NoteResult | null>(null);
  const [history, setHistory] = useState<HistoryItem[]>([]);
  const [historyLoading, setHistoryLoading] = useState(true);
  const [historyError, setHistoryError]     = useState("");
  const [historyHasMore, setHistoryHasMore] = useState(false);
  const [openingId, setOpeningId]           = useState<string | null>(null);
  const [confirmDeleteId, setConfirmDeleteId] = useState<string | null>(null);
  const [deletingId, setDeletingId]         = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState({ title: "", detail: "" });
  const [agentOffline, setAgentOffline] = useState(false);
  const inputRef = useRef<HTMLInputElement>(null);

  const loadHistory = useCallback(async (offset = 0, append = false) => {
    if (!append) setHistoryLoading(true);
    setHistoryError("");
    try {
      const res = await authorizedFetch(`${API}/api/youtube-notes/history?limit=10&offset=${offset}`);
      if (!res.ok) throw new Error("Could not load saved notes.");
      const data = await res.json();
      const items: HistoryItem[] = Array.isArray(data) ? data : (data.items || []);
      setHistory(prev => (append ? [...prev, ...items] : items));
      setHistoryHasMore(Boolean(!Array.isArray(data) && data.has_more));
    } catch {
      setHistoryError("Unable to load saved notes right now.");
    } finally {
      setHistoryLoading(false);
    }
  }, []);

  // Reset user-scoped state cleanly whenever authenticated account changes
  useEffect(() => {
    setResult(null);
    setHistory([]);
    setHistoryHasMore(false);
    setConfirmDeleteId(null);
    setUi("idle");
    setErrorMsg({ title: "", detail: "" });
    if (user?.id) {
      void loadHistory(0, false);
    } else {
      setHistoryLoading(false);
    }
  }, [user?.id, loadHistory]);

  const handleOpenSavedNote = async (item: HistoryItem) => {
    setOpeningId(item.id);
    setHistoryError("");
    try {
      const res = await authorizedFetch(`${API}/api/youtube-notes/${encodeURIComponent(item.id)}`);
      if (!res.ok) throw new Error("Failed to open saved note.");
      const note = await res.json();
      setResult({
        title: note.title || item.title,
        markdown: note.markdown || "",
        pdf_file: note.pdf_file || item.pdf_file,
        note_id: note.id || item.id,
      });
      setUrl(note.url || item.url || "");
      setUi("done");
    } catch {
      setHistoryError("Could not reopen the selected note.");
    } finally {
      setOpeningId(null);
    }
  };

  const handleDeleteNote = async (noteId: string) => {
    setDeletingId(noteId);
    setHistoryError("");
    try {
      const res = await authorizedFetch(`${API}/api/youtube-notes/${encodeURIComponent(noteId)}`, {
        method: "DELETE",
      });
      if (!res.ok) throw new Error("Delete failed.");
      setHistory(prev => prev.filter(n => n.id !== noteId));
      if (result?.note_id === noteId) {
        setResult(null);
        setUi("idle");
      }
      setConfirmDeleteId(null);
    } catch {
      setHistoryError("Failed to delete the selected note.");
    } finally {
      setDeletingId(null);
    }
  };

  // ── Generate ──────────────────────────────────────────────────────────────
  const handleGenerate = useCallback(async (videoUrl?: string) => {
    const u = (videoUrl ?? url).trim();
    if (!u) return;

    setUi("generating");
    setSteps(INIT_STEPS.map(s => ({ ...s, status: "pending" })));
    setResult(null);
    setAgentOffline(false);

    try {
      const res = await fetch(`${API}/api/youtube-notes/generate`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ url: u }),
      });

      const reader  = res.body!.getReader();
      const decoder = new TextDecoder();
      let sseBuffer = "";

      while (true) {
        const { done, value } = await reader.read();
        if (done) break;

        sseBuffer += decoder.decode(value, { stream: true });
        const lines = sseBuffer.split("\n");
        sseBuffer = lines.pop() ?? "";

        for (const line of lines) {
          if (!line.startsWith("data: ")) continue;
          const payload = JSON.parse(line.slice(6));

          if (payload.type === "step") {
            setSteps(prev => {
              const next = [...prev];
              if (next[payload.index]) {
                next[payload.index] = {
                  ...next[payload.index],
                  status: payload.status,
                  message: payload.message,
                  detail: payload.detail,
                };
              }
              // activate next step
              if (payload.status === "done" && next[payload.index + 1]?.status === "pending") {
                next[payload.index + 1] = { ...next[payload.index + 1], status: "active" };
              }
              return next;
            });
          }

          if (payload.type === "done") {
            setResult({
              title:    payload.title,
              markdown: payload.markdown,
              pdf_file: payload.pdf_file,
              note_id:  payload.note_id,
            });
            setUi("done");
            void loadHistory(0, false);
          }

          if (payload.type === "error") {
            setErrorMsg({ title: payload.message, detail: payload.detail });
            setUi("error");
            return;
          }
        }
      }
    } catch {
      setAgentOffline(true);
      setUi("idle");
    }
  }, [url, loadHistory]);

  function handleReset() {
    setUi("idle");
    setUrl("");
    setResult(null);
    setSteps(INIT_STEPS.map(s => ({ ...s, status: "pending" })));
    setTimeout(() => inputRef.current?.focus(), 100);
  }

  // ── Render ────────────────────────────────────────────────────────────────
  return (
    <main className="min-h-screen bg-[#0A0A0A] text-white">
      <Navbar variant="dark" />

      <div className="max-w-2xl mx-auto px-6 py-12 pb-24">

        {/* Back */}
        <Link href="/get-started"
          className="inline-flex items-center gap-2 text-sm text-neutral-500 hover:text-white transition-colors mb-8">
          <span>←</span><span>Back to modules</span>
        </Link>

        {/* Meta */}
        <div className="flex items-center gap-3 mb-2">
          <span className="text-xs font-mono text-neutral-500">04 / 10</span>
          <span className="text-xs text-neutral-400 bg-white/[0.04] border border-white/10 px-2.5 py-0.5 rounded-full">Productivity</span>
        </div>

        {/* Header */}
        <div className="flex items-center gap-4 mb-8">
          <div className="w-12 h-12 rounded-2xl bg-sky-400/10 border border-sky-400/20 flex items-center justify-center text-2xl shrink-0">🎬</div>
          <div>
            <h1 className="text-3xl font-light tracking-tight">YouTube Notes</h1>
            <p className="text-neutral-500 text-sm mt-0.5">Paste any lecture link — get structured PDF notes in seconds</p>
          </div>
        </div>

        {/* Agent offline */}
        {agentOffline && (
          <div className="mb-6 flex items-start gap-3 p-4 rounded-xl bg-red-500/5 border border-red-500/20">
            <span className="text-red-400 text-lg shrink-0">⚠</span>
            <div>
              <p className="text-sm text-white font-medium">ALOA Agent is not running</p>
              <p className="text-xs text-neutral-400 mt-1">Start it: <code className="text-sky-400 bg-white/[0.04] px-1.5 py-0.5 rounded">uvicorn backend.server:app --port 8000</code></p>
            </div>
          </div>
        )}

        {/* ── IDLE ── */}
        {ui === "idle" && (
          <div className="bg-white/[0.03] border border-white/[0.08] rounded-2xl p-6">
            <label className="text-xs font-medium tracking-[0.2em] uppercase text-neutral-500 block mb-4">
              YouTube lecture link
            </label>
            <div className="flex gap-3">
              <input
                ref={inputRef}
                type="text"
                value={url}
                onChange={e => setUrl(e.target.value)}
                onKeyDown={e => e.key === "Enter" && handleGenerate()}
                placeholder="https://youtube.com/watch?v=..."
                className="flex-1 bg-white/[0.04] border border-white/10 rounded-xl px-4 py-3 text-sm text-white placeholder:text-slate-400 outline-none focus:border-sky-400/40 transition-colors"
              />
              <button
                onClick={() => handleGenerate()}
                disabled={!url.trim()}
                className="bg-white text-black text-sm font-medium rounded-xl px-5 py-3 hover:bg-neutral-100 transition-colors disabled:opacity-30 disabled:cursor-not-allowed shrink-0"
              >
                Generate →
              </button>
            </div>
            <p className="text-xs text-neutral-600 mt-3">Works with any YouTube video that has captions (auto-generated or manual)</p>
          </div>
        )}

        {/* ── GENERATING ── */}
        {ui === "generating" && (
          <div className="bg-white/[0.02] border border-white/[0.08] rounded-2xl overflow-hidden">
            <div className="px-5 py-4 border-b border-white/[0.06] flex items-center gap-3">
              <div className="w-2 h-2 rounded-full bg-sky-400 animate-pulse shrink-0" />
              <span className="text-sm text-neutral-400">Generating notes...</span>
              <span className="text-xs text-neutral-600 ml-auto">takes 20–60s</span>
            </div>
            <div className="px-5 py-5 space-y-5">
              {steps.map((step, i) => (
                <div key={i} className="flex items-start gap-3">
                  <div className="shrink-0 mt-0.5">
                    {step.status === "done" && (
                      <div className="w-5 h-5 rounded-full bg-sky-400/10 border border-sky-400/30 flex items-center justify-center">
                        <span className="text-sky-400 text-[10px]">✓</span>
                      </div>
                    )}
                    {step.status === "active" && (
                      <div className="w-5 h-5 rounded-full border-2 border-sky-400/30 border-t-sky-400 animate-spin" />
                    )}
                    {step.status === "pending" && (
                      <div className="w-5 h-5 rounded-full border border-white/10" />
                    )}
                  </div>
                  <div className={step.status === "pending" ? "opacity-25" : ""}>
                    <p className="text-sm text-white">{step.message}</p>
                    <p className="text-xs text-neutral-500 mt-0.5">{step.detail}</p>
                  </div>
                </div>
              ))}
            </div>
          </div>
        )}

        {/* ── DONE ── */}
        {ui === "done" && result && (
          <>
            {/* Header card */}
            <div className="bg-white/[0.03] border border-white/[0.08] rounded-2xl p-5 flex items-center justify-between gap-4 mb-5">
              <div>
                <p className="text-xs text-neutral-500 mb-1">📄 Notes ready</p>
                <p className="text-base font-medium leading-tight">{result.title}</p>
              </div>
              <div className="flex gap-2 shrink-0">
                {result.pdf_file && (
                  <button
                    type="button"
                    onClick={() => void downloadProtectedNotesPdf(result.note_id || result.pdf_file!, result.pdf_file)}
                    className="bg-sky-400 text-black font-semibold text-sm rounded-xl px-4 py-2.5 hover:bg-sky-300 transition-colors flex items-center gap-2"
                  >
                    ⬇ Download PDF
                  </button>
                )}
              </div>
            </div>

            {/* Markdown preview */}
            <div className="flex items-center justify-between mb-3 px-1">
              <span className="text-[10px] tracking-widest uppercase text-neutral-600">Preview</span>
              <button
                onClick={() => navigator.clipboard.writeText(result.markdown)}
                className="text-[11px] text-neutral-500 bg-white/[0.04] border border-white/[0.08] rounded-lg px-3 py-1 hover:text-white transition-colors"
              >
                Copy Markdown
              </button>
            </div>

            <div
              className="bg-white/[0.02] border border-white/[0.08] rounded-2xl p-7 max-h-[520px] overflow-y-auto prose-dark mb-5"
              style={{ scrollbarWidth: "thin", scrollbarColor: "rgba(255,255,255,0.1) transparent" }}
              dangerouslySetInnerHTML={{ __html: renderMarkdown(result.markdown) }}
            />

            <div className="text-center">
              <button onClick={handleReset}
                className="text-xs text-neutral-500 hover:text-white border border-white/[0.08] hover:border-white/15 rounded-full px-5 py-2 transition-colors">
                ↺ Generate notes for another video
              </button>
            </div>
          </>
        )}

        {/* ── ERROR ── */}
        {ui === "error" && (
          <div className="border border-red-500/20 rounded-2xl p-6 bg-red-500/[0.03]">
            <div className="flex items-start gap-3 mb-4">
              <span className="text-red-400 text-xl shrink-0">⚠</span>
              <div>
                <p className="text-white font-medium">{errorMsg.title}</p>
                <p className="text-sm text-neutral-400 mt-1">{errorMsg.detail}</p>
              </div>
            </div>
            <button onClick={handleReset}
              className="w-full border border-white/10 text-neutral-400 hover:text-white text-sm rounded-xl py-3 transition-colors">
              Try again
            </button>
          </div>
        )}

        {/* ── HISTORY ── */}
        {(ui === "idle" || ui === "done") && (
          <div className="mt-10">
            <div className="flex items-center justify-between mb-4 px-1">
              <p className="text-[10px] tracking-widest uppercase text-neutral-500">
                Saved notes library
              </p>
              <button
                type="button"
                onClick={() => void loadHistory(0, false)}
                disabled={historyLoading}
                className="text-[11px] text-neutral-500 hover:text-white transition-colors"
              >
                {historyLoading ? "Loading..." : "Refresh"}
              </button>
            </div>

            {historyError && (
              <div className="mb-3 px-4 py-3 rounded-xl bg-red-500/[0.06] border border-red-500/20 text-xs text-red-300">
                {historyError}
              </div>
            )}

            {historyLoading && history.length === 0 ? (
              <div className="px-4 py-6 rounded-xl bg-white/[0.02] border border-white/[0.06] text-xs text-neutral-500 text-center">
                Loading your saved notes...
              </div>
            ) : history.length === 0 ? (
              <div className="px-4 py-6 rounded-xl bg-white/[0.02] border border-white/[0.06] text-xs text-neutral-500 text-center">
                No saved notes yet. Generate notes from any YouTube lecture above to save them to your account.
              </div>
            ) : (
              <div className="flex flex-col gap-2">
                {history.map(item => (
                  <div key={item.id}
                    className="flex flex-wrap sm:flex-nowrap items-center justify-between gap-3 px-4 py-3.5 bg-white/[0.02] border border-white/[0.06] rounded-xl hover:bg-white/[0.04] transition-colors">
                    <div className="min-w-0 flex-1">
                      <p className="text-sm text-neutral-200 truncate">{item.title}</p>
                      <div className="flex items-center gap-3 mt-1">
                        <span className="text-[11px] text-neutral-500">{timeAgo(item.created_at)}</span>
                        {item.word_count ? (
                          <span className="text-[11px] text-neutral-600">{item.word_count.toLocaleString()} words</span>
                        ) : null}
                      </div>
                    </div>
                    <div className="flex items-center gap-2 shrink-0">
                      <button
                        type="button"
                        onClick={() => void handleOpenSavedNote(item)}
                        disabled={openingId === item.id}
                        className="text-[11px] text-neutral-200 border border-white/10 hover:border-white/25 rounded-lg px-3 py-1.5 transition-colors"
                      >
                        {openingId === item.id ? "Opening..." : "Open"}
                      </button>
                      <button
                        type="button"
                        onClick={() => void downloadProtectedNotesPdf(item.id, item.pdf_file)}
                        className="text-[11px] text-sky-400 border border-sky-400/20 bg-sky-400/[0.06] rounded-lg px-3 py-1.5 hover:bg-sky-400/10 transition-colors"
                      >
                        ⬇ PDF
                      </button>
                      {confirmDeleteId === item.id ? (
                        <>
                          <button
                            type="button"
                            onClick={() => void handleDeleteNote(item.id)}
                            disabled={deletingId === item.id}
                            className="text-[11px] text-red-300 border border-red-500/35 bg-red-500/10 rounded-lg px-2.5 py-1.5 hover:bg-red-500/20 transition-colors"
                          >
                            {deletingId === item.id ? "Deleting..." : "Confirm"}
                          </button>
                          <button
                            type="button"
                            onClick={() => setConfirmDeleteId(null)}
                            className="text-[11px] text-neutral-500 hover:text-neutral-300 px-1.5 py-1.5"
                          >
                            Cancel
                          </button>
                        </>
                      ) : (
                        <button
                          type="button"
                          onClick={() => setConfirmDeleteId(item.id)}
                          className="text-[11px] text-neutral-500 hover:text-red-300 border border-white/[0.06] hover:border-red-500/25 rounded-lg px-2.5 py-1.5 transition-colors"
                        >
                          Delete
                        </button>
                      )}
                    </div>
                  </div>
                ))}
                {historyHasMore && (
                  <button
                    type="button"
                    onClick={() => void loadHistory(history.length, true)}
                    className="mt-2 w-full py-2.5 rounded-xl border border-white/[0.08] bg-white/[0.02] text-xs text-neutral-400 hover:text-white hover:border-white/20 transition-colors"
                  >
                    Load more saved notes
                  </button>
                )}
              </div>
            )}
          </div>
        )}

      </div>

      {/* Prose styles injected globally for the preview */}
      {/* suppressHydrationWarning: prevents content:'' quote mismatch between SSR and client */}
      <style suppressHydrationWarning>{`
        .prose-dark h1 { font-size:1.25rem; font-weight:600; margin-bottom:1rem; color:#fff; }
        .prose-dark h2 { font-size:1.1rem; font-weight:600; color:#38bdf8; margin:1.25rem 0 0.6rem; }
        .prose-dark h3 { font-size:0.95rem; font-weight:600; color:#38bdf8; margin:1.1rem 0 0.5rem; display:flex; align-items:center; gap:6px; }
        .prose-dark p  { font-size:0.8rem; color:rgba(255,255,255,0.6); line-height:1.8; margin-bottom:0.5rem; }
        .prose-dark ul { padding-left:1.2rem; margin-bottom:0.75rem; }
        .prose-dark li { font-size:0.8rem; color:rgba(255,255,255,0.6); line-height:1.8; }
        .prose-dark strong { color:rgba(255,255,255,0.85); font-weight:600; }
        .prose-dark br { display:block; margin:4px 0; content:''; }
      `}</style>

      <Footer />
    </main>
  );
}
