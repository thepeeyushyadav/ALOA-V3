"use client";

import React, { useState, useEffect, useCallback, useRef, useMemo } from "react";
import Link from "next/link";
import {
  Search,
  Menu,
  X,
  RefreshCw,
  FileUp,
  FileText,
  Sparkles,
  ExternalLink,
  Download,
  Copy,
  Check,
  Loader2,
  AlertTriangle,
  Wand2,
  Play,
  Plus,
  ArrowRight,
  Globe2,
  Package,
  GitBranch,
  Flame,
  BookOpen,
  Building2,
  SlidersHorizontal,
} from "lucide-react";
import Navbar from "@/components/Navbar";
import { useAuth } from "@/components/auth/AuthProvider";
import { API_BASE_URL } from "@/lib/api";

const API = API_BASE_URL;

// ── Types matching features/feature_10/core.py ──────────────────────────────
interface RadarWatchlist {
  user_name: string;
  current_role: string;
  career_interests?: string[];
  target_companies: string[];
  tech_stack: string[];
  keywords: string[];
  subreddits: string[];
  packages: string[];
  npm_packages: string[];
  resume_text: string;
  selected_resume_id?: string | null;
  search_preferences?: Record<string, unknown>;
}

interface LinkedResumeMeta {
  id: string;
  title: string;
  slug: string;
  full_name?: string;
  target_title?: string;
  template_name?: string;
  updated_at?: string;
}

interface HNItem {
  title: string;
  url: string;
  score: number;
  comments: number;
  image?: string;
}

interface CompanyNewsItem {
  company: string;
  title: string;
  url: string;
  source?: string;
  published?: string;
  image?: string;
}

interface FieldNewsItem {
  topic: string;
  title: string;
  url: string;
  source?: string;
  published?: string;
  image?: string;
}

interface GitHubRepoItem {
  name: string;
  url: string;
  description: string;
  stars_today: string;
  image?: string;
}

interface DevToItem {
  title: string;
  url: string;
  author: string;
  reactions: number;
  tag: string;
  image?: string;
}

interface PackageUpdateItem {
  package: string;
  latest: string;
  url: string;
  summary?: string;
  description?: string;
}

interface RadarBrief {
  date: string;
  watchlist_hash?: string;
  hackernews: HNItem[];
  company_news: CompanyNewsItem[];
  field_news?: FieldNewsItem[];
  github: GitHubRepoItem[];
  devto: DevToItem[];
  reddit: { title: string; url: string; score: number; subreddit: string }[];
  packages: PackageUpdateItem[];
  npm_packages?: PackageUpdateItem[];
  report: Record<string, string> | null;
  from_cache: boolean;
  cached_at?: string;
}

type NewspaperSection =
  | "home"
  | "affairs"
  | "tech"
  | "upgrades"
  | "opensource"
  | "companies";

const EMPTY_WATCHLIST: RadarWatchlist = {
  user_name: "",
  current_role: "",
  career_interests: [],
  target_companies: [],
  tech_stack: ["Python", "TypeScript", "Next.js", "FastAPI"],
  keywords: ["AI Agents", "OpenAI", "Tech Hiring"],
  subreddits: ["MachineLearning", "Python", "webdev"],
  packages: ["fastapi", "langchain", "pydantic"],
  npm_packages: ["next", "react", "typescript"],
  resume_text: "",
  selected_resume_id: null,
  search_preferences: {},
};

const SAMPLE_RESUME = `Aarav Mehta — Senior AI & Full-Stack Engineer
Bengaluru, India | aarav.mehta@example.com | github.com/aarav-dev

SUMMARY
AI & Full-Stack Software Engineer specializing in production LLM agents, FastAPI microservices, and Next.js SaaS platforms. Built multi-provider RAG workflows, Kubernetes deployments, and real-time analytics dashboards.

TECHNICAL SKILLS
Languages: Python, TypeScript, JavaScript, SQL, Go
AI & ML: Generative AI, LangChain, LangGraph, OpenAI, Anthropic Claude, PyTorch, Scikit-learn, RAG
Web & Backend: Next.js, React, FastAPI, Node.js, Express, Tailwind CSS, PostgreSQL, Redis, Docker, Kubernetes

EXPERIENCE
Software Engineer II — CloudPulse AI (2024 – Present)
• Engineered FastAPI + LangGraph agent orchestration handling 1.2M daily requests with Redis caching.
• Shipped Next.js + TypeScript developer observability console with real-time streaming logs.`;

// Permanent local photojournalistic fallbacks stored in public/radar-images/
const PRESS_PHOTOS = [
  "/radar-images/ai-summit.jpg",
  "/radar-images/datacenter-chips.jpg",
  "/radar-images/cloud-infrastructure.jpg",
  "/radar-images/cybersecurity-ops.jpg",
  "/radar-images/world-markets.jpg",
  "/radar-images/software-newsroom.jpg",
  "/radar-images/startup-stage.jpg",
];

function pickPressFallback(text: string, index = 0): string {
  const low = (text || "").toLowerCase();
  if (/(security|flaw|cve|cisa|cert|nsa|crypt|hack|bug|vulnerability)/.test(low)) {
    return "/radar-images/cybersecurity-ops.jpg";
  }
  if (/(nvidia|chip|silicon|fpga|gpu|hardware|semiconductor|pytorch|compute)/.test(low)) {
    return "/radar-images/datacenter-chips.jpg";
  }
  if (/(aws|cloud|docker|kubernetes|server|cluster|fastapi|postgres|redis|backend)/.test(low)) {
    return "/radar-images/cloud-infrastructure.jpg";
  }
  if (/(openai|anthropic|claude|gpt|gemini|llm|ai|policy|summit|agent)/.test(low)) {
    return "/radar-images/ai-summit.jpg";
  }
  if (/(mckinsey|business|hiring|job|salary|placement|market|company|finance|microsoft|google)/.test(low)) {
    return "/radar-images/world-markets.jpg";
  }
  if (/(github|open source|conference|startup|hackathon|framework)/.test(low)) {
    return "/radar-images/startup-stage.jpg";
  }
  if (/(python|java|typescript|javascript|react|next|code|compiler|type checker|bytecode)/.test(low)) {
    return "/radar-images/software-newsroom.jpg";
  }
  return PRESS_PHOTOS[index % PRESS_PHOTOS.length];
}

// ── Fail-Proof Press Image Component ────────────────────────────────────────
function PressImage({
  primaryUrl,
  topicText,
  index = 0,
  alt,
  className = "w-full h-full object-cover",
}: {
  primaryUrl?: string;
  topicText: string;
  index?: number;
  alt: string;
  className?: string;
}) {
  const fallback = useMemo(() => pickPressFallback(topicText, index), [topicText, index]);
  const [src, setSrc] = useState<string>(primaryUrl && primaryUrl.startsWith("http") ? primaryUrl : fallback);

  useEffect(() => {
    setSrc(primaryUrl && primaryUrl.startsWith("http") ? primaryUrl : fallback);
  }, [primaryUrl, fallback]);

  return (
    // eslint-disable-next-line @next/next/no-img-element
    <img
      src={src}
      alt={alt}
      loading="lazy"
      referrerPolicy="no-referrer"
      onError={() => {
        if (src !== fallback) {
          setSrc(fallback);
        }
      }}
      className={className}
    />
  );
}

function splitSuggestions(text: string): string[] {
  const clean = (text || "").trim();
  if (!clean) return [];
  const chunks = clean.split(/(?:^|\s+)(?=\d+\.\s)/).map((s) => s.trim()).filter(Boolean);
  if (chunks.length > 1) {
    return chunks.map((c) => c.replace(/^\d+\.\s*/, "").trim());
  }
  return [clean];
}

function firstSentence(text: string, maxLen = 115): string {
  const clean = (text || "").trim();
  if (!clean) return "";
  const dot = clean.search(/[.!?](\s|$)/);
  const sentence = dot !== -1 ? clean.slice(0, dot + 1) : clean;
  if (sentence.length <= maxLen) return sentence;
  return sentence.slice(0, maxLen).trim() + "…";
}

function formatTimeAgo(dateStr?: string): string {
  if (!dateStr) return "Today";
  return dateStr;
}

// ── Clean Light-Theme Tag Chip Input for Broadsheet Newsroom Drawer ─────────
function InkTagInput({
  label,
  hint,
  items,
  onChange,
  placeholder,
  presets = [],
}: {
  label: string;
  hint: string;
  items: string[];
  onChange: (next: string[]) => void;
  placeholder: string;
  presets?: string[];
}) {
  const [draft, setDraft] = useState("");

  const addItem = (raw: string) => {
    const parts = raw
      .split(",")
      .map((s) => s.trim())
      .filter(Boolean);
    if (!parts.length) return;
    const seen = new Set(items.map((x) => x.toLowerCase()));
    const next = [...items];
    for (const p of parts) {
      if (!seen.has(p.toLowerCase())) {
        seen.add(p.toLowerCase());
        next.push(p);
      }
    }
    onChange(next);
    setDraft("");
  };

  const unused = presets.filter((p) => !items.some((x) => x.toLowerCase() === p.toLowerCase()));

  return (
    <div className="space-y-1.5">
      <div className="flex items-baseline justify-between gap-2">
        <span className="text-[11px] font-bold uppercase tracking-wider text-[#141414]">
          {label}
        </span>
        <span className="text-[11px] text-[#52525B]">{hint}</span>
      </div>

      <div className="flex gap-2">
        <input
          type="text"
          value={draft}
          onChange={(e) => setDraft(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter" || e.key === ",") {
              e.preventDefault();
              addItem(draft);
            }
          }}
          placeholder={placeholder}
          className="flex-1 border border-[#D4D4D8] bg-white px-3 py-1.5 text-xs text-[#141414] placeholder:text-neutral-400 focus:border-[#141414] focus:outline-none"
        />
        <button
          type="button"
          onClick={() => addItem(draft)}
          disabled={!draft.trim()}
          className="border border-[#141414] bg-[#141414] text-white hover:bg-neutral-800 disabled:opacity-35 px-3 py-1.5 text-xs font-semibold transition-colors inline-flex items-center gap-1"
        >
          <Plus size={12} /> Add
        </button>
      </div>

      {items.length > 0 && (
        <div className="flex flex-wrap gap-1.5 pt-1">
          {items.map((item, idx) => (
            <span
              key={`${item}-${idx}`}
              className="inline-flex items-center gap-1.5 border border-[#D4D4D8] bg-white px-2.5 py-0.5 text-[11px] font-medium text-[#141414]"
            >
              <span>{item}</span>
              <button
                type="button"
                aria-label={`Remove ${item}`}
                onClick={() => onChange(items.filter((_, i) => i !== idx))}
                className="text-neutral-500 hover:text-[#BB1919]"
              >
                <X size={11} />
              </button>
            </span>
          ))}
        </div>
      )}

      {unused.length > 0 && (
        <div className="flex flex-wrap items-center gap-1.5 pt-0.5">
          <span className="text-[10px] text-[#52525B]">Suggested:</span>
          {unused.slice(0, 5).map((p) => (
            <button
              key={p}
              type="button"
              onClick={() => addItem(p)}
              className="border border-[#E4E4E7] bg-[#FAFAFA] hover:border-[#141414] px-2 py-0.5 text-[10px] text-[#3F3F46] transition-colors"
            >
              + {p}
            </button>
          ))}
        </div>
      )}
    </div>
  );
}

// ═════════════════════════════════════════════════════════════════════════════
// MAIN NEWSPAPER FRONT PAGE
// ═════════════════════════════════════════════════════════════════════════════
export default function AloaRadarNewspaperPage() {
  const { user } = useAuth();
  const [watchlist, setWatchlist] = useState<RadarWatchlist>(EMPTY_WATCHLIST);
  const [selectedResume, setSelectedResume] = useState<LinkedResumeMeta | null>(null);
  const [brief, setBrief] = useState<RadarBrief | null>(null);
  const [initDone, setInitDone] = useState(false);

  // Newspaper Navigation & UI Controls
  const [activeNav, setActiveNav] = useState<NewspaperSection>("home");
  const [showNewsroom, setShowNewsroom] = useState(false);
  const [showSearchBar, setShowSearchBar] = useState(false);
  const [searchQuery, setSearchQuery] = useState("");
  const [copiedReport, setCopiedReport] = useState(false);

  // Resume Extraction State
  const [resumeDraft, setResumeDraft] = useState("");
  const [extracting, setExtracting] = useState(false);
  const [extractNotice, setExtractNotice] = useState("");
  const [savedProfiles, setSavedProfiles] = useState<string[]>([]);
  const [savedResumeItems, setSavedResumeItems] = useState<LinkedResumeMeta[]>([]);
  const [loadingBrief, setLoadingBrief] = useState(false);
  const [savingWl, setSavingWl] = useState(false);
  const [errorMsg, setErrorMsg] = useState("");
  const pdfInputRef = useRef<HTMLInputElement>(null);

  // Analyst Insight Modal / Panel
  const [activeAskTitle, setActiveAskTitle] = useState("");
  const [activeAskSource, setActiveAskSource] = useState("");
  const [activeAskUrl, setActiveAskUrl] = useState("");
  const [askLoading, setAskLoading] = useState(false);
  const [askAnswer, setAskAnswer] = useState("");

  // Load initial watchlist + today's edition
  const loadInitialState = useCallback(async () => {
    try {
      const [wlRes, profRes] = await Promise.all([
        fetch(`${API}/api/radar/watchlist`),
        fetch(`${API}/api/resume/profiles`),
      ]);
      if (profRes.ok) {
        const pd = await profRes.json();
        setSavedProfiles((pd.profiles || []).filter((f: string) => f !== "passwd.json"));
        setSavedResumeItems(((pd.items || []) as LinkedResumeMeta[]).filter((r) => r.slug !== "passwd.json"));
      }
      if (wlRes.ok) {
        const wd = await wlRes.json();
        const loaded: RadarWatchlist = {
          ...EMPTY_WATCHLIST,
          ...(wd.watchlist || {}),
          career_interests: wd.watchlist?.career_interests || [],
          npm_packages: wd.watchlist?.npm_packages || [],
        };
        setWatchlist(loaded);
        setSelectedResume(wd.selected_resume || null);
        if (loaded.resume_text) setResumeDraft(loaded.resume_text);
      }
      // Automatically open today's edition (uses cache if fresh, or crawls cleanly)
      const briefRes = await fetch(`${API}/api/radar/brief?force_refresh=false`);
      if (briefRes.ok) {
        const bd = await briefRes.json();
        if (!bd.error) {
          setBrief(bd);
        } else {
          setShowNewsroom(true);
        }
      } else {
        setShowNewsroom(true);
      }
    } catch {
      setShowNewsroom(true);
    } finally {
      setInitDone(true);
    }
  }, []);

  // Reset Radar caches/state on account switch or sign-out
  useEffect(() => {
    setWatchlist(EMPTY_WATCHLIST);
    setSelectedResume(null);
    setBrief(null);
    setSavedProfiles([]);
    setSavedResumeItems([]);
    setResumeDraft("");
    setActiveAskTitle("");
    setAskAnswer("");
    setExtractNotice("");
    setErrorMsg("");
    setInitDone(false);
    if (user?.id) {
      void loadInitialState();
    } else {
      setInitDone(true);
    }
  }, [user?.id, loadInitialState]);

  // ── Resume Extractors ─────────────────────────────────────────────────────
  const handleExtractFromPdf = async (files: FileList | null) => {
    const file = files?.[0];
    if (!file) return;
    setErrorMsg("");
    setExtractNotice("");
    setExtracting(true);
    try {
      const arrayBuf = await file.arrayBuffer();
      const bytes = new Uint8Array(arrayBuf);
      let bin = "";
      for (let i = 0; i < bytes.length; i += 8192) {
        bin += String.fromCharCode(...Array.from(bytes.subarray(i, i + 8192)));
      }
      const b64 = btoa(bin);
      const res = await fetch(`${API}/api/radar/extract-from-resume`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ pdf_b64: b64, filename: file.name, auto_save: true }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || "Could not extract profile from PDF.");
      setWatchlist({ ...EMPTY_WATCHLIST, ...data.watchlist });
      setResumeDraft(data.watchlist?.resume_text || "");
      setExtractNotice(
        `Extracted ${data.watchlist?.tech_stack?.length || 0} technologies & ${data.watchlist?.packages?.length || 0} tracked packages from ${file.name}. Publish edition to update stories.`
      );
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "PDF extraction failed.");
    } finally {
      setExtracting(false);
      if (pdfInputRef.current) pdfInputRef.current.value = "";
    }
  };

  const handleExtractFromProfile = async (identifier: string, label?: string) => {
    setErrorMsg("");
    setExtractNotice("");
    setExtracting(true);
    try {
      const isId = /^[0-9a-f]{8}-[0-9a-f]{4}-/i.test(identifier);
      const res = await fetch(`${API}/api/radar/extract-from-resume`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(
          isId ? { resume_id: identifier, auto_save: true } : { profile_filename: identifier, auto_save: true }
        ),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || "Failed to sync saved Resume Engine profile.");
      setWatchlist({ ...EMPTY_WATCHLIST, ...data.watchlist });
      setSelectedResume(data.selected_resume || null);
      setResumeDraft(data.watchlist?.resume_text || "");
      setExtractNotice(
        `Linked "${label || data.selected_resume?.title || identifier}" into Editorial Desk Watchlist.`
      );
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Profile import failed.");
    } finally {
      setExtracting(false);
    }
  };

  const handleUnlinkResume = async () => {
    setErrorMsg("");
    setSavingWl(true);
    try {
      const res = await fetch(`${API}/api/radar/select-resume`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ resume_id: null }),
      });
      if (!res.ok) throw new Error("Could not unlink saved resume.");
      const data = await res.json();
      setWatchlist({ ...EMPTY_WATCHLIST, ...data.watchlist });
      setSelectedResume(null);
      setExtractNotice("Unlinked Resume Engine profile from ALOA Radar.");
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Failed to unlink resume.");
    } finally {
      setSavingWl(false);
    }
  };

  const handleExtractFromText = async (overrideText?: string) => {
    const raw = (overrideText ?? resumeDraft).trim();
    if (raw.length < 20) {
      setErrorMsg("Please paste at least 20 characters of your resume or technical background.");
      return;
    }
    setErrorMsg("");
    setExtractNotice("");
    setExtracting(true);
    try {
      const res = await fetch(`${API}/api/radar/extract-from-resume`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ resume_text: raw, auto_save: true }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || "Could not parse resume text.");
      setWatchlist({ ...EMPTY_WATCHLIST, ...data.watchlist });
      setResumeDraft(data.watchlist?.resume_text || raw);
      setExtractNotice(
        `Newsroom calibrated for ${data.watchlist?.current_role || "Developer"} (${data.watchlist?.tech_stack?.length || 0} signals).`
      );
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Extraction failed.");
    } finally {
      setExtracting(false);
    }
  };

  const handleSaveWatchlist = async () => {
    setErrorMsg("");
    setSavingWl(true);
    try {
      const payload = { ...watchlist, resume_text: resumeDraft || watchlist.resume_text };
      const res = await fetch(`${API}/api/radar/watchlist`, {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      if (!res.ok) throw new Error("Failed to save editorial desk settings.");
      const data = await res.json();
      setWatchlist({ ...EMPTY_WATCHLIST, ...data.watchlist });
      setExtractNotice("Editorial watchlist saved.");
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Save failed.");
    } finally {
      setSavingWl(false);
    }
  };

  const handlePublishEdition = async (forceRefresh: boolean) => {
    setErrorMsg("");
    setLoadingBrief(true);
    try {
      const payloadWl: RadarWatchlist = {
        ...watchlist,
        resume_text: resumeDraft || watchlist.resume_text,
      };
      const res = await fetch(`${API}/api/radar/brief`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          watchlist: payloadWl,
          force_refresh: forceRefresh,
          save_watchlist: true,
        }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || "Failed to publish today's edition.");
      setBrief(data.brief);
      if (data.watchlist) setWatchlist({ ...EMPTY_WATCHLIST, ...data.watchlist });
      setShowNewsroom(false);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Edition refresh failed.");
    } finally {
      setLoadingBrief(false);
    }
  };

  const handleAskAnalyst = async (title: string, sourceType: string, url = "") => {
    setActiveAskTitle(title);
    setActiveAskSource(sourceType);
    setActiveAskUrl(url);
    setAskAnswer("");
    setAskLoading(true);
    try {
      const res = await fetch(`${API}/api/radar/ask`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ title, source_type: sourceType, url, watchlist }),
      });
      const data = await res.json();
      setAskAnswer(data.explanation || "No editorial analysis returned.");
    } catch {
      setAskAnswer("Unable to reach analyst desk right now.");
    } finally {
      setAskLoading(false);
    }
  };

  const buildMarkdownEdition = useCallback(() => {
    if (!brief) return "";
    const out: string[] = [
      `# ALOA RADAR — DAILY TECH CHRONICLE (${brief.date})`,
      watchlist.user_name ? `Edition for: ${watchlist.user_name} · ${watchlist.current_role || "Developer"}` : "",
      "",
    ];
    if (brief.report) {
      for (const s of ["CURRENT AFFAIRS", "TECH NEWS", "TRENDING TECH", "GENERAL KNOWLEDGE", "SUGGESTIONS"]) {
        if (brief.report[s]) out.push(`## ${s}`, brief.report[s], "");
      }
    }
    for (const p of [...(brief.packages || []), ...(brief.npm_packages || [])]) {
      out.push(`- ${p.package} v${p.latest}: ${p.url}`);
    }
    return out.join("\n");
  }, [brief, watchlist]);

  const handleCopyEdition = async () => {
    const md = buildMarkdownEdition();
    if (!md) return;
    await navigator.clipboard.writeText(md);
    setCopiedReport(true);
    setTimeout(() => setCopiedReport(false), 1800);
  };

  const handleDownloadEdition = () => {
    const md = buildMarkdownEdition();
    if (!md) return;
    const blob = new Blob([md], { type: "text/markdown;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `aloa_chronicle_${new Date().toISOString().slice(0, 10)}.md`;
    a.click();
    URL.revokeObjectURL(url);
  };

  // Derive Front-Page Lead, Left Feature Stories & Right Wire Columns
  const q = searchQuery.trim().toLowerCase();
  const fieldNews = useMemo(
    () => (brief?.field_news || []).filter((n) => !q || n.title.toLowerCase().includes(q) || n.topic.toLowerCase().includes(q)),
    [brief, q]
  );
  const companyNews = useMemo(
    () => (brief?.company_news || []).filter((n) => !q || n.title.toLowerCase().includes(q) || n.company.toLowerCase().includes(q)),
    [brief, q]
  );
  const hnStories = useMemo(
    () => (brief?.hackernews || []).filter((h) => !q || h.title.toLowerCase().includes(q)),
    [brief, q]
  );
  const ghRepos = useMemo(
    () => (brief?.github || []).filter((g) => !q || g.name.toLowerCase().includes(q) || g.description.toLowerCase().includes(q)),
    [brief, q]
  );
  const devtoArticles = useMemo(
    () => (brief?.devto || []).filter((d) => !q || d.title.toLowerCase().includes(q) || d.tag.toLowerCase().includes(q)),
    [brief, q]
  );
  const allPackages = useMemo(
    () => [
      ...(brief?.packages || []).map((p) => ({ ...p, registry: "PyPI" as const })),
      ...(brief?.npm_packages || []).map((p) => ({ ...p, registry: "npm" as const })),
    ].filter((p) => !q || p.package.toLowerCase().includes(q)),
    [brief, q]
  );

  // Lead Story Selection
  const leadHeadline =
    fieldNews[0]?.title ||
    firstSentence(brief?.report?.["CURRENT AFFAIRS"] || "", 95) ||
    hnStories[0]?.title ||
    "Global Technology & Engineering Daily Briefing";
  const leadUrl = fieldNews[0]?.url || hnStories[0]?.url || "";
  const leadSummary =
    brief?.report?.["CURRENT AFFAIRS"] ||
    "Real-time global software engineering current affairs, frontier model updates, and stack intelligence curated from six public sources.";
  const leadImage = fieldNews[0]?.image || hnStories[0]?.image;

  // Left Column Cards (2 visual stories)
  const leftCard1 = hnStories[0];
  const leftCard2 = devtoArticles[0] || hnStories[1];

  // Right Column Rapid Wire Items
  const rightWireItems = useMemo(() => {
    const items: { title: string; summary: string; meta: string; url: string; live?: boolean; video?: boolean; sourceLabel: string }[] = [];
    if (brief?.report?.["TECH NEWS"]) {
      items.push({
        title: firstSentence(brief.report["TECH NEWS"], 82),
        summary: brief.report["TECH NEWS"],
        meta: `${watchlist.tech_stack.slice(0, 2).join(" & ") || "Tech Stack"} · Brief`,
        url: allPackages[0]?.url || "",
        live: true,
        sourceLabel: "Tech News Desk",
      });
    }
    if (hnStories[1]) {
      items.push({
        title: hnStories[1].title,
        summary: `Trending on Hacker News with ${hnStories[1].score} upvotes and ${hnStories[1].comments} engineer discussions.`,
        meta: `${hnStories[1].score} pts · Hacker News`,
        url: hnStories[1].url,
        video: true,
        sourceLabel: "Hacker News",
      });
    }
    if (fieldNews[1]) {
      items.push({
        title: fieldNews[1].title,
        summary: brief?.report?.["GENERAL KNOWLEDGE"] || `Published by ${fieldNews[1].source || "Global Wire"}.`,
        meta: `${formatTimeAgo(fieldNews[1].published)} | ${fieldNews[1].source || fieldNews[1].topic}`,
        url: fieldNews[1].url,
        sourceLabel: fieldNews[1].topic,
      });
    }
    if (ghRepos[0]) {
      items.push({
        title: `${ghRepos[0].name} surges +${ghRepos[0].stars_today || "Trending"} stars on GitHub`,
        summary: ghRepos[0].description || "Fast-rising open-source repository on today's global trending wire.",
        meta: "Open Source | GitHub Trending",
        url: ghRepos[0].url,
        sourceLabel: "GitHub Trending",
      });
    }
    return items;
  }, [brief, hnStories, fieldNews, ghRepos, watchlist.tech_stack, allPackages]);

  const serifFont = 'Georgia, Cambria, "Times New Roman", Times, serif';
  const todayFormatted =
    brief?.date ||
    new Date().toLocaleDateString("en-US", {
      weekday: "long",
      month: "long",
      day: "numeric",
      year: "numeric",
    });

  const navTabs: { id: NewspaperSection; label: string }[] = [
    { id: "home", label: "Home" },
    { id: "affairs", label: "Current Affairs" },
    { id: "tech", label: "Technology" },
    { id: "upgrades", label: `Upgrades (${allPackages.length})` },
    { id: "opensource", label: "Open Source" },
    { id: "companies", label: "Business & Companies" },
  ];

  const showBand = (band: NewspaperSection) => activeNav === "home" || activeNav === band;

  return (
    <div className="min-h-screen bg-white text-[#141414] selection:bg-[#BB1919]/15 selection:text-[#141414]">
      {/* ALOA V3 Light Navigation Header */}
      <div className="border-b border-[#E4E4E7] bg-white">
        <Navbar variant="light" />
      </div>

      {/* ════════════════════════════════════════════════════════════════════ */}
      {/* INTERNATIONAL BROADSHEET MASTHEAD (BBC NEWSINSPIRED)                 */}
      {/* ════════════════════════════════════════════════════════════════════ */}
      <header className="sticky top-0 z-40 bg-white border-b border-[#D4D4D8]">
        {/* Row 1: Controls | [A][L][O][A] RADAR Emblem | Register/Refresh CTAs */}
        <div className="max-w-[1320px] mx-auto px-4 sm:px-6 h-16 flex items-center justify-between gap-4">
          {/* Left Icon Controls (Menu + Search like BBC header) */}
          <div className="flex items-center gap-2 sm:gap-3">
            <button
              type="button"
              onClick={() => setShowNewsroom((v) => !v)}
              title="Open Resume & Watchlist Newsroom Desk"
              className="p-2 text-[#141414] hover:bg-neutral-100 transition-colors inline-flex items-center gap-1.5 text-xs font-semibold"
            >
              <Menu size={20} strokeWidth={2.2} />
              <span className="hidden md:inline">Desk &amp; Resume</span>
            </button>
            <button
              type="button"
              onClick={() => setShowSearchBar((v) => !v)}
              title="Search stories"
              className="p-2 text-[#141414] hover:bg-neutral-100 transition-colors"
              aria-label="Toggle headline search"
            >
              <Search size={19} strokeWidth={2.2} />
            </button>
          </div>

          {/* Center Iconic Boxed Masthead [A][L][O][A] */}
          <button
            type="button"
            onClick={() => {
              setActiveNav("home");
              window.scrollTo({ top: 0, behavior: "smooth" });
            }}
            className="flex items-center gap-2.5 select-none group"
          >
            <div className="flex items-center gap-1">
              {["A", "L", "O", "A"].map((ch) => (
                <span
                  key={ch}
                  className="w-7 h-7 sm:w-8 sm:h-8 bg-[#141414] text-white font-bold text-base sm:text-lg flex items-center justify-center tracking-tight"
                >
                  {ch}
                </span>
              ))}
            </div>
            <span className="hidden sm:inline font-serif text-lg sm:text-xl font-bold tracking-tight text-[#141414]" style={{ fontFamily: serifFont }}>
              RADAR
            </span>
          </button>

          {/* Right Buttons (BBC Register / Sign In style) */}
          <div className="flex items-center gap-2 sm:gap-3">
            <button
              type="button"
              onClick={() => setShowNewsroom((v) => !v)}
              className="bg-[#141414] hover:bg-neutral-800 text-white px-3.5 sm:px-4 py-2 text-xs font-bold tracking-wide transition-colors"
            >
              {watchlist.resume_text ? "Update Resume" : "Feed Resume"}
            </button>

            <button
              type="button"
              onClick={() => handlePublishEdition(true)}
              disabled={loadingBrief}
              className="border border-[#141414] bg-white hover:bg-neutral-100 disabled:opacity-50 text-[#141414] px-3 sm:px-4 py-2 text-xs font-bold tracking-wide transition-colors inline-flex items-center gap-1.5"
            >
              {loadingBrief ? <Loader2 size={13} className="animate-spin" /> : <RefreshCw size={13} />}
              <span className="hidden sm:inline">{loadingBrief ? "Updating…" : "Refresh Wire"}</span>
            </button>
          </div>
        </div>

        {/* Optional Search Strip */}
        {showSearchBar && (
          <div className="border-t border-[#E4E4E7] bg-[#F8F7F4] px-4 sm:px-6 py-2.5">
            <div className="max-w-[1320px] mx-auto flex items-center gap-3">
              <Search size={15} className="text-[#52525B]" />
              <input
                type="text"
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                placeholder="Search headlines, upgrades, GitHub repos, or companies across today's edition…"
                className="flex-1 bg-transparent text-xs sm:text-sm text-[#141414] placeholder:text-neutral-500 focus:outline-none"
                autoFocus
              />
              {searchQuery && (
                <button
                  type="button"
                  onClick={() => setSearchQuery("")}
                  className="text-xs text-[#BB1919] font-semibold"
                >
                  Clear
                </button>
              )}
            </div>
          </div>
        )}

        {/* Row 2: Horizontal BBC Section Nav Bar */}
        <nav className="border-t border-[#E4E4E7] bg-white">
          <div className="max-w-[1320px] mx-auto px-4 sm:px-6 flex items-center justify-start sm:justify-center gap-1 sm:gap-2 overflow-x-auto [scrollbar-width:none]">
            {navTabs.map((tab) => {
              const active = activeNav === tab.id;
              return (
                <button
                  key={tab.id}
                  type="button"
                  onClick={() => setActiveNav(tab.id)}
                  className={`relative px-3 py-2.5 text-xs sm:text-[13px] whitespace-nowrap transition-colors ${
                    active
                      ? "font-bold text-[#141414]"
                      : "font-medium text-[#3F3F46] hover:text-[#141414]"
                  }`}
                >
                  {tab.label}
                  {active && (
                    <span className="absolute left-2 right-2 bottom-0 h-[3px] bg-[#141414]" />
                  )}
                </button>
              );
            })}
          </div>
        </nav>
      </header>

      {/* Dateline & Edition Identity Bar */}
      <div className="border-b border-[#D4D4D8] bg-[#F6F6F6] text-[11px] text-[#3F3F46]">
        <div className="max-w-[1320px] mx-auto px-4 sm:px-6 py-2 flex flex-wrap items-center justify-between gap-2">
          <div className="flex flex-wrap items-center gap-3 font-medium">
            <span className="font-bold uppercase tracking-wider text-[#141414]">
              INTERNATIONAL TECH EDITION
            </span>
            <span className="text-neutral-400">|</span>
            <span>{todayFormatted}</span>
            {watchlist.user_name && (
              <>
                <span className="text-neutral-400">|</span>
                <span>
                  Curated for <strong className="text-[#141414]">{watchlist.user_name}</strong>
                  {watchlist.current_role ? ` (${watchlist.current_role})` : ""}
                </span>
              </>
            )}
          </div>

          <div className="flex items-center gap-3">
            <span>
              <strong>{watchlist.tech_stack.length}</strong> Stack Topics Tracked
            </span>
            {brief && (
              <>
                <span className="text-neutral-400">·</span>
                <button
                  type="button"
                  onClick={handleCopyEdition}
                  className="inline-flex items-center gap-1 hover:text-[#141414] font-semibold"
                >
                  {copiedReport ? <Check size={12} className="text-emerald-700" /> : <Copy size={12} />}
                  <span>{copiedReport ? "Copied" : "Copy Edition"}</span>
                </button>
                <button
                  type="button"
                  onClick={handleDownloadEdition}
                  className="inline-flex items-center gap-1 hover:text-[#141414] font-semibold"
                >
                  <Download size={12} />
                  <span>Save (.md)</span>
                </button>
              </>
            )}
          </div>
        </div>
      </div>

      <main className="max-w-[1320px] mx-auto px-4 sm:px-6 py-6 space-y-10">
        {/* Error & Feedback Ribbons */}
        {errorMsg && (
          <div className="border-l-4 border-[#BB1919] bg-red-50 px-4 py-3 text-xs text-red-900 flex items-center justify-between gap-3">
            <div className="flex items-center gap-2">
              <AlertTriangle size={14} className="text-[#BB1919] shrink-0" />
              <span>{errorMsg}</span>
            </div>
            <button type="button" onClick={() => setErrorMsg("")} className="font-bold">
              Dismiss
            </button>
          </div>
        )}

        {extractNotice && (
          <div className="border-l-4 border-[#141414] bg-[#F8F7F4] px-4 py-3 text-xs text-[#141414] flex items-center justify-between gap-3">
            <div className="flex items-center gap-2">
              <Sparkles size={14} className="text-[#BB1919] shrink-0" />
              <span>{extractNotice}</span>
            </div>
            <button
              type="button"
              onClick={() => handlePublishEdition(true)}
              disabled={loadingBrief}
              className="bg-[#BB1919] text-white px-3 py-1 text-[11px] font-bold hover:bg-red-800 transition-colors shrink-0"
            >
              Publish Updated Edition →
            </button>
          </div>
        )}

        {/* ════════════════════════════════════════════════════════════════════ */}
        {/* NEWSROOM CUSTOMIZATION & RESUME DESK (COLLAPSIBLE BROADSHEET PANEL) */}
        {/* ════════════════════════════════════════════════════════════════════ */}
        {showNewsroom && (
          <section className="border-2 border-[#141414] bg-[#F8F7F4] p-5 sm:p-7 space-y-6">
            <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[#D4D4D8] pb-4">
              <div>
                <div className="text-[11px] font-bold uppercase tracking-widest text-[#BB1919]">
                  ALOA EDITORIAL DESK &amp; PERSONALIZATION ENGINE
                </div>
                <h2
                  className="text-xl sm:text-2xl font-bold text-[#141414] mt-0.5"
                  style={{ fontFamily: serifFont }}
                >
                  Configure Edition From Your Resume &amp; Career Field
                </h2>
              </div>
              <button
                type="button"
                onClick={() => setShowNewsroom(false)}
                className="border border-[#D4D4D8] bg-white hover:border-[#141414] px-3 py-1.5 text-xs font-semibold inline-flex items-center gap-1"
              >
                <X size={14} /> Close Desk
              </button>
            </div>

            <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
              {/* Left 5 cols: Upload PDF / Import Feature 9 / Paste Text */}
              <div className="lg:col-span-5 space-y-4">
                <div className="flex items-center justify-between">
                  <span className="text-xs font-bold uppercase tracking-wider text-[#141414] flex items-center gap-1.5">
                    <FileText size={14} /> 1. Supply Your Resume
                  </span>
                  <button
                    type="button"
                    onClick={() => {
                      setResumeDraft(SAMPLE_RESUME);
                      handleExtractFromText(SAMPLE_RESUME);
                    }}
                    disabled={extracting}
                    className="text-[11px] font-bold text-[#BB1919] hover:underline"
                  >
                    ✨ Load Demo AI Engineer Resume
                  </button>
                </div>

                <input
                  ref={pdfInputRef}
                  type="file"
                  accept="application/pdf,.pdf"
                  className="hidden"
                  onChange={(e) => handleExtractFromPdf(e.target.files)}
                />
                <button
                  type="button"
                  onClick={() => !extracting && pdfInputRef.current?.click()}
                  disabled={extracting}
                  className="w-full border-2 border-dashed border-[#A1A1AA] hover:border-[#141414] bg-white py-3.5 px-4 text-xs font-bold text-[#141414] inline-flex items-center justify-center gap-2 transition-colors"
                >
                  {extracting ? (
                    <>
                      <Loader2 size={14} className="animate-spin text-[#BB1919]" />
                      <span>Extracting Stack &amp; Field…</span>
                    </>
                  ) : (
                    <>
                      <FileUp size={15} className="text-[#BB1919]" />
                      <span>Upload Resume PDF (Auto-Configure Wire)</span>
                    </>
                  )}
                </button>

                {(savedResumeItems.length > 0 || savedProfiles.length > 0) && (
                  <div className="space-y-2 border border-[#D4D4D8] bg-white p-3">
                    <div className="flex items-center justify-between text-[11px]">
                      <span className="font-bold uppercase tracking-wider text-[#3F3F46]">
                        Link Saved Resume Engine Profile
                      </span>
                      <Link href="/get-started/resume-engine" className="text-[#BB1919] font-semibold hover:underline">
                        Open Resume Studio →
                      </Link>
                    </div>
                    {selectedResume && (
                      <div className="flex items-center justify-between gap-2 bg-[#F8F7F4] border border-emerald-700/25 px-2.5 py-1.5 text-[11px]">
                        <span className="text-emerald-800 font-medium truncate">
                          Synced live: <strong>{selectedResume.title}</strong>
                        </span>
                        <button
                          type="button"
                          onClick={() => void handleUnlinkResume()}
                          disabled={savingWl}
                          className="text-[#BB1919] font-semibold hover:underline shrink-0"
                        >
                          Unlink
                        </button>
                      </div>
                    )}
                    <div className="flex flex-wrap gap-1.5">
                      {(savedResumeItems.length > 0
                        ? savedResumeItems
                        : savedProfiles.map((slug) => ({ id: slug, title: slug, slug }))
                      ).map((rec) => {
                        const activeLink = Boolean(selectedResume && selectedResume.id === rec.id);
                        return (
                          <button
                            key={rec.id || rec.slug}
                            type="button"
                            disabled={extracting}
                            onClick={() => void handleExtractFromProfile(rec.id || rec.slug, rec.title)}
                            className={`border px-2.5 py-1 text-[11px] font-mono transition-colors ${
                              activeLink
                                ? "border-[#141414] bg-[#141414] text-white"
                                : "border-[#D4D4D8] bg-white hover:border-[#141414] text-[#141414]"
                            }`}
                          >
                            {rec.title || rec.slug}
                          </button>
                        );
                      })}
                    </div>
                  </div>
                )}

                <textarea
                  rows={5}
                  value={resumeDraft}
                  onChange={(e) => setResumeDraft(e.target.value)}
                  placeholder="Or paste your resume text, skills, and target field here…"
                  className="w-full border border-[#D4D4D8] bg-white p-3 text-xs text-[#141414] placeholder:text-neutral-400 focus:border-[#141414] focus:outline-none leading-relaxed"
                />

                <button
                  type="button"
                  onClick={() => handleExtractFromText()}
                  disabled={extracting || resumeDraft.trim().length < 20}
                  className="w-full border border-[#141414] bg-white hover:bg-[#141414] hover:text-white disabled:opacity-40 py-2.5 text-xs font-bold transition-colors inline-flex items-center justify-center gap-1.5"
                >
                  <Wand2 size={13} /> Extract Tech Stack &amp; Upgrade Wire
                </button>
              </div>

              {/* Right 7 cols: Watchlist Beats */}
              <div className="lg:col-span-7 space-y-4">
                <div className="flex items-center justify-between">
                  <span className="text-xs font-bold uppercase tracking-wider text-[#141414] flex items-center gap-1.5">
                    <SlidersHorizontal size={14} /> 2. Customize Newsroom Beats
                  </span>
                  <button
                    type="button"
                    onClick={handleSaveWatchlist}
                    disabled={savingWl}
                    className="border border-[#D4D4D8] bg-white hover:border-[#141414] px-3 py-1 text-[11px] font-bold"
                  >
                    {savingWl ? "Saving…" : "Save Preferences"}
                  </button>
                </div>

                <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                  <div>
                    <label className="text-[11px] font-bold uppercase tracking-wider text-[#141414] block mb-1">
                      Subscriber Name
                    </label>
                    <input
                      type="text"
                      value={watchlist.user_name}
                      onChange={(e) => setWatchlist({ ...watchlist, user_name: e.target.value })}
                      placeholder="Your Name"
                      className="w-full border border-[#D4D4D8] bg-white px-3 py-1.5 text-xs text-[#141414] focus:border-[#141414] focus:outline-none"
                    />
                  </div>
                  <div>
                    <label className="text-[11px] font-bold uppercase tracking-wider text-[#141414] block mb-1">
                      Role / Field Focus
                    </label>
                    <input
                      type="text"
                      value={watchlist.current_role}
                      onChange={(e) => setWatchlist({ ...watchlist, current_role: e.target.value })}
                      placeholder="AI & Full-Stack Engineer"
                      className="w-full border border-[#D4D4D8] bg-white px-3 py-1.5 text-xs text-[#141414] focus:border-[#141414] focus:outline-none"
                    />
                  </div>
                </div>

                <InkTagInput
                  label="Tech Stack Desk"
                  hint="Powers HN, Dev.to & World Field Wire"
                  items={watchlist.tech_stack}
                  onChange={(next) => setWatchlist({ ...watchlist, tech_stack: next })}
                  placeholder="Python, TypeScript, Next.js, FastAPI…"
                  presets={["Python", "TypeScript", "Next.js", "FastAPI", "LangGraph", "Docker"]}
                />

                <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                  <InkTagInput
                    label="Current Affairs Keywords"
                    hint="Global topics"
                    items={watchlist.keywords}
                    onChange={(next) => setWatchlist({ ...watchlist, keywords: next })}
                    placeholder="OpenAI, Anthropic, Tech Hiring…"
                    presets={["OpenAI", "Anthropic", "AI Agents", "Tech Hiring"]}
                  />
                  <InkTagInput
                    label="Companies Watch"
                    hint="Google News wire"
                    items={watchlist.target_companies}
                    onChange={(next) => setWatchlist({ ...watchlist, target_companies: next })}
                    placeholder="Google, OpenAI, Microsoft…"
                    presets={["Google", "OpenAI", "Anthropic", "Microsoft"]}
                  />
                </div>

                <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                  <InkTagInput
                    label="PyPI Package Tracker"
                    hint="Latest Python upgrades"
                    items={watchlist.packages}
                    onChange={(next) => setWatchlist({ ...watchlist, packages: next })}
                    placeholder="fastapi, langchain, pydantic…"
                    presets={["fastapi", "langchain", "langgraph", "torch"]}
                  />
                  <InkTagInput
                    label="npm Package Tracker"
                    hint="Latest JS/TS upgrades"
                    items={watchlist.npm_packages}
                    onChange={(next) => setWatchlist({ ...watchlist, npm_packages: next })}
                    placeholder="next, react, typescript…"
                    presets={["next", "react", "typescript", "tailwindcss"]}
                  />
                </div>

                <InkTagInput
                  label="Career Interests"
                  hint="Domains & career tracks"
                  items={watchlist.career_interests || []}
                  onChange={(next) => setWatchlist({ ...watchlist, career_interests: next })}
                  placeholder="AI Systems, Distributed Backends, Developer Tools…"
                  presets={["AI Agents", "Distributed Systems", "Cloud Infrastructure", "Full-Stack"]}
                />

                <div className="pt-2 flex justify-end border-t border-[#D4D4D8]">
                  <button
                    type="button"
                    onClick={() => handlePublishEdition(true)}
                    disabled={loadingBrief}
                    className="bg-[#BB1919] hover:bg-red-800 disabled:opacity-50 text-white px-6 py-2.5 text-xs sm:text-sm font-bold tracking-wide inline-flex items-center gap-2 transition-colors"
                  >
                    {loadingBrief ? <Loader2 size={14} className="animate-spin" /> : <RefreshCw size={14} />}
                    <span>Save &amp; Publish Live Newspaper Edition</span>
                  </button>
                </div>
              </div>
            </div>
          </section>
        )}

        {/* Loading State Banner */}
        {(loadingBrief || !initDone) && (
          <div className="border border-[#D4D4D8] bg-[#F8F7F4] p-6 flex items-center justify-center gap-3 text-sm font-serif text-[#141414]">
            <Loader2 size={18} className="animate-spin text-[#BB1919]" />
            <span>Compiling international technology wires, upgrades, and editorial briefing…</span>
          </div>
        )}

        {/* Interactive Analyst Breakdown Ribbon */}
        {activeAskTitle && (
          <div className="border-2 border-[#141414] bg-[#F8F7F4] p-5 space-y-2.5">
            <div className="flex items-start justify-between gap-4">
              <div>
                <div className="text-[11px] font-bold uppercase tracking-widest text-[#BB1919]">
                  CORRESPONDENT BRIEFING · {activeAskSource}
                </div>
                <h3
                  className="text-lg font-bold text-[#141414] mt-0.5"
                  style={{ fontFamily: serifFont }}
                >
                  {activeAskTitle}
                </h3>
              </div>
              <button
                type="button"
                onClick={() => setActiveAskTitle("")}
                className="text-[#52525B] hover:text-[#141414]"
              >
                <X size={18} />
              </button>
            </div>
            {askLoading ? (
              <div className="flex items-center gap-2 text-xs text-[#3F3F46] py-1">
                <Loader2 size={14} className="animate-spin text-[#BB1919]" />
                <span>Analyzing career &amp; tech stack impact…</span>
              </div>
            ) : (
              <p className="text-sm text-[#27272A] leading-relaxed whitespace-pre-line">{askAnswer}</p>
            )}
            {activeAskUrl && (
              <a
                href={activeAskUrl}
                target="_blank"
                rel="noopener noreferrer"
                className="inline-flex items-center gap-1 text-xs font-bold text-[#BB1919] hover:underline pt-1"
              >
                Read Full Original Dispatch <ExternalLink size={12} />
              </a>
            )}
          </div>
        )}

        {/* ════════════════════════════════════════════════════════════════════ */}
        {/* BROADSHEET FRONT PAGE (BBC 3-COLUMN COMPOSITION)                     */}
        {/* ════════════════════════════════════════════════════════════════════ */}
        {brief && showBand("home") && (
          <section className="space-y-8">
            <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 lg:gap-0 lg:divide-x lg:divide-[#E4E4E7]">
              {/* LEFT COLUMN (3 cols — 2 stacked illustrated dispatches like BBC left rail) */}
              <div className="lg:col-span-3 lg:pr-6 space-y-6">
                {leftCard1 && (
                  <article className="group pb-5 border-b border-[#E4E4E7] space-y-2.5">
                    <a
                      href={leftCard1.url}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="block relative aspect-video bg-neutral-100 overflow-hidden"
                    >
                      <PressImage
                        primaryUrl={leftCard1.image}
                        topicText={leftCard1.title}
                        index={5}
                        alt={leftCard1.title}
                        className="w-full h-full object-cover group-hover:scale-[1.02] transition-transform duration-300"
                      />
                      <span className="absolute bottom-0 left-0 bg-[#141414] text-white w-8 h-8 flex items-center justify-center">
                        <Play size={13} fill="currentColor" />
                      </span>
                    </a>
                    <h3
                      className="text-base sm:text-[17px] font-bold leading-snug text-[#141414]"
                      style={{ fontFamily: serifFont }}
                    >
                      <a
                        href={leftCard1.url}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="hover:underline decoration-[#141414] underline-offset-4"
                      >
                        {leftCard1.title}
                      </a>
                    </h3>
                    <p className="text-xs text-[#3F3F46] leading-relaxed">
                      Ranked top discussion on Hacker News with {leftCard1.score} points and {leftCard1.comments} developer comments.
                    </p>
                    <div className="flex items-center justify-between text-[11px] text-[#52525B] pt-0.5">
                      <span>{leftCard1.score} pts | Technology</span>
                      <button
                        type="button"
                        onClick={() => handleAskAnalyst(leftCard1.title, "Front Page Dispatch", leftCard1.url)}
                        className="font-bold text-[#BB1919] hover:underline"
                      >
                        Insight →
                      </button>
                    </div>
                  </article>
                )}

                {leftCard2 && (
                  <article className="group space-y-2.5">
                    <a
                      href={leftCard2.url}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="block relative aspect-video bg-neutral-100 overflow-hidden"
                    >
                      <PressImage
                        primaryUrl={leftCard2.image}
                        topicText={leftCard2.title}
                        index={1}
                        alt={leftCard2.title}
                        className="w-full h-full object-cover group-hover:scale-[1.02] transition-transform duration-300"
                      />
                    </a>
                    <h3
                      className="text-base sm:text-[17px] font-bold leading-snug text-[#141414]"
                      style={{ fontFamily: serifFont }}
                    >
                      <a
                        href={leftCard2.url}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="hover:underline decoration-[#141414] underline-offset-4"
                      >
                        {leftCard2.title}
                      </a>
                    </h3>
                    <p className="text-xs text-[#3F3F46] leading-relaxed">
                      {"tag" in leftCard2
                        ? `Featured technical deep dive tagged #${leftCard2.tag} by ${leftCard2.author}.`
                        : "Key developer engineering dispatch matched against your technical profile."}
                    </p>
                    <div className="flex items-center justify-between text-[11px] text-[#52525B] pt-0.5">
                      <span>{"tag" in leftCard2 ? `Dev.to | #${leftCard2.tag}` : "Engineering Wire"}</span>
                      <button
                        type="button"
                        onClick={() => handleAskAnalyst(leftCard2.title, "Developer Feature", leftCard2.url)}
                        className="font-bold text-[#BB1919] hover:underline"
                      >
                        Insight →
                      </button>
                    </div>
                  </article>
                )}
              </div>

              {/* CENTER HERO COLUMN (6 cols — Iconic BBC Main Story) */}
              <div className="lg:col-span-6 lg:px-6 space-y-4">
                <article className="group space-y-3.5">
                  <div className="relative aspect-video bg-neutral-100 overflow-hidden">
                    <PressImage
                      primaryUrl={leadImage}
                      topicText={leadHeadline}
                      index={0}
                      alt={leadHeadline}
                      className="w-full h-full object-cover group-hover:scale-[1.01] transition-transform duration-500"
                    />
                  </div>

                  <h1
                    className="text-2xl sm:text-[32px] font-bold leading-[1.15] text-[#141414]"
                    style={{ fontFamily: serifFont }}
                  >
                    <span className="inline-flex items-center gap-1.5 text-[#BB1919] font-sans text-lg sm:text-xl font-extrabold tracking-tight mr-2.5 align-baseline">
                      <span className="inline-block w-3 h-3 rounded-full border-2 border-[#BB1919] relative">
                        <span className="absolute inset-0.5 rounded-full bg-[#BB1919] animate-pulse" />
                      </span>
                      LIVE
                    </span>
                    {leadUrl ? (
                      <a
                        href={leadUrl}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="hover:underline decoration-[#141414] decoration-2 underline-offset-4"
                      >
                        {leadHeadline}
                      </a>
                    ) : (
                      leadHeadline
                    )}
                  </h1>

                  <p className="text-sm sm:text-[15px] text-[#3F3F46] leading-relaxed">
                    {leadSummary}
                  </p>

                  {/* Sub-bullet related stories exactly like BBC's hero block */}
                  <ul className="space-y-1.5 pt-2 border-t border-[#E4E4E7] text-xs sm:text-[13px] font-bold text-[#141414]">
                    {fieldNews.slice(1, 3).map((sub, i) => (
                      <li key={i} className="flex items-start gap-2">
                        <span className="text-[#141414] mt-0.5">•</span>
                        <a
                          href={sub.url}
                          target="_blank"
                          rel="noopener noreferrer"
                          className="hover:underline decoration-[#BB1919] underline-offset-2"
                        >
                          {sub.title}
                        </a>
                      </li>
                    ))}
                    {brief.report?.["TRENDING TECH"] && (
                      <li className="flex items-start gap-2 font-medium text-[#3F3F46]">
                        <span className="text-[#BB1919] font-bold mt-0.5">•</span>
                        <span>{firstSentence(brief.report["TRENDING TECH"], 110)}</span>
                      </li>
                    )}
                  </ul>

                  <div className="pt-1">
                    <button
                      type="button"
                      onClick={() => handleAskAnalyst(leadHeadline, "Lead World Tech Story", leadUrl)}
                      className="text-xs font-bold text-[#BB1919] hover:underline inline-flex items-center gap-1"
                    >
                      Correspondent Analysis: Why this matters for your stack <ArrowRight size={12} />
                    </button>
                  </div>
                </article>
              </div>

              {/* RIGHT COLUMN (3 cols — Text-first rapid wire dispatches like BBC right column) */}
              <div className="lg:col-span-3 lg:pl-6 divide-y divide-[#E4E4E7]">
                {rightWireItems.map((wire, idx) => (
                  <article key={idx} className={idx === 0 ? "pb-4 space-y-1.5" : "py-4 space-y-1.5"}>
                    <h3
                      className="text-sm sm:text-[15px] font-bold leading-snug text-[#141414]"
                      style={{ fontFamily: serifFont }}
                    >
                      {wire.live && (
                        <span className="inline-flex items-center gap-1 text-[#BB1919] font-sans text-xs font-extrabold mr-1.5">
                          <span className="w-2 h-2 rounded-full bg-[#BB1919] inline-block animate-pulse" />
                          LIVE
                        </span>
                      )}
                      {wire.video && (
                        <span className="inline-flex items-center justify-center bg-[#141414] text-white w-4 h-4 mr-1.5 align-middle">
                          <Play size={8} fill="currentColor" />
                        </span>
                      )}
                      {wire.url ? (
                        <a
                          href={wire.url}
                          target="_blank"
                          rel="noopener noreferrer"
                          className="hover:underline decoration-[#141414] underline-offset-2"
                        >
                          {wire.title}
                        </a>
                      ) : (
                        wire.title
                      )}
                    </h3>
                    <p className="text-xs text-[#3F3F46] leading-relaxed line-clamp-3">
                      {wire.summary}
                    </p>
                    <div className="flex items-center justify-between text-[11px] text-[#52525B] pt-0.5">
                      <span>{wire.meta}</span>
                      <button
                        type="button"
                        onClick={() => handleAskAnalyst(wire.title, wire.sourceLabel, wire.url)}
                        className="font-bold text-[#BB1919] hover:underline"
                      >
                        Analyze
                      </button>
                    </div>
                  </article>
                ))}
              </div>
            </div>
          </section>
        )}

        {/* ════════════════════════════════════════════════════════════════════ */}
        {/* SECTION BAND 1: UPGRADES DESK & EDITOR'S CAREER MOVES                */}
        {/* ════════════════════════════════════════════════════════════════════ */}
        {brief && (showBand("upgrades") || showBand("home")) && (
          <section className="border-t-2 border-[#141414] pt-5 space-y-5">
            <div className="flex flex-wrap items-baseline justify-between gap-2">
              <div>
                <span className="text-[11px] font-bold uppercase tracking-widest text-[#BB1919]">
                  RELEASE &amp; VERSION TRACKER
                </span>
                <h2
                  className="text-xl sm:text-2xl font-bold text-[#141414]"
                  style={{ fontFamily: serifFont }}
                >
                  Latest Ecosystem Upgrades &amp; Career Recommendations
                </h2>
              </div>
              <span className="text-xs text-[#52525B]">PyPI &amp; npm live registries</span>
            </div>

            <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
              {/* Markets/Ticker Table for Package Upgrades */}
              <div className="lg:col-span-5 border border-[#D4D4D8] bg-white">
                <div className="bg-[#F6F6F6] border-b border-[#D4D4D8] px-4 py-2.5 flex items-center justify-between text-[11px] font-bold uppercase tracking-wider text-[#141414]">
                  <span className="inline-flex items-center gap-1.5">
                    <Package size={13} className="text-[#BB1919]" /> Tracked Packages
                  </span>
                  <span>Latest Release</span>
                </div>

                {allPackages.length === 0 ? (
                  <div className="p-4 text-xs text-[#52525B]">
                    No PyPI or npm packages selected yet — feed your resume or add packages in Desk &amp; Resume.
                  </div>
                ) : (
                  <div className="divide-y divide-[#E4E4E7]">
                    {allPackages.map((pkg) => (
                      <div key={`${pkg.registry}-${pkg.package}`} className="px-4 py-3 flex items-center justify-between gap-3 hover:bg-[#FAFAFA]">
                        <div className="min-w-0">
                          <div className="flex items-center gap-2">
                            <a
                              href={pkg.url}
                              target="_blank"
                              rel="noopener noreferrer"
                              className="text-sm font-bold font-mono text-[#141414] hover:underline truncate"
                            >
                              {pkg.package}
                            </a>
                            <span className="border border-[#D4D4D8] bg-[#F6F6F6] px-1.5 py-0.5 text-[10px] font-bold text-[#3F3F46]">
                              {pkg.registry}
                            </span>
                          </div>
                          {(pkg.summary || pkg.description) && (
                            <p className="text-[11px] text-[#52525B] truncate mt-0.5">
                              {pkg.summary || pkg.description}
                            </p>
                          )}
                        </div>
                        <div className="flex items-center gap-2.5 shrink-0">
                          <span className="bg-[#141414] text-white px-2 py-0.5 text-xs font-mono font-bold">
                            v{pkg.latest}
                          </span>
                          <button
                            type="button"
                            onClick={() => handleAskAnalyst(`${pkg.package} v${pkg.latest} release`, `${pkg.registry} Upgrade`, pkg.url)}
                            className="text-[11px] font-bold text-[#BB1919] hover:underline"
                          >
                            Impact
                          </button>
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </div>

              {/* Editorial Callout Column: AI 3 Career & Tech Moves */}
              <div className="lg:col-span-7 border border-[#D4D4D8] bg-[#F8F7F4] p-5 sm:p-6 space-y-4">
                <div className="flex items-center justify-between border-b border-[#D4D4D8] pb-3">
                  <div>
                    <span className="text-[10px] font-bold uppercase tracking-widest text-[#BB1919]">
                      PERSONALIZED BRIEFING · {watchlist.current_role || "DEVELOPER"}
                    </span>
                    <h3
                      className="text-lg font-bold text-[#141414]"
                      style={{ fontFamily: serifFont }}
                    >
                      Three Actionable Upgrades &amp; Moves This Week
                    </h3>
                  </div>
                  <Globe2 size={18} className="text-[#141414]" />
                </div>

                {brief.report?.SUGGESTIONS ? (
                  <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
                    {splitSuggestions(brief.report.SUGGESTIONS).map((sug, i) => (
                      <div key={i} className="bg-white border border-[#E4E4E7] p-4 space-y-2">
                        <div className="text-xs font-extrabold uppercase tracking-wider text-[#BB1919]">
                          BRIEF 0{i + 1}
                        </div>
                        <p className="text-xs sm:text-[13px] text-[#27272A] leading-relaxed">{sug}</p>
                      </div>
                    ))}
                  </div>
                ) : (
                  <p className="text-xs text-[#52525B]">
                    Refresh wire with an active API key to synthesize tailored career &amp; upgrade advice.
                  </p>
                )}

                {brief.report?.["GENERAL KNOWLEDGE"] && (
                  <div className="border-t border-[#D4D4D8] pt-3 text-xs text-[#3F3F46]">
                    <strong className="text-[#141414] uppercase tracking-wider text-[10px] mr-2">
                      SIDE NOTE / GENERAL KNOWLEDGE:
                    </strong>
                    {brief.report["GENERAL KNOWLEDGE"]}
                  </div>
                )}
              </div>
            </div>
          </section>
        )}

        {/* ════════════════════════════════════════════════════════════════════ */}
        {/* SECTION BAND 2: WORLD FIELD & COMPANY CURRENT AFFAIRS (ILLUSTRATED)  */}
        {/* ════════════════════════════════════════════════════════════════════ */}
        {brief && (showBand("affairs") || showBand("companies") || showBand("home")) && (
          <section className="border-t-2 border-[#141414] pt-5 space-y-5">
            <div className="flex flex-wrap items-baseline justify-between gap-2">
              <div>
                <span className="text-[11px] font-bold uppercase tracking-widest text-[#BB1919]">
                  GLOBAL FIELD DISPATCHES
                </span>
                <h2
                  className="text-xl sm:text-2xl font-bold text-[#141414]"
                  style={{ fontFamily: serifFont }}
                >
                  World Current Affairs &amp; Target Company Wire
                </h2>
              </div>
              <span className="text-xs text-[#52525B]">Google News RSS · Last 14 Days</span>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-5">
              {fieldNews.slice(0, 8).map((item, idx) => (
                <article key={`fn-${idx}`} className="group border-b border-[#E4E4E7] pb-4 space-y-2.5 flex flex-col justify-between">
                  <div className="space-y-2.5">
                    <a
                      href={item.url}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="block relative aspect-video bg-neutral-100 overflow-hidden"
                    >
                      <PressImage
                        primaryUrl={item.image}
                        topicText={item.title}
                        index={idx}
                        alt={item.title}
                        className="w-full h-full object-cover group-hover:scale-[1.03] transition-transform duration-300"
                      />
                    </a>
                    <div className="text-[10px] font-bold uppercase tracking-wider text-[#BB1919]">
                      {item.topic}
                    </div>
                    <h3
                      className="text-sm sm:text-[15px] font-bold leading-snug text-[#141414]"
                      style={{ fontFamily: serifFont }}
                    >
                      <a
                        href={item.url}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="hover:underline decoration-[#141414] underline-offset-2"
                      >
                        {item.title}
                      </a>
                    </h3>
                  </div>

                  <div className="flex items-center justify-between text-[11px] text-[#52525B] pt-1">
                    <span className="truncate">
                      {[item.source, item.published].filter(Boolean).join(" | ") || "World Wire"}
                    </span>
                    <button
                      type="button"
                      onClick={() => handleAskAnalyst(item.title, `${item.topic} Affairs`, item.url)}
                      className="font-bold text-[#141414] hover:text-[#BB1919] shrink-0 ml-2"
                    >
                      Brief →
                    </button>
                  </div>
                </article>
              ))}
            </div>

            {companyNews.length > 0 && (
              <div className="bg-[#F6F6F6] border border-[#E4E4E7] p-5 space-y-3">
                <div className="text-xs font-bold uppercase tracking-wider text-[#141414] flex items-center gap-1.5">
                  <Building2 size={14} className="text-[#BB1919]" /> Tracked Target Companies Wire
                </div>
                <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
                  {companyNews.map((co, i) => (
                    <div key={`co-${i}`} className="bg-white border border-[#E4E4E7] p-3.5 space-y-1.5">
                      <div className="flex items-center justify-between text-[10px] font-bold uppercase tracking-wider">
                        <span className="text-[#BB1919]">{co.company}</span>
                        <span className="text-[#52525B]">{co.published || co.source}</span>
                      </div>
                      <a
                        href={co.url}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="block text-sm font-bold text-[#141414] hover:underline leading-snug"
                        style={{ fontFamily: serifFont }}
                      >
                        {co.title}
                      </a>
                    </div>
                  ))}
                </div>
              </div>
            )}
          </section>
        )}

        {/* ════════════════════════════════════════════════════════════════════ */}
        {/* SECTION BAND 3: OPEN SOURCE, GITHUB, DEV.TO & HACKER NEWS            */}
        {/* ════════════════════════════════════════════════════════════════════ */}
        {brief && (showBand("opensource") || showBand("tech") || showBand("home")) && (
          <section className="border-t-2 border-[#141414] pt-5 space-y-8">
            {/* GitHub Trending Row */}
            <div className="space-y-4">
              <div className="flex items-baseline justify-between gap-2">
                <div>
                  <span className="text-[11px] font-bold uppercase tracking-widest text-[#BB1919]">
                    OPEN SOURCE &amp; REPOSITORIES
                  </span>
                  <h2
                    className="text-xl sm:text-2xl font-bold text-[#141414]"
                    style={{ fontFamily: serifFont }}
                  >
                    GitHub Trending Projects Today
                  </h2>
                </div>
                <span className="text-xs text-[#52525B] inline-flex items-center gap-1">
                  <GitBranch size={13} /> github.com/trending
                </span>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-5">
                {ghRepos.map((repo, idx) => (
                  <article key={`gh-${idx}`} className="group border border-[#E4E4E7] bg-white overflow-hidden flex flex-col justify-between">
                    <div>
                      <a
                        href={repo.url}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="block aspect-[16/9] bg-[#F6F6F6] border-b border-[#E4E4E7] overflow-hidden"
                      >
                        <PressImage
                          primaryUrl={repo.image}
                          topicText={`${repo.name} ${repo.description}`}
                          index={idx + 2}
                          alt={repo.name}
                          className="w-full h-full object-cover group-hover:scale-[1.02] transition-transform duration-300"
                        />
                      </a>
                      <div className="p-4 space-y-2">
                        <div className="flex items-center justify-between gap-2 text-[11px] font-bold">
                          <span className="text-[#BB1919] uppercase tracking-wider">Open Source</span>
                          {repo.stars_today && (
                            <span className="bg-[#141414] text-white px-2 py-0.5 text-[10px]">
                              ★ +{repo.stars_today} today
                            </span>
                          )}
                        </div>
                        <h3
                          className="text-base font-bold text-[#141414] leading-snug"
                          style={{ fontFamily: serifFont }}
                        >
                          <a
                            href={repo.url}
                            target="_blank"
                            rel="noopener noreferrer"
                            className="hover:underline decoration-[#141414] underline-offset-2"
                          >
                            {repo.name}
                          </a>
                        </h3>
                        {repo.description && (
                          <p className="text-xs text-[#3F3F46] leading-relaxed">{repo.description}</p>
                        )}
                      </div>
                    </div>
                    <div className="px-4 py-2.5 border-t border-[#E4E4E7] bg-[#FAFAFA] flex items-center justify-between text-[11px]">
                      <button
                        type="button"
                        onClick={() => handleAskAnalyst(`${repo.name}: ${repo.description}`, "GitHub Trending", repo.url)}
                        className="font-bold text-[#BB1919] hover:underline"
                      >
                        Should I adopt this?
                      </button>
                      <a
                        href={repo.url}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="font-semibold text-[#141414] hover:underline inline-flex items-center gap-1"
                      >
                        Repo <ExternalLink size={11} />
                      </a>
                    </div>
                  </article>
                ))}
              </div>
            </div>

            {/* Bottom Two-Column Desk: Dev.to Articles + Hacker News Wire */}
            <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 pt-2 border-t border-[#E4E4E7]">
              {/* Dev.to Illustrated Articles (7 cols) */}
              <div className="lg:col-span-7 space-y-4">
                <div className="flex items-center justify-between border-b border-[#141414] pb-2">
                  <h3
                    className="text-lg font-bold text-[#141414] inline-flex items-center gap-2"
                    style={{ fontFamily: serifFont }}
                  >
                    <BookOpen size={16} className="text-[#BB1919]" /> Engineering Reads For Your Stack
                  </h3>
                  <span className="text-[11px] text-[#52525B]">Dev.to Top 7d</span>
                </div>

                <div className="divide-y divide-[#E4E4E7]">
                  {devtoArticles.map((art, idx) => (
                    <article key={`dv-${idx}`} className="py-3.5 flex flex-col sm:flex-row gap-4 group">
                      <a
                        href={art.url}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="sm:w-44 aspect-video bg-[#F6F6F6] shrink-0 overflow-hidden"
                      >
                        <PressImage
                          primaryUrl={art.image}
                          topicText={`${art.tag} ${art.title}`}
                          index={idx + 4}
                          alt={art.title}
                          className="w-full h-full object-cover group-hover:scale-[1.03] transition-transform duration-300"
                        />
                      </a>
                      <div className="flex-1 space-y-1.5">
                        <div className="text-[10px] font-bold uppercase tracking-wider text-[#BB1919]">
                          #{art.tag}
                        </div>
                        <h4
                          className="text-sm sm:text-base font-bold text-[#141414] leading-snug"
                          style={{ fontFamily: serifFont }}
                        >
                          <a
                            href={art.url}
                            target="_blank"
                            rel="noopener noreferrer"
                            className="hover:underline"
                          >
                            {art.title}
                          </a>
                        </h4>
                        <div className="flex items-center justify-between text-[11px] text-[#52525B]">
                          <span>By {art.author} · ♥ {art.reactions} reactions</span>
                          <button
                            type="button"
                            onClick={() => handleAskAnalyst(art.title, "Dev.to Feature", art.url)}
                            className="font-bold text-[#BB1919] hover:underline"
                          >
                            Key Takeaway →
                          </button>
                        </div>
                      </div>
                    </article>
                  ))}
                </div>
              </div>

              {/* Hacker News Full Ranked Wire (5 cols) */}
              <div className="lg:col-span-5 space-y-4">
                <div className="flex items-center justify-between border-b border-[#141414] pb-2">
                  <h3
                    className="text-lg font-bold text-[#141414] inline-flex items-center gap-2"
                    style={{ fontFamily: serifFont }}
                  >
                    <Flame size={16} className="text-[#BB1919]" /> Most Read on Hacker News
                  </h3>
                  <span className="text-[11px] text-[#52525B]">Live Wire</span>
                </div>

                <ol className="divide-y divide-[#E4E4E7]">
                  {hnStories.map((story, idx) => (
                    <li key={`hn-${idx}`} className="py-3.5 flex items-start gap-3.5">
                      <span
                        className="text-2xl font-bold text-[#BB1919] leading-none w-6 shrink-0 tabular-nums"
                        style={{ fontFamily: serifFont }}
                      >
                        {idx + 1}
                      </span>
                      <div className="flex-1 space-y-1">
                        <a
                          href={story.url}
                          target="_blank"
                          rel="noopener noreferrer"
                          className="text-sm font-bold text-[#141414] hover:underline leading-snug block"
                          style={{ fontFamily: serifFont }}
                        >
                          {story.title}
                        </a>
                        <div className="flex items-center justify-between text-[11px] text-[#52525B]">
                          <span>▲ {story.score} pts · 💬 {story.comments} comments</span>
                          <button
                            type="button"
                            onClick={() => handleAskAnalyst(story.title, "Hacker News", story.url)}
                            className="font-bold text-[#141414] hover:text-[#BB1919]"
                          >
                            Analyze
                          </button>
                        </div>
                      </div>
                    </li>
                  ))}
                </ol>
              </div>
            </div>
          </section>
        )}
      </main>

      {/* ════════════════════════════════════════════════════════════════════ */}
      {/* AUTHENTIC INTERNATIONAL BROADSHEET NEWSPAPER FOOTER                  */}
      {/* ════════════════════════════════════════════════════════════════════ */}
      <footer className="mt-14 bg-[#141414] text-neutral-300 border-t-4 border-[#BB1919]">
        <div className="max-w-[1320px] mx-auto px-4 sm:px-6 py-10 space-y-8">
          {/* Masthead Footer Mark */}
          <div className="flex flex-wrap items-center justify-between gap-4 pb-6 border-b border-white/15">
            <div className="flex items-center gap-2.5">
              <div className="flex items-center gap-1">
                {["A", "L", "O", "A"].map((ch) => (
                  <span
                    key={ch}
                    className="w-7 h-7 bg-white text-[#141414] font-bold text-sm flex items-center justify-center"
                  >
                    {ch}
                  </span>
                ))}
              </div>
              <span className="font-serif text-base font-bold text-white tracking-wide" style={{ fontFamily: serifFont }}>
                RADAR · THE DAILY TECH CHRONICLE
              </span>
            </div>
            <span className="text-xs text-neutral-400">
              Edition Date: {todayFormatted}
            </span>
          </div>

          {/* 4-Column Editorial Footer Directory */}
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-6 text-xs">
            <div className="space-y-2.5">
              <h4 className="font-bold uppercase tracking-wider text-white">Newspaper Sections</h4>
              <ul className="space-y-1.5 text-neutral-400">
                {navTabs.map((t) => (
                  <li key={t.id}>
                    <button
                      type="button"
                      onClick={() => {
                        setActiveNav(t.id);
                        window.scrollTo({ top: 0, behavior: "smooth" });
                      }}
                      className="hover:text-white hover:underline"
                    >
                      {t.label}
                    </button>
                  </li>
                ))}
              </ul>
            </div>

            <div className="space-y-2.5">
              <h4 className="font-bold uppercase tracking-wider text-white">Intelligence Wires</h4>
              <ul className="space-y-1.5 text-neutral-400">
                <li>Hacker News Top Stories</li>
                <li>Google News Field &amp; Company RSS</li>
                <li>GitHub Trending Repositories</li>
                <li>Dev.to Community Articles</li>
                <li>PyPI &amp; npm Version Registries</li>
              </ul>
            </div>

            <div className="space-y-2.5">
              <h4 className="font-bold uppercase tracking-wider text-white">Subscriber Desk</h4>
              <ul className="space-y-1.5 text-neutral-400">
                <li>
                  <button type="button" onClick={() => setShowNewsroom(true)} className="hover:text-white hover:underline">
                    Upload / Update Resume
                  </button>
                </li>
                <li>
                  <button type="button" onClick={() => handlePublishEdition(true)} className="hover:text-white hover:underline">
                    Force Refresh Live Wire
                  </button>
                </li>
                <li>
                  <button type="button" onClick={handleDownloadEdition} className="hover:text-white hover:underline">
                    Download Today&apos;s Edition (.md)
                  </button>
                </li>
              </ul>
            </div>

            <div className="space-y-2.5">
              <h4 className="font-bold uppercase tracking-wider text-white">ALOA V3 Platform</h4>
              <ul className="space-y-1.5 text-neutral-400">
                <li>
                  <Link href="/get-started" className="hover:text-white hover:underline">
                    All 10 Modules Hub
                  </Link>
                </li>
                <li>
                  <Link href="/get-started/resume-engine" className="hover:text-white hover:underline">
                    Feature 09: Resume Engine
                  </Link>
                </li>
                <li>
                  <Link href="/get-started/auto-deployer" className="hover:text-white hover:underline">
                    Feature 08: Auto-Deployer
                  </Link>
                </li>
                <li>
                  <Link href="/docs#doc-aloa-radar" className="hover:text-white hover:underline">
                    ALOA Radar Documentation
                  </Link>
                </li>
              </ul>
            </div>
          </div>

          {/* Bottom Legal / Copyright Bar */}
          <div className="pt-6 border-t border-white/10 flex flex-wrap items-center justify-between gap-3 text-[11px] text-neutral-500">
            <span>
              Copyright © 2026 ALOA Radar Intelligence Desk. Personalized developer news &amp; release chronicle.
            </span>
            <span>
              Public RSS &amp; registry sources · Preferences saved securely in your Supabase account
            </span>
          </div>
        </div>
      </footer>
    </div>
  );
}
