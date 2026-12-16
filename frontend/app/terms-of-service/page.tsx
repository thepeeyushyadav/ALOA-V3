import type { Metadata } from "next";
import Link from "next/link";
import LegalDocumentShell, { type LegalTocItem } from "@/components/legal/LegalDocumentShell";

export const metadata: Metadata = {
  title: "Terms of Service — ALOA V3 (Autonomous Laptop Operating Agent)",
  description:
    "Terms of Service governing access to ALOA V3, Companion Agent desktop execution permissions, AI output limitations, academic integrity, and licensing disclosures.",
  alternates: {
    canonical: "https://www.aloav3.com/terms-of-service",
  },
  openGraph: {
    title: "Terms of Service — ALOA V3",
    description:
      "Terms and conditions for using ALOA V3 web automation, system execution, and cloud deployment tools.",
    url: "https://www.aloav3.com/terms-of-service",
    type: "website",
  },
  robots: {
    index: true,
    follow: true,
  },
};

const TOC: LegalTocItem[] = [
  { id: "acceptance", number: "01", title: "Acceptance of Terms" },
  { id: "service-scope", number: "02", title: "Service Description & Scope" },
  { id: "academic-status", number: "03", title: "Academic & Experimental Nature" },
  { id: "eligibility", number: "04", title: "Eligibility & Account Security" },
  { id: "acceptable-use", number: "05", title: "Acceptable Use & Prohibitions" },
  { id: "automation-auth", number: "06", title: "Authorization of AI & Device Ops" },
  { id: "companion-perms", number: "07", title: "Companion Agent Permissions" },
  { id: "ai-limitations", number: "08", title: "AI Accuracy Limitations" },
  { id: "system-risks", number: "09", title: "System & Execution Risks" },
  { id: "backups-review", number: "10", title: "Backups & Mandatory Review" },
  { id: "academic-integrity", number: "11", title: "Academic Integrity & Assessments" },
  { id: "github-cloud", number: "12", title: "GitHub, Cloud & Credentials" },
  { id: "third-party-services", number: "13", title: "Third-Party Dependencies" },
  { id: "ip-licensing", number: "14", title: "Intellectual Property & License" },
  { id: "user-content", number: "15", title: "User Content Ownership" },
  { id: "availability", number: "16", title: "Availability & Modifications" },
  { id: "termination", number: "17", title: "Suspension & Termination" },
  { id: "disclaimers", number: "18", title: "Warranties & Liability Limits" },
  { id: "governing-law", number: "19", title: "Applicable Law & Disputes" },
  { id: "changes", number: "20", title: "Changes to These Terms" },
  { id: "contact", number: "21", title: "Official Contact Information" },
];

export default function TermsOfServicePage() {
  return (
    <LegalDocumentShell
      badge="Terms of Service"
      title="Terms of Service"
      subtitle="Clear responsibilities, automation risks, academic integrity rules, and technical boundaries governing your use of the ALOA V3 web application, API backend, and local Companion Agent."
      effectiveDate="December 2, 2026"
      lastUpdated="December 16, 2026"
      counterpartLabel="Privacy Policy"
      counterpartHref="/privacy-policy"
      toc={TOC}
    >
      {/* 01 */}
      <section id="acceptance" aria-labelledby="heading-acceptance" className="scroll-mt-28 space-y-4">
        <h2 id="heading-acceptance" className="text-2xl font-medium tracking-tight text-white">
          1. Acceptance of Terms
        </h2>
        <p>
          By creating an account, signing in (including via Email OTP or Google OAuth), downloading
          or running the Windows Companion Agent, or accessing any workspace route on{" "}
          <a href="https://www.aloav3.com" className="text-sky-400 hover:underline">
            https://www.aloav3.com
          </a>
          , you agree to be bound by these Terms of Service and our{" "}
          <Link href="/privacy-policy" className="text-sky-400 hover:underline">
            Privacy Policy
          </Link>
          . If you do not agree, do not create an account or operate ALOA V3.
        </p>
      </section>

      {/* 02 */}
      <section id="service-scope" aria-labelledby="heading-service-scope" className="scroll-mt-28 space-y-4">
        <h2 id="heading-service-scope" className="text-2xl font-medium tracking-tight text-white">
          2. Description and Scope of the Service
        </h2>
        <p>
          <strong>ALOA V3</strong> (<strong>Autonomous Laptop Operating Agent</strong>) is a hybrid
          developer and productivity platform combining a Next.js web interface, a FastAPI cloud
          backend, Supabase authentication, PostgreSQL Row Level Security storage, private PDF
          storage (<code>aloa-private</code>), multi-provider AI reasoning pipelines, and an optional
          Windows Companion Agent (<code>aloa_agent</code>). Active web modules include App
          App Manager, System Doctor, YouTube Smart Notes, Exam Pilot, Code Healer, Cloud Healer,
          Auto-Deployer, Resume Engine, and ALOA Radar. <strong>Module 03 (Under Maintenance)</strong>{" "}
          is currently unavailable (disabled in the web UI and returning HTTP <code>503</code> on
          public <code>/api/module-03*</code> endpoints) while undergoing redevelopment for a future
          automation experience.
        </p>
      </section>

      {/* 03 */}
      <section id="academic-status" aria-labelledby="heading-academic-status" className="scroll-mt-28 space-y-4">
        <h2 id="heading-academic-status" className="text-2xl font-medium tracking-tight text-white">
          3. Academic and Experimental Nature of the Project
        </h2>
        <p>
          ALOA V3 is created, maintained, and intended to be independently operated by{" "}
          <strong>Piyush Pal</strong> (published as <strong>ALOA V3</strong> at{" "}
          <a href="https://aloav3.com" className="text-sky-400 hover:underline">
            https://aloav3.com
          </a>
          ). It originated in connection with a{" "}
          <strong>B.Tech Computer Science and Engineering major academic project</strong>{" "}
          submission at <strong>Medi-Caps University, Indore, India</strong>. ALOA V3 is{" "}
          <strong>not</strong> offered by a registered commercial corporation or managed
          enterprise vendor, and Medi-Caps University does not own, operate, endorse, certify,
          guarantee, or accept liability for ALOA V3, its live deployment, or user outcomes.
          Features are provided as evolving engineering software that may change or behave
          unpredictably.
        </p>
      </section>

      {/* 04 */}
      <section id="eligibility" aria-labelledby="heading-eligibility" className="scroll-mt-28 space-y-4">
        <h2 id="heading-eligibility" className="text-2xl font-medium tracking-tight text-white">
          4. User Eligibility and Account Responsibilities
        </h2>
        <p>
          You must be legally permitted under the laws of your jurisdiction to enter into these
          Terms (at least 13 years old globally, and where required such as in India, at least 18
          years old or acting with verifiable parent/guardian consent). You agree to provide accurate
          registration details, safeguard your password, email OTP codes, paired device pairing codes,
          and third-party PATs/API keys, and remain accountable for all activity performed under your
          authenticated account.
        </p>
      </section>

      {/* 05 */}
      <section id="acceptable-use" aria-labelledby="heading-acceptable-use" className="scroll-mt-28 space-y-4">
        <h2 id="heading-acceptable-use" className="text-2xl font-medium tracking-tight text-white">
          5. Acceptable Use and Prohibited Activities
        </h2>
        <p>You agree never to use ALOA V3 to:</p>
        <ul className="list-disc pl-6 space-y-1.5">
          <li>Access, pair with, modify, or inspect devices, files, or repositories you do not own or lack explicit authorization to operate.</li>
          <li>Attempt to bypass authentication checks, JWT verification, Row Level Security, rate limits, protected OS process blocks, or path-traversal protections.</li>
          <li>Generate, distribute, or deploy malware, ransomware, exploit payloads, credential harvesters, or spam.</li>
          <li>Abuse upstream AI, Supabase, Brevo, GitHub, Render, or Vercel quotas through automated scraping or denial-of-service traffic.</li>
          <li>Engage in academic dishonesty, unauthorized examination assistance, or deceptive impersonation.</li>
        </ul>
      </section>

      {/* 06 */}
      <section id="automation-auth" aria-labelledby="heading-automation-auth" className="scroll-mt-28 space-y-4">
        <h2 id="heading-automation-auth" className="text-2xl font-medium tracking-tight text-white">
          6. Authorization for AI-Powered Automation and Device Operations
        </h2>
        <p>
          When you enter commands, connect a GitHub repository, upload source code or resumes, pair a
          Companion Agent, or trigger automation modules, you explicitly authorize ALOA V3 to
          transmit those inputs to configured backend/AI endpoints and execute the resulting actions
          across your authenticated session or paired laptop strictly at your instruction.
        </p>
      </section>

      {/* 07 */}
      <section id="companion-perms" aria-labelledby="heading-companion-perms" className="scroll-mt-28 space-y-4">
        <h2 id="heading-companion-perms" className="text-2xl font-medium tracking-tight text-white">
          7. Companion Agent Permissions and User Responsibilities
        </h2>
        <p>
          Pairing your Windows laptop using the 6-character pairing code enables the web dashboard to
          dispatch read diagnostics and OS operations to that computer over WebSockets. You are solely
          responsible for keeping the pairing code confidential and terminating the Companion Agent or
          disconnecting your session when leaving a machine unattended. In graphical UI mode, mutating
          actions trigger a confirmation modal before executing; if you choose to start{" "}
          <code>aloa_agent</code> with the command-line <code>--no-ui</code> option, graphical approval
          dialogs are disabled and you accept full responsibility for commands dispatched to that
          running instance.
        </p>
      </section>

      {/* 08 */}
      <section id="ai-limitations" aria-labelledby="heading-ai-limitations" className="scroll-mt-28 space-y-4">
        <h2 id="ai-limitations" className="text-2xl font-medium tracking-tight text-white">
          8. AI-Generated Content, Recommendations, and Accuracy Limitations
        </h2>
        <p>
          Outputs generated by App Manager, System Doctor insights, YouTube Smart Notes, Exam Pilot,
          Code Healer patches, Cloud Healer commits, Auto-Deployer build advice, Resume Engine
          bullet/ATS scoring, and ALOA Radar intelligence rely on external large language and
          vision models. AI outputs may be inaccurate, incomplete, outdated, insecure, or
          non-functional. Do not rely on ALOA V3 outputs without independent verification.
        </p>
      </section>

      {/* 09 */}
      <section id="system-risks" aria-labelledby="heading-system-risks" className="scroll-mt-28 space-y-4">
        <h2 id="system-risks" className="text-2xl font-medium tracking-tight text-white">
          9. Software Installation, System Modifications, and Automated Execution Risks
        </h2>
        <p>
          Local and paired actions such as installing or removing Windows applications via Winget,
          closing background processes, purging Windows temp files and Recycle Bin contents, running
          arbitrary project build/start scripts, or writing code patches carry inherent operational
          risks including accidental data loss, software conflicts, closed unsaved work, or system
          instability. You voluntarily assume these operational risks whenever triggering system
          execution.
        </p>
      </section>

      {/* 10 */}
      <section id="backups-review" aria-labelledby="heading-backups-review" className="scroll-mt-28 space-y-4">
        <h2 id="backups-review" className="text-2xl font-medium tracking-tight text-white">
          10. User Responsibility for Reviewing Critical Operations and Maintaining Backups
        </h2>
        <p>
          Before clicking Apply, Kill, Cleanup, Push, or Deploy, you agree to inspect generated diffs,
          target process names, target file paths, environment variables, and deployment plans. Even
          though Code Healer creates <code>.bak</code> backup copies when applying local diffs, you
          are solely responsible for maintaining full independent backups (such as committed Git
          history and offline file copies) prior to using any file, document, or system tool.
        </p>
      </section>

      {/* 11 */}
      <section id="academic-integrity" aria-labelledby="heading-academic-integrity" className="scroll-mt-28 space-y-4">
        <h2 id="academic-integrity" className="text-2xl font-medium tracking-tight text-white">
          11. Academic Integrity and Authorized Assessment Usage
        </h2>
        <p>
          Features such as <strong>Exam Pilot</strong> and <strong>YouTube Smart Notes</strong> are
          strictly restricted to authorized self-study, personal exam preparation, practice quizzes,
          accessibility research, and developer demonstrations where assistive tooling is explicitly
          permitted. You agree not to use Exam Pilot or any ALOA V3 module during graded academic
          examinations, certification tests, technical interviews, or proctored assessments in
          violation of any institution&apos;s honor code, testing organization&apos;s rules, or
          employer policy.
        </p>
      </section>

      {/* 12 */}
      <section id="github-cloud" aria-labelledby="heading-github-cloud" className="scroll-mt-28 space-y-4">
        <h2 id="github-cloud" className="text-2xl font-medium tracking-tight text-white">
          12. GitHub Integrations, Deployment Operations, and Third-Party Credentials
        </h2>
        <p>
          Using Cloud Healer or Auto-Deployer with GitHub PATs, Render API keys, or Vercel tokens
          executes real actions against external repositories and hosting platforms under your own
          account permissions. You are responsible for repository visibility (public vs. private),
          secret hygiene in uploaded folders, branch modifications, and any hosting fees, bandwidth
          overages, or quota limits incurred on GitHub, Render, or Vercel.
        </p>
      </section>

      {/* 13 */}
      <section id="third-party-services" aria-labelledby="heading-third-party-services" className="scroll-mt-28 space-y-4">
        <h2 id="third-party-services" className="text-2xl font-medium tracking-tight text-white">
          13. Third-Party Services, Availability, and Usage Limitations
        </h2>
        <p>
          ALOA V3 depends on external infrastructure and APIs including Supabase, Google OAuth, Brevo
          SMTP, Vercel, Render, GitHub, PyPI, npm, Reddit, Hacker News, Dev.to, Google News RSS,
          and external AI model providers (Gemini, Groq, OpenRouter, Cohere, Mistral, Hugging Face,
          and optional AWS Bedrock). Service outages, free-tier container cold starts, or third-party
          rate limits may interrupt availability at any time without notice.
        </p>
      </section>

      {/* 14 */}
      <section id="ip-licensing" aria-labelledby="heading-ip-licensing" className="scroll-mt-28 space-y-4">
        <h2 id="ip-licensing" className="text-2xl font-medium tracking-tight text-white">
          14. Intellectual Property and Open-Source Licensing
        </h2>
        <p>
          <strong>ALOA V3</strong> is created, maintained, and intended to be independently
          operated by <strong>Piyush Pal</strong> (published under <strong>ALOA V3</strong>).
          Future releases are transitioning toward proprietary licensing terms{" "}
          <strong>pending formal contributor and institutional rights clearance</strong>, and no
          standalone root <code>LICENSE</code> file has been activated in the repository yet.
          Historical public documentation and release <code>v3.0.0</code> referenced the{" "}
          <strong>MIT License</strong> and listed historical copyright{" "}
          <code>(c) 2026 Piyush Solanki, Mayank Sahu, Piyush Pal</code>; previously validly
          granted MIT permissions for prior public releases are not represented as revoked, and
          historical copyright acknowledgments remain preserved pending formal rights clearance.
          Open-source dependencies and integrated third-party libraries remain licensed under
          their respective copyright terms. These Terms grant you no ownership right in ALOA
          V3&apos;s branding, original visual assets, or third-party trademarks.
        </p>
      </section>

      {/* 15 */}
      <section id="user-content" aria-labelledby="heading-user-content" className="scroll-mt-28 space-y-4">
        <h2 id="user-content" className="text-2xl font-medium tracking-tight text-white">
          15. User-Generated Content and Ownership
        </h2>
        <p>
          You retain all ownership rights to your original source code, prompts, resumes,
          documents, and generated notes. By using ALOA V3, you grant the maintainers a limited
          technical license strictly to store your user-isolated records and optional private PDFs
          in Supabase (notes, resumes, Radar watchlists/brief caches, and sanitized operation
          metadata), isolate ephemeral execution workspaces on the backend host, and transmit your
          submitted inputs to the backend services, AI models, and deployment targets necessary to
          fulfill your requests. You may view or delete your saved notes, resumes, and operation
          history entries at any time via the dashboard controls.
        </p>
      </section>

      {/* 16 */}
      <section id="availability" aria-labelledby="heading-availability" className="scroll-mt-28 space-y-4">
        <h2 id="availability" className="text-2xl font-medium tracking-tight text-white">
          16. Service Availability and Modifications
        </h2>
        <p>
          As an experimental hosted deployment originally initiated during an academic project and
          currently built on free-tier cloud infrastructure, ALOA V3 offers no service level
          agreement (SLA), uptime guarantee, or guaranteed permanent retention. Ephemeral execution
          workspaces on the backend host are cleared automatically on restarts or workspace cleanup;
          while supported notes, resumes, Radar preferences, and sanitized histories persist in
          Supabase, you remain responsible for maintaining your own offline copies and Git backups.
          The creator and maintainer (Piyush Pal) may modify, place under maintenance, reset, or
          discontinue modules or public endpoints at any time without prior notice.
        </p>
      </section>

      {/* 17 */}
      <section id="termination" aria-labelledby="heading-termination" className="scroll-mt-28 space-y-4">
        <h2 id="termination" className="text-2xl font-medium tracking-tight text-white">
          17. Account Suspension and Termination
        </h2>
        <p>
          We may suspend or terminate access if an account violates Acceptable Use rules, abuses
          shared AI/email/cloud resources, or compromises platform stability. You may stop using the
          service at any time, sign out, disconnect paired agents, revoke Google OAuth consent, or
          email{" "}
          <a href="mailto:hello.aloav3@gmail.com" className="text-sky-400 hover:underline">
            hello.aloav3@gmail.com
          </a>{" "}
          to request manual account deletion.
        </p>
      </section>

      {/* 18 */}
      <section id="disclaimers" aria-labelledby="heading-disclaimers" className="scroll-mt-28 space-y-4">
        <h2 id="disclaimers" className="text-2xl font-medium tracking-tight text-white">
          18. Disclaimers of Warranties and Limitations of Liability
        </h2>
        <p>
          TO THE MAXIMUM EXTENT PERMITTED BY APPLICABLE LAW, ALOA V3 IS PROVIDED &ldquo;AS IS&rdquo;
          AND &ldquo;AS AVAILABLE&rdquo; WITHOUT WARRANTIES OF ANY KIND, EXPRESS OR IMPLIED,
          INCLUDING IMPLIED WARRANTIES OF MERCHANTABILITY, FITNESS FOR A PARTICULAR PURPOSE,
          NON-INFRINGEMENT, ACCURACY, OR SYSTEM SAFETY.
        </p>
        <p>
          TO THE MAXIMUM EXTENT PERMITTED BY APPLICABLE LAW, THE PROJECT CREATOR, MAINTAINER, AND
          HISTORICAL CONTRIBUTORS SHALL NOT BE LIABLE FOR ANY INDIRECT, INCIDENTAL, SPECIAL, CONSEQUENTIAL, OR
          EXEMPLARY DAMAGES, DATA LOSS, DEVICE MALFUNCTION, CODE REGRESSION, ACADEMIC PENALTY, OR
          THIRD-PARTY CLOUD CHARGES ARISING FROM YOUR USE OR INABILITY TO USE ALOA V3, EVEN IF
          ADVISED OF THE POSSIBILITY OF SUCH DAMAGES. Nothing in these Terms excludes liability or
          statutory consumer rights that cannot lawfully be excluded under applicable law.
        </p>
      </section>

      {/* 19 */}
      <section id="governing-law" aria-labelledby="heading-governing-law" className="scroll-mt-28 space-y-4">
        <h2 id="governing-law" className="text-2xl font-medium tracking-tight text-white">
          19. Applicable Law and Dispute Resolution
        </h2>
        <p>
          Without implying corporate registration, these Terms are governed by the applicable laws
          of India, subject to any mandatory non-waivable consumer protections in your country or
          state of residence. Before initiating formal action, both parties agree to attempt
          informal amicable resolution by contacting{" "}
          <a href="mailto:hello.aloav3@gmail.com" className="text-sky-400 hover:underline">
            hello.aloav3@gmail.com
          </a>
          .
        </p>
      </section>

      {/* 20 */}
      <section id="changes" aria-labelledby="heading-changes" className="scroll-mt-28 space-y-4">
        <h2 id="changes" className="text-2xl font-medium tracking-tight text-white">
          20. Changes to the Terms
        </h2>
        <p>
          We may update these Terms of Service periodically and reflect updates by changing the{" "}
          <strong>Last Updated</strong> date at the top of this page. Continued use of ALOA V3 after
          revisions take effect constitutes acceptance of the updated Terms.
        </p>
      </section>

      {/* 21 */}
      <section id="contact" aria-labelledby="heading-contact" className="scroll-mt-28 space-y-4">
        <h2 id="heading-contact" className="text-2xl font-medium tracking-tight text-white">
          21. Official Contact Information
        </h2>
        <div className="rounded-xl border border-white/[0.08] bg-white/[0.02] p-5 text-sm space-y-1.5">
          <p className="text-white font-medium">ALOA V3 — Autonomous Laptop Operating Agent</p>
          <p className="text-neutral-300">
            Creator &amp; Maintainer: Piyush Pal (Publisher: ALOA V3)
          </p>
          <p className="text-neutral-400">
            Academic Origin: Originally submitted as a B.Tech CSE Major Project, Medi-Caps University, Indore, India
          </p>
          <p className="text-neutral-300">
            Official Website:{" "}
            <a href="https://www.aloav3.com" className="text-sky-400 hover:underline">
              https://www.aloav3.com
            </a>
          </p>
          <p className="text-neutral-300">
            Support Email:{" "}
            <a href="mailto:hello.aloav3@gmail.com" className="text-sky-400 hover:underline">
              hello.aloav3@gmail.com
            </a>
          </p>
        </div>
      </section>
    </LegalDocumentShell>
  );
}
