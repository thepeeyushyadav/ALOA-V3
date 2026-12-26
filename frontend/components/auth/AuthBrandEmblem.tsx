"use client";

import Link from "next/link";
import { motion } from "framer-motion";

interface AuthBrandEmblemProps {
  compact?: boolean;
}

/**
 * Top-center ALOA V3 brand emblem matching the auth design suite,
 * wrapped in subtle organic breathing motion and linking home cleanly.
 */
export default function AuthBrandEmblem({ compact = false }: AuthBrandEmblemProps) {
  const sizePx = compact ? 40 : 48;

  return (
    <Link
      href="/"
      aria-label="ALOA V3 Home"
      title="Return to ALOA V3 Home"
      className="group inline-flex items-center justify-center rounded-full p-1 transition-transform duration-300 hover:scale-105 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-white/60"
    >
      <motion.div
        animate={{
          opacity: [0.94, 1, 0.94],
          filter: [
            "drop-shadow(0 0 8px rgba(168,85,247,0.35))",
            "drop-shadow(0 0 18px rgba(192,132,252,0.65))",
            "drop-shadow(0 0 8px rgba(168,85,247,0.35))",
          ],
        }}
        transition={{
          duration: 3.6,
          repeat: Infinity,
          ease: "easeInOut",
        }}
        className="flex items-center justify-center rounded-full border border-white/25 bg-[#120024]/85 p-1 backdrop-blur-md shadow-xl"
        style={{ width: sizePx, height: sizePx }}
      >
        {/* eslint-disable-next-line @next/next/no-img-element */}
        <img
          src="/images/Logo/aloa-v3-mark-dark.png"
          alt="ALOA V3"
          className="h-full w-full rounded-full object-cover"
        />
      </motion.div>
    </Link>
  );
}
