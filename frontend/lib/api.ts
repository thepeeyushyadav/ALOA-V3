/**
 * ALOA V3 — Centralized API, WebSocket & Authenticated Fetch Configuration
 * Automatically switches between local development (http://localhost:8000)
 * and production deployment (NEXT_PUBLIC_API_URL).
 */

import { createSupabaseBrowserClient } from "@/lib/supabase/client";

export const API_BASE_URL = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

export const getApiUrl = (endpoint: string): string => {
  const base = API_BASE_URL.replace(/\/$/, "");
  const path = endpoint.startsWith("/") ? endpoint : `/${endpoint}`;
  return `${base}${path}`;
};

export const getWsUrl = (endpoint: string): string => {
  const base = API_BASE_URL.replace(/\/$/, "");
  const wsBase = base.startsWith("https://")
    ? base.replace("https://", "wss://")
    : base.replace("http://", "ws://");
  const path = endpoint.startsWith("/") ? endpoint : `/${endpoint}`;
  return `${wsBase}${path}`;
};

/**
 * Resolves the active Supabase user access token in browser contexts,
 * refreshing cleanly if close to expiry.
 */
export async function getAccessToken(): Promise<string | null> {
  if (typeof window === "undefined") return null;
  try {
    const supabase = createSupabaseBrowserClient();
    const {
      data: { session },
    } = await supabase.auth.getSession();

    if (!session) return null;

    const nowSec = Math.floor(Date.now() / 1000);
    if (session.expires_at && session.expires_at - nowSec < 60) {
      const { data: refreshed } = await supabase.auth.refreshSession();
      return refreshed.session?.access_token ?? session.access_token;
    }

    return session.access_token;
  } catch {
    return null;
  }
}

/**
 * Performs a fetch with the current Supabase Bearer token automatically attached
 * when targeting the ALOA backend API.
 */
export async function authorizedFetch(
  input: RequestInfo | URL,
  init?: RequestInit
): Promise<Response> {
  const headers = new Headers(init?.headers);
  const urlStr = typeof input === "string" ? input : input instanceof URL ? input.toString() : input.url;
  const apiOrigin = API_BASE_URL.replace(/\/$/, "");

  if (urlStr.startsWith(apiOrigin) && !headers.has("Authorization")) {
    const token = await getAccessToken();
    if (token) {
      headers.set("Authorization", `Bearer ${token}`);
    }
  }

  return fetch(input, { ...init, headers });
}
