"use client";

import { useEffect, useRef, type ReactNode } from "react";
import Link from "next/link";
import { motion } from "framer-motion";
import gsap from "gsap";
import { ArrowLeft } from "lucide-react";
import { AUTH_THEMES, type AuthScreenKey } from "@/lib/auth-config";
import AuthVisualStage from "./AuthVisualStage";

interface AuthShellProps {
  screen: AuthScreenKey;
  title: string;
  subtitle: ReactNode;
  backHref?: string;
  isPrivacyActive?: boolean;
  activityPulse?: number;
  children: ReactNode;
}

/**
 * Shared split-card authentication shell matching the 5 mockups:
 * - Outer ambient colored backdrop with smooth GSAP drifting aura blooms
 * - Crisp white rounded container card framed evenly around the left living VR portrait
 * - Right-hand minimal white form stage with staggered Framer Motion entrance
 */
export default function AuthShell({
  screen,
  title,
  subtitle,
  backHref,
  isPrivacyActive = false,
  activityPulse = 0,
  children,
}: AuthShellProps) {
  const theme = AUTH_THEMES[screen];
  const resolvedBack = backHref ?? theme.backHref;
  const ambientRef = useRef<HTMLDivElement>(null);

  // Subtle slow ambient aurora float in the outer viewport backdrop
  useEffect(() => {
    const prefersReduced =
      typeof window !== "undefined" &&
      window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    if (prefersReduced || !ambientRef.current) return;

    const ctx = gsap.context(() => {
      gsap.to(".auth-orb-top", {
        x: 34,
        y: 22,
        scale: 1.08,
        duration: 7.5,
        repeat: -1,
        yoyo: true,
        ease: "sine.inOut",
      });
      gsap.to(".auth-orb-bottom", {
        x: -36,
        y: -26,
        scale: 1.1,
        duration: 8.8,
        repeat: -1,
        yoyo: true,
        ease: "sine.inOut",
      });
    }, ambientRef);

    return () => ctx.revert();
  }, [screen]);

  return (
    <motion.div
      ref={ambientRef}
      initial={false}
      animate={{ background: theme.backdropGradient }}
      transition={{ duration: 0.7, ease: [0.22, 1, 0.36, 1] }}
      className="relative flex min-h-screen w-full items-center justify-center overflow-x-hidden px-3 py-3 sm:px-6 sm:py-5 md:px-10 md:py-7 lg:px-12 lg:py-8"
      style={{ background: theme.backdropGradient }}
    >
      {/* Floating outer ambient light blooms */}
      <div
        aria-hidden
        className="auth-orb-top pointer-events-none absolute -top-24 -left-16 h-[420px] w-[420px] rounded-full blur-[95px]"
        style={{ background: theme.ambientGlowTop }}
      />
      <div
        aria-hidden
        className="auth-orb-bottom pointer-events-none absolute -bottom-24 -right-12 h-[440px] w-[440px] rounded-full blur-[110px]"
        style={{ background: theme.ambientGlowBottom }}
      />

      {/* Main White Rounded Split Card */}
      <motion.main
        initial={{ opacity: 0, y: 18, scale: 0.985 }}
        animate={{ opacity: 1, y: 0, scale: 1 }}
        transition={{ duration: 0.5, ease: [0.22, 1, 0.36, 1] }}
        className="relative z-10 flex w-full max-w-[1360px] flex-col md:flex-row md:min-h-[calc(100vh-56px)] lg:min-h-[calc(100vh-64px)] rounded-[28px] sm:rounded-[36px] bg-white p-2.5 sm:p-3.5 md:p-4 shadow-[0_36px_90px_-20px_rgba(0,0,0,0.45)]"
      >
        {/* Left: Smooth Movable Living VR Portrait Stage */}
        <div className="relative h-[240px] sm:h-[290px] md:h-auto md:w-[49%] shrink-0">
          <AuthVisualStage
            theme={theme}
            isPrivacyActive={isPrivacyActive}
            activityPulse={activityPulse}
          />
        </div>

        {/* Right: Minimal White Form Canvas */}
        <section className="flex flex-1 flex-col justify-center px-5 py-7 sm:px-10 sm:py-10 lg:px-16 lg:py-12">
          <div className="mx-auto w-full max-w-[440px]">
            {/* Minimal Back Arrow */}
            <motion.div
              initial={{ opacity: 0, x: -6 }}
              animate={{ opacity: 1, x: 0 }}
              transition={{ duration: 0.35 }}
              className="mb-6 sm:mb-7"
            >
              <Link
                href={resolvedBack}
                aria-label="Go back"
                className="group inline-flex h-8 w-8 -ml-1.5 items-center justify-center rounded-full text-neutral-700 transition-colors hover:bg-neutral-100 hover:text-neutral-950"
              >
                <ArrowLeft
                  size={17}
                  strokeWidth={1.6}
                  className="transition-transform duration-200 group-hover:-translate-x-0.5"
                />
              </Link>
            </motion.div>

            {/* Staggered Display Header + Subtitle */}
            <motion.div
              key={`${screen}-header`}
              initial={{ opacity: 0, y: 10 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ duration: 0.4, delay: 0.05, ease: [0.22, 1, 0.36, 1] }}
              className="mb-6"
            >
              <h1 className="text-[1.95rem] sm:text-[2.25rem] font-normal tracking-[-0.03em] leading-[1.12] text-neutral-950">
                {title}
              </h1>
              <div className="mt-2 text-[12.5px] leading-relaxed text-neutral-500">
                {subtitle}
              </div>
            </motion.div>

            {/* Form Body */}
            <motion.div
              key={`${screen}-body`}
              initial={{ opacity: 0, y: 12 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ duration: 0.42, delay: 0.1, ease: [0.22, 1, 0.36, 1] }}
            >
              {children}
            </motion.div>

            {/* Discreet new-tab legal links accessible across every auth screen without losing form input */}
            <div className="mt-5 pt-3 border-t border-neutral-100 flex items-center justify-center gap-3 text-[11px] text-neutral-400">
              <Link
                href="/privacy-policy"
                target="_blank"
                rel="noopener noreferrer"
                className="hover:text-neutral-700 underline underline-offset-2 transition-colors"
              >
                Privacy Policy
              </Link>
              <span aria-hidden="true">·</span>
              <Link
                href="/terms-of-service"
                target="_blank"
                rel="noopener noreferrer"
                className="hover:text-neutral-700 underline underline-offset-2 transition-colors"
              >
                Terms of Service
              </Link>
            </div>
          </div>
        </section>
      </motion.main>
    </motion.div>
  );
}
