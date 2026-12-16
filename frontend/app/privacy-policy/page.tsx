import type { Metadata } from "next";
import Link from "next/link";
import LegalDocumentShell, { type LegalTocItem } from "@/components/legal/LegalDocumentShell";

export const metadata: Metadata = {
  title: "Privacy Policy — ALOA V3 (Autonomous Laptop Operating Agent)",
  description:
    "How ALOA V3 collects, accesses, uses, stores, transmits, and protects personal data, Google OAuth profile information, Supabase accounts, and automation inputs.",
  alternates: {
    canonical: "https://www.aloav3.com/privacy-policy",
  },
  openGraph: {
    title: "Privacy Policy — ALOA V3",
    description:
      "Transparent privacy disclosures for ALOA V3 authentication, Google OAuth Limited Use, Companion Agent execution, and AI provider routing.",
    url: "https://www.aloav3.com/privacy-policy",
    type: "website",
  },
  robots: {
    index: true,
    follow: true,
  },
};

const TOC: LegalTocItem[] = [
  { id: "scope", number: "01", title: "Introduction & Scope" },
  { id: "registration-auth", number: "02", title: "Registration & Auth Data" },
  { id: "google-oauth", number: "03", title: "Google OAuth & Limited Use" },
  { id: "supabase-sessions", number: "04", title: "Supabase Database & Sessions" },
  { id: "brevo-email", number: "05", title: "Brevo Emails & OTP Delivery" },
  { id: "cookies-storage", number: "06", title: "Cookies & Browser Storage" },
  { id: "user-inputs-modules", number: "07", title: "Files, Prompts & 10 Modules" },
  { id: "companion-agent", number: "08", title: "Companion Agent Permissions" },
  { id: "ai-providers", number: "09", title: "Third-Party AI Providers" },
  { id: "github-deploy", number: "10", title: "GitHub & Cloud Credentials" },
  { id: "hosting-infra", number: "11", title: "Vercel & Render Infrastructure" },
  { id: "retention-rights", number: "12", title: "Retention, Rights & Limitations" },
  { id: "security-incidents", number: "13", title: "Security & Incident Notice" },
  { id: "children-age", number: "14", title: "Children's Privacy & Age" },
  { id: "policy-changes", number: "15", title: "Changes to This Policy" },
  { id: "contact", number: "16", title: "Official Privacy Contact" },
];

export default function PrivacyPolicyPage() {
  return (
    <LegalDocumentShell
      badge="Privacy Policy"
      title="Privacy Policy"
      subtitle="A transparent technical disclosure of how ALOA V3 accesses, processes, stores, and transmits your data across web authentication, Google OAuth, the local Windows Companion Agent, and connected AI or cloud providers."
      effectiveDate="December 2, 2026"
      lastUpdated="December 16, 2026"
      counterpartLabel="Terms of Service"
      counterpartHref="/terms-of-service"
      toc={TOC}
    >
      {/* 01 */}
      <section id="scope" aria-labelledby="heading-scope" className="scroll-mt-28 space-y-4">
        <h2 id="heading-scope" className="text-2xl font-medium tracking-tight text-white">
          1. Introduction and Scope of ALOA V3
        </h2>
        <p>
          <strong>ALOA V3</strong> (<strong>Autonomous Laptop Operating Agent</strong>), hosted at{" "}
          <a href="https://www.aloav3.com" className="text-sky-400 hover:underline">
            https://www.aloav3.com
          </a>
          , is created, maintained, and intended to be independently operated by{" "}
          <strong>Piyush Pal</strong> (published under <strong>ALOA V3</strong>). It
          originated in connection with a{" "}
          <strong>B.Tech Computer Science and Engineering major academic project</strong>{" "}
          submission at <strong>Medi-Caps University, Indore, Madhya Pradesh, India</strong>. ALOA
          V3 is not a registered company or commercial corporation, and Medi-Caps University neither
          owns, operates, certifies, nor assumes legal responsibility for the live public deployment.
        </p>
        <p>
          This Privacy Policy explains what information is collected and processed when you visit the
          public website, create or access an account, pair the optional local Windows Companion
          Agent (<code>aloa_agent</code>), or run any automation module through the ALOA V3 web
          dashboard or backend API.
        </p>
      </section>

      {/* 02 */}
      <section id="registration-auth" aria-labelledby="heading-registration-auth" className="scroll-mt-28 space-y-4">
        <h2 id="heading-registration-auth" className="text-2xl font-medium tracking-tight text-white">
          2. Information Collected During Registration and Authentication
        </h2>
        <p>When you register or sign in using email and password, ALOA V3 collects and transmits:</p>
        <ul className="list-disc pl-6 space-y-2 text-neutral-300">
          <li>
            <strong>Identity Fields:</strong> First name, last name, and email address supplied during
            account creation (<code>first_name</code> and <code>last_name</code> are stored in
            Supabase user metadata and mirrored into your profile record).
          </li>
          <li>
            <strong>Credentials &amp; Verification Codes:</strong> Your chosen password and 6-digit
            one-time verification or recovery codes (<code>verifyOtp</code>), processed directly by
            Supabase Auth. Neither the Next.js frontend nor the Python FastAPI backend stores
            plaintext passwords.
          </li>
          <li>
            <strong>Consent Record:</strong> Confirmation checkbox acknowledgment agreeing to the{" "}
            <Link href="/terms-of-service" className="text-sky-400 hover:underline">
              Terms of Service
            </Link>{" "}
            and this Privacy Policy prior to submitting login or signup forms.
          </li>
        </ul>
      </section>

      {/* 03 */}
      <section id="google-oauth" aria-labelledby="heading-google-oauth" className="scroll-mt-28 space-y-4">
        <h2 id="heading-google-oauth" className="text-2xl font-medium tracking-tight text-white">
          3. Google OAuth Data Access and Limited Use Disclosures
        </h2>
        <p>
          If you choose <strong>Continue with Google</strong>, authentication is routed via Supabase
          Auth using OAuth 2.0 with Proof Key for Code Exchange (PKCE) to{" "}
          <code>https://www.aloav3.com/auth/callback</code> (or{" "}
          <code>http://localhost:3000/auth/callback</code> during local development).
        </p>

        <div className="rounded-xl border border-white/[0.08] bg-white/[0.02] p-5 space-y-3">
          <h3 className="text-base font-medium text-white">Requested Scopes &amp; Google User Data Accessed</h3>
          <p className="text-sm text-neutral-300">
            ALOA V3 initiates Google OAuth without custom workspace scopes, requesting only Google&apos;s
            standard OpenID Connect basic identity scopes (<code>openid</code>,{" "}
            <code>email</code>, and <code>profile</code>). We do <strong>not</strong> request access
            to Gmail messages, Google Drive files, Calendar, Contacts, Docs, or YouTube private data.
          </p>
          <ul className="list-disc pl-6 space-y-1.5 text-sm text-neutral-300">
            <li>Verified Google email address</li>
            <li>Display name, given name, and family name (stored as <code>first_name</code> and <code>last_name</code>)</li>
            <li>Google profile avatar image URL (<code>avatar_url</code> / <code>picture</code>)</li>
          </ul>
        </div>

        <ul className="list-disc pl-6 space-y-2">
          <li>
            <strong>How Google User Data Is Used:</strong> Exclusively to sign you into ALOA V3,
            create or populate missing fields in your <code>public.profiles</code> database record,
            render your name and avatar in navigation/account menus, and isolate backend API
            requests and paired device sessions to your verified user ID.
          </li>
          <li>
            <strong>How It Is Stored &amp; Protected:</strong> Account identity records and profile
            fields reside in Supabase (PostgreSQL) protected by Row Level Security (RLS) so only your
            authenticated session can read or update your profile row. Backend API calls require an
            authenticated JWT cryptographically verified against Supabase public JWKS keys.
          </li>
          <li>
            <strong>Sharing &amp; Disclosure:</strong> Google user data is processed by Supabase (our
            authentication and database infrastructure provider) strictly to maintain your account
            and session, and your avatar URL is loaded directly by your browser. ALOA V3 does{" "}
            <strong>not</strong> sell, rent, or transfer Google user data to advertisers, data
            brokers, or third-party AI model training pipelines.
          </li>
        </ul>

        <p className="rounded-xl border border-sky-400/20 bg-sky-400/[0.05] px-4 py-3 text-sm text-neutral-200">
          <strong>Google API Services User Data Policy Statement:</strong> ALOA V3&apos;s use and
          transfer to any other app of information received from Google APIs will adhere to the{" "}
          <a
            href="https://developers.google.com/terms/api-services-user-data-policy"
            target="_blank"
            rel="noopener noreferrer"
            className="text-sky-400 underline"
          >
            Google API Services User Data Policy
          </a>
          , including the Limited Use requirements.
        </p>
      </section>

      {/* 04 */}
      <section id="supabase-sessions" aria-labelledby="heading-supabase-sessions" className="scroll-mt-28 space-y-4">
        <h2 id="heading-supabase-sessions" className="text-2xl font-medium tracking-tight text-white">
          4. Supabase Authentication, PostgreSQL Database, and Session Management
        </h2>
        <p>
          ALOA V3 uses <strong>Supabase</strong> for hosted PostgreSQL storage, private PDF file
          storage, and SSR-compatible authentication:
        </p>
        <ul className="list-disc pl-6 space-y-2">
          <li>
            <strong>Schema &amp; Trigger:</strong> When a user registers via email or Google OAuth, a
            database trigger automatically creates a corresponding row in <code>public.profiles</code>{" "}
            containing <code>id</code> (UUID referencing <code>auth.users(id)</code>),{" "}
            <code>first_name</code>, <code>last_name</code>, <code>avatar_url</code>, and{" "}
            <code>created_at</code>. Persistent module tables (<code>public.youtube_notes</code>,{" "}
            <code>public.code_healer_history</code>, <code>public.cloud_healer_history</code>,{" "}
            <code>public.deployment_history</code>, <code>public.resumes</code>, and{" "}
            <code>public.radar_preferences</code>) also reference <code>auth.users(id)</code> with{" "}
            <code>ON DELETE CASCADE</code>.
          </li>
          <li>
            <strong>Row Level Security (RLS) &amp; Private Storage:</strong> Anonymous PostgREST
            access is revoked and owner-scoped RLS policies (<code>auth.uid() = user_id</code>) are
            enabled across <code>public.profiles</code> and all six persistent module tables. A
            database trigger (<code>enforce_radar_resume_ownership</code>) and RLS checks further
            prevent linking another user&apos;s resume ID inside <code>radar_preferences</code>.
            Optional YouTube Notes PDFs are stored in a private bucket (<code>aloa-private</code>,
            5 MB max per file, <code>application/pdf</code> only) with owner folder policies.
          </li>
          <li>
            <strong>JWT-Enforced Server Requests:</strong> Protected web routes under{" "}
            <code>/get-started</code> are checked in Next.js server middleware via{" "}
            <code>supabase.auth.getUser()</code>. Protected FastAPI endpoints verify Supabase Bearer
            JWTs server-side using asymmetric <code>ES256</code> public JWKS verification (or
            Supabase user verification) and forward the caller&apos;s verified access token alongside
            the public project publishable key so PostgreSQL RLS remains enforced at the database
            layer. Privileged Supabase service-role secret keys are never used in the frontend or
            injected into application code.
          </li>
        </ul>
      </section>

      {/* 05 */}
      <section id="brevo-email" aria-labelledby="heading-brevo-email" className="scroll-mt-28 space-y-4">
        <h2 id="heading-brevo-email" className="text-2xl font-medium tracking-tight text-white">
          5. Brevo Transactional Emails, OTP Verification, and Password Recovery
        </h2>
        <p>
          Account confirmation 6-digit OTPs, code resends, and password recovery codes triggered via
          Supabase Auth are transmitted through <strong>Brevo</strong> custom SMTP infrastructure.
          Only your email address and transactional verification payload are sent to Brevo for the
          sole purpose of delivering account security and verification messages.
        </p>
      </section>

      {/* 06 */}
      <section id="cookies-storage" aria-labelledby="heading-cookies-storage" className="scroll-mt-28 space-y-4">
        <h2 id="cookies-storage" className="text-2xl font-medium tracking-tight text-white">
          6. Cookies, Local Storage, and Authentication Tokens
        </h2>
        <p>
          ALOA V3 does not run third-party behavioral advertising cookies or analytics pixels. The
          application relies strictly on essential cookies and browser storage to keep your session
          authenticated and isolated:
        </p>

        <div className="overflow-x-auto rounded-xl border border-white/[0.08]">
          <table className="w-full text-left text-sm">
            <thead className="bg-white/[0.04] text-xs uppercase tracking-wider text-neutral-400">
              <tr>
                <th className="px-4 py-3 font-medium">Mechanism</th>
                <th className="px-4 py-3 font-medium">Key / Identifier</th>
                <th className="px-4 py-3 font-medium">Purpose</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-white/[0.06] text-neutral-300">
              <tr>
                <td className="px-4 py-3 font-medium text-white">HTTP Cookies</td>
                <td className="px-4 py-3 font-mono text-xs">sb-*-auth-token*</td>
                <td className="px-4 py-3">
                  Managed by <code>@supabase/ssr</code> to maintain SSR authentication, PKCE OAuth
                  state, and automatic session token refresh across routes.
                </td>
              </tr>
              <tr>
                <td className="px-4 py-3 font-medium text-white">localStorage</td>
                <td className="px-4 py-3 font-mono text-xs">
                  aloa_session_id, aloa_session_owner, aloa_session_id_&lt;user_id&gt;
                </td>
                <td className="px-4 py-3">
                  Associates browser tabs with a user-isolated Windows Companion pairing identifier
                  and clears stale companion/session markers on sign-out, disconnect, or account
                  switch to prevent device or UI state leakage on shared browsers.
                </td>
              </tr>
              <tr>
                <td className="px-4 py-3 font-medium text-white">sessionStorage</td>
                <td className="px-4 py-3 font-mono text-xs">aloa_auth_draft_v1</td>
                <td className="px-4 py-3">
                  Temporarily holds entered email/name and flow purpose (<code>signup</code> vs.{" "}
                  <code>recovery</code>) within the active tab during 6-digit OTP verification and
                  is cleared automatically upon completion, sign-out, or account change.
                </td>
              </tr>
            </tbody>
          </table>
        </div>
      </section>

      {/* 07 */}
      <section id="user-inputs-modules" aria-labelledby="heading-user-inputs-modules" className="scroll-mt-28 space-y-4">
        <h2 id="heading-user-inputs-modules" className="text-2xl font-medium tracking-tight text-white">
          7. User-Provided Files, Prompts, Source Code, Resumes, and Automation Data
        </h2>
        <p>
          Depending on which of ALOA V3&apos;s 10 modules you explicitly invoke, the system processes
          the inputs you provide as follows:
        </p>

        <div className="overflow-x-auto rounded-xl border border-white/[0.08]">
          <table className="w-full text-left text-sm">
            <thead className="bg-white/[0.04] text-xs uppercase tracking-wider text-neutral-400">
              <tr>
                <th className="px-4 py-3 font-medium">Module</th>
                <th className="px-4 py-3 font-medium">Data Handled</th>
                <th className="px-4 py-3 font-medium">Storage &amp; Routing Behavior</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-white/[0.06] text-neutral-300">
              <tr>
                <td className="px-4 py-3 font-medium text-white">01. App Manager</td>
                <td className="px-4 py-3">Natural language command prompts, requested app names.</td>
                <td className="px-4 py-3">
                  Prompts sent to AI inference to resolve Winget/app actions; execution occurs on
                  the local host or your paired Companion PC.
                </td>
              </tr>
              <tr>
                <td className="px-4 py-3 font-medium text-white">02. System Doctor</td>
                <td className="px-4 py-3">CPU, RAM, disk percentages, top 5 process names/PIDs/memory, temp file sizes.</td>
                <td className="px-4 py-3">
                  Summary metrics sent to AI inference for diagnostic guidance; metrics are read
                  live without permanent history persistence.
                </td>
              </tr>
              <tr>
                <td className="px-4 py-3 font-medium text-white">03. Under Maintenance</td>
                <td className="px-4 py-3">None — this module is undergoing redevelopment and is currently unavailable.</td>
                <td className="px-4 py-3">
                  Unavailable: disabled in the Web UI and protected on public{" "}
                  <code>/api/module-03*</code> routes with HTTP <code>503</code>. A new automation
                  experience is coming soon; no user data is collected, routed, or stored for this slot.
                </td>
              </tr>
              <tr>
                <td className="px-4 py-3 font-medium text-white">04. YouTube Smart Notes</td>
                <td className="px-4 py-3">Submitted YouTube video URLs, fetched captions/transcripts, preferences.</td>
                <td className="px-4 py-3">
                  Video links/transcripts sent to AI providers (or Gemini multimodal video URI);
                  structured Markdown notes and history persist per user in{" "}
                  <code>public.youtube_notes</code> (RLS-enforced), with optional PDF storage in
                  private bucket <code>aloa-private</code> and on-demand PDF regeneration.
                </td>
              </tr>
              <tr>
                <td className="px-4 py-3 font-medium text-white">05. Exam Pilot</td>
                <td className="px-4 py-3">Screen capture regions, Tesseract OCR extracted text, pasted MCQ text.</td>
                <td className="px-4 py-3">
                  Stateless: extracted text or JPEG screenshots are sent to AI Vision/LLM endpoints
                  for transient inference without database storage; paired desktop agents
                  authenticate via registered <code>agent_id</code>.
                </td>
              </tr>
              <tr>
                <td className="px-4 py-3 font-medium text-white">06. Code Healer</td>
                <td className="px-4 py-3">Project names, scanned code excerpts, terminal error traces, chat prompts.</td>
                <td className="px-4 py-3">
                  Code excerpts and tracebacks sent to AI providers for local patching (creating{" "}
                  <code>.bak</code> backups); only credential-redacted, path-stripped operation
                  summaries persist in <code>public.code_healer_history</code> (full source code is
                  not saved in Supabase).
                </td>
              </tr>
              <tr>
                <td className="px-4 py-3 font-medium text-white">07. Cloud Healer</td>
                <td className="px-4 py-3">GitHub repo URLs, Personal Access Tokens (PATs), cloned code files, commit messages.</td>
                <td className="px-4 py-3">
                  Repos shallow-cloned to temporary session folders owned by your{" "}
                  <code>user_id</code>; embedded PATs are stripped immediately from temporary{" "}
                  <code>.git/config</code> and redacted from logs. Only sanitized metadata (
                  <code>owner/repo</code>, branch, summaries, PR URL) persists in{" "}
                  <code>public.cloud_healer_history</code>; PATs are never stored in Supabase.
                </td>
              </tr>
              <tr>
                <td className="px-4 py-3 font-medium text-white">08. Auto-Deployer</td>
                <td className="px-4 py-3">Uploaded code bundles, scanned local/GitHub projects, env key names, platform tokens.</td>
                <td className="px-4 py-3">
                  Temp workspaces isolated per owner; tokens passed transiently to GitHub, Render, or
                  Vercel APIs solely during triggered deployments and never saved. Only status,
                  sanitized URLs, non-secret env key names, and redacted error summaries persist in{" "}
                  <code>public.deployment_history</code>.
                </td>
              </tr>
              <tr>
                <td className="px-4 py-3 font-medium text-white">09. Resume Engine</td>
                <td className="px-4 py-3">Resumes, imported PDFs, contact links, experience/internships, job descriptions.</td>
                <td className="px-4 py-3">
                  Text sent to AI providers for parsing, STAR rewriting, and ATS scoring; structured
                  resume profiles and template preferences persist per user in{" "}
                  <code>public.resumes</code> (RLS-enforced). Exported PDFs are generated on demand
                  rather than duplicated in storage.
                </td>
              </tr>
              <tr>
                <td className="px-4 py-3 font-medium text-white">10. ALOA Radar</td>
                <td className="px-4 py-3">Developer name, target role, interests, watchlist tags, optional linked resume ID.</td>
                <td className="px-4 py-3">
                  Watchlist preferences, ownership-verified <code>selected_resume_id</code> link (
                  <code>ON DELETE SET NULL</code>), bounded career excerpt, and daily brief cache
                  persist in <code>public.radar_preferences</code>; fetches public feeds (HN, Dev.to,
                  GitHub, Reddit, Google News RSS, PyPI, npm) alongside AI synthesis.
                </td>
              </tr>
            </tbody>
          </table>
        </div>
      </section>

      {/* 08 */}
      <section id="companion-agent" aria-labelledby="heading-companion-agent" className="scroll-mt-28 space-y-4">
        <h2 id="heading-companion-agent" className="text-2xl font-medium tracking-tight text-white">
          8. Companion Agent Permissions, Device Pairing, and Local vs. Cloud Processing
        </h2>
        <p>
          When running the optional Windows Companion Agent (<code>aloa_agent</code>), the desktop
          executable opens an outbound WebSocket tunnel (<code>wss</code>/<code>ws</code> to{" "}
          <code>/ws/agent</code>) and transmits your computer hostname, operating system version,
          and client version to generate a one-time 6-character pairing code (5-minute expiration,
          rate-limited to 5 attempts per minute per session).
        </p>
        <p>
          Once paired in the web UI, the backend locks the paired session exclusively to your
          verified Supabase <code>user_id</code> so no other account can inspect metrics or dispatch
          actions to your laptop. In standard GUI mode, mutating desktop actions (app
          install/uninstall/close, cleanup, process kill, project run, file patching, Exam Pilot
          start, and Git push) display an explicit desktop confirmation dialog before executing. Note
          that launching the agent with the optional headless flag (<code>--no-ui</code>) disables
          graphical confirmation dialogs; local vs. cloud direct filesystem access is separately
          restricted when <code>ALOA_CLOUD_MODE</code> or non-Windows cloud runtime is active.
        </p>
      </section>

      {/* 09 */}
      <section id="ai-providers" aria-labelledby="heading-ai-providers" className="scroll-mt-28 space-y-4">
        <h2 id="ai-providers" className="text-2xl font-medium tracking-tight text-white">
          9. Third-Party AI Providers and External Data Transmission
        </h2>
        <p>
          To power reasoning, code repair, summarization, ATS analysis, and OCR interpretation, ALOA
          V3 routes requests dynamically through a server-side multi-provider failover router (
          <code>features/ai_router.py</code> and feature integrations) to one or more of the
          following third-party inference APIs configured in the server environment:
        </p>
        <ul className="list-disc pl-6 space-y-1.5">
          <li><strong>Google Gemini API</strong> (<code>generativelanguage.googleapis.com</code>)</li>
          <li><strong>Groq</strong> (<code>api.groq.com</code>)</li>
          <li><strong>OpenRouter</strong> (<code>openrouter.ai</code>)</li>
          <li><strong>Cohere</strong> (<code>api.cohere.com</code>)</li>
          <li><strong>Mistral AI</strong> (<code>api.mistral.ai</code>)</li>
          <li><strong>Hugging Face Inference Router</strong> (<code>router.huggingface.co</code>)</li>
          <li><strong>AWS Bedrock</strong> (optional, when configured with a Bedrock runtime key in Cloud Healer)</li>
        </ul>
        <p className="rounded-xl border border-amber-400/20 bg-amber-400/[0.05] px-4 py-3 text-sm text-neutral-200">
          <strong>Important Honesty Disclosure on AI Retention &amp; Training:</strong> Because ALOA
          V3 routes requests using developer/API-tier keys across external third-party AI APIs,{" "}
          <strong>
            we cannot and do not guarantee that prompts, uploaded files, screenshots, or code
            snippets transmitted to external AI providers are never retained, logged for abuse
            monitoring, or used to improve models.
          </strong>{" "}
          Data handling by those providers is governed solely by each provider&apos;s applicable API
          tier terms and privacy policy. Do not input confidential secrets, government IDs, financial
          credentials, or protected third-party intellectual property you are not authorized to share
          with external cloud AI APIs.
        </p>
      </section>

      {/* 10 */}
      <section id="github-deploy" aria-labelledby="heading-github-deploy" className="scroll-mt-28 space-y-4">
        <h2 id="heading-github-deploy" className="text-2xl font-medium tracking-tight text-white">
          10. GitHub Integrations and Personal Access Token Handling
        </h2>
        <p>
          When you use <strong>Cloud Healer</strong> or <strong>Auto-Deployer</strong>, your
          repository URLs, GitHub Personal Access Tokens (PATs), Render API keys, or Vercel tokens
          are submitted over HTTPS to the FastAPI backend purely to validate tokens, clone
          repositories into isolated temporary directories, commit/push user-approved fixes, or
          provision deployments on GitHub, Render, and Vercel. Cloud Healer immediately removes
          embedded PAT credentials from temporary local <code>.git/config</code> files after cloning
          and redacts tokens from git error output before storing sanitized operation history.
          External tokens and secret env values are never written to <code>public.profiles</code>,{" "}
          <code>public.cloud_healer_history</code>, or <code>public.deployment_history</code>,
          remaining only in active server memory/session state until cleared or container restart.
          You should still revoke temporary PATs and deployment tokens when no longer needed.
        </p>
      </section>

      {/* 11 */}
      <section id="hosting-infra" aria-labelledby="heading-hosting-infra" className="scroll-mt-28 space-y-4">
        <h2 id="heading-hosting-infra" className="text-2xl font-medium tracking-tight text-white">
          11. Vercel, Render, and Supabase Hosting Infrastructure
        </h2>
        <ul className="list-disc pl-6 space-y-2">
          <li>
            <strong>Vercel:</strong> Serves the Next.js 14 frontend application at{" "}
            <code>www.aloav3.com</code>, handles SSR middleware/cookies, and processes OAuth{" "}
            <code>/auth/callback</code> requests. Standard web request logs/IP metadata may be
            processed by Vercel infrastructure under Vercel&apos;s Privacy Policy.
          </li>
          <li>
            <strong>Render:</strong> Hosts the Python FastAPI backend API and WebSocket agent gateway
            for transient execution and ephemeral temporary workspaces (such as shallow clones in
            Cloud Healer and upload bundles in Auto-Deployer), which are discarded when sessions are
            deleted or containers rebuild/restart.
          </li>
          <li>
            <strong>Supabase:</strong> Stores durable user-specific records in PostgreSQL (
            <code>profiles</code>, <code>youtube_notes</code>, <code>resumes</code>,{" "}
            <code>radar_preferences</code>, and history tables) plus optional private PDF files in
            the <code>aloa-private</code> bucket so your saved work remains available across Render
            restarts.
          </li>
        </ul>
      </section>

      {/* 12 */}
      <section id="retention-rights" aria-labelledby="heading-retention-rights" className="scroll-mt-28 space-y-4">
        <h2 id="retention-rights" className="text-2xl font-medium tracking-tight text-white">
          12. Data Retention, User Rights, and Current Limitations
        </h2>
        <p>
          <strong>Retention:</strong> Your Supabase authentication account,{" "}
          <code>public.profiles</code> row, and persistent module records/private PDFs (YouTube
          Notes, saved Resumes, ALOA Radar preferences/daily brief cache, and sanitized Code Healer,
          Cloud Healer, and Auto-Deployer history entries) remain stored in Supabase until you delete
          them via module controls or your account is deleted (triggering{" "}
          <code>ON DELETE CASCADE</code>). Temporary Render execution workspaces (Cloud Healer clones
          and Auto-Deployer upload bundles) remain ephemeral and are cleared on workspace deletion or
          container restarts.
        </p>
        <div className="rounded-xl border border-white/[0.08] bg-white/[0.02] p-5 space-y-3">
          <h3 className="text-base font-medium text-white">
            What You Can Control Directly vs. Manual Support Requests (Actual Current State)
          </h3>
          <ul className="list-disc pl-6 space-y-2 text-sm text-neutral-300">
            <li>
              <strong>Available Self-Service Controls:</strong> You can update your profile{" "}
              <code>first_name</code> and <code>last_name</code> directly from the Navbar account
              menu, sign out anytime, view/reopen/download/delete saved YouTube Notes (along with
              their private PDF files), create/edit/delete saved Resumes, link/unlink resumes in ALOA
              Radar, delete individual Code Healer, Cloud Healer, and Auto-Deployer history records,
              delete active temporary workspaces, disconnect local Windows Companion pairing, and
              withdraw Google OAuth consent anytime via your Google Account Third-Party Connections
              settings.
            </li>
            <li>
              <strong>Current Feature Limitation (Full Account Deletion &amp; Bulk Export):</strong>{" "}
              While individual module records and PDFs can be deleted directly inside the web
              dashboard, ALOA V3 does <strong>not currently provide a single self-serve &ldquo;Delete
              Account&rdquo; button</strong> or automated bulk archive export tool for removing your
              underlying <code>auth.users</code> and <code>public.profiles</code> identity row.
            </li>
            <li>
              <strong>How to Request Account Removal, Access, or Correction:</strong> Send a request to{" "}
              <a href="mailto:hello.aloav3@gmail.com" className="text-sky-400 hover:underline">
                hello.aloav3@gmail.com
              </a>{" "}
              from the email address associated with your account specifying whether you want
              profile data corrected, exported, or your Supabase account and cascading user records
              deleted. The project maintainer handles requests manually on a best-effort basis; deletion
              removes data controlled by ALOA V3 but cannot recall data already sent to third-party
              AI APIs, GitHub repositories, Render, or Vercel.
            </li>
          </ul>
        </div>
      </section>

      {/* 13 */}
      <section id="security-incidents" aria-labelledby="heading-security-incidents" className="scroll-mt-28 space-y-4">
        <h2 id="security-incidents" className="text-2xl font-medium tracking-tight text-white">
          13. Security Measures, Limitations, and Incident Communication
        </h2>
        <p>
          Implemented technical safeguards include HTTPS/WSS transport encryption in production,
          Supabase Row Level Security across <code>public.profiles</code>, all six module tables, and
          private <code>aloa-private</code> Storage objects, cross-table resume ownership triggers,
          JWT-forwarded PostgREST queries without service-role keys, asymmetric <code>ES256</code>{" "}
          JWT validation on protected backend routes, regex-based secret/token and local-path
          redaction prior to history persistence, immediate <code>.git/config</code> PAT removal,
          cross-user cleanup of browser storage and paired device sessions, canonical path-traversal
          guards, strict Winget identifier sanitization, protected OS-process termination blocklists,
          and keeping privileged secrets out of frontend bundles.
        </p>
        <p>
          However, ALOA V3 is an experimental software system originally initiated as an academic
          project and running on free-tier cloud
          infrastructure without formal enterprise certifications (such as SOC 2 or ISO 27001), and no
          web platform or local execution agent can guarantee absolute security. If we become aware
          of a confirmed unauthorized breach affecting stored user records, we will notify affected
          registered users via their account email address or a prominent notice on{" "}
          <code>https://www.aloav3.com</code> as soon as practicable.
        </p>
      </section>

      {/* 14 */}
      <section id="children-age" aria-labelledby="heading-children-age" className="scroll-mt-28 space-y-4">
        <h2 id="children-age" className="text-2xl font-medium tracking-tight text-white">
          14. Children&apos;s Privacy and Age Requirements
        </h2>
        <p>
          ALOA V3 is intended for university students, developers, and adult users. We do not
          knowingly collect personal data from children under the age of <strong>13</strong> (or
          under <strong>18</strong> without verifiable parental or legal guardian consent where
          required by applicable law, including the Digital Personal Data Protection Act, 2023 in
          India). If you believe a minor has submitted personal information without required consent,
          please contact{" "}
          <a href="mailto:hello.aloav3@gmail.com" className="text-sky-400 hover:underline">
            hello.aloav3@gmail.com
          </a>{" "}
          for manual removal.
        </p>
      </section>

      {/* 15 */}
      <section id="policy-changes" aria-labelledby="heading-policy-changes" className="scroll-mt-28 space-y-4">
        <h2 id="policy-changes" className="text-2xl font-medium tracking-tight text-white">
          15. Changes to This Privacy Policy
        </h2>
        <p>
          As ALOA V3 evolves, this Privacy Policy may be updated to reflect newly added features,
          database fields, AI integrations, or legal requirements. Revisions will update the{" "}
          <strong>Last Updated</strong> date at the top of this page, and continued use after
          publication constitutes acknowledgment of the updated terms.
        </p>
      </section>

      {/* 16 */}
      <section id="contact" aria-labelledby="heading-contact" className="scroll-mt-28 space-y-4">
        <h2 id="heading-contact" className="text-2xl font-medium tracking-tight text-white">
          16. Official Privacy and Support Contact
        </h2>
        <p>
          For privacy questions, Google OAuth data inquiries, consent withdrawal help, or manual
          account/data deletion requests:
        </p>
        <div className="rounded-xl border border-white/[0.08] bg-white/[0.02] p-5 text-sm space-y-1.5">
          <p className="text-white font-medium">ALOA V3 — Autonomous Laptop Operating Agent</p>
          <p className="text-neutral-300">
            Creator &amp; Maintainer: Piyush Pal (Publisher: ALOA V3)
          </p>
          <p className="text-neutral-400">
            Academic Origin: Originally submitted as a B.Tech CSE Major Project, Medi-Caps University, Indore, India
          </p>
          <p className="text-neutral-300">
            Website:{" "}
            <a href="https://www.aloav3.com" className="text-sky-400 hover:underline">
              https://www.aloav3.com
            </a>
          </p>
          <p className="text-neutral-300">
            Support &amp; Privacy Email:{" "}
            <a href="mailto:hello.aloav3@gmail.com" className="text-sky-400 hover:underline">
              hello.aloav3@gmail.com
            </a>
          </p>
        </div>
      </section>
    </LegalDocumentShell>
  );
}
