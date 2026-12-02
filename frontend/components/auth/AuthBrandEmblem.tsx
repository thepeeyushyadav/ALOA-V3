"use client";

import Link from "next/link";
import { motion } from "framer-motion";

interface AuthBrandEmblemProps {
  compact?: boolean;
}

/**
 * Top-center geometric dual-wing emblem matching the auth design suite,
 * wrapped in subtle organic breathing motion and linking home cleanly.
 */
export default function AuthBrandEmblem({ compact = false }: AuthBrandEmblemProps) {
  const width = compact ? 38 : 44;
  const height = compact ? 26 : 30;

  return (
    <Link
      href="/"
      aria-label="ALOA V3 Home"
      title="Return to ALOA V3 Home"
      className="group inline-flex items-center justify-center rounded-full p-2 transition-transform duration-300 hover:scale-105 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-white/60"
    >
      <motion.svg
        width={width}
        height={height}
        viewBox="0 0 64 44"
        fill="none"
        xmlns="http://www.w3.org/2000/svg"
        animate={{
          opacity: [0.92, 1, 0.92],
          filter: [
            "drop-shadow(0 0 6px rgba(255,255,255,0.18))",
            "drop-shadow(0 0 14px rgba(255,255,255,0.42))",
            "drop-shadow(0 0 6px rgba(255,255,255,0.18))",
          ],
        }}
        transition={{
          duration: 3.6,
          repeat: Infinity,
          ease: "easeInOut",
        }}
      >
        <motion.path
          d="M31.5 14.5C28.2 7.8 21.3 4.2 14.8 5.2C8.8 6.1 5.6 11.4 7.7 16.9C9.1 20.6 12.6 22.1 16.4 22.4C11.7 23.3 8.1 26.8 8.3 31.4C8.5 36.8 14.3 40.3 20.4 38.7C25.8 37.2 29.7 32.8 31.5 27.6C33.3 32.8 37.2 37.2 42.6 38.7C48.7 40.3 54.5 36.8 54.7 31.4C54.9 26.8 51.3 23.3 46.6 22.4C50.4 22.1 53.9 20.6 55.3 16.9C57.4 11.4 54.2 6.1 48.2 5.2C41.7 4.2 34.8 7.8 31.5 14.5Z"
          stroke="white"
          strokeWidth="3.2"
          strokeLinecap="round"
          strokeLinejoin="round"
          initial={{ pathLength: 0.4, opacity: 0.6 }}
          animate={{ pathLength: 1, opacity: 1 }}
          transition={{ duration: 0.9, ease: "easeOut" }}
        />
        <path
          d="M31.5 14.5C33.5 19.8 33.5 24.2 31.5 27.6C29.5 24.2 29.5 19.8 31.5 14.5Z"
          stroke="white"
          strokeWidth="2.8"
          strokeLinecap="round"
          strokeLinejoin="round"
        />
      </motion.svg>
    </Link>
  );
}
