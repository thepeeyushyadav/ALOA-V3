"use client";

import React, { useState, useEffect, useCallback, useRef } from "react";
import {
  motion,
  AnimatePresence,
  useMotionValue,
  useSpring,
  useMotionTemplate,
  useTransform,
} from "framer-motion";
import {
  FileUser,
  Brain,
  FileUp,
  FolderOpen,
  PenTool,
  Sparkles,
  CheckCircle2,
  Plus,
  Trash2,
  Download,
  Printer,
  Save,
  BarChart3,
  Code2,
  User,
  Briefcase,
  GraduationCap,
  FolderGit2,
  Cpu,
  Award,
  Layers,
  Loader2,
  AlertTriangle,
  HelpCircle,
  Check,
  Wand2,
  ArrowLeft,
  Copy,
  FileText,
  SlidersHorizontal,
  Radar,
  RefreshCw,
} from "lucide-react";
import Navbar from "@/components/Navbar";
import Footer from "@/components/Footer";
import { useAuth } from "@/components/auth/AuthProvider";
import { API_BASE_URL, authorizedFetch } from "@/lib/api";
import { EASE } from "@/lib/motion";

const API = API_BASE_URL;

function formatApiError(err: unknown, fallback: string): string {
  if (err instanceof Error) {
    if (err.message === "Failed to fetch" || /networkerror/i.test(err.message)) {
      return `Cannot reach ALOA backend (${API}). Ensure the backend server is running and retry.`;
    }
    return err.message || fallback;
  }
  return fallback;
}

// ── Types matching features/feature_9/core.py EMPTY_PROFILE ─────────────────
interface PersonalInfo {
  full_name: string;
  title: string;
  email: string;
  phone: string;
  location: string;
  linkedin: string;
  github: string;
  portfolio: string;
  website: string;
}

interface SkillItem {
  name: string;
  category: string;
  proficiency: number;
}

interface ExperienceItem {
  title: string;
  company: string;
  location: string;
  start_date: string;
  end_date: string;
  bullets: string[];
}

interface EducationItem {
  degree: string;
  field: string;
  institution: string;
  location: string;
  start_date: string;
  end_date: string;
  gpa: string;
  coursework: string[];
}

interface ProjectItem {
  name: string;
  technologies: string[];
  date: string;
  link: string;
  bullets: string[];
}

interface CertificationItem {
  name: string;
  issuer: string;
  date: string;
  link: string;
}

interface CourseItem {
  name: string;
  provider: string;
}

interface VolunteerItem {
  role: string;
  organization: string;
  bullets: string[];
}

interface ResumeProfile {
  personal: PersonalInfo;
  summary: string;
  skills: SkillItem[];
  experience: ExperienceItem[];
  internships: ExperienceItem[];
  education: EducationItem[];
  projects: ProjectItem[];
  certifications: CertificationItem[];
  achievements: string[];
  strengths: string[];
  courses: CourseItem[];
  volunteer: VolunteerItem[];
}

interface SavedResumeMeta {
  id: string;
  title: string;
  slug: string;
  full_name: string;
  target_title: string;
  template_name: TemplateKey;
  updated_at?: string;
  created_at?: string;
}

interface ATSAnalysis {
  score: number;
  matching_keywords: string[];
  missing_keywords: string[];
  weak_bullets: string[];
  strengths: string[];
  recommendations: string[];
  error?: string;
}

type TemplateKey = "ats_classic" | "modern_professional" | "creative_twocolumn";
type StudioTab = "editor" | "ats" | "json";
type SectionKey =
  | "personal"
  | "summary"
  | "experience"
  | "projects"
  | "education"
  | "skills"
  | "certifications"
  | "extras";

const EMPTY_PROFILE: ResumeProfile = {
  personal: {
    full_name: "",
    title: "",
    email: "",
    phone: "",
    location: "",
    linkedin: "",
    github: "",
    portfolio: "",
    website: "",
  },
  summary: "",
  skills: [],
  experience: [],
  internships: [],
  education: [],
  projects: [],
  certifications: [],
  achievements: [],
  strengths: [],
  courses: [],
  volunteer: [],
};

const SAMPLE_PROFILE: ResumeProfile = {
  personal: {
    full_name: "Aarav Mehta",
    title: "Senior Full-Stack & Cloud Systems Engineer",
    email: "aarav.mehta@example.com",
    phone: "+91 98765 43210",
    location: "Bengaluru, India",
    linkedin: "https://linkedin.com/in/aaravmehta-dev",
    github: "aaravmehta-dev",
    portfolio: "aaravmehta.dev",
    website: "",
  },
  summary:
    "Results-driven Full-Stack Engineer with 4+ years building resilient Python/FastAPI microservices and Next.js platforms. Scaled production APIs above 1.5M daily requests and automated multi-cloud CI/CD pipelines across Render and Vercel.",
  skills: [
    { name: "Python", category: "Languages", proficiency: 94 },
    { name: "TypeScript", category: "Languages", proficiency: 90 },
    { name: "FastAPI", category: "Frameworks", proficiency: 92 },
    { name: "Next.js", category: "Frameworks", proficiency: 88 },
    { name: "React", category: "Frameworks", proficiency: 88 },
    { name: "PostgreSQL", category: "Databases", proficiency: 84 },
    { name: "Redis", category: "Databases", proficiency: 80 },
    { name: "Docker", category: "Tools", proficiency: 85 },
  ],
  experience: [
    {
      title: "Software Engineer II",
      company: "CloudScale Systems",
      location: "Bengaluru, India",
      start_date: "Jan 2023",
      end_date: "Present",
      bullets: [
        "Architected asynchronous FastAPI microservices serving 1.5M daily API requests at p99 latency under 42ms.",
        "Automated multi-environment Docker CI/CD pipelines cutting release deployment time from 28 minutes to 4 minutes.",
      ],
    },
    {
      title: "Frontend Engineering Intern",
      company: "FinPulse Technologies",
      location: "Remote",
      start_date: "May 2022",
      end_date: "Dec 2022",
      bullets: [
        "Built real-time analytics dashboards in Next.js and TypeScript used daily by 40+ enterprise finance teams.",
      ],
    },
  ],
  internships: [],
  education: [
    {
      degree: "B.Tech",
      field: "Computer Science & Engineering",
      institution: "IIT Indore",
      location: "Indore, India",
      start_date: "2019",
      end_date: "2023",
      gpa: "8.9 / 10",
      coursework: ["Distributed Systems", "Operating Systems", "Database Management Systems"],
    },
  ],
  projects: [
    {
      name: "ALOA Autonomous Deployer",
      technologies: ["Python", "FastAPI", "Next.js", "Render API", "Vercel REST"],
      date: "2025",
      link: "https://github.com/aaravmehta-dev/aloa-deployer",
      bullets: [
        "Engineered full-stack auto-deployment orchestrator that provisions Render backends and injects live URLs into Vercel frontends.",
      ],
    },
  ],
  certifications: [
    {
      name: "AWS Certified Solutions Architect — Associate",
      issuer: "Amazon Web Services",
      date: "2024",
      link: "https://aws.amazon.com/certification",
    },
  ],
  achievements: [
    "National Finalist — Smart India Hackathon (Top 1% of 15,000 teams)",
    "Maintainer of open-source FastAPI telemetry middleware (1.4k+ GitHub stars)",
  ],
  strengths: ["Distributed Architecture", "End-to-End Ownership", "Zero-Downtime Releases"],
  courses: [{ name: "Designing Data-Intensive Applications", provider: "O'Reilly" }],
  volunteer: [
    {
      role: "Technical Mentor",
      organization: "OpenCode India",
      bullets: ["Mentored 35+ undergraduate engineers on Git workflows, TypeScript, and backend testing."],
    },
  ],
};

const SAMPLE_JD = `Senior Full-Stack / Platform Engineer
Required Skills:
- 3+ years building backend APIs in Python and FastAPI
- Production expertise with TypeScript, Next.js, and React
- Hands-on experience with PostgreSQL, Redis caching, Docker, and Kubernetes
- CI/CD automation, GitHub Actions, Terraform, and cloud observability`;

const TEMPLATES: { id: TemplateKey; name: string; tag: string; desc: string }[] = [
  { id: "ats_classic", name: "ATS Classic", tag: "FAANG · Workday", desc: "Clean single-column LaTeX style" },
  { id: "modern_professional", name: "Modern Pro", tag: "Corporate", desc: "Navy gradient band & timeline" },
  { id: "creative_twocolumn", name: "Creative Split", tag: "Two-Column", desc: "Dark sidebar with skill bars" },
];

function normalizeProfile(raw: unknown): ResumeProfile {
  const obj = (raw && typeof raw === "object" ? raw : {}) as Record<string, unknown>;
  const pRaw = (obj.personal && typeof obj.personal === "object" ? obj.personal : {}) as Record<string, unknown>;

  const personal: PersonalInfo = {
    full_name: String(pRaw.full_name ?? obj.name ?? ""),
    title: String(pRaw.title ?? ""),
    email: String(pRaw.email ?? ""),
    phone: String(pRaw.phone ?? ""),
    location: String(pRaw.location ?? ""),
    linkedin: String(pRaw.linkedin ?? ""),
    github: String(pRaw.github ?? ""),
    portfolio: String(pRaw.portfolio ?? ""),
    website: String(pRaw.website ?? ""),
  };

  const skillsRaw = Array.isArray(obj.skills) ? obj.skills : [];
  const skills: SkillItem[] = skillsRaw
    .map((s) => {
      if (typeof s === "string") return { name: s, category: "Other", proficiency: 75 };
      if (s && typeof s === "object") {
        const sr = s as Record<string, unknown>;
        return {
          name: String(sr.name ?? ""),
          category: String(sr.category || "Other"),
          proficiency: Math.max(10, Math.min(100, Number(sr.proficiency ?? 75) || 75)),
        };
      }
      return null;
    })
    .filter((x): x is SkillItem => Boolean(x && x.name.trim()));

  const expRaw = Array.isArray(obj.experience) ? obj.experience : [];
  const experience: ExperienceItem[] = expRaw.map((e) => {
    const er = (e && typeof e === "object" ? e : {}) as Record<string, unknown>;
    return {
      title: String(er.title ?? ""),
      company: String(er.company ?? ""),
      location: String(er.location ?? ""),
      start_date: String(er.start_date ?? ""),
      end_date: String(er.end_date ?? ""),
      bullets: Array.isArray(er.bullets) ? er.bullets.map(String) : [],
    };
  });

  const internRaw = Array.isArray(obj.internships) ? obj.internships : [];
  const internships: ExperienceItem[] = internRaw.map((e) => {
    const er = (e && typeof e === "object" ? e : {}) as Record<string, unknown>;
    return {
      title: String(er.title ?? ""),
      company: String(er.company ?? ""),
      location: String(er.location ?? ""),
      start_date: String(er.start_date ?? ""),
      end_date: String(er.end_date ?? ""),
      bullets: Array.isArray(er.bullets) ? er.bullets.map(String) : [],
    };
  });

  const eduRaw = Array.isArray(obj.education) ? obj.education : [];
  const education: EducationItem[] = eduRaw.map((e) => {
    const er = (e && typeof e === "object" ? e : {}) as Record<string, unknown>;
    return {
      degree: String(er.degree ?? ""),
      field: String(er.field ?? ""),
      institution: String(er.institution ?? ""),
      location: String(er.location ?? ""),
      start_date: String(er.start_date ?? ""),
      end_date: String(er.end_date ?? ""),
      gpa: String(er.gpa ?? ""),
      coursework: Array.isArray(er.coursework) ? er.coursework.map(String) : [],
    };
  });

  const projRaw = Array.isArray(obj.projects) ? obj.projects : [];
  const projects: ProjectItem[] = projRaw.map((p) => {
    const pr = (p && typeof p === "object" ? p : {}) as Record<string, unknown>;
    return {
      name: String(pr.name ?? ""),
      technologies: Array.isArray(pr.technologies) ? pr.technologies.map(String) : [],
      date: String(pr.date ?? ""),
      link: String(pr.link ?? ""),
      bullets: Array.isArray(pr.bullets) ? pr.bullets.map(String) : [],
    };
  });

  const certRaw = Array.isArray(obj.certifications) ? obj.certifications : [];
  const certifications: CertificationItem[] = certRaw.map((c) => {
    const cr = (c && typeof c === "object" ? c : {}) as Record<string, unknown>;
    return {
      name: String(cr.name ?? ""),
      issuer: String(cr.issuer ?? ""),
      date: String(cr.date ?? ""),
      link: String(cr.link ?? ""),
    };
  });

  const coursesRaw = Array.isArray(obj.courses) ? obj.courses : [];
  const courses: CourseItem[] = coursesRaw.map((c) => {
    const cr = (c && typeof c === "object" ? c : {}) as Record<string, unknown>;
    return { name: String(cr.name ?? ""), provider: String(cr.provider ?? "") };
  });

  const volRaw = Array.isArray(obj.volunteer) ? obj.volunteer : [];
  const volunteer: VolunteerItem[] = volRaw.map((v) => {
    const vr = (v && typeof v === "object" ? v : {}) as Record<string, unknown>;
    return {
      role: String(vr.role ?? ""),
      organization: String(vr.organization ?? ""),
      bullets: Array.isArray(vr.bullets) ? vr.bullets.map(String) : [],
    };
  });

  return {
    personal,
    summary: String(obj.summary ?? ""),
    skills,
    experience,
    internships,
    education,
    projects,
    certifications,
    achievements: Array.isArray(obj.achievements) ? obj.achievements.map(String) : [],
    strengths: Array.isArray(obj.strengths) ? obj.strengths.map(String) : [],
    courses,
    volunteer,
  };
}

function arrayBufferToBase64(buffer: ArrayBuffer): string {
  const bytes = new Uint8Array(buffer);
  let binary = "";
  const chunk = 0x8000;
  for (let i = 0; i < bytes.length; i += chunk) {
    binary += String.fromCharCode(...Array.from(bytes.subarray(i, i + chunk)));
  }
  return btoa(binary);
}

// ── Reusable dark form field ───────────────────────────────────────────────
function Field({
  label,
  value,
  onChange,
  placeholder,
  type = "text",
}: {
  label: string;
  value: string;
  onChange: (v: string) => void;
  placeholder?: string;
  type?: string;
}) {
  return (
    <div>
      <div className="text-[10px] font-mono uppercase tracking-[0.12em] text-neutral-500 mb-1">
        {label}
      </div>
      <input
        type={type}
        value={value}
        onChange={(e) => onChange(e.target.value)}
        placeholder={placeholder}
        className="w-full rounded-lg border border-white/10 bg-[#070709] px-3 py-2 text-xs text-white placeholder:text-neutral-600 focus:border-sky-400/50 focus:outline-none transition-colors"
      />
    </div>
  );
}

// ── Radial ATS Gauge ──────────────────────────────────────────────────────
function ATSScoreGauge({ score }: { score: number }) {
  const clamped = Math.max(0, Math.min(100, score));
  const radius = 46;
  const circ = 2 * Math.PI * radius;
  const dashOffset = circ - (clamped / 100) * circ;
  const color = clamped >= 75 ? "#10b981" : clamped >= 50 ? "#f59e0b" : "#f43f5e";

  return (
    <div className="relative w-32 h-32 flex items-center justify-center shrink-0">
      <svg className="w-32 h-32 -rotate-90" viewBox="0 0 112 112">
        <circle cx="56" cy="56" r={radius} stroke="rgba(255,255,255,0.08)" strokeWidth="8" fill="none" />
        <motion.circle
          cx="56"
          cy="56"
          r={radius}
          stroke={color}
          strokeWidth="8"
          strokeLinecap="round"
          fill="none"
          strokeDasharray={circ}
          initial={{ strokeDashoffset: circ }}
          animate={{ strokeDashoffset: dashOffset }}
          transition={{ duration: 0.9, ease: EASE }}
        />
      </svg>
      <div className="absolute inset-0 flex flex-col items-center justify-center">
        <span className="text-2xl font-bold text-white tabular-nums">{clamped}%</span>
        <span className="text-[10px] font-mono uppercase tracking-widest text-neutral-400">ATS Match</span>
      </div>
    </div>
  );
}

// ═════════════════════════════════════════════════════════════════════════════
// MAIN PAGE
// ═════════════════════════════════════════════════════════════════════════════
export default function ResumeEnginePage() {
  const { user } = useAuth();
  // Mouse spotlight matching ALOA V3 flagship pages
  const mouseX = useMotionValue(0.5);
  const mouseY = useMotionValue(0.25);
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

  // Core Workspace State
  const [profile, setProfile] = useState<ResumeProfile | null>(null);
  const [activeResumeId, setActiveResumeId] = useState("");
  const [activeFilename, setActiveFilename] = useState("");
  const [resumeTitle, setResumeTitle] = useState("");
  const [studioTab, setStudioTab] = useState<StudioTab>("editor");
  const [section, setSection] = useState<SectionKey>("personal");
  const [template, setTemplate] = useState<TemplateKey>("ats_classic");
  const [previewHtml, setPreviewHtml] = useState("");
  const [previewLoading, setPreviewLoading] = useState(false);

  // Onboarding Hub State
  const [brainText, setBrainText] = useState("");
  const [brainLoading, setBrainLoading] = useState(false);
  const [pdfLoading, setPdfLoading] = useState(false);
  const [showPdfGuide, setShowPdfGuide] = useState(false);
  const [savedProfiles, setSavedProfiles] = useState<string[]>([]);
  const [savedRecords, setSavedRecords] = useState<SavedResumeMeta[]>([]);
  const [profilesLoading, setProfilesLoading] = useState(false);
  const [profilesError, setProfilesError] = useState("");
  const [confirmDeleteId, setConfirmDeleteId] = useState<string | null>(null);
  const [deletingId, setDeletingId] = useState<string | null>(null);
  const [radarSyncBusyId, setRadarSyncBusyId] = useState<string | null>(null);
  const [hubError, setHubError] = useState("");
  const pdfInputRef = useRef<HTMLInputElement>(null);

  // Save & Export status
  const [saving, setSaving] = useState(false);
  const [saveBanner, setSaveBanner] = useState("");
  const [exportingPdf, setExportingPdf] = useState(false);
  const previewFrameRef = useRef<HTMLIFrameElement>(null);

  // AI Helpers inside Editor
  const [targetRole, setTargetRole] = useState("");
  const [genSummaryLoading, setGenSummaryLoading] = useState(false);
  const [summarySuggestion, setSummarySuggestion] = useState("");
  const [starBusyKey, setStarBusyKey] = useState("");

  // Skills quick-add state
  const [newSkillCategory, setNewSkillCategory] = useState("Languages");
  const [newSkillNames, setNewSkillNames] = useState("");
  const [newSkillProf, setNewSkillProf] = useState(80);

  // Extras quick-add states
  const [newAchievement, setNewAchievement] = useState("");
  const [newStrength, setNewStrength] = useState("");

  // ATS State
  const [jdText, setJdText] = useState("");
  const [atsLoading, setAtsLoading] = useState(false);
  const [atsResult, setAtsResult] = useState<ATSAnalysis | null>(null);
  const [copiedWeakIdx, setCopiedWeakIdx] = useState<number | null>(null);

  // JSON Tab State
  const [jsonDraft, setJsonDraft] = useState("");
  const [jsonError, setJsonError] = useState("");

  // ── Load list of saved profiles ─────────────────────────────────────────
  const fetchSavedProfiles = useCallback(async () => {
    setProfilesLoading(true);
    setProfilesError("");
    try {
      const res = await authorizedFetch(`${API}/api/resume/profiles`);
      if (!res.ok) throw new Error("Failed to load saved resumes.");
      const data = await res.json();
      const filtered = (data.profiles || []).filter(
        (f: string) => f !== "passwd.json"
      );
      setSavedProfiles(filtered);
      const recs = ((data.items || []) as SavedResumeMeta[]).filter(
        (r) => r.slug !== "passwd.json"
      );
      setSavedRecords(recs);
    } catch {
      setProfilesError("Unable to load saved resumes right now.");
    }
    setProfilesLoading(false);
  }, []);

  // Reset all user-specific Resume state when authenticated account changes
  useEffect(() => {
    setProfile(null);
    setActiveResumeId("");
    setActiveFilename("");
    setResumeTitle("");
    setPreviewHtml("");
    setSavedProfiles([]);
    setSavedRecords([]);
    setAtsResult(null);
    setHubError("");
    setConfirmDeleteId(null);
    if (user?.id) {
      void fetchSavedProfiles();
    } else {
      setProfilesLoading(false);
    }
  }, [user?.id, fetchSavedProfiles]);

  // ── Debounced Live HTML Render whenever profile or template changes ─────
  useEffect(() => {
    if (!profile) return;
    let cancelled = false;
    setPreviewLoading(true);

    const timer = setTimeout(async () => {
      try {
        const res = await authorizedFetch(`${API}/api/resume/render`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ profile, template_name: template }),
        });
        if (res.ok && !cancelled) {
          const data = await res.json();
          setPreviewHtml(data.html || "");
        }
      } catch {}
      if (!cancelled) setPreviewLoading(false);
    }, 260);

    return () => {
      cancelled = true;
      clearTimeout(timer);
    };
  }, [profile, template]);

  // Keep JSON editor synced when opening JSON tab
  useEffect(() => {
    if (studioTab === "json" && profile) {
      setJsonDraft(JSON.stringify(profile, null, 2));
      setJsonError("");
    }
  }, [studioTab, profile]);

  const showToast = (msg: string) => {
    setSaveBanner(msg);
    setTimeout(() => setSaveBanner(""), 3200);
  };

  // ── Onboarding Handlers ─────────────────────────────────────────────────
  const handleBrainDump = async () => {
    if (!brainText.trim()) return;
    setBrainLoading(true);
    setHubError("");
    try {
      const res = await authorizedFetch(`${API}/api/resume/brain-dump`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ raw_text: brainText.trim() }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || "AI extraction failed.");
      const normalized = normalizeProfile(data);
      setProfile(normalized);
      setStudioTab("editor");
      showToast("Profile structured from Brain Dump!");
    } catch (err) {
      setHubError(formatApiError(err, "Brain dump failed."));
    }
    setBrainLoading(false);
  };

  const handlePdfUpload = async (fileList: FileList | null) => {
    if (!fileList || fileList.length === 0) return;
    const file = fileList[0];
    setPdfLoading(true);
    setHubError("");
    try {
      if (file.size > 10 * 1024 * 1024) throw new Error("PDF exceeds 10 MB limit.");
      const buf = await file.arrayBuffer();
      const b64 = arrayBufferToBase64(buf);
      const res = await authorizedFetch(`${API}/api/resume/import-pdf`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ filename: file.name, content_b64: b64 }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || "Could not parse PDF.");
      const normalized = normalizeProfile(data.profile);
      setProfile(normalized);
      setStudioTab("editor");
      showToast(`Imported ${data.chars_extracted} chars from ${file.name}`);
    } catch (err) {
      setHubError(formatApiError(err, "PDF import failed."));
    }
    setPdfLoading(false);
  };

  const handleLoadSaved = async (identifier: string) => {
    setHubError("");
    try {
      const res = await authorizedFetch(`${API}/api/resume/record/${encodeURIComponent(identifier)}`);
      if (res.ok) {
        const rec = await res.json();
        setProfile(normalizeProfile(rec.content || {}));
        setActiveResumeId(rec.id || "");
        setActiveFilename(rec.slug || identifier);
        setResumeTitle(rec.title || "");
        if (
          rec.template_name === "ats_classic" ||
          rec.template_name === "modern_professional" ||
          rec.template_name === "creative_twocolumn"
        ) {
          setTemplate(rec.template_name);
        }
        setStudioTab("editor");
        showToast(`Loaded ${rec.title || rec.slug || identifier}`);
        return;
      }
      const fallbackRes = await authorizedFetch(`${API}/api/resume/profile/${encodeURIComponent(identifier)}`);
      const data = await fallbackRes.json();
      if (!fallbackRes.ok) throw new Error(data.detail || "Failed to load profile.");
      setProfile(normalizeProfile(data));
      setActiveResumeId("");
      setActiveFilename(identifier);
      setStudioTab("editor");
      showToast(`Loaded ${identifier}`);
    } catch (err) {
      setHubError(formatApiError(err, "Load failed."));
    }
  };

  const handleDeleteSaved = async (identifier: string) => {
    setDeletingId(identifier);
    setHubError("");
    try {
      const res = await authorizedFetch(`${API}/api/resume/profile/${encodeURIComponent(identifier)}`, {
        method: "DELETE",
      });
      if (!res.ok) throw new Error("Failed to delete resume.");
      setSavedRecords((prev) => prev.filter((r) => r.id !== identifier && r.slug !== identifier));
      setSavedProfiles((prev) => prev.filter((s) => s !== identifier));
      if (activeResumeId === identifier || activeFilename === identifier) {
        setProfile(null);
        setActiveResumeId("");
        setActiveFilename("");
        setResumeTitle("");
      }
      setConfirmDeleteId(null);
      showToast("Resume deleted from your library.");
    } catch (err) {
      setHubError(formatApiError(err, "Delete failed."));
    } finally {
      setDeletingId(null);
    }
  };

  const handleSelectForRadar = async (resumeId: string, label?: string) => {
    if (!resumeId) return;
    setRadarSyncBusyId(resumeId);
    setHubError("");
    try {
      const res = await authorizedFetch(`${API}/api/radar/select-resume`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ resume_id: resumeId }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || "Could not link resume to ALOA Radar.");
      showToast(`Linked "${label || "Resume"}" to ALOA Radar!`);
    } catch (err) {
      setHubError(formatApiError(err, "Radar sync failed."));
    } finally {
      setRadarSyncBusyId(null);
    }
  };

  const handleStartBlank = () => {
    setProfile(structuredClone(EMPTY_PROFILE));
    setActiveResumeId("");
    setActiveFilename("");
    setResumeTitle("");
    setStudioTab("editor");
    setSection("personal");
  };

  const handleLoadDemo = () => {
    setProfile(structuredClone(SAMPLE_PROFILE));
    setActiveResumeId("");
    setActiveFilename("");
    setResumeTitle("Aarav Mehta — Senior Full-Stack & Cloud Systems Engineer");
    setStudioTab("editor");
    showToast("Sample Senior Engineer profile loaded!");
  };

  // ── Save & Export Handlers ──────────────────────────────────────────────
  const handleSaveProfile = async () => {
    if (!profile) return;
    setSaving(true);
    try {
      const res = await authorizedFetch(`${API}/api/resume/save`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          profile,
          filename: activeFilename || null,
          resume_id: activeResumeId || null,
          title: resumeTitle.trim() || null,
          template_name: template,
          preferences: { template_name: template },
        }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || "Save failed.");
      if (data.id) setActiveResumeId(data.id);
      if (data.filename) setActiveFilename(data.filename);
      if (data.title) setResumeTitle(data.title);
      await fetchSavedProfiles();
      showToast(`Saved ${data.title || data.filename || "resume"}!`);
    } catch (err) {
      showToast(formatApiError(err, "Save failed."));
    }
    setSaving(false);
  };

  const handleDownloadHtml = () => {
    if (!previewHtml || !profile) return;
    const base = (profile.personal.full_name || "resume")
      .toLowerCase()
      .replace(/[^a-z0-9]+/g, "_")
      .replace(/^_|_$/g, "");
    const blob = new Blob([previewHtml], { type: "text/html;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `${base || "resume"}_${template}.html`;
    a.click();
    URL.revokeObjectURL(url);
  };

  const handleExportPdf = async () => {
    if (!profile) return;
    setExportingPdf(true);
    try {
      const res = await authorizedFetch(`${API}/api/resume/export-pdf`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ profile, template_name: template }),
      });
      if (res.ok) {
        const data = await res.json();
        if (data.pdf_available && data.pdf_b64) {
          const bin = atob(data.pdf_b64);
          const bytes = new Uint8Array(bin.length);
          for (let i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);
          const blob = new Blob([bytes], { type: "application/pdf" });
          const url = URL.createObjectURL(blob);
          const a = document.createElement("a");
          a.href = url;
          a.download = `${(profile.personal.full_name || "resume").replace(/\s+/g, "_").toLowerCase()}_${template}.pdf`;
          a.click();
          URL.revokeObjectURL(url);
          setExportingPdf(false);
          showToast("PDF downloaded!");
          return;
        }
      }
    } catch {}
    setExportingPdf(false);
    // Browser Print -> Save as PDF fallback with native @page A4 CSS
    if (previewFrameRef.current?.contentWindow) {
      previewFrameRef.current.contentWindow.focus();
      previewFrameRef.current.contentWindow.print();
    } else if (previewHtml) {
      const w = window.open("", "_blank");
      if (w) {
        w.document.write(previewHtml);
        w.document.close();
        w.focus();
        w.print();
      }
    }
  };

  // ── AI Summary & STAR Bullet Handlers ───────────────────────────────────
  const handleGenerateSummary = async () => {
    if (!profile) return;
    setGenSummaryLoading(true);
    setSummarySuggestion("");
    try {
      const res = await authorizedFetch(`${API}/api/resume/summary`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ profile, target_role: targetRole.trim() }),
      });
      const data = await res.json();
      if (res.ok && data.summary) {
        setSummarySuggestion(data.summary);
      } else {
        showToast("AI summary generation failed.");
      }
    } catch {
      showToast("Backend unreachable.");
    }
    setGenSummaryLoading(false);
  };

  const handleStarRewriteExp = async (expIdx: number, bIdx: number) => {
    if (!profile) return;
    const orig = profile.experience[expIdx]?.bullets[bIdx];
    if (!orig?.trim()) return;
    const key = `exp-${expIdx}-${bIdx}`;
    setStarBusyKey(key);
    try {
      const roleCtx = `${profile.experience[expIdx].title} at ${profile.experience[expIdx].company}`;
      const res = await authorizedFetch(`${API}/api/resume/star-bullet`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ bullet: orig, job_context: roleCtx }),
      });
      const data = await res.json();
      if (res.ok && data.bullet) {
        setProfile((prev) => {
          if (!prev) return prev;
          const next = structuredClone(prev);
          next.experience[expIdx].bullets[bIdx] = data.bullet;
          return next;
        });
        showToast("Bullet enhanced with STAR framework!");
      }
    } catch {}
    setStarBusyKey("");
  };

  const handleStarRewriteProj = async (pIdx: number, bIdx: number) => {
    if (!profile) return;
    const orig = profile.projects[pIdx]?.bullets[bIdx];
    if (!orig?.trim()) return;
    const key = `proj-${pIdx}-${bIdx}`;
    setStarBusyKey(key);
    try {
      const ctx = `Project: ${profile.projects[pIdx].name}`;
      const res = await authorizedFetch(`${API}/api/resume/star-bullet`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ bullet: orig, job_context: ctx }),
      });
      const data = await res.json();
      if (res.ok && data.bullet) {
        setProfile((prev) => {
          if (!prev) return prev;
          const next = structuredClone(prev);
          next.projects[pIdx].bullets[bIdx] = data.bullet;
          return next;
        });
        showToast("Project bullet enhanced with STAR!");
      }
    } catch {}
    setStarBusyKey("");
  };

  // ── ATS Analyzer Handlers ───────────────────────────────────────────────
  const handleRunATS = async () => {
    if (!profile || !jdText.trim()) return;
    setAtsLoading(true);
    setAtsResult(null);
    try {
      const res = await authorizedFetch(`${API}/api/resume/ats-analyze`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ profile, job_description: jdText.trim() }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || "ATS analysis failed.");
      setAtsResult(data);
    } catch (err) {
      setAtsResult({
        score: 0,
        matching_keywords: [],
        missing_keywords: [],
        weak_bullets: [],
        strengths: [],
        recommendations: [],
        error: formatApiError(err, "ATS analysis failed."),
      });
    }
    setAtsLoading(false);
  };

  const handleAddSkillsFromATS = (keywords: string[]) => {
    if (!profile || keywords.length === 0) return;
    const existing = new Set(profile.skills.map((s) => s.name.toLowerCase()));
    const toAdd: SkillItem[] = [];
    for (const kw of keywords) {
      const clean = kw.trim();
      if (clean && !existing.has(clean.toLowerCase())) {
        existing.add(clean.toLowerCase());
        toAdd.push({ name: clean, category: "Other", proficiency: 75 });
      }
    }
    if (toAdd.length === 0) {
      showToast("All selected skills are already in your profile.");
      return;
    }
    setProfile((p) => (p ? { ...p, skills: [...p.skills, ...toAdd] } : p));
    showToast(`Added ${toAdd.length} missing keyword(s) to Skills!`);
  };

  // ── Profile Section Status Computation (mirroring CLI get_profile_status) ─
  const sectionStatuses = profile
    ? [
        { key: "personal" as SectionKey, label: "Personal", ok: Boolean(profile.personal.full_name.trim()), detail: profile.personal.full_name || "Required", icon: <User size={14} /> },
        { key: "summary" as SectionKey, label: "Summary", ok: Boolean(profile.summary.trim()), detail: profile.summary ? `${profile.summary.trim().split(/\s+/).length}w` : "Empty", icon: <FileText size={14} /> },
        { key: "experience" as SectionKey, label: "Experience", ok: profile.experience.length + profile.internships.length > 0, detail: `${profile.experience.length + profile.internships.length}`, icon: <Briefcase size={14} /> },
        { key: "projects" as SectionKey, label: "Projects", ok: profile.projects.length > 0, detail: `${profile.projects.length}`, icon: <FolderGit2 size={14} /> },
        { key: "education" as SectionKey, label: "Education", ok: profile.education.length > 0, detail: `${profile.education.length}`, icon: <GraduationCap size={14} /> },
        { key: "skills" as SectionKey, label: "Skills", ok: profile.skills.length > 0, detail: `${profile.skills.length}`, icon: <Cpu size={14} /> },
        { key: "certifications" as SectionKey, label: "Certs", ok: profile.certifications.length > 0, detail: `${profile.certifications.length}`, icon: <Award size={14} /> },
        {
          key: "extras" as SectionKey,
          label: "Extras",
          ok: profile.achievements.length + profile.strengths.length + profile.courses.length + profile.volunteer.length > 0,
          detail: `${profile.achievements.length + profile.strengths.length + profile.courses.length + profile.volunteer.length}`,
          icon: <Layers size={14} />,
        },
      ]
    : [];

  // ═════════════════════════════════════════════════════════════════════════
  // RENDER: ONBOARDING HUB (No active profile selected)
  // ═════════════════════════════════════════════════════════════════════════
  if (!profile) {
    return (
      <div className="min-h-screen bg-[#070709] text-white selection:bg-sky-400/20">
        <div className="sticky top-0 z-40">
          <Navbar variant="dark" />
        </div>

        {/* Hero */}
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
              className="inline-flex items-center gap-2 px-3.5 py-1.5 rounded-full border border-sky-400/25 bg-sky-400/10 text-[11px] font-mono uppercase tracking-[0.14em] text-sky-300 mb-6"
            >
              <FileUser size={13} /> Feature 09 · Resume Engine
            </motion.div>

            <motion.h1
              initial={{ opacity: 0, y: 18 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ duration: 0.6, delay: 0.06, ease: EASE }}
              className="text-4xl sm:text-5xl md:text-6xl font-light tracking-tight leading-[1.06] text-white"
            >
              Craft ATS-beating resumes.{" "}
              <span className="text-white/50">Scored &amp; styled live.</span>
            </motion.h1>

            <motion.p
              initial={{ opacity: 0, y: 14 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ duration: 0.6, delay: 0.14, ease: EASE }}
              className="text-sm sm:text-base text-neutral-400 max-w-2xl mx-auto mt-4 font-light leading-relaxed"
            >
              Dump raw career notes or import your LinkedIn PDF. Edit every section with{" "}
              <span className="text-sky-400 font-medium">STAR bullet rewriting</span>, switch between
              3 crisp A4 templates in real time, and benchmark against any job description.
            </motion.p>
          </div>
        </section>

        {/* 4 Onboarding Cards */}
        <main className="max-w-5xl mx-auto px-4 sm:px-8 py-10 space-y-6">
          {hubError && (
            <div className="rounded-xl border border-rose-500/25 bg-rose-500/10 px-4 py-3 text-xs text-rose-300 flex items-center gap-2">
              <AlertTriangle size={14} /> {hubError}
            </div>
          )}

          <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
            {/* Option 1: AI Brain Dump */}
            <motion.div
              initial={{ opacity: 0, y: 14 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ duration: 0.4, ease: EASE }}
              className="relative rounded-2xl border border-white/[0.08] bg-[#0B0B0E]/90 p-6 space-y-4 overflow-hidden"
            >
              <div className="absolute top-0 left-0 right-0 h-px bg-gradient-to-r from-transparent via-sky-400/50 to-transparent" />
              <div className="flex items-center justify-between gap-2">
                <div className="flex items-center gap-2.5">
                  <div className="w-9 h-9 rounded-xl border border-sky-400/30 bg-sky-400/10 text-sky-400 flex items-center justify-center">
                    <Brain size={17} />
                  </div>
                  <div>
                    <h2 className="text-sm font-semibold text-white">1. AI Brain Dump</h2>
                    <p className="text-[11px] text-neutral-400">Paste messy bio, old resume, or career notes</p>
                  </div>
                </div>
                <button
                  type="button"
                  onClick={handleLoadDemo}
                  className="text-[11px] font-medium text-sky-400 hover:text-sky-300 border border-sky-400/25 bg-sky-400/10 rounded-full px-3 py-1 transition-colors"
                >
                  ✨ Load Sample Demo
                </button>
              </div>

              <textarea
                rows={7}
                value={brainText}
                onChange={(e) => setBrainText(e.target.value)}
                placeholder="Paste everything here — past jobs, college projects, GitHub links, skills, certifications, hackathons… ALOA extracts and formats every section automatically."
                className="aloa-inner-scroll w-full rounded-xl border border-white/10 bg-[#070709] p-3.5 text-xs text-white placeholder:text-neutral-600 focus:border-sky-400/50 focus:outline-none leading-relaxed"
              />

              <button
                type="button"
                onClick={handleBrainDump}
                disabled={!brainText.trim() || brainLoading}
                className="w-full flex items-center justify-center gap-2 rounded-xl bg-white text-black hover:bg-neutral-200 disabled:opacity-45 py-3 text-xs sm:text-sm font-semibold transition-colors"
              >
                {brainLoading ? (
                  <>
                    <Loader2 size={15} className="animate-spin" />
                    <span>Extracting structured profile…</span>
                  </>
                ) : (
                  <>
                    <Sparkles size={15} />
                    <span>Extract &amp; Open Resume Studio →</span>
                  </>
                )}
              </button>
            </motion.div>

            {/* Right Stack: LinkedIn PDF + Load Saved + Blank */}
            <div className="space-y-4">
              {/* Option 2: LinkedIn PDF */}
              <div className="rounded-2xl border border-white/[0.08] bg-[#0B0B0E]/90 p-5 space-y-3">
                <div className="flex items-center justify-between gap-2">
                  <div className="flex items-center gap-2.5">
                    <div className="w-9 h-9 rounded-xl border border-violet-400/30 bg-violet-400/10 text-violet-300 flex items-center justify-center">
                      <FileUp size={17} />
                    </div>
                    <div>
                      <h2 className="text-sm font-semibold text-white">2. Import LinkedIn / Resume PDF</h2>
                      <p className="text-[11px] text-neutral-400">Extracts text via PyPDF2/pdfminer → AI structures it</p>
                    </div>
                  </div>
                  <button
                    type="button"
                    onClick={() => setShowPdfGuide((s) => !s)}
                    className="inline-flex items-center gap-1 text-[11px] text-neutral-400 hover:text-white"
                  >
                    <HelpCircle size={12} /> Guide
                  </button>
                </div>

                {showPdfGuide && (
                  <div className="rounded-xl border border-white/[0.07] bg-black/50 p-3 text-[11px] text-neutral-400 space-y-1">
                    <div>1. Open your LinkedIn Profile page.</div>
                    <div>2. Click <strong className="text-neutral-200">Resources</strong> → <strong className="text-neutral-200">Save to PDF</strong>.</div>
                    <div>3. Drop or choose that PDF below.</div>
                  </div>
                )}

                <input
                  ref={pdfInputRef}
                  type="file"
                  accept="application/pdf,.pdf"
                  className="hidden"
                  onChange={(e) => {
                    const files = e.target.files;
                    void handlePdfUpload(files);
                    e.target.value = "";
                  }}
                />
                <button
                  type="button"
                  onClick={() => !pdfLoading && pdfInputRef.current?.click()}
                  disabled={pdfLoading}
                  className="w-full flex items-center justify-center gap-2 rounded-xl border border-dashed border-white/15 hover:border-violet-400/50 bg-white/[0.02] hover:bg-violet-400/[0.05] py-3.5 text-xs font-medium text-neutral-200 transition-colors"
                >
                  {pdfLoading ? (
                    <>
                      <Loader2 size={15} className="animate-spin text-violet-300" />
                      <span>Parsing PDF &amp; building profile…</span>
                    </>
                  ) : (
                    <>
                      <FileUp size={15} className="text-violet-300" />
                      <span>Choose PDF File to Import</span>
                    </>
                  )}
                </button>
              </div>

              {/* Option 3: Saved Resumes Library */}
              <div className="rounded-2xl border border-white/[0.08] bg-[#0B0B0E]/90 p-5 space-y-3">
                <div className="flex items-center justify-between gap-2">
                  <div className="flex items-center gap-2.5">
                    <div className="w-9 h-9 rounded-xl border border-emerald-400/30 bg-emerald-400/10 text-emerald-400 flex items-center justify-center">
                      <FolderOpen size={17} />
                    </div>
                    <div>
                      <h2 className="text-sm font-semibold text-white">3. Saved Resumes Library</h2>
                      <p className="text-[11px] text-neutral-400">Stored privately in your Supabase library across devices</p>
                    </div>
                  </div>
                  <button
                    type="button"
                    onClick={() => void fetchSavedProfiles()}
                    disabled={profilesLoading}
                    className="inline-flex items-center gap-1 text-[11px] text-neutral-400 hover:text-white transition-colors"
                  >
                    <RefreshCw size={11} className={profilesLoading ? "animate-spin" : ""} />
                    <span>Refresh</span>
                  </button>
                </div>

                {profilesError && (
                  <div className="text-xs text-rose-300 bg-rose-500/10 border border-rose-500/20 rounded-lg px-3 py-2">
                    {profilesError}
                  </div>
                )}

                {profilesLoading ? (
                  <div className="text-xs text-neutral-500 py-2">Checking saved resumes…</div>
                ) : savedRecords.length === 0 && savedProfiles.length === 0 ? (
                  <div className="text-xs text-neutral-500 py-2">
                    No saved resumes yet. Create or import a resume above and save it to your account.
                  </div>
                ) : (
                  <div className="space-y-2 max-h-60 overflow-y-auto pr-1 aloa-inner-scroll" data-lenis-prevent>
                    {(savedRecords.length > 0
                      ? savedRecords
                      : savedProfiles.map(
                          (slug): SavedResumeMeta => ({
                            id: slug,
                            title: slug,
                            slug,
                            full_name: "",
                            target_title: "",
                            template_name: "ats_classic",
                            updated_at: "",
                          })
                        )
                    ).map((rec) => (
                      <div
                        key={rec.id || rec.slug}
                        className="flex flex-wrap sm:flex-nowrap items-center justify-between gap-2 rounded-xl border border-white/10 bg-white/[0.025] px-3 py-2.5"
                      >
                        <button
                          type="button"
                          onClick={() => void handleLoadSaved(rec.id || rec.slug)}
                          className="min-w-0 flex-1 text-left group"
                        >
                          <div className="flex items-center gap-2">
                            <FileText size={13} className="text-emerald-400 shrink-0" />
                            <span className="text-xs font-medium text-white group-hover:text-sky-300 truncate transition-colors">
                              {rec.title || rec.slug}
                            </span>
                            <span className="text-[10px] font-mono px-1.5 py-0.5 rounded bg-white/[0.05] text-neutral-400 shrink-0">
                              {rec.template_name || "ats_classic"}
                            </span>
                          </div>
                          {rec.updated_at && (
                            <div className="text-[10px] text-neutral-500 mt-0.5 pl-5">
                              Updated {new Date(rec.updated_at).toLocaleDateString()}
                            </div>
                          )}
                        </button>

                        <div className="flex items-center gap-1.5 shrink-0">
                          <button
                            type="button"
                            onClick={() => void handleLoadSaved(rec.id || rec.slug)}
                            className="rounded-lg border border-white/10 hover:border-sky-400/40 bg-white/[0.04] px-2.5 py-1 text-[11px] text-neutral-200 hover:text-white"
                          >
                            Edit
                          </button>
                          {rec.id && rec.id !== rec.slug && (
                            <button
                              type="button"
                              disabled={radarSyncBusyId === rec.id}
                              onClick={() => void handleSelectForRadar(rec.id, rec.title)}
                              title="Use this resume for ALOA Radar personalization"
                              className="inline-flex items-center gap-1 rounded-lg border border-sky-400/25 bg-sky-400/10 hover:bg-sky-400/20 px-2.5 py-1 text-[11px] text-sky-300"
                            >
                              {radarSyncBusyId === rec.id ? <Loader2 size={11} className="animate-spin" /> : <Radar size={11} />}
                              <span>Radar</span>
                            </button>
                          )}
                          {confirmDeleteId === (rec.id || rec.slug) ? (
                            <>
                              <button
                                type="button"
                                disabled={deletingId === (rec.id || rec.slug)}
                                onClick={() => void handleDeleteSaved(rec.id || rec.slug)}
                                className="rounded-lg border border-rose-500/35 bg-rose-500/15 px-2 py-1 text-[11px] text-rose-300"
                              >
                                {deletingId === (rec.id || rec.slug) ? "Deleting…" : "Confirm"}
                              </button>
                              <button
                                type="button"
                                onClick={() => setConfirmDeleteId(null)}
                                className="text-[11px] text-neutral-500 hover:text-neutral-300 px-1"
                              >
                                Cancel
                              </button>
                            </>
                          ) : (
                            <button
                              type="button"
                              onClick={() => setConfirmDeleteId(rec.id || rec.slug)}
                              title="Delete saved resume"
                              className="rounded-lg border border-white/10 hover:border-rose-500/30 p-1.5 text-neutral-400 hover:text-rose-300 transition-colors"
                            >
                              <Trash2 size={12} />
                            </button>
                          )}
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </div>

              {/* Option 4: Start Blank */}
              <button
                type="button"
                onClick={handleStartBlank}
                className="w-full flex items-center justify-between rounded-2xl border border-white/[0.08] bg-[#0B0B0E]/90 hover:border-white/25 p-5 text-left transition-colors"
              >
                <div className="flex items-center gap-2.5">
                  <div className="w-9 h-9 rounded-xl border border-white/10 bg-white/[0.04] text-white flex items-center justify-center">
                    <PenTool size={16} />
                  </div>
                  <div>
                    <div className="text-sm font-semibold text-white">4. Start from Scratch (Manual Entry)</div>
                    <div className="text-[11px] text-neutral-400">Interactive section builder with real-time A4 preview</div>
                  </div>
                </div>
                <span className="text-xs font-medium text-neutral-300">Open →</span>
              </button>
            </div>
          </div>
        </main>

        <Footer />
      </div>
    );
  }

  // ═════════════════════════════════════════════════════════════════════════
  // RENDER: ACTIVE RESUME STUDIO (Dual-Pane Editor + Live Preview + ATS)
  // ═════════════════════════════════════════════════════════════════════════
  return (
    <div className="min-h-screen bg-[#070709] text-white selection:bg-sky-400/20 flex flex-col">
      <div className="sticky top-0 z-40">
        <Navbar variant="dark" />
      </div>

      {/* Studio Top Bar */}
      <div className="sticky top-[68px] z-30 border-b border-white/[0.07] bg-[#09090D]/90 backdrop-blur-xl px-4 sm:px-6 py-3">
        <div className="max-w-[1480px] mx-auto flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-3 min-w-0">
            <button
              type="button"
              onClick={() => setProfile(null)}
              className="inline-flex items-center gap-1.5 rounded-lg border border-white/10 bg-white/[0.03] hover:bg-white/[0.07] px-2.5 py-1.5 text-xs text-neutral-300 transition-colors"
            >
              <ArrowLeft size={13} /> Profiles
            </button>
            <div className="min-w-0">
              <div className="text-sm font-semibold text-white truncate">
                {profile.personal.full_name || "Untitled Resume"}
              </div>
              <div className="text-[11px] text-neutral-500 truncate">
                {activeFilename || "Unsaved draft"}
              </div>
            </div>
          </div>

          {/* Studio Mode Switcher */}
          <div className="inline-flex rounded-xl border border-white/10 bg-black/60 p-1 text-xs">
            {(
              [
                { id: "editor", label: "Builder & Live Preview", icon: <PenTool size={13} /> },
                { id: "ats", label: "ATS Score Analyzer", icon: <BarChart3 size={13} /> },
                { id: "json", label: "JSON", icon: <Code2 size={13} /> },
              ] as const
            ).map((tab) => {
              const active = studioTab === tab.id;
              return (
                <button
                  key={tab.id}
                  type="button"
                  onClick={() => setStudioTab(tab.id)}
                  className={`relative inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 font-medium transition-colors ${
                    active ? "text-black" : "text-neutral-400 hover:text-white"
                  }`}
                >
                  {active && (
                    <motion.span
                      layoutId="resumeStudioTab"
                      transition={{ type: "spring", stiffness: 360, damping: 30 }}
                      className="absolute inset-0 rounded-lg bg-white"
                    />
                  )}
                  <span className="relative z-10 flex items-center gap-1.5">
                    {tab.icon}
                    <span>{tab.label}</span>
                  </span>
                </button>
              );
            })}
          </div>

          {/* Save / Download / Export PDF */}
          <div className="flex flex-wrap items-center gap-2">
            {saveBanner && (
              <span className="text-[11px] font-medium text-emerald-400 bg-emerald-500/10 border border-emerald-500/25 rounded-full px-2.5 py-1">
                {saveBanner}
              </span>
            )}
            <input
              type="text"
              value={resumeTitle}
              onChange={(e) => setResumeTitle(e.target.value)}
              placeholder="Resume title..."
              className="w-36 sm:w-44 rounded-lg border border-white/10 bg-white/[0.04] px-2.5 py-1.5 text-xs text-white placeholder:text-neutral-500 focus:border-sky-400/50 focus:outline-none"
            />
            {activeResumeId && (
              <button
                type="button"
                onClick={() => void handleSelectForRadar(activeResumeId, resumeTitle)}
                disabled={radarSyncBusyId === activeResumeId}
                title="Select this resume for ALOA Radar personalization"
                className="inline-flex items-center gap-1.5 rounded-lg border border-sky-400/25 bg-sky-400/10 hover:bg-sky-400/20 px-3 py-1.5 text-xs font-medium text-sky-300 transition-colors"
              >
                {radarSyncBusyId === activeResumeId ? <Loader2 size={13} className="animate-spin" /> : <Radar size={13} />}
                <span>Use in Radar</span>
              </button>
            )}
            <button
              type="button"
              onClick={handleSaveProfile}
              disabled={saving}
              className="inline-flex items-center gap-1.5 rounded-lg border border-white/15 bg-white/[0.04] hover:bg-white/[0.09] px-3 py-1.5 text-xs font-medium text-white transition-colors"
            >
              {saving ? <Loader2 size={13} className="animate-spin" /> : <Save size={13} />}
              <span>Save Resume</span>
            </button>
            <button
              type="button"
              onClick={handleDownloadHtml}
              disabled={!previewHtml}
              className="inline-flex items-center gap-1.5 rounded-lg border border-white/15 bg-white/[0.04] hover:bg-white/[0.09] px-3 py-1.5 text-xs font-medium text-neutral-200 transition-colors"
            >
              <Download size={13} />
              <span>HTML</span>
            </button>
            <button
              type="button"
              onClick={handleExportPdf}
              disabled={exportingPdf || !previewHtml}
              className="inline-flex items-center gap-1.5 rounded-lg bg-sky-400 text-black hover:bg-sky-300 px-3.5 py-1.5 text-xs font-bold transition-colors"
            >
              {exportingPdf ? <Loader2 size={13} className="animate-spin" /> : <Printer size={13} />}
              <span>Save PDF / Print</span>
            </button>
          </div>
        </div>
      </div>

      {/* ══════════════════════════════════════════════════════════════════ */}
      {/* TAB 1: SPLIT-SCREEN BUILDER + LIVE PAPER PREVIEW                   */}
      {/* ══════════════════════════════════════════════════════════════════ */}
      {studioTab === "editor" && (
        <div className="flex-1 max-w-[1480px] w-full mx-auto px-4 sm:px-6 py-6 grid grid-cols-1 xl:grid-cols-[1.05fr_0.95fr] gap-6 items-start">
          {/* LEFT: Section Nav + Editor Form */}
          <div className="space-y-4">
            {/* Section Pills Checklist */}
            <div className="grid grid-cols-4 sm:grid-cols-8 gap-1.5 rounded-2xl border border-white/[0.08] bg-[#0B0B0E] p-2">
              {sectionStatuses.map((st) => {
                const active = section === st.key;
                return (
                  <button
                    key={st.key}
                    type="button"
                    onClick={() => setSection(st.key)}
                    className={`flex flex-col items-center gap-1 rounded-xl px-2 py-2 text-[11px] font-medium transition-colors ${
                      active
                        ? "bg-white text-black"
                        : "text-neutral-400 hover:bg-white/[0.04] hover:text-white"
                    }`}
                  >
                    <div className="flex items-center gap-1">
                      {st.icon}
                      <span
                        className={`w-1.5 h-1.5 rounded-full ${
                          st.ok ? (active ? "bg-emerald-600" : "bg-emerald-400") : "bg-neutral-600"
                        }`}
                      />
                    </div>
                    <span className="truncate max-w-full">{st.label}</span>
                  </button>
                );
              })}
            </div>

            {/* Editor Surface */}
            <div className="rounded-2xl border border-white/[0.08] bg-[#0B0B0E] p-5 sm:p-6 space-y-5">
              {/* SECTION 1: PERSONAL */}
              {section === "personal" && (
                <div className="space-y-4">
                  <h3 className="text-sm font-semibold text-white">Personal &amp; Contact Information</h3>
                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-3.5">
                    <Field
                      label="Full Name"
                      value={profile.personal.full_name}
                      onChange={(v) => setProfile({ ...profile, personal: { ...profile.personal, full_name: v } })}
                      placeholder="Aarav Mehta"
                    />
                    <Field
                      label="Professional Title"
                      value={profile.personal.title}
                      onChange={(v) => setProfile({ ...profile, personal: { ...profile.personal, title: v } })}
                      placeholder="Senior Software Engineer"
                    />
                    <Field
                      label="Email"
                      value={profile.personal.email}
                      onChange={(v) => setProfile({ ...profile, personal: { ...profile.personal, email: v } })}
                      placeholder="name@example.com"
                    />
                    <Field
                      label="Phone"
                      value={profile.personal.phone}
                      onChange={(v) => setProfile({ ...profile, personal: { ...profile.personal, phone: v } })}
                      placeholder="+91 98765 43210"
                    />
                    <Field
                      label="Location"
                      value={profile.personal.location}
                      onChange={(v) => setProfile({ ...profile, personal: { ...profile.personal, location: v } })}
                      placeholder="Bengaluru, India"
                    />
                    <Field
                      label="LinkedIn URL or Username"
                      value={profile.personal.linkedin}
                      onChange={(v) => setProfile({ ...profile, personal: { ...profile.personal, linkedin: v } })}
                      placeholder="https://linkedin.com/in/username"
                    />
                    <Field
                      label="GitHub URL or Username"
                      value={profile.personal.github}
                      onChange={(v) => setProfile({ ...profile, personal: { ...profile.personal, github: v } })}
                      placeholder="username"
                    />
                    <Field
                      label="Portfolio / Website"
                      value={profile.personal.portfolio}
                      onChange={(v) => setProfile({ ...profile, personal: { ...profile.personal, portfolio: v } })}
                      placeholder="https://portfolio.dev"
                    />
                  </div>
                </div>
              )}

              {/* SECTION 2: SUMMARY */}
              {section === "summary" && (
                <div className="space-y-4">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <h3 className="text-sm font-semibold text-white">Professional Summary</h3>
                    <div className="flex items-center gap-2">
                      <input
                        type="text"
                        value={targetRole}
                        onChange={(e) => setTargetRole(e.target.value)}
                        placeholder="Target role (optional)…"
                        className="rounded-lg border border-white/10 bg-[#070709] px-2.5 py-1 text-xs text-white placeholder:text-neutral-600 focus:outline-none w-44"
                      />
                      <button
                        type="button"
                        onClick={handleGenerateSummary}
                        disabled={genSummaryLoading}
                        className="inline-flex items-center gap-1.5 rounded-lg bg-sky-400/15 border border-sky-400/30 text-sky-300 hover:bg-sky-400/25 px-3 py-1 text-xs font-medium transition-colors"
                      >
                        {genSummaryLoading ? <Loader2 size={12} className="animate-spin" /> : <Sparkles size={12} />}
                        <span>AI Generate</span>
                      </button>
                    </div>
                  </div>

                  {summarySuggestion && (
                    <div className="rounded-xl border border-sky-400/30 bg-sky-400/[0.06] p-3.5 space-y-2.5">
                      <div className="text-[11px] font-mono text-sky-300">AI Suggested Summary</div>
                      <p className="text-xs text-neutral-200 leading-relaxed">{summarySuggestion}</p>
                      <div className="flex gap-2">
                        <button
                          type="button"
                          onClick={() => {
                            setProfile({ ...profile, summary: summarySuggestion });
                            setSummarySuggestion("");
                          }}
                          className="rounded-lg bg-sky-400 text-black px-3 py-1 text-xs font-semibold"
                        >
                          Use This Summary
                        </button>
                        <button
                          type="button"
                          onClick={() => setSummarySuggestion("")}
                          className="rounded-lg border border-white/10 px-3 py-1 text-xs text-neutral-400"
                        >
                          Discard
                        </button>
                      </div>
                    </div>
                  )}

                  <textarea
                    rows={5}
                    value={profile.summary}
                    onChange={(e) => setProfile({ ...profile, summary: e.target.value })}
                    placeholder="Concise 2–4 sentence career pitch highlighting years of experience and top impact…"
                    className="w-full rounded-xl border border-white/10 bg-[#070709] p-3.5 text-xs text-white leading-relaxed focus:border-sky-400/50 focus:outline-none"
                  />
                </div>
              )}

              {/* SECTION 3: EXPERIENCE + INLINE STAR REWRITER */}
              {section === "experience" && (
                <div className="space-y-4">
                  <div className="flex items-center justify-between">
                    <h3 className="text-sm font-semibold text-white">Work Experience</h3>
                    <button
                      type="button"
                      onClick={() =>
                        setProfile({
                          ...profile,
                          experience: [
                            ...profile.experience,
                            { title: "", company: "", location: "", start_date: "", end_date: "Present", bullets: [""] },
                          ],
                        })
                      }
                      className="inline-flex items-center gap-1.5 rounded-lg bg-white text-black px-3 py-1.5 text-xs font-semibold hover:bg-neutral-200"
                    >
                      <Plus size={13} /> Add Job
                    </button>
                  </div>

                  {profile.experience.length === 0 && (
                    <div className="text-xs text-neutral-500 py-4 text-center border border-dashed border-white/10 rounded-xl">
                      No roles added yet. Click &ldquo;Add Job&rdquo; to enter work experience.
                    </div>
                  )}

                  {profile.experience.map((exp, idx) => (
                    <div key={idx} className="rounded-xl border border-white/10 bg-[#070709] p-4 space-y-3">
                      <div className="flex items-center justify-between">
                        <span className="text-xs font-mono text-sky-400">Role #{idx + 1}</span>
                        <button
                          type="button"
                          onClick={() =>
                            setProfile({
                              ...profile,
                              experience: profile.experience.filter((_, i) => i !== idx),
                            })
                          }
                          className="text-rose-400 hover:text-rose-300 text-xs inline-flex items-center gap-1"
                        >
                          <Trash2 size={12} /> Remove
                        </button>
                      </div>

                      <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                        <Field
                          label="Job Title"
                          value={exp.title}
                          onChange={(v) => {
                            const next = structuredClone(profile.experience);
                            next[idx].title = v;
                            setProfile({ ...profile, experience: next });
                          }}
                        />
                        <Field
                          label="Company"
                          value={exp.company}
                          onChange={(v) => {
                            const next = structuredClone(profile.experience);
                            next[idx].company = v;
                            setProfile({ ...profile, experience: next });
                          }}
                        />
                        <Field
                          label="Location"
                          value={exp.location}
                          onChange={(v) => {
                            const next = structuredClone(profile.experience);
                            next[idx].location = v;
                            setProfile({ ...profile, experience: next });
                          }}
                        />
                        <div className="grid grid-cols-2 gap-2">
                          <Field
                            label="Start"
                            value={exp.start_date}
                            onChange={(v) => {
                              const next = structuredClone(profile.experience);
                              next[idx].start_date = v;
                              setProfile({ ...profile, experience: next });
                            }}
                          />
                          <Field
                            label="End"
                            value={exp.end_date}
                            onChange={(v) => {
                              const next = structuredClone(profile.experience);
                              next[idx].end_date = v;
                              setProfile({ ...profile, experience: next });
                            }}
                          />
                        </div>
                      </div>

                      <div className="space-y-2 pt-1">
                        <div className="flex items-center justify-between">
                          <span className="text-[10px] font-mono uppercase tracking-wider text-neutral-500">
                            Impact Bullets (click ✨ to STAR-rewrite with AI)
                          </span>
                          <button
                            type="button"
                            onClick={() => {
                              const next = structuredClone(profile.experience);
                              next[idx].bullets.push("");
                              setProfile({ ...profile, experience: next });
                            }}
                            className="text-[11px] text-sky-400 hover:underline"
                          >
                            + Add Bullet
                          </button>
                        </div>

                        {exp.bullets.map((b, bIdx) => {
                          const busy = starBusyKey === `exp-${idx}-${bIdx}`;
                          return (
                            <div key={bIdx} className="flex gap-2 items-center">
                              <input
                                type="text"
                                value={b}
                                onChange={(e) => {
                                  const next = structuredClone(profile.experience);
                                  next[idx].bullets[bIdx] = e.target.value;
                                  setProfile({ ...profile, experience: next });
                                }}
                                placeholder="Built service cutting latency by 40%…"
                                className="flex-1 rounded-lg border border-white/10 bg-black/70 px-3 py-1.5 text-xs text-white focus:border-sky-400/50 focus:outline-none"
                              />
                              <button
                                type="button"
                                onClick={() => handleStarRewriteExp(idx, bIdx)}
                                disabled={!b.trim() || busy}
                                title="Rewrite using STAR framework with AI"
                                className="rounded-lg border border-violet-400/30 bg-violet-400/10 hover:bg-violet-400/20 text-violet-300 px-2.5 py-1.5 text-[11px] font-medium shrink-0 disabled:opacity-40"
                              >
                                {busy ? <Loader2 size={12} className="animate-spin" /> : <Wand2 size={12} />}
                              </button>
                              <button
                                type="button"
                                onClick={() => {
                                  const next = structuredClone(profile.experience);
                                  next[idx].bullets.splice(bIdx, 1);
                                  setProfile({ ...profile, experience: next });
                                }}
                                className="text-neutral-500 hover:text-rose-400 p-1"
                              >
                                <Trash2 size={12} />
                              </button>
                            </div>
                          );
                        })}
                      </div>
                    </div>
                  ))}

                  {/* Internships Subsection */}
                  <div className="pt-4 border-t border-white/[0.06] space-y-3">
                    <div className="flex items-center justify-between">
                      <h4 className="text-xs font-semibold uppercase tracking-wider text-neutral-300">Internships</h4>
                      <button
                        type="button"
                        onClick={() =>
                          setProfile({
                            ...profile,
                            internships: [
                              ...profile.internships,
                              { title: "", company: "", location: "", start_date: "", end_date: "", bullets: [""] },
                            ],
                          })
                        }
                        className="inline-flex items-center gap-1 rounded-lg border border-white/15 bg-white/[0.04] hover:bg-white/[0.08] px-2.5 py-1 text-xs font-medium text-white"
                      >
                        <Plus size={12} /> Add Internship
                      </button>
                    </div>
                    {profile.internships.map((intern, idx) => (
                      <div key={idx} className="rounded-xl border border-white/10 bg-[#070709] p-4 space-y-3">
                        <div className="flex items-center justify-between">
                          <span className="text-xs font-mono text-emerald-400">Internship #{idx + 1}</span>
                          <button
                            type="button"
                            onClick={() =>
                              setProfile({
                                ...profile,
                                internships: profile.internships.filter((_, i) => i !== idx),
                              })
                            }
                            className="text-rose-400 hover:text-rose-300 text-xs inline-flex items-center gap-1"
                          >
                            <Trash2 size={12} /> Remove
                          </button>
                        </div>
                        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                          <Field
                            label="Role Title"
                            value={intern.title}
                            onChange={(v) => {
                              const next = structuredClone(profile.internships);
                              next[idx].title = v;
                              setProfile({ ...profile, internships: next });
                            }}
                          />
                          <Field
                            label="Company / Lab"
                            value={intern.company}
                            onChange={(v) => {
                              const next = structuredClone(profile.internships);
                              next[idx].company = v;
                              setProfile({ ...profile, internships: next });
                            }}
                          />
                          <Field
                            label="Location"
                            value={intern.location}
                            onChange={(v) => {
                              const next = structuredClone(profile.internships);
                              next[idx].location = v;
                              setProfile({ ...profile, internships: next });
                            }}
                          />
                          <div className="grid grid-cols-2 gap-2">
                            <Field
                              label="Start"
                              value={intern.start_date}
                              onChange={(v) => {
                                const next = structuredClone(profile.internships);
                                next[idx].start_date = v;
                                setProfile({ ...profile, internships: next });
                              }}
                            />
                            <Field
                              label="End"
                              value={intern.end_date}
                              onChange={(v) => {
                                const next = structuredClone(profile.internships);
                                next[idx].end_date = v;
                                setProfile({ ...profile, internships: next });
                              }}
                            />
                          </div>
                        </div>
                        <div className="space-y-1.5">
                          <div className="flex items-center justify-between">
                            <span className="text-[10px] font-mono uppercase tracking-wider text-neutral-500">
                              Highlights
                            </span>
                            <button
                              type="button"
                              onClick={() => {
                                const next = structuredClone(profile.internships);
                                next[idx].bullets.push("");
                                setProfile({ ...profile, internships: next });
                              }}
                              className="text-[11px] text-sky-400 hover:underline"
                            >
                              + Add Bullet
                            </button>
                          </div>
                          {intern.bullets.map((b, bIdx) => (
                            <div key={bIdx} className="flex gap-2 items-center">
                              <input
                                type="text"
                                value={b}
                                onChange={(e) => {
                                  const next = structuredClone(profile.internships);
                                  next[idx].bullets[bIdx] = e.target.value;
                                  setProfile({ ...profile, internships: next });
                                }}
                                placeholder="Implemented data pipeline..."
                                className="flex-1 rounded-lg border border-white/10 bg-black/70 px-3 py-1.5 text-xs text-white focus:border-sky-400/50 focus:outline-none"
                              />
                              <button
                                type="button"
                                onClick={() => {
                                  const next = structuredClone(profile.internships);
                                  next[idx].bullets.splice(bIdx, 1);
                                  setProfile({ ...profile, internships: next });
                                }}
                                className="text-neutral-500 hover:text-rose-400 p-1"
                              >
                                <Trash2 size={12} />
                              </button>
                            </div>
                          ))}
                        </div>
                      </div>
                    ))}
                  </div>
                </div>
              )}

              {/* SECTION 4: PROJECTS */}
              {section === "projects" && (
                <div className="space-y-4">
                  <div className="flex items-center justify-between">
                    <h3 className="text-sm font-semibold text-white">Projects</h3>
                    <button
                      type="button"
                      onClick={() =>
                        setProfile({
                          ...profile,
                          projects: [
                            ...profile.projects,
                            { name: "", technologies: [], date: "", link: "", bullets: [""] },
                          ],
                        })
                      }
                      className="inline-flex items-center gap-1.5 rounded-lg bg-white text-black px-3 py-1.5 text-xs font-semibold"
                    >
                      <Plus size={13} /> Add Project
                    </button>
                  </div>

                  {profile.projects.map((proj, pIdx) => (
                    <div key={pIdx} className="rounded-xl border border-white/10 bg-[#070709] p-4 space-y-3">
                      <div className="flex items-center justify-between">
                        <span className="text-xs font-mono text-sky-400">Project #{pIdx + 1}</span>
                        <button
                          type="button"
                          onClick={() =>
                            setProfile({
                              ...profile,
                              projects: profile.projects.filter((_, i) => i !== pIdx),
                            })
                          }
                          className="text-rose-400 text-xs inline-flex items-center gap-1"
                        >
                          <Trash2 size={12} /> Remove
                        </button>
                      </div>

                      <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                        <Field
                          label="Project Name"
                          value={proj.name}
                          onChange={(v) => {
                            const next = structuredClone(profile.projects);
                            next[pIdx].name = v;
                            setProfile({ ...profile, projects: next });
                          }}
                        />
                        <Field
                          label="Date"
                          value={proj.date}
                          onChange={(v) => {
                            const next = structuredClone(profile.projects);
                            next[pIdx].date = v;
                            setProfile({ ...profile, projects: next });
                          }}
                        />
                        <Field
                          label="Technologies (comma-separated)"
                          value={proj.technologies.join(", ")}
                          onChange={(v) => {
                            const next = structuredClone(profile.projects);
                            next[pIdx].technologies = v.split(",").map((x) => x.trim()).filter(Boolean);
                            setProfile({ ...profile, projects: next });
                          }}
                        />
                        <Field
                          label="Repo / Live Link"
                          value={proj.link}
                          onChange={(v) => {
                            const next = structuredClone(profile.projects);
                            next[pIdx].link = v;
                            setProfile({ ...profile, projects: next });
                          }}
                        />
                      </div>

                      <div className="space-y-2">
                        <div className="flex items-center justify-between">
                          <span className="text-[10px] font-mono uppercase text-neutral-500">Project Highlights</span>
                          <button
                            type="button"
                            onClick={() => {
                              const next = structuredClone(profile.projects);
                              next[pIdx].bullets.push("");
                              setProfile({ ...profile, projects: next });
                            }}
                            className="text-[11px] text-sky-400 hover:underline"
                          >
                            + Add Bullet
                          </button>
                        </div>
                        {proj.bullets.map((b, bIdx) => {
                          const busy = starBusyKey === `proj-${pIdx}-${bIdx}`;
                          return (
                            <div key={bIdx} className="flex gap-2 items-center">
                              <input
                                type="text"
                                value={b}
                                onChange={(e) => {
                                  const next = structuredClone(profile.projects);
                                  next[pIdx].bullets[bIdx] = e.target.value;
                                  setProfile({ ...profile, projects: next });
                                }}
                                className="flex-1 rounded-lg border border-white/10 bg-black/70 px-3 py-1.5 text-xs text-white focus:border-sky-400/50 focus:outline-none"
                              />
                              <button
                                type="button"
                                onClick={() => handleStarRewriteProj(pIdx, bIdx)}
                                disabled={!b.trim() || busy}
                                className="rounded-lg border border-violet-400/30 bg-violet-400/10 text-violet-300 px-2.5 py-1.5 text-[11px]"
                              >
                                {busy ? <Loader2 size={12} className="animate-spin" /> : <Wand2 size={12} />}
                              </button>
                              <button
                                type="button"
                                onClick={() => {
                                  const next = structuredClone(profile.projects);
                                  next[pIdx].bullets.splice(bIdx, 1);
                                  setProfile({ ...profile, projects: next });
                                }}
                                className="text-neutral-500 hover:text-rose-400 p-1"
                              >
                                <Trash2 size={12} />
                              </button>
                            </div>
                          );
                        })}
                      </div>
                    </div>
                  ))}
                </div>
              )}

              {/* SECTION 5: EDUCATION */}
              {section === "education" && (
                <div className="space-y-4">
                  <div className="flex items-center justify-between">
                    <h3 className="text-sm font-semibold text-white">Education</h3>
                    <button
                      type="button"
                      onClick={() =>
                        setProfile({
                          ...profile,
                          education: [
                            ...profile.education,
                            { degree: "", field: "", institution: "", location: "", start_date: "", end_date: "", gpa: "", coursework: [] },
                          ],
                        })
                      }
                      className="inline-flex items-center gap-1.5 rounded-lg bg-white text-black px-3 py-1.5 text-xs font-semibold"
                    >
                      <Plus size={13} /> Add Degree
                    </button>
                  </div>

                  {profile.education.map((edu, idx) => (
                    <div key={idx} className="rounded-xl border border-white/10 bg-[#070709] p-4 space-y-3">
                      <div className="flex justify-between items-center">
                        <span className="text-xs font-mono text-sky-400">Education #{idx + 1}</span>
                        <button
                          type="button"
                          onClick={() =>
                            setProfile({ ...profile, education: profile.education.filter((_, i) => i !== idx) })
                          }
                          className="text-rose-400 text-xs inline-flex items-center gap-1"
                        >
                          <Trash2 size={12} /> Remove
                        </button>
                      </div>
                      <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                        <Field label="Degree" value={edu.degree} onChange={(v) => { const n = structuredClone(profile.education); n[idx].degree = v; setProfile({ ...profile, education: n }); }} />
                        <Field label="Field of Study" value={edu.field} onChange={(v) => { const n = structuredClone(profile.education); n[idx].field = v; setProfile({ ...profile, education: n }); }} />
                        <Field label="Institution" value={edu.institution} onChange={(v) => { const n = structuredClone(profile.education); n[idx].institution = v; setProfile({ ...profile, education: n }); }} />
                        <Field label="Location" value={edu.location} onChange={(v) => { const n = structuredClone(profile.education); n[idx].location = v; setProfile({ ...profile, education: n }); }} />
                        <div className="grid grid-cols-2 gap-2">
                          <Field label="Start Year" value={edu.start_date} onChange={(v) => { const n = structuredClone(profile.education); n[idx].start_date = v; setProfile({ ...profile, education: n }); }} />
                          <Field label="End Year" value={edu.end_date} onChange={(v) => { const n = structuredClone(profile.education); n[idx].end_date = v; setProfile({ ...profile, education: n }); }} />
                        </div>
                        <Field label="GPA / CGPA" value={edu.gpa} onChange={(v) => { const n = structuredClone(profile.education); n[idx].gpa = v; setProfile({ ...profile, education: n }); }} />
                      </div>
                      <Field
                        label="Relevant Coursework (comma-separated)"
                        value={edu.coursework.join(", ")}
                        onChange={(v) => {
                          const n = structuredClone(profile.education);
                          n[idx].coursework = v.split(",").map((c) => c.trim()).filter(Boolean);
                          setProfile({ ...profile, education: n });
                        }}
                      />
                    </div>
                  ))}
                </div>
              )}

              {/* SECTION 6: SKILLS WITH PROFICIENCY BARS */}
              {section === "skills" && (
                <div className="space-y-4">
                  <div className="flex items-center justify-between">
                    <h3 className="text-sm font-semibold text-white">Skills &amp; Proficiency</h3>
                    {profile.skills.length > 0 && (
                      <button
                        type="button"
                        onClick={() => setProfile({ ...profile, skills: [] })}
                        className="text-xs text-rose-400 hover:underline"
                      >
                        Clear All
                      </button>
                    )}
                  </div>

                  {/* Bulk Add Bar matching CLI */}
                  <div className="rounded-xl border border-white/10 bg-[#070709] p-3.5 grid grid-cols-1 sm:grid-cols-[130px_1fr_95px_auto] gap-2.5 items-end">
                    <div>
                      <div className="text-[10px] font-mono uppercase text-neutral-500 mb-1">Category</div>
                      <select
                        value={newSkillCategory}
                        onChange={(e) => setNewSkillCategory(e.target.value)}
                        className="w-full rounded-lg border border-white/10 bg-black px-2.5 py-2 text-xs text-white focus:outline-none"
                      >
                        {["Languages", "Frameworks", "Databases", "Tools", "Soft Skills", "Other"].map((c) => (
                          <option key={c} value={c}>{c}</option>
                        ))}
                      </select>
                    </div>
                    <Field
                      label="Comma-separated Skills"
                      value={newSkillNames}
                      onChange={setNewSkillNames}
                      placeholder="Python, FastAPI, Docker"
                    />
                    <div>
                      <div className="text-[10px] font-mono uppercase text-neutral-500 mb-1">Level {newSkillProf}%</div>
                      <input
                        type="range"
                        min={20}
                        max={100}
                        step={5}
                        value={newSkillProf}
                        onChange={(e) => setNewSkillProf(Number(e.target.value))}
                        className="w-full accent-sky-400"
                      />
                    </div>
                    <button
                      type="button"
                      onClick={() => {
                        const additions = newSkillNames
                          .split(",")
                          .map((s) => s.trim())
                          .filter(Boolean)
                          .map((name) => ({ name, category: newSkillCategory, proficiency: newSkillProf }));
                        if (additions.length > 0) {
                          setProfile({ ...profile, skills: [...profile.skills, ...additions] });
                          setNewSkillNames("");
                        }
                      }}
                      className="rounded-lg bg-white text-black px-3.5 py-2 text-xs font-semibold hover:bg-neutral-200"
                    >
                      + Add
                    </button>
                  </div>

                  <div className="space-y-2">
                    {profile.skills.map((s, idx) => (
                      <div
                        key={`${s.name}-${idx}`}
                        className="flex items-center gap-3 rounded-lg border border-white/[0.07] bg-[#070709] px-3 py-2"
                      >
                        <span className="text-[10px] font-mono px-2 py-0.5 rounded bg-white/[0.06] text-neutral-300 shrink-0 w-24 text-center truncate">
                          {s.category}
                        </span>
                        <span className="text-xs font-medium text-white flex-1 truncate">{s.name}</span>
                        <div className="flex items-center gap-2 shrink-0">
                          <SlidersHorizontal size={11} className="text-neutral-500" />
                          <input
                            type="range"
                            min={10}
                            max={100}
                            step={5}
                            value={s.proficiency}
                            onChange={(e) => {
                              const next = structuredClone(profile.skills);
                              next[idx].proficiency = Number(e.target.value);
                              setProfile({ ...profile, skills: next });
                            }}
                            className="w-20 accent-sky-400"
                          />
                          <span className="text-[11px] font-mono text-sky-300 w-8 text-right">{s.proficiency}%</span>
                        </div>
                        <button
                          type="button"
                          onClick={() =>
                            setProfile({ ...profile, skills: profile.skills.filter((_, i) => i !== idx) })
                          }
                          className="text-neutral-500 hover:text-rose-400"
                        >
                          <Trash2 size={12} />
                        </button>
                      </div>
                    ))}
                  </div>
                </div>
              )}

              {/* SECTION 7: CERTIFICATIONS */}
              {section === "certifications" && (
                <div className="space-y-4">
                  <div className="flex items-center justify-between">
                    <h3 className="text-sm font-semibold text-white">Certifications</h3>
                    <button
                      type="button"
                      onClick={() =>
                        setProfile({
                          ...profile,
                          certifications: [
                            ...profile.certifications,
                            { name: "", issuer: "", date: "", link: "" },
                          ],
                        })
                      }
                      className="inline-flex items-center gap-1.5 rounded-lg bg-white text-black px-3 py-1.5 text-xs font-semibold"
                    >
                      <Plus size={13} /> Add Certification
                    </button>
                  </div>
                  {profile.certifications.map((cert, idx) => (
                    <div key={idx} className="rounded-xl border border-white/10 bg-[#070709] p-4 space-y-3">
                      <div className="flex justify-between">
                        <span className="text-xs font-mono text-sky-400">Cert #{idx + 1}</span>
                        <button
                          type="button"
                          onClick={() =>
                            setProfile({
                              ...profile,
                              certifications: profile.certifications.filter((_, i) => i !== idx),
                            })
                          }
                          className="text-rose-400 text-xs"
                        >
                          Remove
                        </button>
                      </div>
                      <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                        <Field label="Name" value={cert.name} onChange={(v) => { const n = structuredClone(profile.certifications); n[idx].name = v; setProfile({ ...profile, certifications: n }); }} />
                        <Field label="Issuer" value={cert.issuer} onChange={(v) => { const n = structuredClone(profile.certifications); n[idx].issuer = v; setProfile({ ...profile, certifications: n }); }} />
                        <Field label="Date" value={cert.date} onChange={(v) => { const n = structuredClone(profile.certifications); n[idx].date = v; setProfile({ ...profile, certifications: n }); }} />
                        <Field label="Credential URL" value={cert.link} onChange={(v) => { const n = structuredClone(profile.certifications); n[idx].link = v; setProfile({ ...profile, certifications: n }); }} />
                      </div>
                    </div>
                  ))}
                </div>
              )}

              {/* SECTION 8: EXTRAS (Achievements, Strengths, Courses, Volunteer) */}
              {section === "extras" && (
                <div className="space-y-6">
                  {/* Achievements */}
                  <div className="space-y-2.5">
                    <h4 className="text-xs font-semibold uppercase tracking-wider text-neutral-300">Achievements</h4>
                    <div className="flex gap-2">
                      <input
                        type="text"
                        value={newAchievement}
                        onChange={(e) => setNewAchievement(e.target.value)}
                        onKeyDown={(e) => {
                          if (e.key === "Enter" && newAchievement.trim()) {
                            setProfile({ ...profile, achievements: [...profile.achievements, newAchievement.trim()] });
                            setNewAchievement("");
                          }
                        }}
                        placeholder="Won hackathon, published package…"
                        className="flex-1 rounded-lg border border-white/10 bg-[#070709] px-3 py-2 text-xs text-white focus:outline-none"
                      />
                      <button
                        type="button"
                        onClick={() => {
                          if (newAchievement.trim()) {
                            setProfile({ ...profile, achievements: [...profile.achievements, newAchievement.trim()] });
                            setNewAchievement("");
                          }
                        }}
                        className="rounded-lg bg-white text-black px-3 py-2 text-xs font-semibold"
                      >
                        Add
                      </button>
                    </div>
                    {profile.achievements.map((a, i) => (
                      <div key={i} className="flex items-center justify-between text-xs bg-[#070709] border border-white/[0.06] rounded-lg px-3 py-2">
                        <span className="text-neutral-200">{a}</span>
                        <button
                          type="button"
                          onClick={() =>
                            setProfile({ ...profile, achievements: profile.achievements.filter((_, j) => j !== i) })
                          }
                          className="text-neutral-500 hover:text-rose-400"
                        >
                          <Trash2 size={12} />
                        </button>
                      </div>
                    ))}
                  </div>

                  {/* Strengths */}
                  <div className="space-y-2.5">
                    <h4 className="text-xs font-semibold uppercase tracking-wider text-neutral-300">Core Strengths</h4>
                    <div className="flex gap-2">
                      <input
                        type="text"
                        value={newStrength}
                        onChange={(e) => setNewStrength(e.target.value)}
                        onKeyDown={(e) => {
                          if (e.key === "Enter" && newStrength.trim()) {
                            setProfile({ ...profile, strengths: [...profile.strengths, newStrength.trim()] });
                            setNewStrength("");
                          }
                        }}
                        placeholder="System Architecture, Rapid Prototyping…"
                        className="flex-1 rounded-lg border border-white/10 bg-[#070709] px-3 py-2 text-xs text-white focus:outline-none"
                      />
                      <button
                        type="button"
                        onClick={() => {
                          if (newStrength.trim()) {
                            setProfile({ ...profile, strengths: [...profile.strengths, newStrength.trim()] });
                            setNewStrength("");
                          }
                        }}
                        className="rounded-lg bg-white text-black px-3 py-2 text-xs font-semibold"
                      >
                        Add
                      </button>
                    </div>
                    <div className="flex flex-wrap gap-2">
                      {profile.strengths.map((s, i) => (
                        <span key={i} className="inline-flex items-center gap-1.5 rounded-full border border-white/10 bg-white/[0.04] px-3 py-1 text-xs text-neutral-200">
                          {s}
                          <button
                            type="button"
                            onClick={() =>
                              setProfile({ ...profile, strengths: profile.strengths.filter((_, j) => j !== i) })
                            }
                            className="text-neutral-400 hover:text-rose-400"
                          >
                            ×
                          </button>
                        </span>
                      ))}
                    </div>
                  </div>

                  {/* Courses */}
                  <div className="space-y-3 pt-2 border-t border-white/[0.06]">
                    <div className="flex items-center justify-between">
                      <h4 className="text-xs font-semibold uppercase tracking-wider text-neutral-300">Courses &amp; Training</h4>
                      <button
                        type="button"
                        onClick={() =>
                          setProfile({
                            ...profile,
                            courses: [...profile.courses, { name: "", provider: "" }],
                          })
                        }
                        className="inline-flex items-center gap-1 rounded-lg border border-white/15 bg-white/[0.06] hover:bg-white/[0.12] px-2.5 py-1 text-[11px] font-medium text-white transition-colors"
                      >
                        <Plus size={12} /> Add Course
                      </button>
                    </div>
                    {profile.courses.map((course, idx) => (
                      <div key={idx} className="rounded-xl border border-white/10 bg-[#070709] p-3 space-y-2.5">
                        <div className="flex items-center justify-between">
                          <span className="text-[11px] font-mono text-sky-400">Course #{idx + 1}</span>
                          <button
                            type="button"
                            onClick={() =>
                              setProfile({
                                ...profile,
                                courses: profile.courses.filter((_, i) => i !== idx),
                              })
                            }
                            className="text-neutral-500 hover:text-rose-400"
                          >
                            <Trash2 size={12} />
                          </button>
                        </div>
                        <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
                          <Field
                            label="Course Name"
                            value={course.name}
                            onChange={(v) => {
                              const next = structuredClone(profile.courses);
                              next[idx].name = v;
                              setProfile({ ...profile, courses: next });
                            }}
                            placeholder="Designing Data-Intensive Applications"
                          />
                          <Field
                            label="Provider / Platform"
                            value={course.provider}
                            onChange={(v) => {
                              const next = structuredClone(profile.courses);
                              next[idx].provider = v;
                              setProfile({ ...profile, courses: next });
                            }}
                            placeholder="Coursera / O'Reilly"
                          />
                        </div>
                      </div>
                    ))}
                  </div>

                  {/* Volunteer Experience */}
                  <div className="space-y-3 pt-2 border-t border-white/[0.06]">
                    <div className="flex items-center justify-between">
                      <h4 className="text-xs font-semibold uppercase tracking-wider text-neutral-300">Volunteer &amp; Community</h4>
                      <button
                        type="button"
                        onClick={() =>
                          setProfile({
                            ...profile,
                            volunteer: [...profile.volunteer, { role: "", organization: "", bullets: [""] }],
                          })
                        }
                        className="inline-flex items-center gap-1 rounded-lg border border-white/15 bg-white/[0.06] hover:bg-white/[0.12] px-2.5 py-1 text-[11px] font-medium text-white transition-colors"
                      >
                        <Plus size={12} /> Add Volunteer
                      </button>
                    </div>
                    {profile.volunteer.map((vol, idx) => (
                      <div key={idx} className="rounded-xl border border-white/10 bg-[#070709] p-3 space-y-2.5">
                        <div className="flex items-center justify-between">
                          <span className="text-[11px] font-mono text-sky-400">Volunteer #{idx + 1}</span>
                          <button
                            type="button"
                            onClick={() =>
                              setProfile({
                                ...profile,
                                volunteer: profile.volunteer.filter((_, i) => i !== idx),
                              })
                            }
                            className="text-neutral-500 hover:text-rose-400"
                          >
                            <Trash2 size={12} />
                          </button>
                        </div>
                        <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
                          <Field
                            label="Role"
                            value={vol.role}
                            onChange={(v) => {
                              const next = structuredClone(profile.volunteer);
                              next[idx].role = v;
                              setProfile({ ...profile, volunteer: next });
                            }}
                            placeholder="Open Source Mentor"
                          />
                          <Field
                            label="Organization"
                            value={vol.organization}
                            onChange={(v) => {
                              const next = structuredClone(profile.volunteer);
                              next[idx].organization = v;
                              setProfile({ ...profile, volunteer: next });
                            }}
                            placeholder="PyCon India"
                          />
                        </div>
                        <div className="space-y-1.5 pt-1">
                          <div className="flex items-center justify-between">
                            <span className="text-[10px] font-mono uppercase tracking-[0.12em] text-neutral-500">Highlights</span>
                            <button
                              type="button"
                              onClick={() => {
                                const next = structuredClone(profile.volunteer);
                                next[idx].bullets.push("");
                                setProfile({ ...profile, volunteer: next });
                              }}
                              className="text-[11px] text-sky-400 hover:text-sky-300"
                            >
                              + Highlight
                            </button>
                          </div>
                          {vol.bullets.map((b, bIdx) => (
                            <div key={bIdx} className="flex gap-2 items-center">
                              <input
                                type="text"
                                value={b}
                                onChange={(e) => {
                                  const next = structuredClone(profile.volunteer);
                                  next[idx].bullets[bIdx] = e.target.value;
                                  setProfile({ ...profile, volunteer: next });
                                }}
                                placeholder="Mentored 12 contributors on first OSS pull requests"
                                className="flex-1 rounded-lg border border-white/10 bg-[#0B0B0E] px-2.5 py-1.5 text-xs text-white focus:border-sky-400/50 focus:outline-none"
                              />
                              <button
                                type="button"
                                onClick={() => {
                                  const next = structuredClone(profile.volunteer);
                                  next[idx].bullets = next[idx].bullets.filter((_, j) => j !== bIdx);
                                  setProfile({ ...profile, volunteer: next });
                                }}
                                className="text-neutral-500 hover:text-rose-400"
                              >
                                <Trash2 size={12} />
                              </button>
                            </div>
                          ))}
                        </div>
                      </div>
                    ))}
                  </div>
                </div>
              )}
            </div>
          </div>

          {/* RIGHT: Sticky Live Template Preview */}
          <div className="xl:sticky xl:top-36 space-y-3">
            {/* Template Switcher Pills */}
            <div className="grid grid-cols-3 gap-2">
              {TEMPLATES.map((tpl) => {
                const active = template === tpl.id;
                return (
                  <button
                    key={tpl.id}
                    type="button"
                    onClick={() => setTemplate(tpl.id)}
                    className={`rounded-xl border p-2.5 text-left transition-all ${
                      active
                        ? "border-sky-400/60 bg-sky-400/10"
                        : "border-white/[0.08] bg-[#0B0B0E] hover:border-white/20"
                    }`}
                  >
                    <div className="flex items-center justify-between gap-1">
                      <span className="text-xs font-semibold text-white">{tpl.name}</span>
                      {active && <CheckCircle2 size={12} className="text-sky-400 shrink-0" />}
                    </div>
                    <div className="text-[10px] font-mono text-neutral-400 mt-0.5 truncate">{tpl.tag}</div>
                  </button>
                );
              })}
            </div>

            {/* Live Resume Frame */}
            <div className="relative rounded-2xl border border-white/10 bg-white overflow-hidden shadow-2xl">
              {previewLoading && (
                <div className="absolute top-3 right-3 z-10 inline-flex items-center gap-1.5 rounded-full bg-black/80 text-white px-2.5 py-1 text-[10px] font-mono">
                  <Loader2 size={11} className="animate-spin text-sky-400" /> Rendering
                </div>
              )}
              <iframe
                ref={previewFrameRef}
                title="Live Resume Preview"
                srcDoc={previewHtml}
                className="w-full h-[760px] bg-white border-0"
              />
            </div>
          </div>
        </div>
      )}

      {/* ══════════════════════════════════════════════════════════════════ */}
      {/* TAB 2: ATS RESUME ANALYZER                                         */}
      {/* ══════════════════════════════════════════════════════════════════ */}
      {studioTab === "ats" && (
        <div className="flex-1 max-w-5xl w-full mx-auto px-4 sm:px-6 py-8 space-y-6">
          <div className="rounded-2xl border border-white/[0.08] bg-[#0B0B0E] p-6 space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <h2 className="text-base font-semibold text-white">ATS Compatibility Analyzer</h2>
                <p className="text-xs text-neutral-400 mt-0.5">
                  Paste any Job Description to compute keyword match, weak bullets &amp; 1-click missing skill injection.
                </p>
              </div>
              <button
                type="button"
                onClick={() => setJdText(SAMPLE_JD)}
                className="text-[11px] font-medium text-sky-400 hover:text-sky-300 border border-sky-400/25 bg-sky-400/10 rounded-full px-3 py-1"
              >
                Use Sample JD
              </button>
            </div>

            <textarea
              rows={6}
              value={jdText}
              onChange={(e) => setJdText(e.target.value)}
              placeholder="Paste target job description here…"
              className="w-full rounded-xl border border-white/10 bg-[#070709] p-3.5 text-xs text-white placeholder:text-neutral-600 focus:border-sky-400/50 focus:outline-none leading-relaxed"
            />

            <button
              type="button"
              onClick={handleRunATS}
              disabled={!jdText.trim() || atsLoading}
              className="w-full flex items-center justify-center gap-2 rounded-xl bg-white text-black hover:bg-neutral-200 disabled:opacity-45 py-3 text-sm font-semibold"
            >
              {atsLoading ? (
                <>
                  <Loader2 size={16} className="animate-spin" />
                  <span>Scoring resume against Job Description…</span>
                </>
              ) : (
                <>
                  <BarChart3 size={16} />
                  <span>Analyze ATS Match Score →</span>
                </>
              )}
            </button>
          </div>

          <AnimatePresence>
            {atsResult && (
              <motion.div
                initial={{ opacity: 0, y: 12 }}
                animate={{ opacity: 1, y: 0 }}
                exit={{ opacity: 0 }}
                transition={{ duration: 0.35, ease: EASE }}
                className="rounded-2xl border border-white/[0.08] bg-[#0B0B0E] p-6 space-y-6"
              >
                {atsResult.error ? (
                  <div className="rounded-xl border border-rose-500/25 bg-rose-500/10 p-4 text-xs text-rose-300">
                    {atsResult.error}
                  </div>
                ) : (
                  <>
                    {/* Header Gauge + Summary */}
                    <div className="flex flex-col sm:flex-row items-center gap-6 pb-6 border-b border-white/[0.06]">
                      <ATSScoreGauge score={atsResult.score} />
                      <div className="space-y-3 flex-1">
                        <div>
                          <div className="text-xs font-mono text-emerald-400 uppercase tracking-wider mb-1.5">
                            Matching Keywords ({atsResult.matching_keywords.length})
                          </div>
                          <div className="flex flex-wrap gap-1.5">
                            {atsResult.matching_keywords.map((kw) => (
                              <span
                                key={kw}
                                className="rounded-full border border-emerald-500/30 bg-emerald-500/10 px-2.5 py-0.5 text-[11px] text-emerald-300"
                              >
                                ✓ {kw}
                              </span>
                            ))}
                          </div>
                        </div>

                        {atsResult.missing_keywords.length > 0 && (
                          <div>
                            <div className="flex flex-wrap items-center justify-between gap-2 mb-1.5">
                              <span className="text-xs font-mono text-amber-300 uppercase tracking-wider">
                                Missing Keywords ({atsResult.missing_keywords.length})
                              </span>
                              <button
                                type="button"
                                onClick={() => handleAddSkillsFromATS(atsResult.missing_keywords)}
                                className="inline-flex items-center gap-1 rounded-full bg-amber-400 text-black px-3 py-0.5 text-[11px] font-bold hover:bg-amber-300"
                              >
                                <Plus size={11} /> Add All Missing to Skills
                              </button>
                            </div>
                            <div className="flex flex-wrap gap-1.5">
                              {atsResult.missing_keywords.map((kw) => (
                                <button
                                  key={kw}
                                  type="button"
                                  onClick={() => handleAddSkillsFromATS([kw])}
                                  title="Click to add skill to your resume"
                                  className="rounded-full border border-amber-500/30 bg-amber-500/10 hover:bg-amber-500/20 px-2.5 py-0.5 text-[11px] text-amber-200 transition-colors"
                                >
                                  + {kw}
                                </button>
                              ))}
                            </div>
                          </div>
                        )}
                      </div>
                    </div>

                    {/* Weak Bullets + Recommendations */}
                    <div className="grid grid-cols-1 md:grid-cols-2 gap-5">
                      <div className="space-y-2.5">
                        <div className="text-xs font-semibold text-white">Bullet Rewrite Suggestions</div>
                        {atsResult.weak_bullets.map((wb, idx) => (
                          <div key={idx} className="rounded-xl border border-white/[0.07] bg-black/40 p-3 text-xs text-neutral-300 flex items-start justify-between gap-2">
                            <span className="leading-relaxed">{wb}</span>
                            <button
                              type="button"
                              onClick={() => {
                                navigator.clipboard.writeText(wb);
                                setCopiedWeakIdx(idx);
                                setTimeout(() => setCopiedWeakIdx(null), 1500);
                              }}
                              className="text-neutral-400 hover:text-white shrink-0"
                            >
                              {copiedWeakIdx === idx ? <Check size={13} className="text-emerald-400" /> : <Copy size={13} />}
                            </button>
                          </div>
                        ))}
                      </div>

                      <div className="space-y-2.5">
                        <div className="text-xs font-semibold text-white">Actionable Recommendations</div>
                        {atsResult.recommendations.map((rec, idx) => (
                          <div key={idx} className="rounded-xl border border-white/[0.07] bg-black/40 p-3 text-xs text-neutral-300 leading-relaxed">
                            {rec}
                          </div>
                        ))}
                      </div>
                    </div>
                  </>
                )}
              </motion.div>
            )}
          </AnimatePresence>
        </div>
      )}

      {/* ══════════════════════════════════════════════════════════════════ */}
      {/* TAB 3: RAW PROFILE JSON INSPECTOR & EDITOR                         */}
      {/* ══════════════════════════════════════════════════════════════════ */}
      {studioTab === "json" && (
        <div className="flex-1 max-w-5xl w-full mx-auto px-4 sm:px-6 py-8 space-y-4">
          <div className="rounded-2xl border border-white/[0.08] bg-[#0B0B0E] p-5 space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="text-sm font-semibold text-white">Raw Profile JSON (CLI-compatible schema)</div>
              <button
                type="button"
                onClick={() => {
                  try {
                    const parsed = JSON.parse(jsonDraft);
                    setProfile(normalizeProfile(parsed));
                    setJsonError("");
                    showToast("Applied JSON edits to Studio!");
                  } catch (e) {
                    setJsonError(e instanceof Error ? e.message : "Invalid JSON");
                  }
                }}
                className="rounded-lg bg-white text-black px-3.5 py-1.5 text-xs font-semibold hover:bg-neutral-200"
              >
                Apply JSON Changes
              </button>
            </div>
            {jsonError && <div className="text-xs text-rose-400">{jsonError}</div>}
            <textarea
              rows={24}
              value={jsonDraft}
              onChange={(e) => setJsonDraft(e.target.value)}
              className="aloa-inner-scroll w-full rounded-xl border border-white/10 bg-black p-4 font-mono text-xs text-sky-200 focus:outline-none leading-relaxed"
            />
          </div>
        </div>
      )}

      <style>{`
        .aloa-inner-scroll::-webkit-scrollbar {
          display: block !important;
          width: 6px !important;
        }
        .aloa-inner-scroll::-webkit-scrollbar-track {
          background: transparent !important;
        }
        .aloa-inner-scroll::-webkit-scrollbar-thumb {
          background: rgba(255,255,255,0.2) !important;
          border-radius: 999px !important;
        }
        .aloa-inner-scroll {
          scrollbar-width: thin !important;
          scrollbar-color: rgba(255,255,255,0.2) transparent !important;
        }
      `}</style>
    </div>
  );
}
