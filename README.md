<div align="center">

  <img src="./assets/logo/aloa-v3-logo-dark.png" alt="ALOA V3 Logo" width="340" />

  # ALOA V3 — Autonomous Laptop Operating Agent
  ### *Your Laptop. Run by an Agent.*

  <p>
    <strong>A cloud-integrated, multi-user Agentic AI automation platform combining a Next.js web workspace, FastAPI orchestration backend, Supabase authentication and Row-Level Security storage, and an optional Windows Companion Agent for consented local execution.</strong>
  </p>

  <p>
    <a href="https://www.aloav3.com"><img src="https://img.shields.io/badge/Website-www.aloav3.com-0A0A0A?style=for-the-badge&logo=vercel&logoColor=white" alt="Official Website" /></a>
    <a href="https://www.aloav3.com/docs"><img src="https://img.shields.io/badge/Docs-aloav3.com%2Fdocs-0284C7?style=for-the-badge&logo=readthedocs&logoColor=white" alt="Documentation" /></a>
    <a href="https://github.com/thepeeyushyadav/ALOA-V3/releases/latest/download/aloa-agent.exe"><img src="https://img.shields.io/badge/Download-Companion%20.exe%20(v3.0.0)-16A34A?style=for-the-badge&logo=windows&logoColor=white" alt="Download Windows Companion Agent" /></a>
    <a href="https://youtu.be/2GkvDYdWEqE"><img src="https://img.shields.io/badge/Demo-Watch%20Video-DC2626?style=for-the-badge&logo=youtube&logoColor=white" alt="Project Demo Video" /></a>
  </p>

  <p>
    <img src="https://img.shields.io/badge/Next.js-14.2-000000?style=flat-square&logo=next.js&logoColor=white" alt="Next.js 14.2" />
    <img src="https://img.shields.io/badge/React-18-61DAFB?style=flat-square&logo=react&logoColor=black" alt="React 18" />
    <img src="https://img.shields.io/badge/TypeScript-5-3178C6?style=flat-square&logo=typescript&logoColor=white" alt="TypeScript 5" />
    <img src="https://img.shields.io/badge/FastAPI-0.110%2B-009688?style=flat-square&logo=fastapi&logoColor=white" alt="FastAPI" />
    <img src="https://img.shields.io/badge/Python-3.10%2B-3776AB?style=flat-square&logo=python&logoColor=white" alt="Python 3.10+" />
    <img src="https://img.shields.io/badge/Supabase-Auth%20%7C%20PostgreSQL%20%7C%20Storage-3ECF8E?style=flat-square&logo=supabase&logoColor=black" alt="Supabase" />
    <img src="https://img.shields.io/badge/Brevo-Custom%20SMTP-0B996E?style=flat-square" alt="Brevo SMTP" />
    <img src="https://img.shields.io/badge/Medi--Caps%20University-B.Tech%20CSE%20(AI)%20%E2%80%A2%202023--2027-F59E0B?style=flat-square" alt="Medi-Caps University Academic Project" />
  </p>

  <p>
    <a href="https://www.aloav3.com">Live App</a> ·
    <a href="https://www.aloav3.com/features">Explore Modules</a> ·
    <a href="https://www.aloav3.com/docs">Documentation</a> ·
    <a href="https://github.com/thepeeyushyadav/ALOA-V3/releases">GitHub Releases</a> ·
    <a href="https://youtu.be/2GkvDYdWEqE">Watch Demo</a>
  </p>

</div>

---

## Platform Overview

**ALOA V3** connects a cloud-hosted web workspace at **[www.aloav3.com](https://www.aloav3.com)** with multi-provider AI reasoning and optional desktop automation on Windows 10/11:

- **Multi-User Authentication (Supabase Auth):** Email and password registration/login, 6-digit OTP verification and password recovery, Google OAuth (PKCE), and SSR cookie-based route protection.
- **Custom Transactional Email (Brevo SMTP):** Verification OTPs and password reset emails delivered via custom Brevo SMTP configuration.
- **Persistent Cloud Data & Isolation:** User-owned records stored in **Supabase PostgreSQL** across `youtube_notes`, `resumes`, `radar_preferences`, `code_healer_history`, `cloud_healer_history`, and `deployment_history`, protected with native **Row-Level Security (RLS)** (`auth.uid() = user_id`).
- **Private Document Storage:** Optional generated YouTube Notes PDFs persisted in the private `aloa-private` Supabase Storage bucket with owner-scoped policies (5 MB max per PDF), alongside on-demand PDF generation.
- **JWT-Protected Backend APIs:** FastAPI routes validate Supabase Bearer JWTs server-side (`ES256` JWKS / Supabase verification) and forward verified user tokens so PostgreSQL RLS remains enforced at the database layer.
- **Windows Companion Agent (`aloa-agent.exe`):** Standalone desktop client connecting over an outbound TLS WebSocket tunnel (`wss://`) with dynamic 6-character pairing codes (5-minute TTL) and native desktop confirmation prompts before local actions execute.
- **Custom Domain & Cloud Deployment:** Production frontend served via **Vercel** on `www.aloav3.com` and FastAPI backend hosted on **Render**.

<details>
<summary><strong>Visual Interface Tour</strong> — Screenshots from Debugging, Deployment &amp; Productivity Workspaces</summary>
<br />
<table>
  <tr>
    <td width="33%" align="center">
      <img src="./assets/screenshots/debugging.png" alt="Code Healer & Cloud Debugging Console" />
      <br />
      <strong>Code &amp; Cloud Debugging</strong><br />
      <sub>Local diagnostics, AST patch verification, and GitHub PR automation</sub>
    </td>
    <td width="33%" align="center">
      <img src="./assets/screenshots/deployment.png" alt="System Insights & Cloud Delivery Workspace" />
      <br />
      <strong>Deployment &amp; System Health</strong><br />
      <sub>Framework detection, Vercel/Render shipping, and live system telemetry</sub>
    </td>
    <td width="33%" align="center">
      <img src="./assets/screenshots/productivity.png" alt="AI Notes, Career & Intelligence Suite" />
      <br />
      <strong>AI Productivity Suite</strong><br />
      <sub>YouTube Smart Notes, Exam Pilot, Resume Engine, and ALOA Radar</sub>
    </td>
  </tr>
</table>
</details>

---

## Architecture & Infrastructure

```mermaid
flowchart LR
    Browser["Web Browser<br/>www.aloav3.com"] <-->|HTTPS / SSR Cookies| Vercel["Frontend<br/>Next.js 14 · React 18 · TypeScript<br/>(Vercel)"]
    Vercel <-->|HTTPS REST + SSE + Bearer JWT| Render["Backend Orchestrator<br/>Python · FastAPI · Uvicorn<br/>(Render)"]
    Browser -.->|Auth / OAuth PKCE| SupaAuth["Supabase Auth<br/>Google OAuth + Brevo SMTP OTP"]
    SupaAuth --> Postgres["Supabase PostgreSQL (RLS)<br/>+ Private Storage (aloa-private)"]
    Render <-->|JWT-Forwarded Queries| Postgres
    Render <-->|Multi-Provider Failover| AI["AI Providers<br/>Gemini · Groq · OpenRouter<br/>Cohere · Mistral · Hugging Face · Bedrock"]
    Companion["Windows Companion Agent<br/>aloa-agent.exe (PyInstaller)"] -->|Outbound WSS + 6-Char Pairing| Render
```

| Layer | Technology Stack | Hosting / Role |
| :--- | :--- | :--- |
| **Frontend** | Next.js `14.2.35` (App Router), React `18`, TypeScript `5`, Tailwind CSS `3.4`, Framer Motion | **Vercel** (`https://www.aloav3.com`) |
| **Backend API** | Python `3.10+`, FastAPI `>=0.110`, Uvicorn, Pydantic `>=2.7`, WebSockets, HTTPX, Cryptography | **Render** (`render.yaml` Web Service) |
| **Database & Storage** | Supabase PostgreSQL (RLS + ownership triggers), Private Storage (`aloa-private`) | **Supabase** |
| **Auth & Email** | `@supabase/ssr`, Google OAuth 2.0 (PKCE), 6-digit Email OTP | **Supabase Auth** + **Brevo SMTP** |
| **AI Orchestration** | `google-genai`, `groq` / `langchain-groq`, OpenRouter, Cohere, Mistral, Hugging Face, optional AWS Bedrock | Round-robin key rotation & provider failover (`features/ai_router.py`) |
| **Desktop Integration** | Python desktop client packaged via PyInstaller (`aloa-agent.exe`, Windows 10/11) | Local machine via outbound `wss://` tunnel & native consent prompts |

---

## Automation Modules

ALOA V3 organizes **10 modular automation slots**, integrating persistent Supabase storage where user history or documents add multi-device continuity while keeping stateless device/diagnostic tools ephemeral:

| # | Module | Category | Persistence | Description |
| :---: | :--- | :--- | :--- | :--- |
| **01** | **App Manager** | System | Stateless | Resolves natural-language app requests into confirmed Winget installs, launches, uninstalls, or process closures on your paired Windows laptop. |
| **02** | **System Insights** | System | Stateless | Reads live CPU, RAM, disk, and top-process metrics with AI diagnostic summaries, temp-junk size previews, and selective process termination. |
| **03** | **Under Maintenance** | Productivity | Unavailable | *This module is undergoing redevelopment. A new automation experience is coming soon.* Web access is disabled and public `/api/module-03*` routes return HTTP `503`. |
| **04** | **YouTube Smart Notes** | Productivity | PostgreSQL + `aloa-private` | Generates structured study guides from YouTube transcripts or multimodal URIs, saving per-user history, on-demand PDFs, and optional private PDF files. |
| **05** | **Exam Pilot** | Productivity | Stateless | Assists with authorized self-study and practice quizzes using screen capture/OCR or pasted text via the paired desktop agent or web workflow. |
| **06** | **Code Healer** | Debugging | `code_healer_history` | Scans local repositories (via paired agent), executes diagnostics, AST-validates AI patches, writes `.bak` backups on approval, and stores sanitized run summaries. |
| **07** | **Cloud Healer** | Debugging | `cloud_healer_history` | Shallow-clones target GitHub repositories into user-isolated temp workspaces, analyzes issues, applies reviewed branches/PRs, strips PATs, and logs sanitized history. |
| **08** | **Auto-Deployer** | Deployment | `deployment_history` | Inspects frameworks (`React`, `Next.js`, `FastAPI`, monorepos) and automates GitHub, Vercel, or Render deployments while saving non-secret status metadata. |
| **09** | **Resume Engine** | Career | `resumes` | Turns career notes or imported PDFs into structured profiles, polishes bullets in STAR format, runs ATS scoring, and renders A4 PDF resumes on demand. |
| **10** | **ALOA Radar** | Intelligence | `radar_preferences` | Aggregates developer news feeds (Hacker News, GitHub, Dev.to, Reddit, PyPI, npm, RSS) personalized to your watchlist and optionally linked saved resume. |

---

## Security & Reliability

- **Database Row-Level Security (RLS):** Every persistent user table (`profiles`, `youtube_notes`, `code_healer_history`, `cloud_healer_history`, `deployment_history`, `resumes`, `radar_preferences`) enforces `auth.uid() = user_id` policies alongside foreign-key ownership checks (including `enforce_radar_resume_ownership`) and `ON DELETE CASCADE`.
- **No Service-Role Key Exposure:** Protected backend endpoints verify caller JWTs cryptographically (`ES256` JWKS / Supabase user check) and query Supabase using the caller's verified access token and public publishable key so database policies remain active end-to-end.
- **Private File Isolation:** Uploaded PDFs in `aloa-private` are restricted by owner folder policies, `5 MB` max size, and `application/pdf` MIME rules.
- **Credential & Path Hygiene:** GitHub PATs are stripped from cloned `.git/config` files; regex redaction removes detected tokens, Bearer headers, API keys, and local user paths before persisting operation history; workspace routes enforce canonical root containment (`os.path.realpath`).
- **Session & Device Isolation:** Paired Companion sessions bind strictly to the authenticated Supabase `user_id`, use 5-minute single-use 6-character codes with per-session rate limiting, and clear browser pairing state cleanly on sign-out or account change.
- **Safety Boundaries & Honest Scope:** Mutating Windows Companion commands execute via parameterized `shell=False` argument arrays with explicit GUI confirmation prompts (unless launched with `--no-ui`) and a protected OS process blocklist. ALOA V3 is an academic/experimental platform running on free-tier cloud services and does not claim formal compliance certifications or uptime SLAs; see the [Privacy Policy](https://www.aloav3.com/privacy-policy) and [Terms of Service](https://www.aloav3.com/terms-of-service) for full disclosures.

---

## Getting Started

### Using the Live Web Platform

1. **Create an Account:** Visit **[www.aloav3.com](https://www.aloav3.com)** and sign up with Google OAuth or email/password + 6-digit OTP verification.
2. **Connect Your Windows Laptop (Optional — for Modules 01, 02, 05 & Local 06/08):**
   - Download **[aloa-agent.exe](https://github.com/thepeeyushyadav/ALOA-V3/releases/latest/download/aloa-agent.exe)** from the [v3.0.0 GitHub Release](https://github.com/thepeeyushyadav/ALOA-V3/releases) (or click **Connect Laptop → Download** inside the workspace).
   - Run `aloa-agent.exe` *(if Windows SmartScreen prompts on first run of an unsigned binary, choose **More info → Run anyway**)* and wait for the green connected indicator *(Render free-tier backends may take 30–45 seconds on cold start)*.
   - Copy the displayed **6-character code** into **Connect Laptop** on the website to link your desktop session.

### Local Development Setup

**Prerequisites:** Node.js `>=18` (LTS recommended), Python `3.10+`, and a configured Supabase project with [migrations](./supabase/migrations) applied (`001_persistent_multiuser_schema.sql`, `002_private_storage_bucket.sql`).

```bash
# 1. Clone the repository
git clone https://github.com/thepeeyushyadav/ALOA-V3.git
cd ALOA-V3

# 2. Install Python dependencies (choose full local or cloud-only requirements)
pip install -r requirements.txt

# 3. Install frontend dependencies
cd frontend
npm install
cd ..
```

Create `.env` in the repository root and `frontend/.env.local` in `frontend/` using environment variable names only (never commit actual credentials):

```ini
# Root .env (FastAPI Backend & AI Router)
SUPABASE_URL=https://your-project-ref.supabase.co
SUPABASE_PUBLISHABLE_KEY=sb_publishable_your_key
ALLOWED_ORIGINS=http://localhost:3000,http://127.0.0.1:3000
GROQ_API_KEY=your_groq_key
GEMINI_API_KEY_1=your_gemini_key
# Optional failover / integrations: OPENROUTER_API_KEY, COHERE_API_KEY_1, MISTRAL_API_KEY_1, HUGGINGFACE_API_KEY, BEDROCK_API_KEY, TESSERACT_PATH
```

```ini
# frontend/.env.local (Next.js App)
NEXT_PUBLIC_SUPABASE_URL=https://your-project-ref.supabase.co
NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY=sb_publishable_your_key
NEXT_PUBLIC_API_URL=http://localhost:8000
```

Run both servers (and optionally the local Companion Agent):

```bash
# Terminal 1 — Backend API (http://localhost:8000)
uvicorn backend.server:app --reload --port 8000

# Terminal 2 — Frontend Web App (http://localhost:3000)
cd frontend && npm run dev

# Terminal 3 — Windows Companion Agent (auto-uses local ws://localhost:8000/ws/agent or --server)
python -m aloa_agent.main --server ws://127.0.0.1:8000/ws/agent
```

---

## Development Team & Academic Attribution

**THE ALOA V3** was collaboratively designed, architected, and engineered by three core developers from the **Department of Computer Science & Engineering (Specialization in Artificial Intelligence)** at **Medi-Caps University, Indore (M.P.), India**.

<div align="center">
  <table width="100%" style="border-collapse: collapse; text-align: center;">
    <thead>
      <tr style="border-bottom: 2px solid #30363d;">
        <th width="33.33%" align="center"><h3>1. Piyush Solanki</h3></th>
        <th width="33.33%" align="center"><h3>2. Mayank Sahu</h3></th>
        <th width="33.33%" align="center"><h3>3. Piyush Pal</h3></th>
      </tr>
    </thead>
    <tbody>
      <!-- ROW 1: Symmetrical Circular Avatars -->
      <tr>
        <td width="33.33%" align="center" valign="middle" style="padding: 16px;">
          <img src="./assets/team/piyush-solanki.jpeg" width="130" height="130" style="border-radius: 50%; object-fit: cover; border: 3px solid #58a6ff;" alt="Piyush Solanki" />
        </td>
        <td width="33.33%" align="center" valign="middle" style="padding: 16px;">
          <img src="./assets/team/mayank-sahu.jpeg" width="130" height="130" style="border-radius: 50%; object-fit: cover; border: 3px solid #58a6ff;" alt="Mayank Sahu" />
        </td>
        <td width="33.33%" align="center" valign="middle" style="padding: 16px;">
          <img src="./assets/team/piyush-pal.jpg" width="130" height="130" style="border-radius: 50%; object-fit: cover; border: 3px solid #58a6ff;" alt="Piyush Pal" />
        </td>
      </tr>
      <!-- ROW 2: Professional Role & Contribution -->
      <tr>
        <td width="33.33%" align="center" valign="top" style="padding: 6px 16px;">
          <strong>Full-Stack &amp; AI Integration Developer</strong><br />
          <span style="color: #8b949e; font-size: 13px;">Project Contribution: 33.33%</span>
        </td>
        <td width="33.33%" align="center" valign="top" style="padding: 6px 16px;">
          <strong>System Automation &amp; Backend Developer</strong><br />
          <span style="color: #8b949e; font-size: 13px;">Project Contribution: 33.33%</span>
        </td>
        <td width="33.33%" align="center" valign="top" style="padding: 6px 16px;">
          <strong>AI &amp; Backend Developer</strong><br />
          <span style="color: #8b949e; font-size: 13px;">Project Contribution: 33.33%</span>
        </td>
      </tr>
      <!-- ROW 3: Academic Credentials Table -->
      <tr>
        <td width="33.33%" align="left" valign="top" style="padding: 12px 18px; font-size: 13px; line-height: 1.6;">
          🎓 <strong>Enrollment:</strong> <code>EN23CS304045</code><br />
          🆔 <strong>Scholar No:</strong> <code>2300395</code><br />
          📚 <strong>Program:</strong> B.Tech – CSE (AI)<br />
          🏛️ <strong>University:</strong> Medi-Caps University, Indore<br />
          📅 <strong>Batch:</strong> 2023 – 2027
        </td>
        <td width="33.33%" align="left" valign="top" style="padding: 12px 18px; font-size: 13px; line-height: 1.6;">
          🎓 <strong>Enrollment:</strong> <code>EN23CS304037</code><br />
          🆔 <strong>Scholar No:</strong> <code>2302374</code><br />
          📚 <strong>Program:</strong> B.Tech – CSE (AI)<br />
          🏛️ <strong>University:</strong> Medi-Caps University, Indore<br />
          📅 <strong>Batch:</strong> 2023 – 2027
        </td>
        <td width="33.33%" align="left" valign="top" style="padding: 12px 18px; font-size: 13px; line-height: 1.6;">
          🎓 <strong>Enrollment:</strong> <code>EN23CS304044</code><br />
          🆔 <strong>Scholar No:</strong> <code>2302214</code><br />
          📚 <strong>Program:</strong> B.Tech – CSE (AI)<br />
          🏛️ <strong>University:</strong> Medi-Caps University, Indore<br />
          📅 <strong>Batch:</strong> 2023 – 2027
        </td>
      </tr>
      <!-- ROW 4: Assigned Core Modules Header -->
      <tr style="border-top: 1px solid #30363d;">
        <th width="33.33%" align="center" style="padding: 8px 12px; font-size: 13px;">Assigned Core Modules</th>
        <th width="33.33%" align="center" style="padding: 8px 12px; font-size: 13px;">Assigned Core Modules</th>
        <th width="33.33%" align="center" style="padding: 8px 12px; font-size: 13px;">Assigned Core Modules</th>
      </tr>
      <!-- ROW 5: Assigned Core Modules List -->
      <tr>
        <td width="33.33%" align="left" valign="top" style="padding: 10px 18px; font-size: 13px; line-height: 1.6;">
          • <strong>Feature 03:</strong> Under Maintenance (Unavailable)<br />
          • <strong>Feature 04:</strong> YouTube Smart Notes<br />
          • <strong>Feature 09:</strong> Resume Engine<br />
          • <strong>Feature 10:</strong> ALOA Radar
        </td>
        <td width="33.33%" align="left" valign="top" style="padding: 10px 18px; font-size: 13px; line-height: 1.6;">
          • <strong>Feature 01:</strong> App Manager<br />
          • <strong>Feature 02:</strong> System Doctor<br />
          • <strong>Feature 05:</strong> Exam Pilot<br />
          • <strong>Core Subsystem:</strong> Windows Companion Agent
        </td>
        <td width="33.33%" align="left" valign="top" style="padding: 10px 18px; font-size: 13px; line-height: 1.6;">
          • <strong>Feature 06:</strong> Code Healer<br />
          • <strong>Feature 07:</strong> Cloud Healer<br />
          • <strong>Feature 08:</strong> Auto-Deployer<br />
          • <strong>Core Subsystem:</strong> Multi-Model AI Pipelines
        </td>
      </tr>
      <!-- ROW 6: Verified Social & Professional Badges -->
      <tr style="border-top: 1px solid #30363d;">
        <td width="33.33%" align="center" valign="middle" style="padding: 14px;">
          <a href="https://github.com/piyushsolanki8934" target="_blank"><img src="https://img.shields.io/badge/GitHub-181717?style=for-the-badge&logo=github&logoColor=white" alt="GitHub" /></a>
          <a href="https://www.linkedin.com/in/piyush-solanki-38850b2a5/" target="_blank"><img src="https://img.shields.io/badge/LinkedIn-0A66C2?style=for-the-badge&logo=linkedin&logoColor=white" alt="LinkedIn" /></a>
          <br /><br />
          <a href="mailto:solankipiyush1946@gmail.com"><img src="https://img.shields.io/badge/Email-D14836?style=for-the-badge&logo=gmail&logoColor=white" alt="Email" /></a>
        </td>
        <td width="33.33%" align="center" valign="middle" style="padding: 14px;">
          <a href="https://github.com/mayankksahuu" target="_blank"><img src="https://img.shields.io/badge/GitHub-181717?style=for-the-badge&logo=github&logoColor=white" alt="GitHub" /></a>
          <a href="https://www.linkedin.com/in/mayank-sahu-29644a2b0/" target="_blank"><img src="https://img.shields.io/badge/LinkedIn-0A66C2?style=for-the-badge&logo=linkedin&logoColor=white" alt="LinkedIn" /></a>
          <br /><br />
          <a href="mailto:mayanksahu55074@gmail.com"><img src="https://img.shields.io/badge/Email-D14836?style=for-the-badge&logo=gmail&logoColor=white" alt="Email" /></a>
        </td>
        <td width="33.33%" align="center" valign="middle" style="padding: 14px;">
          <a href="https://www.piyushpal.com/" target="_blank"><img src="https://img.shields.io/badge/Portfolio-piyushpal.com-4F46E5?style=for-the-badge&logo=googlechrome&logoColor=white" alt="Portfolio" /></a>
          <a href="https://github.com/thepeeyushyadav" target="_blank"><img src="https://img.shields.io/badge/GitHub-181717?style=for-the-badge&logo=github&logoColor=white" alt="GitHub" /></a>
          <br /><br />
          <a href="https://www.linkedin.com/in/piyush-pal-751067306/" target="_blank"><img src="https://img.shields.io/badge/LinkedIn-0A66C2?style=for-the-badge&logo=linkedin&logoColor=white" alt="LinkedIn" /></a>
        </td>
      </tr>
    </tbody>
  </table>
</div>

---

### 🤝 Shared Engineering Responsibilities Matrix

ALOA V3 is an integrated software platform. In addition to module ownership, all three engineers shared equal responsibility across system architecture, quality gates, and deployment:

| Engineering Discipline | Implementation Scope & Core Activities | Contributors |
| :--- | :--- | :---: |
| **System Architecture & Protocols** | Design of the hybrid Edge-to-Desktop WebSocket tunnel, session pairing protocol, and SSE streaming pipeline | **All 3 Developers** |
| **Code Review & Quality Gates** | Peer code reviews, strict typing validation with Pyright and TypeScript, and anti-pattern refactoring | **All 3 Developers** |
| **End-to-End Testing & Verification**| Automated integration tests, cross-browser compatibility checks, and Windows OS regression tests | **All 3 Developers** |
| **Security & Privacy Audits** | Air-gapped token governance, permission approval gates, and sandboxed execution verification | **All 3 Developers** |
| **Production CI/CD Pipelines** | Vercel Edge configuration, Render YAML blueprint provisioning, and custom DNS domain routing | **All 3 Developers** |
| **Project Documentation & Defense** | Technical whitepapers, architectural flowcharts, and major project presentations | **All 3 Developers** |

---

## Contact & License

- **Official Website:** [https://www.aloav3.com](https://www.aloav3.com)
- **Inquiries & Support:** [hello.aloav3@gmail.com](mailto:hello.aloav3@gmail.com)
- **Issues & Releases:** [GitHub Repository](https://github.com/thepeeyushyadav/ALOA-V3) · [Issues](https://github.com/thepeeyushyadav/ALOA-V3/issues)

Documented under the **MIT License** (Copyright © 2026 Piyush Solanki, Mayank Sahu, Piyush Pal — Department of Computer Science & Engineering (AI), Medi-Caps University, Indore, M.P., India).
