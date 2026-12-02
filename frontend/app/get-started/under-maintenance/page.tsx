"use client";

import Link from "next/link";
import { ArrowLeft, Wrench, ShieldCheck, BookOpen } from "lucide-react";
import Navbar from "@/components/Navbar";
import Footer from "@/components/Footer";

export default function Module03UnderMaintenancePage() {
  return (
    <main className="min-h-screen bg-[#0A0A0A] text-white flex flex-col">
      <Navbar variant="dark" />

      <div className="flex-1 max-w-2xl w-full mx-auto px-6 py-12 pb-24">
        <Link
          href="/get-started"
          className="inline-flex items-center gap-2 text-sm text-neutral-500 hover:text-white transition-colors mb-8"
        >
          <ArrowLeft size={14} />
          <span>Back to modules</span>
        </Link>

        <div className="flex items-center gap-3 mb-3">
          <span className="text-xs font-mono text-neutral-500">03 / 10</span>
          <span className="text-xs text-neutral-400 bg-white/[0.04] border border-white/10 px-2.5 py-0.5 rounded-full">
            Productivity
          </span>
          <span className="text-[11px] font-mono uppercase tracking-wider px-2.5 py-0.5 rounded-full bg-amber-500/10 border border-amber-500/30 text-amber-300 inline-flex items-center gap-1.5">
            <Wrench size={11} />
            Unavailable
          </span>
        </div>

        <div className="rounded-2xl bg-white/[0.03] border border-amber-500/25 p-8 space-y-6">
          <div className="flex items-start gap-4">
            <div className="w-12 h-12 rounded-2xl bg-amber-500/10 border border-amber-500/25 flex items-center justify-center shrink-0">
              <Wrench size={22} className="text-amber-300" />
            </div>
            <div>
              <h1 className="text-2xl sm:text-3xl font-light tracking-tight text-white">
                Under Maintenance
              </h1>
              <p className="text-sm text-neutral-400 mt-2 leading-relaxed">
                This module is undergoing redevelopment. A new automation experience is coming soon.
              </p>
            </div>
          </div>

          <div className="rounded-xl bg-black/40 border border-white/[0.06] p-4 flex items-start gap-3">
            <ShieldCheck size={16} className="text-sky-400 shrink-0 mt-0.5" />
            <div className="text-xs text-neutral-400 leading-relaxed space-y-1">
              <p className="text-neutral-200 font-medium">Access disabled &amp; zero data stored</p>
              <p>
                Module 03 is currently unavailable across the web dashboard and public API (HTTP 503 protection active). No user data is processed or stored for this slot while the remaining nine modules continue to operate normally.
              </p>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-3 pt-2">
            <Link
              href="/get-started"
              className="inline-flex items-center gap-2 bg-white text-black text-sm font-medium rounded-full px-5 py-2.5 hover:bg-neutral-200 transition-colors"
            >
              <ArrowLeft size={14} />
              <span>Explore Active Modules</span>
            </Link>
            <Link
              href="/docs#doc-under-maintenance"
              className="inline-flex items-center gap-2 border border-white/15 text-neutral-200 hover:border-white/30 text-sm font-medium rounded-full px-5 py-2.5 transition-colors"
            >
              <BookOpen size={14} />
              <span>Module Documentation</span>
            </Link>
          </div>
        </div>
      </div>

      <Footer />
    </main>
  );
}
