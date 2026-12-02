"use client";

/**
 * Client-side frontend auth draft store & simulated async handlers.
 * Preserves realistic navigation across Signup -> Verify -> Dashboard
 * and Forgot Password -> Verify -> Reset Password -> Login until
 * Supabase URL/Anon credentials are wired into these exact seam functions.
 */

export type AuthFlowPurpose = "signup" | "recovery";

export interface AuthDraftState {
  email: string;
  firstName?: string;
  lastName?: string;
  purpose: AuthFlowPurpose;
}

const DRAFT_STORAGE_KEY = "aloa_auth_draft_v1";

export function saveAuthDraft(draft: AuthDraftState): void {
  if (typeof window === "undefined") return;
  try {
    window.sessionStorage.setItem(DRAFT_STORAGE_KEY, JSON.stringify(draft));
  } catch {
    // Ignore storage quota / privacy mode restrictions cleanly.
  }
}

export function clearAuthDraft(): void {
  if (typeof window === "undefined") return;
  try {
    window.sessionStorage.removeItem(DRAFT_STORAGE_KEY);
  } catch {
    // Ignore storage restrictions cleanly.
  }
}

export function readAuthDraft(): AuthDraftState {
  if (typeof window === "undefined") {
    return { email: "john52martinez@gmail.com", purpose: "recovery" };
  }
  try {
    const raw = window.sessionStorage.getItem(DRAFT_STORAGE_KEY);
    if (!raw) {
      return { email: "john52martinez@gmail.com", purpose: "recovery" };
    }
    const parsed = JSON.parse(raw) as Partial<AuthDraftState>;
    return {
      email: typeof parsed.email === "string" && parsed.email ? parsed.email : "john52martinez@gmail.com",
      firstName: typeof parsed.firstName === "string" ? parsed.firstName : undefined,
      lastName: typeof parsed.lastName === "string" ? parsed.lastName : undefined,
      purpose: parsed.purpose === "signup" ? "signup" : "recovery",
    };
  } catch {
    return { email: "john52martinez@gmail.com", purpose: "recovery" };
  }
}

export function maskEmailAddress(email: string): string {
  const clean = email.trim();
  const atIdx = clean.indexOf("@");
  if (atIdx <= 0) return "....martinez@gmail.com";
  const local = clean.slice(0, atIdx);
  const domain = clean.slice(atIdx);
  if (local.length <= 4) {
    return `....${local}${domain}`;
  }
  return `....${local.slice(-8)}${domain}`;
}

export function waitMs(ms: number): Promise<void> {
  return new Promise((resolve) => setTimeout(resolve, ms));
}
