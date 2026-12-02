"use client";

import React, { useState, useRef, useCallback, useEffect } from "react";
import {
  motion,
  AnimatePresence,
  useMotionValue,
  useSpring,
  useMotionTemplate,
  useTransform,
} from "framer-motion";
import {
  Rocket,
  FolderOpen,
  UploadCloud,
  GitBranch,
  Terminal,
  CheckCircle2,
  XCircle,
  Loader2,
  ArrowRight,
  Copy,
  Check,
  ExternalLink,
  KeyRound,
  ShieldCheck,
  Sparkles,
  Server,
  Globe,
  Cpu,
  Link2,
  HelpCircle,
  RotateCcw,
  Eye,
  EyeOff,
  Folder,
  ArrowUp,
  Search,
  Layers,
  AlertTriangle,
} from "lucide-react";
import Navbar from "@/components/Navbar";
import Footer from "@/components/Footer";
import DeviceStatusBadge from "@/components/DeviceStatusBadge";
import OperationHistorySection, { type HistoryDisplayRow } from "@/components/features/OperationHistorySection";
import { useAuth } from "@/components/auth/AuthProvider";
import { API_BASE_URL } from "@/lib/api";
import { EASE } from "@/lib/motion";

const API = API_BASE_URL;

// ── Types ────────────────────────────────────────────────────────────────────
type SequenceMode = "auto" | "frontend" | "backend" | "fullstack";
type SourceMode = "upload" | "browse" | "github";
type FullstackLayout = "separate" | "monorepo";

interface LocalhostHit {
  file: string;
  line: number;
  matched_url: string;
  snippet: string;
}

interface UrlTargets {
  recommended_env_key: string;
  detected_env_keys: string[];
  localhost_hits: LocalhostHit[];
  has_env_production: boolean;
}

interface DetectResult {
  workspace_id: string;
  source_kind: string;
  framework: string;
  framework_display: string;
  deploy_target: "vercel" | "render" | "both";
  build_command: string;
  start_command: string;
  project_name: string;
  is_fullstack: boolean;
  frontend_path: string;
  backend_path: string;
  env_vars: Record<string, string>;
  env_var_keys: string[];
  url_targets: UrlTargets;
  source_file_count: number;
}

interface DirListing {
  current_path: string;
  parent_path: string;
  shortcuts: { name: string; path: string }[];
  dirs: { name: string; path: string }[];
}

interface PipelineStep {
  index: number;
  title: string;
  detail: string;
  status: "pending" | "running" | "done" | "error";
  url?: string;
}

interface TokenStatus {
  github?: { valid: boolean; username?: string; scopes?: string[]; error?: string };
  render?: { valid: boolean; workspace_name?: string; owner_id?: string; error?: string };
  vercel?: { valid: boolean; username?: string; email?: string; error?: string };
}

interface LaunchResult {
  github_url?: string;
  backend_github_url?: string;
  frontend_github_url?: string;
  render_url?: string;
  vercel_url?: string;
  framework?: string;
  project_name?: string;
  wire_summary?: {
    modified_files?: string[];
    env_key?: string;
    backend_url?: string;
  };
}

interface SourceSlotState {
  sourceMode: SourceMode;
  folderPath: string;
  githubUrl: string;
  workspaceId: string;
  detect: DetectResult | null;
  uploading: boolean;
  detecting: boolean;
  error: string;
  repoName: string;
  buildCmd: string;
  startCmd: string;
}

const INITIAL_SLOT: SourceSlotState = {
  sourceMode: "upload",
  folderPath: "",
  githubUrl: "",
  workspaceId: "",
  detect: null,
  uploading: false,
  detecting: false,
  error: "",
  repoName: "",
  buildCmd: "",
  startCmd: "",
};

const UPLOAD_SKIP_PREFIXES = new Set([
  "node_modules",
  ".git",
  ".next",
  "dist",
  "build",
  "out",
  ".vercel",
  "__pycache__",
  "venv",
  ".venv",
  "env",
  ".pytest_cache",
]);

function arrayBufferToBase64(buffer: ArrayBuffer): string {
  const bytes = new Uint8Array(buffer);
  let binary = "";
  const chunk = 0x8000;
  for (let i = 0; i < bytes.length; i += chunk) {
    binary += String.fromCharCode(...Array.from(bytes.subarray(i, i + chunk)));
  }
  return btoa(binary);
}

// ── Reusable Token Input with Show/Hide, Guide & Verification Pill ──────────
function TokenCard({
  id,
  label,
  badge,
  accent,
  value,
  onChange,
  placeholder,
  status,
  verifying,
  onVerify,
  guideTitle,
  guideSteps,
  guideUrl,
}: {
  id: string;
  label: string;
  badge: string;
  accent: string;
  value: string;
  onChange: (v: string) => void;
  placeholder: string;
  status?: { valid: boolean; info?: string; error?: string };
  verifying?: boolean;
  onVerify?: () => void;
  guideTitle: string;
  guideSteps: string[];
  guideUrl: string;
}) {
  const [reveal, setReveal] = useState(false);
  const [showGuide, setShowGuide] = useState(false);

  return (
    <div className="rounded-xl border border-white/[0.08] bg-white/[0.02] p-4 transition-colors hover:border-white/[0.14]">
      <div className="flex flex-wrap items-center justify-between gap-2 mb-2.5">
        <div className="flex items-center gap-2">
          <KeyRound size={14} style={{ color: accent }} />
          <label htmlFor={id} className="text-xs font-semibold tracking-[0.08em] uppercase text-neutral-300">
            {label}
          </label>
          <span
            className="text-[10px] font-mono px-2 py-0.5 rounded-full border"
            style={{
              color: accent,
              borderColor: `${accent}35`,
              backgroundColor: `${accent}12`,
            }}
          >
            {badge}
          </span>
        </div>

        <div className="flex items-center gap-3">
          {status?.valid && (
            <span className="inline-flex items-center gap-1 text-[11px] font-medium text-emerald-400">
              <CheckCircle2 size={12} />
              {status.info || "Verified"}
            </span>
          )}
          {onVerify && value.trim().length > 6 && (
            <button
              type="button"
              onClick={onVerify}
              disabled={verifying}
              className="text-[11px] font-medium text-sky-400 hover:text-sky-300 transition-colors disabled:opacity-50"
            >
              {verifying ? "Checking…" : "Verify token"}
            </button>
          )}
          <button
            type="button"
            onClick={() => setShowGuide((s) => !s)}
            className="inline-flex items-center gap-1 text-[11px] text-neutral-400 hover:text-white transition-colors"
          >
            <HelpCircle size={12} />
            <span>{showGuide ? "Hide guide" : "How to get?"}</span>
          </button>
        </div>
      </div>

      <div className="relative">
        <input
          id={id}
          type={reveal ? "text" : "password"}
          value={value}
          onChange={(e) => onChange(e.target.value)}
          placeholder={placeholder}
          className="w-full rounded-lg border border-white/10 bg-[#070709] px-3.5 py-2.5 pr-10 text-xs font-mono text-white placeholder:text-neutral-600 focus:border-sky-400/50 focus:outline-none transition-colors"
        />
        <button
          type="button"
          onClick={() => setReveal((r) => !r)}
          aria-label={reveal ? "Hide token" : "Show token"}
          className="absolute right-2.5 top-1/2 -translate-y-1/2 text-neutral-500 hover:text-neutral-300 p-1"
        >
          {reveal ? <EyeOff size={14} /> : <Eye size={14} />}
        </button>
      </div>

      {status && !status.valid && status.error && (
        <p className="mt-2 text-[11px] text-rose-400 flex items-center gap-1.5">
          <AlertTriangle size={12} /> {status.error}
        </p>
      )}

      <AnimatePresence>
        {showGuide && (
          <motion.div
            initial={{ opacity: 0, height: 0 }}
            animate={{ opacity: 1, height: "auto" }}
            exit={{ opacity: 0, height: 0 }}
            transition={{ duration: 0.25, ease: EASE }}
            className="overflow-hidden"
          >
            <div className="mt-3 rounded-lg border border-white/[0.07] bg-black/50 p-3 text-xs text-neutral-400 space-y-1.5">
              <div className="font-medium text-neutral-200">{guideTitle}</div>
              {guideSteps.map((st, idx) => (
                <div key={idx} className="flex gap-2 leading-relaxed">
                  <span className="font-mono text-sky-400/80">{idx + 1}.</span>
                  <span>{st}</span>
                </div>
              ))}
              <a
                href={guideUrl}
                target="_blank"
                rel="noopener noreferrer"
                className="inline-flex items-center gap-1 text-sky-400 hover:underline pt-1 font-medium"
              >
                Open token page <ExternalLink size={11} />
              </a>
            </div>
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  );
}

// ── Copyable Live URL Card ─────────────────────────────────────────────────
function LiveUrlTile({
  label,
  url,
  icon,
  accent,
}: {
  label: string;
  url: string;
  icon: React.ReactNode;
  accent: string;
}) {
  const [copied, setCopied] = useState(false);

  const handleCopy = () => {
    navigator.clipboard.writeText(url).then(() => {
      setCopied(true);
      setTimeout(() => setCopied(false), 1800);
    });
  };

  return (
    <div className="group flex items-center justify-between gap-3 rounded-xl border border-white/10 bg-black/40 p-3.5 hover:border-white/20 transition-colors">
      <div className="flex items-center gap-3 min-w-0">
        <div
          className="w-9 h-9 rounded-lg flex items-center justify-center shrink-0 border"
          style={{ borderColor: `${accent}35`, backgroundColor: `${accent}12`, color: accent }}
        >
          {icon}
        </div>
        <div className="min-w-0">
          <div className="text-[10px] font-mono uppercase tracking-[0.12em] text-neutral-500">
            {label}
          </div>
          <a
            href={url}
            target="_blank"
            rel="noopener noreferrer"
            className="text-xs sm:text-sm font-mono text-sky-400 hover:text-sky-300 truncate block"
          >
            {url}
          </a>
        </div>
      </div>

      <div className="flex items-center gap-2 shrink-0">
        <button
          type="button"
          onClick={handleCopy}
          className="inline-flex items-center gap-1.5 rounded-lg border border-white/10 bg-white/[0.04] hover:bg-white/[0.08] px-2.5 py-1.5 text-[11px] font-medium text-neutral-300 transition-colors"
        >
          {copied ? <Check size={12} className="text-emerald-400" /> : <Copy size={12} />}
          <span>{copied ? "Copied" : "Copy"}</span>
        </button>
        <a
          href={url}
          target="_blank"
          rel="noopener noreferrer"
          className="inline-flex items-center gap-1 rounded-lg bg-white text-black px-2.5 py-1.5 text-[11px] font-semibold hover:bg-neutral-200 transition-colors"
        >
          <span>Visit</span>
          <ExternalLink size={11} />
        </a>
      </div>
    </div>
  );
}

// ── Animated Sequence Pipeline Topology Diagram ────────────────────────────
function PipelineArchitecture({
  sequence,
  activeStage,
}: {
  sequence: SequenceMode;
  activeStage: "source" | "backend" | "wire" | "frontend" | "live";
}) {
  const effective = sequence === "auto" ? "fullstack" : sequence;

  const nodes =
    effective === "frontend"
      ? [
          { key: "source", label: "Frontend", sub: "Folder / Repo", color: "#38bdf8" },
          { key: "github", label: "GitHub", sub: "Clean Push", color: "#e5e5e5" },
          { key: "frontend", label: "Vercel", sub: "Edge Production", color: "#ffffff" },
        ]
      : effective === "backend"
        ? [
            { key: "source", label: "Backend API", sub: "Folder / Repo", color: "#34d399" },
            { key: "github", label: "GitHub", sub: "Repo Sync", color: "#e5e5e5" },
            { key: "backend", label: "Render", sub: "Web Service", color: "#10b981" },
          ]
        : [
            { key: "backend", label: "Backend", sub: "GitHub → Render", color: "#10b981" },
            { key: "wire", label: "Auto-Wire", sub: "Render URL → Code", color: "#a78bfa" },
            { key: "frontend", label: "Frontend", sub: "GitHub → Vercel", color: "#38bdf8" },
            { key: "live", label: "Live Stack", sub: "Connected URLs", color: "#34d399" },
          ];

  return (
    <div className="w-full max-w-4xl mx-auto mt-8 rounded-2xl border border-white/[0.08] bg-white/[0.02] px-4 py-4 sm:px-6 backdrop-blur-md">
      <div className="flex flex-wrap items-center justify-between gap-2 mb-3">
        <span className="text-[10px] font-mono uppercase tracking-[0.2em] text-neutral-500">
          Execution Sequence · {effective === "frontend" ? "Sequence 01 — Frontend" : effective === "backend" ? "Sequence 02 — Backend" : "Sequence 03 — Full-Stack"}
        </span>
        <span className="text-[11px] text-neutral-400">
          {effective === "fullstack"
            ? "Backend deploys first → Render URL auto-injects into Frontend → Vercel ships live"
            : effective === "backend"
              ? "Auto-detect runtime & entry → GitHub push → Render Web Service"
              : "Auto-detect build output → GitHub push → Vercel Production"}
        </span>
      </div>

      <div className="flex flex-col sm:flex-row items-stretch sm:items-center justify-between gap-2 sm:gap-1">
        {nodes.map((node, idx) => {
          const isHighlighted = activeStage === node.key || (activeStage === "live");
          return (
            <React.Fragment key={node.key}>
              <motion.div
                layout
                transition={{ duration: 0.35, ease: EASE }}
                className="flex-1 flex items-center gap-3 rounded-xl border px-3.5 py-2.5 transition-colors"
                style={{
                  borderColor: isHighlighted ? `${node.color}55` : "rgba(255,255,255,0.07)",
                  backgroundColor: isHighlighted ? `${node.color}12` : "rgba(255,255,255,0.02)",
                }}
              >
                <span
                  className="h-2.5 w-2.5 rounded-full shrink-0"
                  style={{
                    backgroundColor: node.color,
                    boxShadow: isHighlighted ? `0 0 12px ${node.color}` : "none",
                  }}
                />
                <div className="min-w-0">
                  <div className="text-xs font-semibold text-white truncate">{node.label}</div>
                  <div className="text-[10px] font-mono text-neutral-400 truncate">{node.sub}</div>
                </div>
              </motion.div>

              {idx < nodes.length - 1 && (
                <div className="hidden sm:flex items-center justify-center px-1 text-neutral-600 shrink-0">
                  <motion.div
                    animate={{ x: [0, 3, 0], opacity: [0.4, 1, 0.4] }}
                    transition={{ duration: 2.2, repeat: Infinity, ease: "easeInOut" }}
                  >
                    <ArrowRight size={14} />
                  </motion.div>
                </div>
              )}
            </React.Fragment>
          );
        })}
      </div>
    </div>
  );
}

// ── Reusable Source Selector Slot (Upload Folder | Browse/Companion | GitHub) ──
function ProjectSourceCard({
  title,
  subtitle,
  badge,
  accent,
  slot,
  setSlot,
  onUploadFolder,
  onDetectSource,
  onOpenBrowse,
}: {
  title: string;
  subtitle: string;
  badge: string;
  accent: string;
  slot: SourceSlotState;
  setSlot: React.Dispatch<React.SetStateAction<SourceSlotState>>;
  onUploadFolder: (files: FileList | null) => void;
  onDetectSource: (overridePath?: string) => void;
  onOpenBrowse: () => void;
}) {
  const fileInputRef = useRef<HTMLInputElement>(null);

  const handleDrop = (e: React.DragEvent) => {
    e.preventDefault();
    if (e.dataTransfer.files && e.dataTransfer.files.length > 0) {
      onUploadFolder(e.dataTransfer.files);
    }
  };

  return (
    <div className="relative rounded-2xl border border-white/[0.08] bg-[#0B0B0E]/90 p-5 sm:p-6 overflow-hidden">
      <div
        className="absolute top-0 left-0 right-0 h-px"
        style={{ background: `linear-gradient(90deg, transparent, ${accent}60, transparent)` }}
      />

      <div className="flex flex-wrap items-center justify-between gap-2 mb-4">
        <div>
          <div className="flex items-center gap-2">
            <span
              className="text-[10px] font-mono uppercase tracking-[0.14em] px-2.5 py-0.5 rounded-full border"
              style={{ color: accent, borderColor: `${accent}40`, backgroundColor: `${accent}12` }}
            >
              {badge}
            </span>
            <h3 className="text-base font-semibold text-white">{title}</h3>
          </div>
          <p className="text-xs text-neutral-400 mt-1">{subtitle}</p>
        </div>

        {/* Input Source Switcher */}
        <div className="inline-flex rounded-lg border border-white/10 bg-black/50 p-0.5 text-[11px]">
          {(
            [
              { id: "upload", label: "Upload Folder", icon: <UploadCloud size={12} /> },
              { id: "browse", label: "Explorer / Path", icon: <FolderOpen size={12} /> },
              { id: "github", label: "GitHub URL", icon: <GitBranch size={12} /> },
            ] as const
          ).map((m) => {
            const active = slot.sourceMode === m.id;
            return (
              <button
                key={m.id}
                type="button"
                onClick={() => setSlot((prev) => ({ ...prev, sourceMode: m.id, error: "" }))}
                className={`inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-md font-medium transition-colors ${
                  active ? "bg-white text-black" : "text-neutral-400 hover:text-white"
                }`}
              >
                {m.icon}
                <span className="hidden sm:inline">{m.label}</span>
              </button>
            );
          })}
        </div>
      </div>

      {/* Input Area */}
      {slot.sourceMode === "upload" && (
        <div
          onDragOver={(e) => e.preventDefault()}
          onDrop={handleDrop}
          onClick={() => !slot.uploading && fileInputRef.current?.click()}
          className="cursor-pointer rounded-xl border border-dashed border-white/15 hover:border-sky-400/50 bg-white/[0.015] hover:bg-sky-400/[0.03] px-4 py-6 text-center transition-all"
        >
          <input
            ref={fileInputRef}
            type="file"
            multiple
            // eslint-disable-next-line @typescript-eslint/no-explicit-any
            {...({ webkitdirectory: "", directory: "" } as any)}
            className="hidden"
            onChange={(e) => onUploadFolder(e.target.files)}
          />
          {slot.uploading ? (
            <div className="flex flex-col items-center gap-2 text-sky-400">
              <Loader2 size={22} className="animate-spin" />
              <span className="text-xs font-medium">Uploading workspace & detecting framework…</span>
            </div>
          ) : (
            <div className="flex flex-col items-center gap-2">
              <div className="w-10 h-10 rounded-xl border border-white/10 bg-white/[0.04] flex items-center justify-center text-sky-400">
                <UploadCloud size={18} />
              </div>
              <div className="text-xs sm:text-sm font-medium text-white">
                Click to pick folder from Explorer{" "}
                <span className="text-neutral-400 font-normal">or drop project files</span>
              </div>
              <div className="text-[11px] text-neutral-500">
                Works on both Localhost and Deployed Cloud · Auto-skips <code className="text-neutral-400">node_modules</code>, <code className="text-neutral-400">.git</code> &amp; <code className="text-neutral-400">.env</code>
              </div>
            </div>
          )}
        </div>
      )}

      {slot.sourceMode === "browse" && (
        <div className="space-y-2.5">
          <div className="flex flex-col sm:flex-row gap-2">
            <input
              type="text"
              value={slot.folderPath}
              onChange={(e) => setSlot((prev) => ({ ...prev, folderPath: e.target.value, workspaceId: "" }))}
              onKeyDown={(e) => e.key === "Enter" && onDetectSource()}
              placeholder="C:\Users\you\Projects\my-app"
              className="flex-1 rounded-xl border border-white/10 bg-black/60 px-3.5 py-2.5 text-xs font-mono text-white placeholder:text-neutral-600 focus:border-sky-400/50 focus:outline-none"
            />
            <button
              type="button"
              onClick={onOpenBrowse}
              className="inline-flex items-center justify-center gap-2 rounded-xl border border-white/15 bg-white/[0.04] hover:bg-white/[0.08] px-4 py-2.5 text-xs font-medium text-neutral-200 transition-colors shrink-0"
            >
              <FolderOpen size={14} />
              <span>Browse</span>
            </button>
            <button
              type="button"
              onClick={() => onDetectSource()}
              disabled={!slot.folderPath.trim() || slot.detecting}
              className="inline-flex items-center justify-center gap-2 rounded-xl bg-white text-black hover:bg-neutral-200 disabled:opacity-40 px-4 py-2.5 text-xs font-semibold transition-colors shrink-0"
            >
              {slot.detecting ? <Loader2 size={14} className="animate-spin" /> : <Search size={14} />}
              <span>Analyze</span>
            </button>
          </div>
        </div>
      )}

      {slot.sourceMode === "github" && (
        <div className="flex flex-col sm:flex-row gap-2">
          <input
            type="url"
            value={slot.githubUrl}
            onChange={(e) => setSlot((prev) => ({ ...prev, githubUrl: e.target.value, workspaceId: "" }))}
            onKeyDown={(e) => e.key === "Enter" && onDetectSource()}
            placeholder="https://github.com/username/my-project"
            className="flex-1 rounded-xl border border-white/10 bg-black/60 px-3.5 py-2.5 text-xs font-mono text-white placeholder:text-neutral-600 focus:border-sky-400/50 focus:outline-none"
          />
          <button
            type="button"
            onClick={() => onDetectSource()}
            disabled={!slot.githubUrl.trim() || slot.detecting}
            className="inline-flex items-center justify-center gap-2 rounded-xl bg-white text-black hover:bg-neutral-200 disabled:opacity-40 px-4 py-2.5 text-xs font-semibold transition-colors shrink-0"
          >
            {slot.detecting ? <Loader2 size={14} className="animate-spin" /> : <GitBranch size={14} />}
            <span>Inspect Repo</span>
          </button>
        </div>
      )}

      {/* Error */}
      {slot.error && (
        <div className="mt-3 rounded-xl border border-rose-500/25 bg-rose-500/10 px-3.5 py-2.5 text-xs text-rose-300 flex items-start gap-2">
          <AlertTriangle size={14} className="shrink-0 mt-0.5" />
          <span>{slot.error}</span>
        </div>
      )}

      {/* Detected Stack Summary & Quick Overrides */}
      <AnimatePresence>
        {slot.detect && (
          <motion.div
            initial={{ opacity: 0, y: 10 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0 }}
            transition={{ duration: 0.3, ease: EASE }}
            className="mt-4 rounded-xl border border-emerald-500/20 bg-emerald-500/[0.04] p-4 space-y-3"
          >
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2">
                <CheckCircle2 size={15} className="text-emerald-400" />
                <span className="text-sm font-semibold text-white">{slot.detect.framework_display}</span>
                <span className="text-[11px] font-mono px-2 py-0.5 rounded-full border border-white/10 bg-white/[0.05] text-neutral-300">
                  {slot.detect.deploy_target.toUpperCase()}
                </span>
              </div>
              <span className="text-[11px] font-mono text-neutral-400">
                {slot.detect.source_file_count} source files
              </span>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-3 gap-2.5">
              <div>
                <div className="text-[10px] font-mono uppercase tracking-wider text-neutral-500 mb-1">
                  Repo / Service Name
                </div>
                <input
                  type="text"
                  value={slot.repoName}
                  onChange={(e) => setSlot((p) => ({ ...p, repoName: e.target.value }))}
                  className="w-full rounded-lg border border-white/10 bg-black/50 px-2.5 py-1.5 text-xs font-mono text-white focus:border-sky-400/50 focus:outline-none"
                />
              </div>
              <div>
                <div className="text-[10px] font-mono uppercase tracking-wider text-neutral-500 mb-1">
                  Build Command
                </div>
                <input
                  type="text"
                  value={slot.buildCmd}
                  onChange={(e) => setSlot((p) => ({ ...p, buildCmd: e.target.value }))}
                  className="w-full rounded-lg border border-white/10 bg-black/50 px-2.5 py-1.5 text-xs font-mono text-neutral-200 focus:border-sky-400/50 focus:outline-none"
                />
              </div>
              <div>
                <div className="text-[10px] font-mono uppercase tracking-wider text-neutral-500 mb-1">
                  Start Command
                </div>
                <input
                  type="text"
                  value={slot.startCmd}
                  onChange={(e) => setSlot((p) => ({ ...p, startCmd: e.target.value }))}
                  className="w-full rounded-lg border border-white/10 bg-black/50 px-2.5 py-1.5 text-xs font-mono text-neutral-200 focus:border-sky-400/50 focus:outline-none"
                />
              </div>
            </div>
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  );
}

// ═════════════════════════════════════════════════════════════════════════════
// MAIN AUTO-DEPLOYER PAGE
// ═════════════════════════════════════════════════════════════════════════════
export default function AutoDeployerPage() {
  const { user } = useAuth();
  const [historyRefresh, setHistoryRefresh] = useState(0);

  // Mouse spotlight tracking matching ALOA flagship hero bar
  const mouseX = useMotionValue(0.5);
  const mouseY = useMotionValue(0.2);
  const smoothX = useSpring(mouseX, { damping: 28, stiffness: 140, mass: 0.5 });
  const smoothY = useSpring(mouseY, { damping: 28, stiffness: 140, mass: 0.5 });
  const spotlightGradient = useMotionTemplate`radial-gradient(640px circle at ${useTransform(
    smoothX,
    (v: number) => `${v * 100}%`
  )} ${useTransform(
    smoothY,
    (v: number) => `${v * 100}%`
  )}, rgba(56, 189, 248, 0.09) 0%, transparent 72%)`;

  useEffect(() => {
    const onMove = (e: MouseEvent) => {
      mouseX.set(e.clientX / window.innerWidth);
      mouseY.set(e.clientY / window.innerHeight);
    };
    window.addEventListener("mousemove", onMove, { passive: true });
    return () => window.removeEventListener("mousemove", onMove);
  }, [mouseX, mouseY]);

  // Sequence state
  const [sequence, setSequence] = useState<SequenceMode>("auto");
  const [fullstackLayout, setFullstackLayout] = useState<FullstackLayout>("separate");
  const [fullstackStepMode, setFullstackStepMode] = useState<"guided" | "express">("guided");
  const [guidedStage, setGuidedStage] = useState<"backend" | "frontend">("backend");

  // Project source slots
  const [singleSlot, setSingleSlot] = useState<SourceSlotState>(INITIAL_SLOT);
  const [backendSlot, setBackendSlot] = useState<SourceSlotState>(INITIAL_SLOT);
  const [frontendSlot, setFrontendSlot] = useState<SourceSlotState>(INITIAL_SLOT);

  // Credentials
  const [githubPat, setGithubPat] = useState("");
  const [renderKey, setRenderKey] = useState("");
  const [vercelToken, setVercelToken] = useState("");
  const [isPrivateRepo, setIsPrivateRepo] = useState(false);
  const [tokenStatus, setTokenStatus] = useState<TokenStatus>({});
  const [verifyingField, setVerifyingField] = useState<string>("");

  // Fullstack Backend -> Frontend wiring state
  const [liveBackendUrl, setLiveBackendUrl] = useState("");
  const [liveBackendRepoUrl, setLiveBackendRepoUrl] = useState("");
  const [envKeyName, setEnvKeyName] = useState("NEXT_PUBLIC_API_URL");
  const [patchLocalhostCode, setPatchLocalhostCode] = useState(true);
  const [wiringPreview, setWiringPreview] = useState<UrlTargets | null>(null);
  const [customEnvText, setCustomEnvText] = useState("");

  // Pipeline Execution State
  const [deploying, setDeploying] = useState(false);
  const [steps, setSteps] = useState<PipelineStep[]>([]);
  const [logs, setLogs] = useState<string[]>([]);
  const [launchResult, setLaunchResult] = useState<LaunchResult | null>(null);
  const [deployError, setDeployError] = useState("");

  // In-Page Dark Folder Picker modal state
  const [pickerTarget, setPickerTarget] = useState<"single" | "backend" | "frontend" | null>(null);
  const [pickerListing, setPickerListing] = useState<DirListing>({
    current_path: "",
    parent_path: "",
    shortcuts: [],
    dirs: [],
  });
  const [pickerFilter, setPickerFilter] = useState("");
  const [pickerLoading, setPickerLoading] = useState(false);
  const [pickerError, setPickerError] = useState("");
  const pickerListRef = useRef<HTMLDivElement>(null);
  const logsEndRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    logsEndRef.current?.scrollIntoView({ behavior: "smooth", block: "nearest" });
  }, [logs, steps]);

  const getSessionId = () =>
    typeof window !== "undefined" ? localStorage.getItem("aloa_session_id") || "" : "";

  const appendLog = useCallback((msg: string) => {
    const ts = new Date().toLocaleTimeString([], { hour12: false });
    setLogs((prev) => [...prev.slice(-140), `[${ts}] ${msg}`]);
  }, []);

  // ── Helper to update the right slot ─────────────────────────────────────
  const getSlotSetter = (target: "single" | "backend" | "frontend") =>
    target === "backend" ? setBackendSlot : target === "frontend" ? setFrontendSlot : setSingleSlot;

  const getSlotVal = (target: "single" | "backend" | "frontend") =>
    target === "backend" ? backendSlot : target === "frontend" ? frontendSlot : singleSlot;

  // ── Token validation ─────────────────────────────────────────────────────
  const verifyToken = async (which: "github" | "render" | "vercel") => {
    setVerifyingField(which);
    try {
      const payload =
        which === "github"
          ? { github_pat: githubPat.trim() }
          : which === "render"
            ? { render_api_key: renderKey.trim() }
            : { vercel_token: vercelToken.trim() };

      const res = await fetch(`${API}/api/auto-deployer/validate-tokens`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      if (res.ok) {
        const data = await res.json();
        setTokenStatus((prev) => ({ ...prev, ...data }));
      }
    } catch {}
    setVerifyingField("");
  };

  // ── Browser Folder Upload (works on BOTH Local & Cloud!) ─────────────────
  const handleUploadFolder = async (
    target: "single" | "backend" | "frontend",
    fileList: FileList | null
  ) => {
    if (!fileList || fileList.length === 0) return;
    const setSlot = getSlotSetter(target);

    setSlot((p) => ({ ...p, uploading: true, error: "" }));
    try {
      const candidates: File[] = [];
      let rootName = "project";

      for (let i = 0; i < fileList.length; i++) {
        const f = fileList[i];
        const rel = (f as File & { webkitRelativePath?: string }).webkitRelativePath || f.name;
        const parts = rel.split("/").filter(Boolean);
        if (i === 0 && parts.length > 1) rootName = parts[0];
        if (parts.some((seg) => UPLOAD_SKIP_PREFIXES.has(seg))) continue;
        const fname = parts[parts.length - 1];
        if (fname === ".env" || fname === ".env.local" || fname === ".DS_Store") continue;
        if (f.size > 2 * 1024 * 1024) continue;
        candidates.push(f);
      }

      if (candidates.length === 0) {
        throw new Error("No valid source files found in selection.");
      }

      const encoded = await Promise.all(
        candidates.slice(0, 400).map(async (file) => {
          const fullRel = (file as File & { webkitRelativePath?: string }).webkitRelativePath || file.name;
          const parts = fullRel.split("/").filter(Boolean);
          const stripped = parts.length > 1 ? parts.slice(1).join("/") : parts[0];
          const buf = await file.arrayBuffer();
          return { path: stripped, content_b64: arrayBufferToBase64(buf) };
        })
      );

      const res = await fetch(`${API}/api/auto-deployer/upload-workspace`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ project_name: rootName, files: encoded }),
      });
      if (!res.ok) {
        const e = await res.json().catch(() => ({ detail: "Upload failed" }));
        throw new Error(e.detail || "Workspace upload failed.");
      }

      const data: DetectResult = await res.json();
      setSlot((p) => ({
        ...p,
        uploading: false,
        workspaceId: data.workspace_id,
        detect: data,
        repoName: data.project_name || rootName,
        buildCmd: data.build_command,
        startCmd: data.start_command,
        error: "",
      }));

      // Auto-Sequence detection when user uploaded in "auto" mode!
      if (target === "single" && sequence === "auto") {
        if (data.is_fullstack) {
          setSequence("fullstack");
          setFullstackLayout("monorepo");
        } else if (data.deploy_target === "render") {
          setSequence("backend");
        } else {
          setSequence("frontend");
        }
      }

      if (target === "frontend" && data.url_targets?.recommended_env_key) {
        setEnvKeyName(data.url_targets.recommended_env_key);
        setWiringPreview(data.url_targets);
      }
    } catch (err) {
      setSlot((p) => ({
        ...p,
        uploading: false,
        error: err instanceof Error ? err.message : "Upload failed.",
      }));
    }
  };

  // ── Analyze Local Path / Companion / GitHub Repo ─────────────────────────
  const handleDetectSource = async (
    target: "single" | "backend" | "frontend",
    overridePath?: string
  ) => {
    const slot = getSlotVal(target);
    const setSlot = getSlotSetter(target);
    const pathToUse = overridePath !== undefined ? overridePath : slot.folderPath;

    setSlot((p) => ({ ...p, detecting: true, error: "" }));
    try {
      const payload =
        slot.sourceMode === "github"
          ? { github_repo_url: slot.githubUrl.trim(), github_pat: githubPat.trim() }
          : { folder_path: pathToUse.trim(), session_id: getSessionId() };

      const res = await fetch(`${API}/api/auto-deployer/detect`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      if (!res.ok) {
        const e = await res.json().catch(() => ({ detail: "Detection failed." }));
        throw new Error(e.detail || "Could not analyze project.");
      }
      const data: DetectResult = await res.json();

      setSlot((p) => ({
        ...p,
        detecting: false,
        folderPath: pathToUse,
        workspaceId: data.workspace_id || "",
        detect: data,
        repoName: data.project_name,
        buildCmd: data.build_command,
        startCmd: data.start_command,
        error: "",
      }));

      if (target === "single" && sequence === "auto") {
        if (data.is_fullstack) {
          setSequence("fullstack");
          setFullstackLayout("monorepo");
        } else if (data.deploy_target === "render") {
          setSequence("backend");
        } else {
          setSequence("frontend");
        }
      }

      if (target === "frontend" && data.url_targets) {
        if (data.url_targets.recommended_env_key) setEnvKeyName(data.url_targets.recommended_env_key);
        setWiringPreview(data.url_targets);
      }
    } catch (err) {
      setSlot((p) => ({
        ...p,
        detecting: false,
        error: err instanceof Error ? err.message : "Failed to inspect project.",
      }));
    }
  };

  // ── Folder Browser (Native Dialog + Dark In-Page Picker Fallback) ────────
  const loadPickerDir = useCallback(async (path = "") => {
    setPickerLoading(true);
    setPickerError("");
    setPickerFilter("");
    try {
      const res = await fetch(`${API}/api/code-healer/list-dirs?path=${encodeURIComponent(path)}`);
      const data = await res.json();
      if (!res.ok) {
        throw new Error(data.detail || "Cannot list directories.");
      }
      setPickerListing({
        current_path: data.current_path || "",
        parent_path: data.parent_path || "",
        shortcuts: data.shortcuts || [],
        dirs: data.dirs || [],
      });
      if (pickerListRef.current) pickerListRef.current.scrollTop = 0;
    } catch (err) {
      setPickerError(err instanceof Error ? err.message : "Directory listing unavailable in cloud without Companion Agent.");
    }
    setPickerLoading(false);
  }, []);

  const handleOpenBrowse = async (target: "single" | "backend" | "frontend") => {
    const sid = getSessionId();
    try {
      const res = await fetch(
        `${API}/api/code-healer/browse-folder${sid ? `?session_id=${encodeURIComponent(sid)}` : ""}`
      );
      const data = await res.json();
      if (data.path && !data.cancelled) {
        await handleDetectSource(target, data.path);
        return;
      }
      if (data.use_inpage_picker) {
        setPickerTarget(target);
        loadPickerDir("");
        return;
      }
      // If cloud unpaired without companion, show in-page hint or error clearly
      if (data.message) {
        getSlotSetter(target)((p) => ({ ...p, error: data.message }));
        return;
      }
    } catch {}
    setPickerTarget(target);
    loadPickerDir("");
  };

  // ── Preview Frontend Wiring whenever liveBackendUrl & frontend source exist ─
  useEffect(() => {
    const url = liveBackendUrl.trim();
    const fe = frontendSlot;
    if (!url || (!fe.workspaceId && !fe.folderPath && !fe.githubUrl)) return;

    const timer = setTimeout(async () => {
      try {
        const res = await fetch(`${API}/api/auto-deployer/preview-wiring`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            workspace_id: fe.workspaceId,
            folder_path: fe.folderPath,
            github_repo_url: fe.githubUrl,
            github_pat: githubPat.trim(),
            session_id: getSessionId(),
            backend_url: url,
            env_key: envKeyName,
          }),
        });
        if (res.ok) {
          const data = await res.json();
          setWiringPreview(data);
        }
      } catch {}
    }, 300);

    return () => clearTimeout(timer);
  }, [liveBackendUrl, frontendSlot, envKeyName, githubPat]);

  // ── Parse optional KEY=VALUE lines ──────────────────────────────────────
  const parseCustomEnv = (): Record<string, string> => {
    const out: Record<string, string> = {};
    for (const line of customEnvText.split(/\r?\n/)) {
      const s = line.trim();
      if (!s || s.startsWith("#") || !s.includes("=")) continue;
      const idx = s.indexOf("=");
      const k = s.slice(0, idx).trim();
      const v = s.slice(idx + 1).trim();
      if (k) out[k] = v;
    }
    return out;
  };

  // ── SSE Stream Consumer ─────────────────────────────────────────────────
  const streamDeploy = async (
    endpoint: string,
    payload: Record<string, unknown>,
    initialSteps: PipelineStep[],
    onDoneCallback?: (doneData: LaunchResult) => void
  ) => {
    setDeploying(true);
    setDeployError("");
    setLaunchResult(null);
    setSteps(initialSteps);
    setLogs([]);
    appendLog(`Starting pipeline on ${endpoint}…`);

    try {
      const res = await fetch(`${API}${endpoint}`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });

      if (!res.ok || !res.body) {
        const errObj = await res.json().catch(() => ({ detail: `HTTP ${res.status}` }));
        throw new Error(errObj.detail || "Deployment request failed.");
      }

      const reader = res.body.getReader();
      const decoder = new TextDecoder();
      let buf = "";

      while (true) {
        const { value, done } = await reader.read();
        if (done) break;
        buf += decoder.decode(value, { stream: true });
        const frames = buf.split("\n\n");
        buf = frames.pop() ?? "";

        for (const frame of frames) {
          const line = frame.trim();
          if (!line.startsWith("data:")) continue;
          try {
            const ev = JSON.parse(line.slice(5).trim());
            if (ev.type === "step") {
              setSteps((prev) =>
                prev.map((s) =>
                  s.index === ev.index
                    ? { ...s, status: ev.status, title: ev.title, detail: ev.detail || "", url: ev.url }
                    : s
                )
              );
              appendLog(`${ev.title}${ev.detail ? ` — ${ev.detail}` : ""}`);
            } else if (ev.type === "error") {
              const msg = `${ev.message || "Error"}${ev.detail ? `: ${ev.detail}` : ""}`;
              setDeployError(msg);
              appendLog(`ERROR: ${msg}`);
              setSteps((prev) =>
                prev.map((s) => (s.status === "running" ? { ...s, status: "error" } : s))
              );
            } else if (ev.type === "done") {
              appendLog("Pipeline completed successfully.");
              const finalRes: LaunchResult = ev;
              setLaunchResult(finalRes);
              if (onDoneCallback) onDoneCallback(finalRes);
            }
          } catch {}
        }
      }
    } catch (err) {
      const msg = err instanceof Error ? err.message : "Deployment stream interrupted.";
      setDeployError(msg);
      appendLog(`FATAL: ${msg}`);
    } finally {
      setDeploying(false);
      setHistoryRefresh((n) => n + 1);
    }
  };

  // ── Deploy Single Stack (Frontend Only OR Backend Only) ─────────────────
  const handleDeploySingle = async () => {
    const slot = singleSlot;
    if (!slot.workspaceId && !slot.folderPath.trim() && !slot.githubUrl.trim()) {
      setDeployError("Select a project folder or enter a GitHub repo URL first.");
      return;
    }

    const effectiveTarget =
      sequence === "backend"
        ? "render"
        : sequence === "frontend"
          ? "vercel"
          : slot.detect?.deploy_target || "vercel";

    if (effectiveTarget === "render") {
      if (!githubPat.trim() && !slot.githubUrl.trim()) {
        setDeployError("GitHub PAT or existing GitHub repo URL is required for Render.");
        return;
      }
      if (!renderKey.trim()) {
        setDeployError("Render API key is required.");
        return;
      }
    } else if (!vercelToken.trim()) {
      setDeployError("Vercel token is required for frontend deployment.");
      return;
    }

    const initialSteps: PipelineStep[] = [
      { index: 0, title: "Analyze stack", detail: "", status: "pending" },
      { index: 1, title: "Sync GitHub repository", detail: "", status: "pending" },
      {
        index: 2,
        title: effectiveTarget === "render" ? "Deploy to Render" : "Deploy to Vercel",
        detail: "",
        status: "pending",
      },
    ];

    await streamDeploy(
      "/api/auto-deployer/deploy",
      {
        workspace_id: slot.workspaceId,
        folder_path: slot.folderPath.trim(),
        github_repo_url: slot.githubUrl.trim(),
        session_id: getSessionId(),
        github_pat: githubPat.trim(),
        render_api_key: renderKey.trim(),
        vercel_token: vercelToken.trim(),
        repo_name: slot.repoName.trim(),
        is_private: isPrivateRepo,
        override_target: effectiveTarget,
        override_build_cmd: slot.buildCmd.trim(),
        override_start_cmd: slot.startCmd.trim(),
        env_vars: parseCustomEnv(),
        inject_backend_url: effectiveTarget === "vercel" ? liveBackendUrl.trim() : "",
        backend_env_url_key: envKeyName.trim() || "NEXT_PUBLIC_API_URL",
        patch_localhost: patchLocalhostCode,
      },
      initialSteps
    );
  };

  // ── Full-Stack Stage 1: Deploy Backend First to Render ───────────────────
  const handleDeployBackendStage = async () => {
    const slot = backendSlot;
    if (!slot.workspaceId && !slot.folderPath.trim() && !slot.githubUrl.trim()) {
      setDeployError("Select your Backend project folder or GitHub URL.");
      return;
    }
    if (!githubPat.trim() && !slot.githubUrl.trim()) {
      setDeployError("GitHub PAT (or Backend GitHub repo URL) is required so Render can pull your code.");
      return;
    }
    if (!renderKey.trim()) {
      setDeployError("Render API Key is required for Backend deployment.");
      return;
    }

    const initialSteps: PipelineStep[] = [
      { index: 0, title: "Analyze backend runtime", detail: "", status: "pending" },
      { index: 1, title: "Push backend to GitHub", detail: "", status: "pending" },
      { index: 2, title: "Provision & deploy on Render", detail: "", status: "pending" },
    ];

    await streamDeploy(
      "/api/auto-deployer/deploy",
      {
        workspace_id: slot.workspaceId,
        folder_path: slot.folderPath.trim(),
        github_repo_url: slot.githubUrl.trim(),
        session_id: getSessionId(),
        github_pat: githubPat.trim(),
        render_api_key: renderKey.trim(),
        repo_name: slot.repoName.trim(),
        is_private: isPrivateRepo,
        override_target: "render",
        override_build_cmd: slot.buildCmd.trim(),
        override_start_cmd: slot.startCmd.trim(),
        env_vars: parseCustomEnv(),
      },
      initialSteps,
      (done) => {
        if (done.render_url) {
          setLiveBackendUrl(done.render_url);
        }
        if (done.github_url) {
          setLiveBackendRepoUrl(done.github_url);
        }
      }
    );
  };

  // ── Full-Stack Stage 2: Wire Render URL into Frontend Code & Deploy Vercel ─
  const handleDeployFrontendStage = async () => {
    const slot = frontendSlot;
    if (!slot.workspaceId && !slot.folderPath.trim() && !slot.githubUrl.trim()) {
      setDeployError("Select your Frontend project folder or GitHub URL.");
      return;
    }
    if (!vercelToken.trim()) {
      setDeployError("Vercel Token is required to deploy your Frontend.");
      return;
    }

    const initialSteps: PipelineStep[] = [
      { index: 0, title: "Analyze & inject Render URL into frontend code", detail: "", status: "pending" },
      { index: 1, title: "Push updated frontend to GitHub", detail: "", status: "pending" },
      { index: 2, title: "Deploy frontend to Vercel", detail: "", status: "pending" },
    ];

    await streamDeploy(
      "/api/auto-deployer/deploy",
      {
        workspace_id: slot.workspaceId,
        folder_path: slot.folderPath.trim(),
        github_repo_url: slot.githubUrl.trim(),
        session_id: getSessionId(),
        github_pat: githubPat.trim(),
        vercel_token: vercelToken.trim(),
        repo_name: slot.repoName.trim(),
        is_private: isPrivateRepo,
        override_target: "vercel",
        override_build_cmd: slot.buildCmd.trim(),
        env_vars: parseCustomEnv(),
        inject_backend_url: liveBackendUrl.trim(),
        backend_env_url_key: envKeyName.trim() || "NEXT_PUBLIC_API_URL",
        patch_localhost: patchLocalhostCode,
        push_github_before_deploy: Boolean(githubPat.trim()),
      },
      initialSteps,
      (done) => {
        setLaunchResult((prev) => ({
          ...done,
          render_url: liveBackendUrl.trim() || prev?.render_url,
          backend_github_url: liveBackendRepoUrl || prev?.backend_github_url,
          frontend_github_url: done.github_url,
        }));
      }
    );
  };

  // ── Express Full-Stack (Monorepo or Both Slots Together) ─────────────────
  const handleDeployFullstackExpress = async () => {
    if (!githubPat.trim() || !renderKey.trim() || !vercelToken.trim()) {
      setDeployError("GitHub PAT, Render API Key, and Vercel Token are all required for Full-Stack Express.");
      return;
    }
    const isMono = fullstackLayout === "monorepo";
    if (isMono && !singleSlot.workspaceId && !singleSlot.folderPath.trim() && !singleSlot.githubUrl.trim()) {
      setDeployError("Load your monorepo folder or GitHub URL first.");
      return;
    }
    if (
      !isMono &&
      (!backendSlot.workspaceId && !backendSlot.folderPath.trim() && !backendSlot.githubUrl.trim())
    ) {
      setDeployError("Load your Backend project source first.");
      return;
    }
    if (
      !isMono &&
      (!frontendSlot.workspaceId && !frontendSlot.folderPath.trim() && !frontendSlot.githubUrl.trim())
    ) {
      setDeployError("Load your Frontend project source first.");
      return;
    }

    const initialSteps: PipelineStep[] = [
      { index: 0, title: "Map Full-Stack topology", detail: "", status: "pending" },
      { index: 1, title: "Push Backend to GitHub", detail: "", status: "pending" },
      { index: 2, title: "Deploy Backend on Render", detail: "", status: "pending" },
      { index: 3, title: "Wire Render URL into Frontend code & push", detail: "", status: "pending" },
      { index: 4, title: "Deploy Frontend on Vercel", detail: "", status: "pending" },
    ];

    const payload = isMono
      ? {
          folder_path: singleSlot.folderPath.trim(),
          workspace_id: singleSlot.workspaceId,
          github_repo_url: singleSlot.githubUrl.trim(),
          repo_name: singleSlot.repoName.trim(),
          session_id: getSessionId(),
          github_pat: githubPat.trim(),
          render_api_key: renderKey.trim(),
          vercel_token: vercelToken.trim(),
          backend_env_url_key: envKeyName.trim() || "NEXT_PUBLIC_API_URL",
          patch_localhost: patchLocalhostCode,
          is_private: isPrivateRepo,
          env_vars: parseCustomEnv(),
        }
      : {
          backend_folder_path: backendSlot.folderPath.trim(),
          backend_workspace_id: backendSlot.workspaceId,
          backend_github_url: backendSlot.githubUrl.trim(),
          backend_repo_name: backendSlot.repoName.trim(),
          backend_build_cmd: backendSlot.buildCmd.trim(),
          backend_start_cmd: backendSlot.startCmd.trim(),
          frontend_folder_path: frontendSlot.folderPath.trim(),
          frontend_workspace_id: frontendSlot.workspaceId,
          frontend_github_url: frontendSlot.githubUrl.trim(),
          frontend_repo_name: frontendSlot.repoName.trim(),
          frontend_build_cmd: frontendSlot.buildCmd.trim(),
          session_id: getSessionId(),
          github_pat: githubPat.trim(),
          render_api_key: renderKey.trim(),
          vercel_token: vercelToken.trim(),
          backend_env_url_key: envKeyName.trim() || "NEXT_PUBLIC_API_URL",
          patch_localhost: patchLocalhostCode,
          is_private: isPrivateRepo,
          env_vars: parseCustomEnv(),
        };

    await streamDeploy("/api/auto-deployer/deploy-fullstack", payload, initialSteps);
  };

  const resetAll = useCallback(() => {
    const wsIds = [
      singleSlot.workspaceId,
      backendSlot.workspaceId,
      frontendSlot.workspaceId,
    ].filter(Boolean);
    for (const wsId of wsIds) {
      fetch(`${API}/api/auto-deployer/workspace/${encodeURIComponent(wsId)}`, {
        method: "DELETE",
      }).catch(() => {});
    }
    setSingleSlot(INITIAL_SLOT);
    setBackendSlot(INITIAL_SLOT);
    setFrontendSlot(INITIAL_SLOT);
    setSteps([]);
    setLogs([]);
    setLaunchResult(null);
    setDeployError("");
    setLiveBackendUrl("");
    setLiveBackendRepoUrl("");
    setGuidedStage("backend");
  }, [singleSlot.workspaceId, backendSlot.workspaceId, frontendSlot.workspaceId]);

  useEffect(() => {
    setSingleSlot(INITIAL_SLOT);
    setBackendSlot(INITIAL_SLOT);
    setFrontendSlot(INITIAL_SLOT);
    setGithubPat("");
    setRenderKey("");
    setVercelToken("");
    setTokenStatus({});
    setSteps([]);
    setLogs([]);
    setLaunchResult(null);
    setDeployError("");
    setLiveBackendUrl("");
    setLiveBackendRepoUrl("");
  }, [user?.id]);

  const mapDeployHistory = useCallback((raw: Record<string, unknown>): HistoryDisplayRow => {
    const status = String(raw.deployment_status || "pending");
    const tone: HistoryDisplayRow["badgeTone"] =
      status === "success" ? "emerald" : status === "failed" ? "rose" : "amber";
    const details = [];
    if (raw.deployment_url) {
      details.push({ label: "Live URL", value: String(raw.deployment_url), href: String(raw.deployment_url) });
    }
    if (raw.backend_url && raw.backend_url !== raw.deployment_url) {
      details.push({ label: "Backend URL", value: String(raw.backend_url), href: String(raw.backend_url) });
    }
    if (raw.github_url) {
      details.push({ label: "GitHub Repository", value: String(raw.github_url), href: String(raw.github_url) });
    }
    const meta = (raw.metadata && typeof raw.metadata === "object" ? raw.metadata : {}) as Record<string, unknown>;
    if (meta.build_command || meta.start_command) {
      details.push({
        label: "Build Configuration",
        value: `build: ${String(meta.build_command || "auto")} · start: ${String(meta.start_command || "auto")}`,
      });
    }
    if (raw.error_summary) {
      details.push({ label: "Sanitized Error Summary", value: String(raw.error_summary) });
    }
    return {
      id: String(raw.id || ""),
      title: String(raw.project_name || "Deployment"),
      subtitle: `${String(raw.framework || "App")} · ${String(raw.deployment_platform || "vercel")}`,
      badge: status,
      badgeTone: tone,
      timestamp: String(raw.created_at || raw.updated_at || ""),
      details,
    };
  }, []);

  const activeTopologyStage: "source" | "backend" | "wire" | "frontend" | "live" = launchResult
    ? "live"
    : sequence === "fullstack" && guidedStage === "frontend"
      ? liveBackendUrl
        ? "wire"
        : "frontend"
      : sequence === "backend" || (sequence === "fullstack" && guidedStage === "backend")
        ? "backend"
        : "source";

  // ═══════════════════════════════════════════════════════════════════════════
  // RENDER
  // ═══════════════════════════════════════════════════════════════════════════
  return (
    <div className="min-h-screen bg-[#070709] text-white selection:bg-sky-400/20">
      <div className="sticky top-0 z-40">
        <Navbar variant="dark" />
      </div>

      {/* Hero with architectural grid & spotlight */}
      <section className="relative overflow-hidden border-b border-white/[0.06] pt-14 pb-12 px-4 sm:px-8">
        <div className="absolute inset-0 pointer-events-none" aria-hidden="true">
          <div
            className="absolute inset-0 opacity-35"
            style={{
              backgroundImage:
                "linear-gradient(to right, rgba(255,255,255,0.035) 1px, transparent 1px), linear-gradient(to bottom, rgba(255,255,255,0.035) 1px, transparent 1px)",
              backgroundSize: "56px 56px",
              maskImage: "radial-gradient(ellipse 75% 70% at 50% 30%, #000 30%, transparent 80%)",
              WebkitMaskImage: "radial-gradient(ellipse 75% 70% at 50% 30%, #000 30%, transparent 80%)",
            }}
          />
          <motion.div className="absolute inset-0" style={{ background: spotlightGradient }} />
        </div>

        <div className="relative z-10 max-w-5xl mx-auto text-center">
          <motion.div
            initial={{ opacity: 0, y: 12 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.45, ease: EASE }}
            className="inline-flex items-center gap-3 mb-6"
          >
            <span className="inline-flex items-center gap-2 px-3.5 py-1.5 rounded-full border border-sky-400/25 bg-sky-400/10 text-[11px] font-mono uppercase tracking-[0.14em] text-sky-300">
              <Rocket size={13} /> Feature 08 · Auto-Deployer
            </span>
            <DeviceStatusBadge variant="dark" />
          </motion.div>

          <motion.h1
            initial={{ opacity: 0, y: 18 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.6, delay: 0.06, ease: EASE }}
            className="text-4xl sm:text-5xl md:text-6xl font-light tracking-tight leading-[1.06] text-white"
          >
            Ship code to production.{" "}
            <span className="text-white/50">Zero manual wiring.</span>
          </motion.h1>

          <motion.p
            initial={{ opacity: 0, y: 14 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.6, delay: 0.14, ease: EASE }}
            className="text-sm sm:text-base text-neutral-400 max-w-2xl mx-auto mt-4 font-light leading-relaxed"
          >
            Choose your deployment sequence or drop a project folder. ALOA detects the stack,
            deploys your backend on <span className="text-emerald-400 font-medium">Render</span> first,
            injects the live API URL straight into your frontend code &amp; pushes to{" "}
            <span className="text-white font-medium">GitHub</span>, then launches your frontend on{" "}
            <span className="text-sky-400 font-medium">Vercel</span>.
          </motion.p>

          {/* Animated Sequence Pipeline Architecture */}
          <PipelineArchitecture sequence={sequence} activeStage={activeTopologyStage} />
        </div>
      </section>

      {/* Main Studio Container */}
      <main className="max-w-5xl mx-auto px-4 sm:px-8 py-10 space-y-8">
        {/* Sequence Selector Tabs */}
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
          <div className="inline-flex flex-wrap gap-1.5 rounded-2xl border border-white/[0.08] bg-white/[0.02] p-1.5">
            {(
              [
                { id: "auto", label: "Auto-Detect", icon: <Sparkles size={14} /> },
                { id: "frontend", label: "Frontend Only", icon: <Globe size={14} /> },
                { id: "backend", label: "Backend Only", icon: <Server size={14} /> },
                { id: "fullstack", label: "Full-Stack (Render → Vercel)", icon: <Layers size={14} /> },
              ] as const
            ).map((tab) => {
              const active = sequence === tab.id;
              return (
                <button
                  key={tab.id}
                  type="button"
                  onClick={() => {
                    setSequence(tab.id);
                    setDeployError("");
                  }}
                  className={`relative inline-flex items-center gap-2 rounded-xl px-4 py-2 text-xs font-medium transition-colors ${
                    active ? "text-black" : "text-neutral-400 hover:text-white"
                  }`}
                >
                  {active && (
                    <motion.span
                      layoutId="sequenceTabPill"
                      transition={{ type: "spring", stiffness: 360, damping: 32 }}
                      className="absolute inset-0 rounded-xl bg-white"
                    />
                  )}
                  <span className="relative z-10 flex items-center gap-2">
                    {tab.icon}
                    <span>{tab.label}</span>
                  </span>
                </button>
              );
            })}
          </div>

          {(steps.length > 0 || launchResult) && (
            <button
              type="button"
              onClick={resetAll}
              className="inline-flex items-center gap-1.5 rounded-xl border border-white/10 bg-white/[0.03] hover:bg-white/[0.07] px-3.5 py-2 text-xs text-neutral-300 transition-colors self-start"
            >
              <RotateCcw size={13} />
              <span>Reset Deployment</span>
            </button>
          )}
        </div>

        {/* ════════════════════════════════════════════════════════════════ */}
        {/* FLOW A: AUTO / FRONTEND ONLY / BACKEND ONLY                       */}
        {/* ════════════════════════════════════════════════════════════════ */}
        {sequence !== "fullstack" && (
          <motion.div
            key="single-flow"
            initial={{ opacity: 0, y: 12 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.35, ease: EASE }}
            className="space-y-6"
          >
            <ProjectSourceCard
              title={
                sequence === "backend"
                  ? "Backend Project Source"
                  : sequence === "frontend"
                    ? "Frontend Project Source"
                    : "Drop Project Folder or Link Repository"
              }
              subtitle={
                sequence === "auto"
                  ? "Upload or browse any project — ALOA automatically routes it to Vercel, Render, or splits Full-Stack."
                  : sequence === "backend"
                    ? "FastAPI, Flask, Django, Node/Express, Go, Rust → pushed to GitHub & deployed to Render."
                    : "Next.js, React, Vite, Vue, Svelte, Static HTML → pushed to GitHub & deployed to Vercel."
              }
              badge={
                sequence === "backend"
                  ? "Render"
                  : sequence === "frontend"
                    ? "Vercel"
                    : "Smart Detect"
              }
              accent={sequence === "backend" ? "#10b981" : "#38bdf8"}
              slot={singleSlot}
              setSlot={setSingleSlot}
              onUploadFolder={(files) => handleUploadFolder("single", files)}
              onDetectSource={(p) => handleDetectSource("single", p)}
              onOpenBrowse={() => handleOpenBrowse("single")}
            />

            {/* Single-stack Credentials & Launch */}
            <div className="rounded-2xl border border-white/[0.08] bg-[#0B0B0E]/90 p-5 sm:p-6 space-y-5">
              <div className="flex items-center justify-between">
                <div className="flex items-center gap-2">
                  <ShieldCheck size={16} className="text-sky-400" />
                  <h3 className="text-sm font-semibold text-white">Deployment Credentials</h3>
                </div>
                <label className="inline-flex items-center gap-2 text-xs text-neutral-400 cursor-pointer">
                  <input
                    type="checkbox"
                    checked={isPrivateRepo}
                    onChange={(e) => setIsPrivateRepo(e.target.checked)}
                    className="rounded border-white/20 bg-black"
                  />
                  Private GitHub Repo
                </label>
              </div>

              <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                <TokenCard
                  id="single-gh-pat"
                  label="GitHub PAT"
                  badge={sequence === "frontend" ? "Optional for Direct Upload" : "Required"}
                  accent="#e5e5e5"
                  value={githubPat}
                  onChange={setGithubPat}
                  placeholder="ghp_xxxxxxxxxxxxxxxxxxxx"
                  status={
                    tokenStatus.github
                      ? {
                          valid: tokenStatus.github.valid,
                          info: tokenStatus.github.username ? `@${tokenStatus.github.username}` : undefined,
                          error: tokenStatus.github.error,
                        }
                      : undefined
                  }
                  verifying={verifyingField === "github"}
                  onVerify={() => verifyToken("github")}
                  guideTitle="Generate GitHub Personal Access Token"
                  guideSteps={[
                    "Open GitHub Settings → Developer settings → Personal access tokens → Tokens (classic).",
                    "Click Generate new token and check the 'repo' scope.",
                    "Copy & paste the ghp_... token here.",
                  ]}
                  guideUrl="https://github.com/settings/tokens/new?scopes=repo&description=ALOA+Auto-Deployer"
                />

                {(sequence === "backend" ||
                  (sequence === "auto" && singleSlot.detect?.deploy_target === "render")) ? (
                  <TokenCard
                    id="single-render-key"
                    label="Render API Key"
                    badge="Backend Cloud"
                    accent="#10b981"
                    value={renderKey}
                    onChange={setRenderKey}
                    placeholder="rnd_xxxxxxxxxxxxxxxxxxxx"
                    status={
                      tokenStatus.render
                        ? {
                            valid: tokenStatus.render.valid,
                            info: tokenStatus.render.workspace_name,
                            error: tokenStatus.render.error,
                          }
                        : undefined
                    }
                    verifying={verifyingField === "render"}
                    onVerify={() => verifyToken("render")}
                    guideTitle="Create a Render API Key"
                    guideSteps={[
                      "Go to dashboard.render.com → Account Settings → API Keys.",
                      "Click Create API Key and name it 'ALOA Deployer'.",
                      "Paste your rnd_... key above.",
                    ]}
                    guideUrl="https://dashboard.render.com/u/settings#api-keys"
                  />
                ) : (
                  <TokenCard
                    id="single-vercel-tok"
                    label="Vercel Access Token"
                    badge="Frontend Edge"
                    accent="#38bdf8"
                    value={vercelToken}
                    onChange={setVercelToken}
                    placeholder="vercel_xxxxxxxxxxxxxxxx"
                    status={
                      tokenStatus.vercel
                        ? {
                            valid: tokenStatus.vercel.valid,
                            info: tokenStatus.vercel.username ? `@${tokenStatus.vercel.username}` : undefined,
                            error: tokenStatus.vercel.error,
                          }
                        : undefined
                    }
                    verifying={verifyingField === "vercel"}
                    onVerify={() => verifyToken("vercel")}
                    guideTitle="Create a Vercel Token"
                    guideSteps={[
                      "Open vercel.com/account/tokens.",
                      "Click Create, pick Full Account scope, and copy the token.",
                      "ALOA automatically injects env vars and uploads directly.",
                    ]}
                    guideUrl="https://vercel.com/account/tokens"
                  />
                )}
              </div>

              {/* Optional Backend URL if frontend-only */}
              {sequence === "frontend" && (
                <div className="rounded-xl border border-white/[0.07] bg-black/40 p-4 grid grid-cols-1 sm:grid-cols-2 gap-3">
                  <div>
                    <div className="text-[10px] font-mono uppercase tracking-wider text-neutral-500 mb-1">
                      Optional: Backend API URL to inject
                    </div>
                    <input
                      type="url"
                      value={liveBackendUrl}
                      onChange={(e) => setLiveBackendUrl(e.target.value)}
                      placeholder="https://my-api.onrender.com"
                      className="w-full rounded-lg border border-white/10 bg-[#070709] px-3 py-2 text-xs font-mono text-white focus:border-sky-400/50 focus:outline-none"
                    />
                  </div>
                  <div>
                    <div className="text-[10px] font-mono uppercase tracking-wider text-neutral-500 mb-1">
                      Frontend Env Var Name
                    </div>
                    <input
                      type="text"
                      value={envKeyName}
                      onChange={(e) => setEnvKeyName(e.target.value)}
                      className="w-full rounded-lg border border-white/10 bg-[#070709] px-3 py-2 text-xs font-mono text-sky-300 focus:border-sky-400/50 focus:outline-none"
                    />
                  </div>
                </div>
              )}

              {/* Optional Env Vars */}
              <details className="rounded-xl border border-white/[0.06] bg-black/30 px-4 py-2.5">
                <summary className="cursor-pointer text-xs text-neutral-400 hover:text-white select-none font-medium">
                  + Add Custom Environment Variables (optional KEY=VALUE)
                </summary>
                <textarea
                  rows={3}
                  value={customEnvText}
                  onChange={(e) => setCustomEnvText(e.target.value)}
                  placeholder={"GEMINI_API_KEY=...\nCORS_ORIGIN=https://myapp.vercel.app"}
                  className="mt-2.5 w-full rounded-lg border border-white/10 bg-[#070709] p-2.5 text-xs font-mono text-white placeholder:text-neutral-600 focus:border-sky-400/50 focus:outline-none"
                />
              </details>

              {deployError && (
                <div className="rounded-xl border border-rose-500/25 bg-rose-500/10 px-4 py-3 text-xs text-rose-300 flex items-start gap-2">
                  <AlertTriangle size={14} className="shrink-0 mt-0.5" />
                  <span className="whitespace-pre-wrap">{deployError}</span>
                </div>
              )}

              <button
                type="button"
                onClick={handleDeploySingle}
                disabled={deploying}
                className="w-full flex items-center justify-center gap-2 rounded-xl bg-white text-black hover:bg-neutral-200 disabled:opacity-45 py-3.5 text-sm font-semibold transition-all active:scale-[0.99]"
              >
                {deploying ? (
                  <>
                    <Loader2 size={16} className="animate-spin" />
                    <span>Deploying…</span>
                  </>
                ) : (
                  <>
                    <Rocket size={16} />
                    <span>
                      {sequence === "backend" ||
                      (sequence === "auto" && singleSlot.detect?.deploy_target === "render")
                        ? "Push to GitHub & Deploy to Render"
                        : "Push & Deploy to Vercel"}
                    </span>
                  </>
                )}
              </button>
            </div>
          </motion.div>
        )}

        {/* ════════════════════════════════════════════════════════════════ */}
        {/* FLOW B: FULL-STACK SEQUENCE (Backend First → Wire URL → Frontend) */}
        {/* ════════════════════════════════════════════════════════════════ */}
        {sequence === "fullstack" && (
          <motion.div
            key="fullstack-flow"
            initial={{ opacity: 0, y: 12 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.35, ease: EASE }}
            className="space-y-6"
          >
            {/* Full-Stack Layout + Execution Bar */}
            <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-white/[0.08] bg-white/[0.02] p-4">
              <div className="flex flex-wrap items-center gap-2">
                <span className="text-xs text-neutral-400 mr-1">Project Structure:</span>
                {(
                  [
                    { id: "separate", label: "Separate Frontend & Backend" },
                    { id: "monorepo", label: "Single Monorepo Folder" },
                  ] as const
                ).map((opt) => (
                  <button
                    key={opt.id}
                    type="button"
                    onClick={() => setFullstackLayout(opt.id)}
                    className={`rounded-lg px-3 py-1.5 text-xs font-medium border transition-colors ${
                      fullstackLayout === opt.id
                        ? "border-sky-400/50 bg-sky-400/15 text-sky-300"
                        : "border-white/10 bg-black/40 text-neutral-400 hover:text-white"
                    }`}
                  >
                    {opt.label}
                  </button>
                ))}
              </div>

              <div className="flex items-center gap-2">
                <span className="text-xs text-neutral-400">Workflow:</span>
                {(
                  [
                    { id: "guided", label: "2-Stage (Recommended)" },
                    { id: "express", label: "1-Click Express" },
                  ] as const
                ).map((m) => (
                  <button
                    key={m.id}
                    type="button"
                    onClick={() => setFullstackStepMode(m.id)}
                    className={`rounded-lg px-3 py-1.5 text-xs font-medium border transition-colors ${
                      fullstackStepMode === m.id
                        ? "border-violet-400/50 bg-violet-400/15 text-violet-300"
                        : "border-white/10 bg-black/40 text-neutral-400 hover:text-white"
                    }`}
                  >
                    {m.label}
                  </button>
                ))}
              </div>
            </div>

            {/* MONOREPO INPUT OR SEPARATE GUIDED STAGES */}
            {fullstackLayout === "monorepo" ? (
              <div className="space-y-5">
                <ProjectSourceCard
                  title="Monorepo Project Folder"
                  subtitle="Contains separate frontend/ & backend/ directories inside one root folder."
                  badge="Monorepo"
                  accent="#a78bfa"
                  slot={singleSlot}
                  setSlot={setSingleSlot}
                  onUploadFolder={(files) => handleUploadFolder("single", files)}
                  onDetectSource={(p) => handleDetectSource("single", p)}
                  onOpenBrowse={() => handleOpenBrowse("single")}
                />

                <div className="rounded-2xl border border-white/[0.08] bg-[#0B0B0E]/90 p-5 sm:p-6 space-y-4">
                  <h3 className="text-sm font-semibold text-white">Full-Stack Tokens &amp; Wiring</h3>
                  <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
                    <TokenCard
                      id="mono-gh"
                      label="GitHub PAT"
                      badge="Step 1"
                      accent="#e5e5e5"
                      value={githubPat}
                      onChange={setGithubPat}
                      placeholder="ghp_xxx"
                      guideTitle="GitHub PAT"
                      guideSteps={["GitHub Settings → Developer settings → Tokens (classic) → check 'repo'."]}
                      guideUrl="https://github.com/settings/tokens/new?scopes=repo"
                    />
                    <TokenCard
                      id="mono-rnd"
                      label="Render Key"
                      badge="Backend"
                      accent="#10b981"
                      value={renderKey}
                      onChange={setRenderKey}
                      placeholder="rnd_xxx"
                      guideTitle="Render API Key"
                      guideSteps={["dashboard.render.com → Account Settings → API Keys."]}
                      guideUrl="https://dashboard.render.com/u/settings#api-keys"
                    />
                    <TokenCard
                      id="mono-vcl"
                      label="Vercel Token"
                      badge="Frontend"
                      accent="#38bdf8"
                      value={vercelToken}
                      onChange={setVercelToken}
                      placeholder="vercel_xxx"
                      guideTitle="Vercel Token"
                      guideSteps={["vercel.com/account/tokens → Create Token."]}
                      guideUrl="https://vercel.com/account/tokens"
                    />
                  </div>
                  <button
                    type="button"
                    onClick={handleDeployFullstackExpress}
                    disabled={deploying}
                    className="w-full flex items-center justify-center gap-2 rounded-xl bg-gradient-to-r from-emerald-400 via-sky-400 to-violet-400 text-black py-3.5 text-sm font-bold hover:opacity-95 disabled:opacity-45 transition-all"
                  >
                    {deploying ? <Loader2 size={16} className="animate-spin" /> : <Rocket size={16} />}
                    <span>Deploy Monorepo (Backend Render → Wire URL → Frontend Vercel)</span>
                  </button>
                </div>
              </div>
            ) : fullstackStepMode === "guided" ? (
              /* ── SEPARATE 2-STAGE GUIDED FLOW (Exact User Specification) ── */
              <div className="space-y-5">
                {/* Stage Switcher Pills */}
                <div className="grid grid-cols-2 gap-3">
                  <button
                    type="button"
                    onClick={() => setGuidedStage("backend")}
                    className={`flex items-center justify-between rounded-xl border p-4 text-left transition-all ${
                      guidedStage === "backend"
                        ? "border-emerald-400/50 bg-emerald-400/10"
                        : "border-white/[0.08] bg-white/[0.02] hover:border-white/20"
                    }`}
                  >
                    <div>
                      <div className="text-[10px] font-mono uppercase tracking-[0.14em] text-emerald-400">
                        Stage 01 · Backend First
                      </div>
                      <div className="text-sm font-semibold text-white mt-0.5">
                        GitHub + Render API
                      </div>
                    </div>
                    {liveBackendUrl ? (
                      <CheckCircle2 size={18} className="text-emerald-400" />
                    ) : (
                      <Server size={18} className="text-emerald-400/70" />
                    )}
                  </button>

                  <button
                    type="button"
                    onClick={() => setGuidedStage("frontend")}
                    className={`flex items-center justify-between rounded-xl border p-4 text-left transition-all ${
                      guidedStage === "frontend"
                        ? "border-sky-400/50 bg-sky-400/10"
                        : "border-white/[0.08] bg-white/[0.02] hover:border-white/20"
                    }`}
                  >
                    <div>
                      <div className="text-[10px] font-mono uppercase tracking-[0.14em] text-sky-400">
                        Stage 02 · Code Wiring &amp; Frontend
                      </div>
                      <div className="text-sm font-semibold text-white mt-0.5">
                        Inject Render URL → Vercel
                      </div>
                    </div>
                    <Globe size={18} className="text-sky-400/80" />
                  </button>
                </div>

                {/* STAGE 1: BACKEND DEPLOY */}
                {guidedStage === "backend" && (
                  <motion.div
                    key="stage-1"
                    initial={{ opacity: 0, x: -12 }}
                    animate={{ opacity: 1, x: 0 }}
                    transition={{ duration: 0.3, ease: EASE }}
                    className="space-y-5"
                  >
                    <ProjectSourceCard
                      title="Step 1: Select Backend Folder or Repo"
                      subtitle="Upload/browse your FastAPI, Flask, Django, or Node backend (or paste its GitHub repo URL)."
                      badge="Backend → Render"
                      accent="#10b981"
                      slot={backendSlot}
                      setSlot={setBackendSlot}
                      onUploadFolder={(files) => handleUploadFolder("backend", files)}
                      onDetectSource={(p) => handleDetectSource("backend", p)}
                      onOpenBrowse={() => handleOpenBrowse("backend")}
                    />

                    <div className="rounded-2xl border border-white/[0.08] bg-[#0B0B0E]/90 p-5 sm:p-6 space-y-4">
                      <div className="flex items-center justify-between">
                        <h3 className="text-sm font-semibold text-white">
                          Step 2: Backend GitHub &amp; Render Credentials
                        </h3>
                        <button
                          type="button"
                          onClick={() => setGuidedStage("frontend")}
                          className="text-xs text-sky-400 hover:underline"
                        >
                          Already deployed Backend? Jump to Stage 2 →
                        </button>
                      </div>

                      <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                        <TokenCard
                          id="be-gh-pat"
                          label="GitHub PAT"
                          badge="Pushes Backend"
                          accent="#e5e5e5"
                          value={githubPat}
                          onChange={setGithubPat}
                          placeholder="ghp_xxxxxxxxxxxxxxxxxxxx"
                          status={
                            tokenStatus.github
                              ? {
                                  valid: tokenStatus.github.valid,
                                  info: tokenStatus.github.username ? `@${tokenStatus.github.username}` : undefined,
                                  error: tokenStatus.github.error,
                                }
                              : undefined
                          }
                          verifying={verifyingField === "github"}
                          onVerify={() => verifyToken("github")}
                          guideTitle="GitHub PAT"
                          guideSteps={["Settings → Developer settings → Tokens (classic) → select 'repo'."]}
                          guideUrl="https://github.com/settings/tokens/new?scopes=repo"
                        />

                        <TokenCard
                          id="be-render-key"
                          label="Render API Key"
                          badge="Creates Service"
                          accent="#10b981"
                          value={renderKey}
                          onChange={setRenderKey}
                          placeholder="rnd_xxxxxxxxxxxxxxxxxxxx"
                          status={
                            tokenStatus.render
                              ? {
                                  valid: tokenStatus.render.valid,
                                  info: tokenStatus.render.workspace_name,
                                  error: tokenStatus.render.error,
                                }
                              : undefined
                          }
                          verifying={verifyingField === "render"}
                          onVerify={() => verifyToken("render")}
                          guideTitle="Render API Key"
                          guideSteps={["dashboard.render.com → Account Settings → API Keys → Create API Key."]}
                          guideUrl="https://dashboard.render.com/u/settings#api-keys"
                        />
                      </div>

                      {/* Captured Render URL Banner + Proceed Button */}
                      {liveBackendUrl && (
                        <div className="rounded-xl border border-emerald-500/30 bg-emerald-500/10 p-4 flex flex-col sm:flex-row sm:items-center justify-between gap-3">
                          <div className="min-w-0">
                            <div className="text-[10px] font-mono uppercase tracking-wider text-emerald-300">
                              Backend Live URL Captured
                            </div>
                            <div className="text-sm font-mono text-white truncate">{liveBackendUrl}</div>
                          </div>
                          <button
                            type="button"
                            onClick={() => setGuidedStage("frontend")}
                            className="inline-flex items-center gap-2 rounded-xl bg-emerald-400 text-black px-4 py-2 text-xs font-bold hover:bg-emerald-300 transition-colors shrink-0"
                          >
                            <span>Continue to Stage 2: Wire Frontend</span>
                            <ArrowRight size={14} />
                          </button>
                        </div>
                      )}

                      {deployError && (
                        <div className="rounded-xl border border-rose-500/25 bg-rose-500/10 px-4 py-3 text-xs text-rose-300 flex items-start gap-2">
                          <AlertTriangle size={14} className="shrink-0 mt-0.5" />
                          <span className="whitespace-pre-wrap">{deployError}</span>
                        </div>
                      )}

                      <button
                        type="button"
                        onClick={handleDeployBackendStage}
                        disabled={deploying}
                        className="w-full flex items-center justify-center gap-2 rounded-xl bg-emerald-400 text-black hover:bg-emerald-300 disabled:opacity-45 py-3.5 text-sm font-bold transition-all"
                      >
                        {deploying ? (
                          <>
                            <Loader2 size={16} className="animate-spin" />
                            <span>Deploying Backend to Render…</span>
                          </>
                        ) : (
                          <>
                            <Server size={16} />
                            <span>Stage 1: Push &amp; Deploy Backend to Render →</span>
                          </>
                        )}
                      </button>
                    </div>
                  </motion.div>
                )}

                {/* STAGE 2: FRONTEND WIRING & VERCEL DEPLOY */}
                {guidedStage === "frontend" && (
                  <motion.div
                    key="stage-2"
                    initial={{ opacity: 0, x: 12 }}
                    animate={{ opacity: 1, x: 0 }}
                    transition={{ duration: 0.3, ease: EASE }}
                    className="space-y-5"
                  >
                    <ProjectSourceCard
                      title="Step 1: Select Frontend Folder or Repo"
                      subtitle="Upload/browse Next.js, React, Vite, or Vue frontend so ALOA can inject your live Render URL."
                      badge="Frontend → Vercel"
                      accent="#38bdf8"
                      slot={frontendSlot}
                      setSlot={setFrontendSlot}
                      onUploadFolder={(files) => handleUploadFolder("frontend", files)}
                      onDetectSource={(p) => handleDetectSource("frontend", p)}
                      onOpenBrowse={() => handleOpenBrowse("frontend")}
                    />

                    {/* Auto Code Wiring Card */}
                    <div className="rounded-2xl border border-violet-400/25 bg-violet-500/[0.04] p-5 sm:p-6 space-y-4">
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <div className="flex items-center gap-2">
                          <Link2 size={16} className="text-violet-400" />
                          <h3 className="text-sm font-semibold text-white">
                            Render URL → Frontend Code Auto-Wiring
                          </h3>
                        </div>
                        <span className="text-[11px] font-mono text-violet-300">
                          Injected into .env.production, source fallback &amp; Vercel env
                        </span>
                      </div>

                      <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                        <div>
                          <div className="text-[10px] font-mono uppercase tracking-wider text-neutral-400 mb-1">
                            Live Render Backend URL
                          </div>
                          <input
                            type="url"
                            value={liveBackendUrl}
                            onChange={(e) => setLiveBackendUrl(e.target.value)}
                            placeholder="https://my-api.onrender.com"
                            className="w-full rounded-xl border border-violet-400/30 bg-black/60 px-3.5 py-2.5 text-xs font-mono text-emerald-300 focus:border-violet-400 focus:outline-none"
                          />
                        </div>
                        <div>
                          <div className="text-[10px] font-mono uppercase tracking-wider text-neutral-400 mb-1">
                            Frontend API Env Variable
                          </div>
                          <input
                            type="text"
                            value={envKeyName}
                            onChange={(e) => setEnvKeyName(e.target.value)}
                            className="w-full rounded-xl border border-white/10 bg-black/60 px-3.5 py-2.5 text-xs font-mono text-sky-300 focus:border-sky-400 focus:outline-none"
                          />
                        </div>
                      </div>

                      <label className="flex items-center gap-2.5 text-xs text-neutral-300 cursor-pointer">
                        <input
                          type="checkbox"
                          checked={patchLocalhostCode}
                          onChange={(e) => setPatchLocalhostCode(e.target.checked)}
                          className="rounded border-white/20 bg-black"
                        />
                        <span>
                          Automatically replace hardcoded{" "}
                          <code className="text-violet-300">http://localhost:*</code> URLs in frontend source &amp; push update to GitHub
                        </span>
                      </label>

                      {wiringPreview && wiringPreview.localhost_hits && wiringPreview.localhost_hits.length > 0 && (
                        <div className="rounded-xl border border-white/[0.08] bg-black/50 p-3 space-y-2">
                          <div className="text-[11px] font-mono text-amber-300">
                            Detected {wiringPreview.localhost_hits.length} localhost reference(s) to replace cleanly:
                          </div>
                          <div
                            data-lenis-prevent
                            className="aloa-inner-scroll max-h-36 overflow-y-auto space-y-1.5 pr-1"
                            style={{ overscrollBehavior: "contain" }}
                          >
                            {wiringPreview.localhost_hits.map((hit, idx) => (
                              <div key={idx} className="text-[11px] font-mono bg-white/[0.03] rounded-lg px-2.5 py-1.5">
                                <span className="text-sky-400">{hit.file}:{hit.line}</span>
                                <div className="text-neutral-400 truncate">{hit.snippet}</div>
                              </div>
                            ))}
                          </div>
                        </div>
                      )}
                    </div>

                    {/* Vercel Token + Optional GitHub PAT */}
                    <div className="rounded-2xl border border-white/[0.08] bg-[#0B0B0E]/90 p-5 sm:p-6 space-y-4">
                      <h3 className="text-sm font-semibold text-white">Step 2: Frontend GitHub &amp; Vercel Credentials</h3>
                      <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                        <TokenCard
                          id="fe-vercel-token"
                          label="Vercel Access Token"
                          badge="Deploys Frontend"
                          accent="#38bdf8"
                          value={vercelToken}
                          onChange={setVercelToken}
                          placeholder="vercel_xxxxxxxxxxxxxxxx"
                          status={
                            tokenStatus.vercel
                              ? {
                                  valid: tokenStatus.vercel.valid,
                                  info: tokenStatus.vercel.username ? `@${tokenStatus.vercel.username}` : undefined,
                                  error: tokenStatus.vercel.error,
                                }
                              : undefined
                          }
                          verifying={verifyingField === "vercel"}
                          onVerify={() => verifyToken("vercel")}
                          guideTitle="Vercel Token"
                          guideSteps={["vercel.com/account/tokens → Create → paste here."]}
                          guideUrl="https://vercel.com/account/tokens"
                        />

                        <TokenCard
                          id="fe-gh-pat"
                          label="GitHub PAT"
                          badge="Syncs Patched Code"
                          accent="#e5e5e5"
                          value={githubPat}
                          onChange={setGithubPat}
                          placeholder="ghp_xxxxxxxxxxxxxxxxxxxx"
                          guideTitle="GitHub PAT"
                          guideSteps={["Needed to commit & push wired frontend repo to GitHub."]}
                          guideUrl="https://github.com/settings/tokens/new?scopes=repo"
                        />
                      </div>

                      {deployError && (
                        <div className="rounded-xl border border-rose-500/25 bg-rose-500/10 px-4 py-3 text-xs text-rose-300 flex items-start gap-2">
                          <AlertTriangle size={14} className="shrink-0 mt-0.5" />
                          <span className="whitespace-pre-wrap">{deployError}</span>
                        </div>
                      )}

                      <button
                        type="button"
                        onClick={handleDeployFrontendStage}
                        disabled={deploying}
                        className="w-full flex items-center justify-center gap-2 rounded-xl bg-sky-400 text-black hover:bg-sky-300 disabled:opacity-45 py-3.5 text-sm font-bold transition-all"
                      >
                        {deploying ? (
                          <>
                            <Loader2 size={16} className="animate-spin" />
                            <span>Wiring &amp; Deploying Frontend to Vercel…</span>
                          </>
                        ) : (
                          <>
                            <Rocket size={16} />
                            <span>Stage 2: Wire Render URL, Push &amp; Deploy to Vercel →</span>
                          </>
                        )}
                      </button>
                    </div>
                  </motion.div>
                )}
              </div>
            ) : (
              /* ── SEPARATE 1-CLICK EXPRESS MODE ── */
              <div className="space-y-5">
                <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
                  <ProjectSourceCard
                    title="Backend Project"
                    subtitle="Deployed first to Render Web Service"
                    badge="Backend"
                    accent="#10b981"
                    slot={backendSlot}
                    setSlot={setBackendSlot}
                    onUploadFolder={(files) => handleUploadFolder("backend", files)}
                    onDetectSource={(p) => handleDetectSource("backend", p)}
                    onOpenBrowse={() => handleOpenBrowse("backend")}
                  />
                  <ProjectSourceCard
                    title="Frontend Project"
                    subtitle="Auto-receives live Render URL & ships to Vercel"
                    badge="Frontend"
                    accent="#38bdf8"
                    slot={frontendSlot}
                    setSlot={setFrontendSlot}
                    onUploadFolder={(files) => handleUploadFolder("frontend", files)}
                    onDetectSource={(p) => handleDetectSource("frontend", p)}
                    onOpenBrowse={() => handleOpenBrowse("frontend")}
                  />
                </div>

                <div className="rounded-2xl border border-white/[0.08] bg-[#0B0B0E]/90 p-5 sm:p-6 space-y-4">
                  <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
                    <TokenCard
                      id="exp-gh"
                      label="GitHub PAT"
                      badge="Required"
                      accent="#e5e5e5"
                      value={githubPat}
                      onChange={setGithubPat}
                      placeholder="ghp_xxx"
                      guideTitle="GitHub PAT"
                      guideSteps={["Scopes: repo"]}
                      guideUrl="https://github.com/settings/tokens/new?scopes=repo"
                    />
                    <TokenCard
                      id="exp-rnd"
                      label="Render API Key"
                      badge="Backend"
                      accent="#10b981"
                      value={renderKey}
                      onChange={setRenderKey}
                      placeholder="rnd_xxx"
                      guideTitle="Render API Key"
                      guideSteps={["dashboard.render.com → Account Settings → API Keys"]}
                      guideUrl="https://dashboard.render.com/u/settings#api-keys"
                    />
                    <TokenCard
                      id="exp-vcl"
                      label="Vercel Token"
                      badge="Frontend"
                      accent="#38bdf8"
                      value={vercelToken}
                      onChange={setVercelToken}
                      placeholder="vercel_xxx"
                      guideTitle="Vercel Token"
                      guideSteps={["vercel.com/account/tokens"]}
                      guideUrl="https://vercel.com/account/tokens"
                    />
                  </div>

                  {deployError && (
                    <div className="rounded-xl border border-rose-500/25 bg-rose-500/10 px-4 py-3 text-xs text-rose-300 flex items-start gap-2">
                      <AlertTriangle size={14} className="shrink-0 mt-0.5" />
                      <span>{deployError}</span>
                    </div>
                  )}

                  <button
                    type="button"
                    onClick={handleDeployFullstackExpress}
                    disabled={deploying}
                    className="w-full flex items-center justify-center gap-2 rounded-xl bg-gradient-to-r from-emerald-400 via-sky-400 to-violet-400 text-black py-3.5 text-sm font-bold hover:opacity-95 disabled:opacity-45 transition-all"
                  >
                    {deploying ? <Loader2 size={16} className="animate-spin" /> : <Rocket size={16} />}
                    <span>1-Click Full-Stack Launch (Backend → Inject URL → Frontend)</span>
                  </button>
                </div>
              </div>
            )}
          </motion.div>
        )}

        {/* ════════════════════════════════════════════════════════════════ */}
        {/* LIVE TELEMETRY & PIPELINE STEPS PANEL                           */}
        {/* ════════════════════════════════════════════════════════════════ */}
        <AnimatePresence>
          {(steps.length > 0 || launchResult) && (
            <motion.section
              initial={{ opacity: 0, y: 16 }}
              animate={{ opacity: 1, y: 0 }}
              exit={{ opacity: 0 }}
              transition={{ duration: 0.4, ease: EASE }}
              className="rounded-2xl border border-white/[0.1] bg-[#0B0B0E] overflow-hidden shadow-2xl"
            >
              <div className="px-5 sm:px-6 py-4 border-b border-white/[0.06] flex items-center justify-between bg-white/[0.02]">
                <div className="flex items-center gap-2.5">
                  {deploying ? (
                    <Loader2 size={16} className="text-sky-400 animate-spin" />
                  ) : launchResult ? (
                    <CheckCircle2 size={16} className="text-emerald-400" />
                  ) : (
                    <XCircle size={16} className="text-rose-400" />
                  )}
                  <span className="text-sm font-semibold text-white">
                    {deploying ? "Live Deployment Pipeline" : launchResult ? "Deployment Complete" : "Pipeline Halted"}
                  </span>
                </div>
                <span className="text-[11px] font-mono text-neutral-500">SSE Stream</span>
              </div>

              <div className="p-5 sm:p-6 grid grid-cols-1 lg:grid-cols-[1.2fr_1fr] gap-6">
                {/* Step Checklist */}
                <div className="space-y-3">
                  {steps.map((s) => (
                    <div
                      key={s.index}
                      className={`flex items-start gap-3 rounded-xl border p-3.5 transition-all ${
                        s.status === "done"
                          ? "border-emerald-500/25 bg-emerald-500/[0.04]"
                          : s.status === "error"
                            ? "border-rose-500/30 bg-rose-500/[0.06]"
                            : s.status === "running"
                              ? "border-sky-400/35 bg-sky-400/[0.06]"
                              : "border-white/[0.05] bg-white/[0.01] opacity-55"
                      }`}
                    >
                      <div className="mt-0.5 shrink-0">
                        {s.status === "done" ? (
                          <CheckCircle2 size={16} className="text-emerald-400" />
                        ) : s.status === "error" ? (
                          <XCircle size={16} className="text-rose-400" />
                        ) : s.status === "running" ? (
                          <Loader2 size={16} className="text-sky-400 animate-spin" />
                        ) : (
                          <div className="w-4 h-4 rounded-full border border-white/25" />
                        )}
                      </div>
                      <div className="min-w-0 flex-1">
                        <div className="text-xs sm:text-sm font-semibold text-white">{s.title}</div>
                        {s.detail && (
                          <div className="text-xs font-mono text-neutral-400 mt-1 break-all whitespace-pre-wrap">
                            {s.url ? (
                              <a
                                href={s.url}
                                target="_blank"
                                rel="noopener noreferrer"
                                className="text-sky-400 hover:underline inline-flex items-center gap-1"
                              >
                                {s.detail} <ExternalLink size={11} />
                              </a>
                            ) : (
                              s.detail
                            )}
                          </div>
                        )}
                      </div>
                    </div>
                  ))}
                </div>

                {/* Live Telemetry Log Console */}
                <div className="rounded-xl border border-white/[0.07] bg-black flex flex-col overflow-hidden">
                  <div className="px-3.5 py-2 border-b border-white/[0.06] flex items-center gap-2 text-[11px] font-mono text-neutral-400 bg-white/[0.02]">
                    <Terminal size={12} />
                    <span>Deployment Telemetry</span>
                  </div>
                  <div
                    data-lenis-prevent
                    className="aloa-inner-scroll p-3.5 font-mono text-[11px] leading-relaxed text-neutral-300 space-y-1 max-h-64 overflow-y-auto"
                    style={{ overscrollBehavior: "contain" }}
                  >
                    {logs.map((l, idx) => (
                      <div key={idx} className={l.includes("ERROR") || l.includes("FATAL") ? "text-rose-400" : ""}>
                        {l}
                      </div>
                    ))}
                    <div ref={logsEndRef} />
                  </div>
                </div>
              </div>

              {/* Final Live Launch Showcase */}
              {launchResult && (
                <div className="px-5 sm:px-6 pb-6 pt-2 border-t border-white/[0.06]">
                  <div className="rounded-2xl border border-emerald-500/25 bg-gradient-to-b from-emerald-500/[0.08] to-transparent p-5 space-y-3">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div>
                        <div className="text-sm font-bold text-emerald-300 flex items-center gap-2">
                          <Sparkles size={15} /> Live in Production
                        </div>
                        <div className="text-xs text-neutral-400 mt-0.5">
                          {launchResult.framework} · {launchResult.project_name}
                        </div>
                      </div>
                      {launchResult.wire_summary?.env_key && launchResult.wire_summary?.backend_url && (
                        <span className="text-[11px] font-mono px-2.5 py-1 rounded-full border border-violet-400/30 bg-violet-400/10 text-violet-300">
                          Wired {launchResult.wire_summary.env_key} → Render
                        </span>
                      )}
                    </div>

                    <div className="grid grid-cols-1 gap-2.5">
                      {launchResult.vercel_url && (
                        <LiveUrlTile
                          label="Vercel Frontend Live URL"
                          url={launchResult.vercel_url}
                          icon={<Globe size={16} />}
                          accent="#38bdf8"
                        />
                      )}
                      {launchResult.render_url && (
                        <LiveUrlTile
                          label="Render Backend API URL"
                          url={launchResult.render_url}
                          icon={<Server size={16} />}
                          accent="#10b981"
                        />
                      )}
                      {launchResult.backend_github_url && (
                        <LiveUrlTile
                          label="Backend GitHub Repository"
                          url={launchResult.backend_github_url}
                          icon={<GitBranch size={16} />}
                          accent="#e5e5e5"
                        />
                      )}
                      {(launchResult.frontend_github_url || launchResult.github_url) &&
                        (launchResult.frontend_github_url || launchResult.github_url) !==
                          launchResult.backend_github_url && (
                          <LiveUrlTile
                            label="Frontend / Project GitHub Repository"
                            url={launchResult.frontend_github_url || launchResult.github_url || ""}
                            icon={<GitBranch size={16} />}
                            accent="#e5e5e5"
                          />
                        )}
                    </div>
                  </div>
                </div>
              )}
            </motion.section>
          )}
        </AnimatePresence>

        {/* Persistent Deployment History */}
        <OperationHistorySection
          title="Deployment History"
          subtitle="Saved deployment outcomes, URLs, and sanitized diagnostics stored without deployment tokens or secrets."
          endpoint="/api/auto-deployer/history"
          emptyText="No deployment history recorded yet. Trigger a deployment above to track live builds across sessions."
          refreshSignal={historyRefresh}
          mapItem={mapDeployHistory}
        />

        {/* Supported Stack Bento */}
        <section className="pt-4 border-t border-white/[0.06] grid grid-cols-1 sm:grid-cols-3 gap-4">
          {[
            {
              icon: <Cpu size={16} className="text-sky-400" />,
              title: "18+ Stacks Detected",
              body: "Next.js, Vite, React, Vue, Svelte, FastAPI, Flask, Django, Node, Go, Rust & Spring Boot.",
            },
            {
              icon: <Link2 size={16} className="text-violet-400" />,
              title: "Full-Stack Auto-Wiring",
              body: "Deploys Backend to Render first, writes live API URL into Frontend code & Vercel env.",
            },
            {
              icon: <ShieldCheck size={16} className="text-emerald-400" />,
              title: "Cloud + Companion Ready",
              body: "Upload via browser on cloud, pair Windows Companion Agent, or clone GitHub directly.",
            },
          ].map((card) => (
            <div
              key={card.title}
              className="rounded-2xl border border-white/[0.07] bg-white/[0.02] p-4 space-y-2"
            >
              <div className="flex items-center gap-2 text-xs font-semibold text-white">
                {card.icon}
                <span>{card.title}</span>
              </div>
              <p className="text-xs text-neutral-400 leading-relaxed">{card.body}</p>
            </div>
          ))}
        </section>
      </main>

      {/* Dark In-Page Folder Browser Modal */}
      {pickerTarget !== null && (
        <div
          data-lenis-prevent
          className="fixed inset-0 z-50 bg-black/75 backdrop-blur-sm flex items-center justify-center p-4"
        >
          <div className="w-full max-w-xl bg-[#0f0f12] border border-white/15 rounded-2xl overflow-hidden shadow-2xl">
            <div className="flex items-center justify-between px-4 py-3.5 border-b border-white/[0.08] bg-[#141418]">
              <div className="flex items-center gap-2 text-sm font-semibold text-white">
                <Folder size={16} className="text-amber-400" />
                <span>Select Project Folder</span>
              </div>
              <button
                type="button"
                onClick={() => setPickerTarget(null)}
                className="text-neutral-400 hover:text-white text-sm px-2 py-1"
              >
                ✕
              </button>
            </div>

            <div className="flex gap-1.5 flex-wrap px-4 py-2.5 border-b border-white/[0.06] bg-[#0a0a0d]">
              <button
                type="button"
                onClick={() => loadPickerDir("")}
                className={`px-2.5 py-1 rounded-md text-xs border ${
                  !pickerListing.current_path
                    ? "border-sky-400/40 bg-sky-400/15 text-sky-300"
                    : "border-white/10 bg-[#17171c] text-neutral-300"
                }`}
              >
                Drives
              </button>
              {pickerListing.shortcuts.map((sc) => (
                <button
                  key={sc.path}
                  type="button"
                  onClick={() => loadPickerDir(sc.path)}
                  className={`px-2.5 py-1 rounded-md text-xs border ${
                    pickerListing.current_path === sc.path
                      ? "border-sky-400/40 bg-sky-400/15 text-sky-300"
                      : "border-white/10 bg-[#17171c] text-neutral-300"
                  }`}
                >
                  {sc.name}
                </button>
              ))}
            </div>

            <div className="flex items-center gap-2 px-4 py-2.5 border-b border-white/[0.06]">
              {pickerListing.current_path && (
                <button
                  type="button"
                  onClick={() => loadPickerDir(pickerListing.parent_path)}
                  className="inline-flex items-center gap-1 px-2.5 py-1 rounded-md border border-white/10 bg-[#1a1a20] text-xs text-white shrink-0"
                >
                  <ArrowUp size={12} /> Up
                </button>
              )}
              <div className="flex-1 font-mono text-xs text-sky-300 truncate">
                {pickerListing.current_path || "Select a drive or shortcut"}
              </div>
              <input
                type="text"
                value={pickerFilter}
                onChange={(e) => setPickerFilter(e.target.value)}
                placeholder="Filter…"
                className="w-28 rounded-md border border-white/10 bg-[#17171c] px-2.5 py-1 text-xs text-white focus:outline-none"
              />
            </div>

            <div
              ref={pickerListRef}
              data-lenis-prevent
              className="aloa-inner-scroll max-h-72 overflow-y-auto p-2"
              style={{ overscrollBehavior: "contain" }}
            >
              {pickerLoading ? (
                <div className="p-6 text-center text-xs text-neutral-400">Loading folders…</div>
              ) : pickerError ? (
                <div className="p-4 text-xs text-rose-400">{pickerError}</div>
              ) : (
                pickerListing.dirs
                  .filter((d) =>
                    pickerFilter.trim()
                      ? d.name.toLowerCase().includes(pickerFilter.trim().toLowerCase())
                      : true
                  )
                  .map((d) => (
                    <button
                      key={d.path}
                      type="button"
                      onClick={() => loadPickerDir(d.path)}
                      className="w-full flex items-center gap-2.5 px-3 py-2 rounded-lg text-left text-xs text-neutral-200 hover:bg-sky-400/10 transition-colors"
                    >
                      <Folder size={14} className="text-amber-400 shrink-0" />
                      <span className="truncate font-mono">{d.name}</span>
                    </button>
                  ))
              )}
            </div>

            <div className="flex items-center justify-end gap-2.5 px-4 py-3 border-t border-white/[0.08] bg-[#0a0a0d]">
              <button
                type="button"
                onClick={() => setPickerTarget(null)}
                className="px-4 py-2 rounded-lg border border-white/15 text-xs text-neutral-300 hover:text-white"
              >
                Cancel
              </button>
              <button
                type="button"
                disabled={!pickerListing.current_path}
                onClick={() => {
                  const t = pickerTarget;
                  const chosen = pickerListing.current_path;
                  setPickerTarget(null);
                  if (t && chosen) {
                    handleDetectSource(t, chosen);
                  }
                }}
                className="px-4 py-2 rounded-lg bg-sky-400 text-black text-xs font-bold disabled:opacity-35"
              >
                ✓ Select This Folder
              </button>
            </div>
          </div>
        </div>
      )}

      <Footer />

      <style>{`
        .aloa-inner-scroll::-webkit-scrollbar {
          display: block !important;
          width: 6px !important;
          height: 6px !important;
        }
        .aloa-inner-scroll::-webkit-scrollbar-track {
          background: transparent !important;
        }
        .aloa-inner-scroll::-webkit-scrollbar-thumb {
          background: rgba(255,255,255,0.22) !important;
          border-radius: 999px !important;
        }
        .aloa-inner-scroll {
          scrollbar-width: thin !important;
          scrollbar-color: rgba(255,255,255,0.22) transparent !important;
        }
      `}</style>
    </div>
  );
}
