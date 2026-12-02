"use client";

import { useEffect, useRef } from "react";
import { AnimatePresence, motion } from "framer-motion";
import gsap from "gsap";
import type { AuthScreenTheme } from "@/lib/auth-config";
import AuthBrandEmblem from "./AuthBrandEmblem";

interface AuthVisualStageProps {
  theme: AuthScreenTheme;
  /** Subtle visor shield effect when user enters a password field. */
  isPrivacyActive?: boolean;
  /** Incremented on keystrokes or OTP steps to pulse optical energy softly. */
  activityPulse?: number;
}

interface FloatingMote {
  x: number;
  y: number;
  vx: number;
  vy: number;
  radius: number;
  phase: number;
  speed: number;
  useSecondary: boolean;
}

/**
 * Interactive living VR portrait stage matching the smooth continuous motion
 * language of ALOA's homepage video hero:
 * - GSAP dual-frequency breathing + figure-eight optical drift (never static)
 * - Damped 3D gimbal perspective tracking mouse/pointer across the stage
 * - Canvas 60fps ambient light motes & holographic visor shimmer sweep
 * - Smooth Framer Motion crossfade when transitioning between auth screens
 */
export default function AuthVisualStage({
  theme,
  isPrivacyActive = false,
  activityPulse = 0,
}: AuthVisualStageProps) {
  const containerRef = useRef<HTMLDivElement>(null);
  const gimbalRef = useRef<HTMLDivElement>(null);
  const breathRef = useRef<HTMLDivElement>(null);
  const sheenRef = useRef<HTMLDivElement>(null);
  const canvasRef = useRef<HTMLCanvasElement>(null);

  // Continuous living breathing + head drift + light sweep (GSAP)
  useEffect(() => {
    const prefersReduced =
      typeof window !== "undefined" &&
      window.matchMedia("(prefers-reduced-motion: reduce)").matches;

    if (prefersReduced) return;

    const ctx = gsap.context(() => {
      if (breathRef.current) {
        // Vertical gentle breathing float
        gsap.to(breathRef.current, {
          y: -10,
          duration: 3.8,
          repeat: -1,
          yoyo: true,
          ease: "sine.inOut",
        });
        // Prime-period horizontal & micro head-tilt drift for organic life
        gsap.to(breathRef.current, {
          x: 8,
          rotation: 1.35,
          scale: 1.11,
          duration: 5.7,
          repeat: -1,
          yoyo: true,
          ease: "sine.inOut",
        });
      }

      if (sheenRef.current) {
        gsap.fromTo(
          sheenRef.current,
          { xPercent: -130, opacity: 0 },
          {
            xPercent: 190,
            opacity: 0.45,
            duration: 3.4,
            repeat: -1,
            repeatDelay: 3.6,
            ease: "power2.inOut",
          }
        );
      }
    }, containerRef);

    return () => ctx.revert();
  }, [theme.key]);

  // Smooth cursor-reactive 3D head/visor gimbal (damped quickTo inertia)
  useEffect(() => {
    const prefersReduced =
      typeof window !== "undefined" &&
      window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    if (prefersReduced || !gimbalRef.current) return;

    const gimbal = gimbalRef.current;
    const rxTo = gsap.quickTo(gimbal, "rotateX", {
      duration: 0.95,
      ease: "power3.out",
    });
    const ryTo = gsap.quickTo(gimbal, "rotateY", {
      duration: 0.95,
      ease: "power3.out",
    });
    const txTo = gsap.quickTo(gimbal, "x", {
      duration: 1.05,
      ease: "power3.out",
    });
    const tyTo = gsap.quickTo(gimbal, "y", {
      duration: 1.05,
      ease: "power3.out",
    });

    const handlePointerMove = (e: MouseEvent) => {
      const w = window.innerWidth || 1;
      const h = window.innerHeight || 1;
      // Normalized -1 .. 1 across viewport so even typing on right card moves gaze smoothly
      const nx = (e.clientX / w - 0.5) * 2;
      const ny = (e.clientY / h - 0.5) * 2;
      rxTo(-ny * 4.5);
      ryTo(nx * 5.8);
      txTo(-nx * 10);
      tyTo(-ny * 7);
    };

    const handlePointerLeave = () => {
      rxTo(0);
      ryTo(0);
      txTo(0);
      tyTo(0);
    };

    window.addEventListener("mousemove", handlePointerMove, { passive: true });
    document.addEventListener("mouseleave", handlePointerLeave);
    return () => {
      window.removeEventListener("mousemove", handlePointerMove);
      document.removeEventListener("mouseleave", handlePointerLeave);
    };
  }, []);

  // Gentle pulse reaction when typing/advancing OTP
  useEffect(() => {
    if (activityPulse <= 0 || !breathRef.current) return;
    const prefersReduced =
      typeof window !== "undefined" &&
      window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    if (prefersReduced) return;

    gsap.fromTo(
      breathRef.current,
      { filter: "brightness(1.09) saturate(1.08)" },
      { filter: "brightness(1) saturate(1)", duration: 0.75, ease: "power2.out" }
    );
  }, [activityPulse]);

  // 60fps floating volumetric light motes layered gently over portrait
  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const prefersReduced =
      typeof window !== "undefined" &&
      window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    if (prefersReduced) return;

    const ctx2d = canvas.getContext("2d");
    if (!ctx2d) return;

    let rafId = 0;
    let width = 0;
    let height = 0;

    const motes: FloatingMote[] = Array.from({ length: 22 }, (_, i) => ({
      x: ((i * 37) % 100) / 100,
      y: ((i * 53) % 100) / 100,
      vx: (((i % 5) - 2) * 0.00018),
      vy: -(0.00024 + (i % 4) * 0.00009),
      radius: 1.4 + (i % 4) * 0.9,
      phase: i * 0.75,
      speed: 0.018 + (i % 3) * 0.008,
      useSecondary: i % 3 === 0,
    }));

    const resize = () => {
      const parent = canvas.parentElement;
      if (!parent) return;
      const dpr = Math.min(window.devicePixelRatio || 1, 2);
      width = parent.clientWidth;
      height = parent.clientHeight;
      canvas.width = Math.max(1, Math.floor(width * dpr));
      canvas.height = Math.max(1, Math.floor(height * dpr));
      ctx2d.setTransform(dpr, 0, 0, dpr, 0, 0);
    };

    resize();
    window.addEventListener("resize", resize);

    const draw = () => {
      ctx2d.clearRect(0, 0, width, height);

      for (const m of motes) {
        m.phase += m.speed;
        m.x += m.vx + Math.sin(m.phase * 0.8) * 0.00018;
        m.y += m.vy;
        if (m.y < -0.05) m.y = 1.05;
        if (m.x < -0.05) m.x = 1.05;
        if (m.x > 1.05) m.x = -0.05;

        const px = m.x * width;
        const py = m.y * height;
        const alpha = 0.25 + 0.55 * (0.5 + 0.5 * Math.sin(m.phase));

        const grad = ctx2d.createRadialGradient(px, py, 0, px, py, m.radius * 4.5);
        const color = m.useSecondary ? theme.particleSecondary : theme.particlePrimary;
        grad.addColorStop(0, color);
        grad.addColorStop(1, "rgba(0,0,0,0)");

        ctx2d.globalAlpha = alpha;
        ctx2d.fillStyle = grad;
        ctx2d.beginPath();
        ctx2d.arc(px, py, m.radius * 4.5, 0, Math.PI * 2);
        ctx2d.fill();
      }

      ctx2d.globalAlpha = 1;
      rafId = requestAnimationFrame(draw);
    };

    rafId = requestAnimationFrame(draw);
    return () => {
      cancelAnimationFrame(rafId);
      window.removeEventListener("resize", resize);
    };
  }, [theme.particlePrimary, theme.particleSecondary]);

  return (
    <div
      ref={containerRef}
      className="relative h-full w-full overflow-hidden rounded-[22px] sm:rounded-[28px] bg-neutral-950 select-none"
      style={{ perspective: "1100px" }}
    >
      {/* Living 3D Gimbal + Continuous Breathing Portrait Layer */}
      <div
        ref={gimbalRef}
        className="absolute inset-0 will-change-transform"
        style={{ transformStyle: "preserve-3d" }}
      >
        <div
          ref={breathRef}
          className="relative h-full w-full scale-[1.07] will-change-transform"
        >
          <AnimatePresence mode="wait">
            <motion.img
              key={theme.key}
              src={theme.imageSrc}
              alt={theme.imageAlt}
              className="h-full w-full object-cover object-center"
              initial={{ opacity: 0.2, scale: 1.09, filter: "blur(6px)" }}
              animate={{ opacity: 1, scale: 1, filter: "blur(0px)" }}
              exit={{ opacity: 0.2, scale: 0.98, filter: "blur(4px)" }}
              transition={{ duration: 0.65, ease: [0.22, 1, 0.36, 1] }}
              draggable={false}
            />
          </AnimatePresence>
        </div>
      </div>

      {/* Subtle top-vignette so the white top emblem stays luminous */}
      <div
        className="pointer-events-none absolute inset-x-0 top-0 h-32"
        style={{
          background:
            "linear-gradient(180deg, rgba(10,12,18,0.42) 0%, rgba(10,12,18,0) 100%)",
        }}
      />

      {/* Interactive Privacy Visor Aura (illuminates softly on password focus) */}
      <motion.div
        aria-hidden
        className="pointer-events-none absolute inset-0"
        animate={{
          opacity: isPrivacyActive ? 1 : 0.35,
          scale: isPrivacyActive ? 1.04 : 1,
        }}
        transition={{ duration: 0.6, ease: "easeOut" }}
        style={{
          background: `radial-gradient(circle at 50% 42%, ${theme.visorGlowColor} 0%, transparent 62%)`,
          mixBlendMode: "screen",
        }}
      />

      {/* Sweeping diagonal optical glass flare */}
      <div
        ref={sheenRef}
        aria-hidden
        className="pointer-events-none absolute inset-y-0 -left-1/3 w-1/2 -skew-x-12"
        style={{
          background:
            "linear-gradient(90deg, rgba(255,255,255,0) 0%, rgba(255,255,255,0.22) 50%, rgba(255,255,255,0) 100%)",
          mixBlendMode: "overlay",
        }}
      />

      {/* Continuous 60fps floating optical particles */}
      <canvas
        ref={canvasRef}
        aria-hidden
        className="pointer-events-none absolute inset-0 h-full w-full"
        style={{ mixBlendMode: "screen" }}
      />

      {/* Top-center geometric emblem */}
      <div className="absolute inset-x-0 top-5 sm:top-7 z-10 flex justify-center">
        <AuthBrandEmblem />
      </div>
    </div>
  );
}
