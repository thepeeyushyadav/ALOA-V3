/**
 * Theme, route, and ambient visual tokens for the 5 ALOA authentication screens.
 * Designed so screen transitions smoothly morph backdrop gradients, canvas light motes,
 * and studio VR portraits as one cohesive application flow.
 */

export type AuthScreenKey =
  | "signup"
  | "login"
  | "forgot-password"
  | "verify"
  | "reset-password";

export interface AuthScreenTheme {
  key: AuthScreenKey;
  route: string;
  backHref: string;
  imageSrc: string;
  imageAlt: string;
  /** Ambient viewport gradient mirroring each design mockup. */
  backdropGradient: string;
  /** Soft secondary radial bloom anchored behind the card. */
  ambientGlowTop: string;
  ambientGlowBottom: string;
  /** Canvas particle and visor sheen accent palette. */
  particlePrimary: string;
  particleSecondary: string;
  visorGlowColor: string;
}

/**
 * Default OTP length aligned with standard Supabase 6-digit email OTPs.
 */
export const AUTH_OTP_LENGTH = 6;

export const AUTH_THEMES: Record<AuthScreenKey, AuthScreenTheme> = {
  signup: {
    key: "signup",
    route: "/signup",
    backHref: "/",
    imageSrc: "/auth-images/signup-vr.jpg",
    imageAlt: "ALOA V3 futuristic VR creator wearing illuminated headset",
    backdropGradient:
      "radial-gradient(circle at 18% 15%, #516F99 0%, #2B3F5E 42%, #18253A 76%, #415B80 100%)",
    ambientGlowTop: "rgba(96, 165, 250, 0.28)",
    ambientGlowBottom: "rgba(251, 146, 60, 0.22)",
    particlePrimary: "rgba(147, 197, 253, 0.72)",
    particleSecondary: "rgba(251, 146, 60, 0.65)",
    visorGlowColor: "rgba(56, 189, 248, 0.34)",
  },
  login: {
    key: "login",
    route: "/login",
    backHref: "/",
    imageSrc: "/auth-images/login-vr.jpg",
    imageAlt: "ALOA V3 member illuminated by crimson and amber studio light",
    backdropGradient:
      "radial-gradient(circle at 16% 18%, #9A2A1E 0%, #741614 42%, #470A0A 78%, #8E231B 100%)",
    ambientGlowTop: "rgba(249, 115, 22, 0.28)",
    ambientGlowBottom: "rgba(220, 38, 38, 0.30)",
    particlePrimary: "rgba(251, 146, 60, 0.72)",
    particleSecondary: "rgba(248, 113, 113, 0.60)",
    visorGlowColor: "rgba(251, 146, 60, 0.32)",
  },
  "forgot-password": {
    key: "forgot-password",
    route: "/forgot-password",
    backHref: "/login",
    imageSrc: "/auth-images/forgot-vr.jpg",
    imageAlt: "ALOA V3 security recovery portrait in lavender and mint glow",
    backdropGradient:
      "radial-gradient(circle at 20% 15%, #73449A 0%, #4E276F 44%, #311548 80%, #5F3385 100%)",
    ambientGlowTop: "rgba(52, 211, 153, 0.24)",
    ambientGlowBottom: "rgba(192, 132, 252, 0.30)",
    particlePrimary: "rgba(110, 231, 183, 0.72)",
    particleSecondary: "rgba(216, 180, 254, 0.65)",
    visorGlowColor: "rgba(52, 211, 153, 0.35)",
  },
  verify: {
    key: "verify",
    route: "/verify",
    backHref: "/forgot-password",
    imageSrc: "/auth-images/verify-vr.jpg",
    imageAlt: "ALOA V3 holographic cyan visor verification portrait",
    backdropGradient:
      "radial-gradient(circle at 22% 16%, #B8357D 0%, #861C58 45%, #550E37 82%, #A42B6E 100%)",
    ambientGlowTop: "rgba(34, 211, 238, 0.26)",
    ambientGlowBottom: "rgba(244, 114, 182, 0.32)",
    particlePrimary: "rgba(34, 211, 238, 0.75)",
    particleSecondary: "rgba(244, 114, 182, 0.65)",
    visorGlowColor: "rgba(34, 211, 238, 0.38)",
  },
  "reset-password": {
    key: "reset-password",
    route: "/reset-password",
    backHref: "/verify",
    imageSrc: "/auth-images/reset-vr.jpg",
    imageAlt: "ALOA V3 password reset portrait framed by azure and amber streams",
    backdropGradient:
      "radial-gradient(circle at 18% 18%, #8FB2D9 0%, #648AB6 44%, #476A94 78%, #9BBBE0 100%)",
    ambientGlowTop: "rgba(56, 189, 248, 0.28)",
    ambientGlowBottom: "rgba(251, 146, 60, 0.24)",
    particlePrimary: "rgba(125, 211, 252, 0.78)",
    particleSecondary: "rgba(253, 186, 116, 0.68)",
    visorGlowColor: "rgba(56, 189, 248, 0.36)",
  },
};
