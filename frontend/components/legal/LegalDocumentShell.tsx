import Link from "next/link";
import type { ReactNode } from "react";
import { ArrowLeft, ChevronDown, FileText, Mail, ShieldCheck } from "lucide-react";
import Navbar from "@/components/Navbar";
import Footer from "@/components/Footer";

export interface LegalTocItem {
  id: string;
  number: string;
  title: string;
}

interface LegalDocumentShellProps {
  badge: string;
  title: string;
  subtitle: string;
  effectiveDate: string;
  lastUpdated: string;
  counterpartLabel: string;
  counterpartHref: "/privacy-policy" | "/terms-of-service";
  toc: LegalTocItem[];
  children: ReactNode;
}

/**
 * Shared dark editorial shell matching ALOA V3's documentation & marketing pages.
 * Keeps typography clean and avoids unnecessary animations for accessible legal reading.
 */
export default function LegalDocumentShell({
  badge,
  title,
  subtitle,
  effectiveDate,
  lastUpdated,
  counterpartLabel,
  counterpartHref,
  toc,
  children,
}: LegalDocumentShellProps) {
  return (
    <div className="min-h-screen bg-[#0A0A0A] text-white selection:bg-sky-400/20 selection:text-white flex flex-col">
      <div className="sticky top-0 z-50">
        <Navbar variant="dark" />
      </div>

      {/* Document Header */}
      <header className="relative border-b border-white/[0.08] bg-[#0A0A0A] pt-14 pb-12 sm:pt-20 sm:pb-16">
        <div
          aria-hidden="true"
          className="pointer-events-none absolute inset-0 opacity-25"
          style={{
            backgroundImage:
              "linear-gradient(to right, rgba(255,255,255,0.04) 1px, transparent 1px), linear-gradient(to bottom, rgba(255,255,255,0.04) 1px, transparent 1px)",
            backgroundSize: "64px 64px",
            maskImage:
              "radial-gradient(ellipse 75% 65% at 50% 45%, #000 25%, transparent 82%)",
            WebkitMaskImage:
              "radial-gradient(ellipse 75% 65% at 50% 45%, #000 25%, transparent 82%)",
          }}
        />

        <div className="relative z-10 mx-auto max-w-7xl px-6 md:px-12">
          <div className="flex flex-wrap items-center justify-between gap-4 mb-8">
            <Link
              href="/"
              className="inline-flex items-center gap-2 text-xs font-medium text-neutral-400 hover:text-white transition-colors"
            >
              <ArrowLeft size={14} />
              <span>Back to Home</span>
            </Link>

            <Link
              href={counterpartHref}
              className="inline-flex items-center gap-2 rounded-full border border-white/15 bg-white/[0.03] px-4 py-1.5 text-xs font-medium text-neutral-200 hover:border-white/30 hover:bg-white/[0.07] transition-colors"
            >
              {counterpartHref === "/privacy-policy" ? (
                <ShieldCheck size={14} className="text-sky-400" />
              ) : (
                <FileText size={14} className="text-sky-400" />
              )}
              <span>Read {counterpartLabel}</span>
            </Link>
          </div>

          <div className="flex items-center gap-3 mb-5">
            <span className="text-[11px] font-medium tracking-[0.26em] uppercase text-sky-400">
              {badge}
            </span>
            <span className="h-px w-10 bg-white/20" aria-hidden="true" />
            <span className="text-[11px] font-mono text-neutral-500">ALOA V3</span>
          </div>

          <h1 className="text-4xl sm:text-5xl md:text-6xl font-light tracking-tight leading-[1.06] text-white max-w-4xl">
            {title}
          </h1>

          <p className="mt-5 max-w-3xl text-base sm:text-lg font-light leading-relaxed text-neutral-400">
            {subtitle}
          </p>

          {/* Verified Document Metadata Bar */}
          <div className="mt-8 grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3 pt-7 border-t border-white/[0.08]">
            <div className="rounded-xl border border-white/[0.08] bg-white/[0.02] px-4 py-3">
              <p className="text-[11px] uppercase tracking-wider text-neutral-500">
                Effective Date
              </p>
              <p className="mt-1 text-sm font-medium text-neutral-200">{effectiveDate}</p>
            </div>
            <div className="rounded-xl border border-white/[0.08] bg-white/[0.02] px-4 py-3">
              <p className="text-[11px] uppercase tracking-wider text-neutral-500">
                Last Updated
              </p>
              <p className="mt-1 text-sm font-medium text-neutral-200">{lastUpdated}</p>
            </div>
            <div className="rounded-xl border border-white/[0.08] bg-white/[0.02] px-4 py-3">
              <p className="text-[11px] uppercase tracking-wider text-neutral-500">
                Creator &amp; Maintainer
              </p>
              <p className="mt-1 text-sm font-medium text-neutral-200">
                Piyush Pal · Origin: Medi-Caps University Project
              </p>
            </div>
            <div className="rounded-xl border border-white/[0.08] bg-white/[0.02] px-4 py-3">
              <p className="text-[11px] uppercase tracking-wider text-neutral-500">
                Official Support
              </p>
              <a
                href="mailto:hello.aloav3@gmail.com"
                className="mt-1 inline-flex items-center gap-1.5 text-sm font-medium text-sky-400 hover:text-sky-300 transition-colors"
              >
                <Mail size={13} />
                <span>hello.aloav3@gmail.com</span>
              </a>
            </div>
          </div>
        </div>
      </header>

      {/* Main Content + Sticky Table of Contents */}
      <main className="flex-1 mx-auto w-full max-w-7xl px-6 md:px-12 py-12 sm:py-16">
        <div className="flex flex-col lg:flex-row gap-10 lg:gap-14 items-start">
          {/* Mobile / Tablet Quick Jump Menu */}
          <details className="w-full lg:hidden rounded-2xl border border-white/[0.08] bg-white/[0.02] p-4">
            <summary className="flex cursor-pointer list-none items-center justify-between text-sm font-medium text-white">
              <span>Table of Contents ({toc.length} Sections)</span>
              <ChevronDown size={16} className="text-neutral-400" />
            </summary>
            <nav aria-label="Mobile table of contents" className="mt-4 pt-3 border-t border-white/[0.06]">
              <ol className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                {toc.map((item) => (
                  <li key={item.id}>
                    <a
                      href={`#${item.id}`}
                      className="flex items-baseline gap-2 rounded-lg px-2 py-1.5 text-xs text-neutral-300 hover:bg-white/[0.05] hover:text-white transition-colors"
                    >
                      <span className="font-mono text-neutral-500">{item.number}</span>
                      <span>{item.title}</span>
                    </a>
                  </li>
                ))}
              </ol>
            </nav>
          </details>

          {/* Desktop Sticky Sidebar Navigation */}
          <aside className="hidden lg:block w-72 shrink-0 sticky top-28">
            <nav
              aria-label="Table of contents"
              className="rounded-2xl border border-white/[0.08] bg-white/[0.02] p-5 max-h-[calc(100vh-140px)] overflow-y-auto"
            >
              <p className="text-[11px] font-medium tracking-[0.2em] uppercase text-neutral-500 mb-4">
                Contents
              </p>
              <ol className="space-y-1.5">
                {toc.map((item) => (
                  <li key={item.id}>
                    <a
                      href={`#${item.id}`}
                      className="group flex items-baseline gap-2.5 rounded-lg px-2.5 py-1.5 text-[13px] leading-snug text-neutral-400 hover:bg-white/[0.05] hover:text-white transition-colors"
                    >
                      <span className="font-mono text-[11px] text-neutral-600 group-hover:text-sky-400 shrink-0">
                        {item.number}
                      </span>
                      <span>{item.title}</span>
                    </a>
                  </li>
                ))}
              </ol>
            </nav>
          </aside>

          {/* Document Article Body */}
          <article className="min-w-0 flex-1 max-w-4xl space-y-12 text-[15px] leading-[1.78] text-neutral-300">
            {children}
          </article>
        </div>
      </main>

      <Footer />
    </div>
  );
}
