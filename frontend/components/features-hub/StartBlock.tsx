"use client";

/**
 * /frontend/components/features-hub/StartBlock.tsx
 *
 * Bottom action card for each module documentation section.
 */

import { useState } from "react";
import Link from "next/link";
import { Lock, ArrowRight, Wrench } from "lucide-react";

export interface StartBlockProps {
  slug: string;
  shortName: string;
  available?: boolean;
  underMaintenance?: boolean;
}

export default function StartBlock({
  slug,
  shortName,
  available = false,
  underMaintenance = false,
}: StartBlockProps) {
  const [showTooltip, setShowTooltip] = useState(false);

  return (
    <div className="relative rounded-2xl border border-white/[0.08] bg-gradient-to-b from-white/[0.04] to-transparent p-6 md:p-8 flex flex-col sm:flex-row sm:items-center justify-between gap-6 overflow-hidden">
      {/* Left Details */}
      <div>
        <span className="text-xs font-mono tracking-[0.25em] uppercase text-neutral-500 block mb-2">
          {underMaintenance ? "Status" : "Start"}
        </span>
        <h4 className="text-xl md:text-2xl font-light text-white mb-1">
          {underMaintenance ? shortName : `Run ${shortName}`}
        </h4>
        <p className="text-xs md:text-sm text-neutral-400 font-light">
          {underMaintenance
            ? "This module is undergoing redevelopment. A new automation experience is coming soon."
            : "Requires the ALOA Agent running on your machine."}
        </p>
      </div>

      {/* Right Action Button */}
      <div className="shrink-0">
        {available ? (
          <Link
            href={`/get-started/${slug}`}
            className="inline-flex items-center gap-2 bg-white text-black text-sm font-medium rounded-full px-6 py-3 hover:bg-neutral-200 transition-colors active:scale-[0.98]"
          >
            <span>Start module</span>
            <ArrowRight size={14} />
          </Link>
        ) : (
          <div
            className="relative inline-block"
            onMouseEnter={() => setShowTooltip(true)}
            onMouseLeave={() => setShowTooltip(false)}
          >
            <button
              disabled
              aria-disabled="true"
              className={`inline-flex items-center gap-2 border text-sm font-medium rounded-full px-6 py-3 cursor-not-allowed ${
                underMaintenance
                  ? "border-amber-500/25 bg-amber-500/[0.06] text-amber-300/90"
                  : "border-white/10 bg-white/[0.02] text-neutral-500"
              }`}
            >
              {underMaintenance ? (
                <>
                  <Wrench size={13} className="text-amber-400" />
                  <span>Unavailable</span>
                </>
              ) : (
                <>
                  <Lock size={13} className="text-neutral-500" />
                  <span>Launching soon</span>
                </>
              )}
            </button>

            {showTooltip && (
              <div
                role="tooltip"
                className="absolute bottom-full right-0 sm:left-1/2 sm:-translate-x-1/2 mb-2 px-3 py-1.5 rounded-lg bg-neutral-900 border border-white/10 text-neutral-300 text-xs whitespace-nowrap shadow-xl pointer-events-none z-30"
              >
                {underMaintenance
                  ? "This module is undergoing redevelopment. A new automation experience is coming soon."
                  : "This module opens in the next release"}
              </div>
            )}
          </div>
        )}
      </div>
    </div>
  );
}
