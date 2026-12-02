"use client";

import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from "react";
import { usePathname, useRouter } from "next/navigation";
import type { AuthChangeEvent, Session, User } from "@supabase/supabase-js";
import { createSupabaseBrowserClient } from "@/lib/supabase/client";
import { API_BASE_URL, getAccessToken } from "@/lib/api";
import { clearAuthDraft } from "@/lib/auth-demo";

export interface UserProfile {
  id: string;
  first_name: string | null;
  last_name: string | null;
  avatar_url: string | null;
  created_at: string | null;
}

interface AuthContextValue {
  user: User | null;
  profile: UserProfile | null;
  loading: boolean;
  displayName: string;
  avatarUrl: string | null;
  initials: string;
  refreshProfile: () => Promise<void>;
  updateProfile: (fields: { first_name: string; last_name: string }) => Promise<{ error?: string }>;
  signOut: () => Promise<void>;
}

const AuthContext = createContext<AuthContextValue | null>(null);

const DEVICE_SESSION_KEY = "aloa_session_id";
const DEVICE_OWNER_KEY = "aloa_session_owner";

/**
 * Ensures device pairing session IDs stay isolated per signed-in Supabase user
 * across shared browsers and clean logout flows.
 */
function syncDeviceSessionOwnership(activeUserId: string | null) {
  if (typeof window === "undefined") return;
  try {
    const prevOwner = window.localStorage.getItem(DEVICE_OWNER_KEY);
    if (!activeUserId) {
      window.localStorage.removeItem(DEVICE_SESSION_KEY);
      window.localStorage.removeItem(DEVICE_OWNER_KEY);
      clearAuthDraft();
      window.dispatchEvent(new Event("aloa-device-status-changed"));
      return;
    }

    if (prevOwner && prevOwner !== activeUserId) {
      const prevSid = window.localStorage.getItem(DEVICE_SESSION_KEY);
      if (prevSid) {
        window.localStorage.setItem(`${DEVICE_SESSION_KEY}_${prevOwner}`, prevSid);
      }
      const nextSaved = window.localStorage.getItem(`${DEVICE_SESSION_KEY}_${activeUserId}`);
      if (nextSaved) {
        window.localStorage.setItem(DEVICE_SESSION_KEY, nextSaved);
      } else {
        window.localStorage.removeItem(DEVICE_SESSION_KEY);
      }
      clearAuthDraft();
      window.dispatchEvent(new Event("aloa-device-status-changed"));
    } else if (!prevOwner) {
      const existingForUser = window.localStorage.getItem(`${DEVICE_SESSION_KEY}_${activeUserId}`);
      if (existingForUser) {
        window.localStorage.setItem(DEVICE_SESSION_KEY, existingForUser);
      }
    }

    window.localStorage.setItem(DEVICE_OWNER_KEY, activeUserId);
  } catch {
    // Ignore storage unavailability cleanly.
  }
}

export function AuthProvider({ children }: { children: ReactNode }) {
  const supabase = useMemo(() => createSupabaseBrowserClient(), []);
  const router = useRouter();
  const pathname = usePathname();

  const [user, setUser] = useState<User | null>(null);
  const [profile, setProfile] = useState<UserProfile | null>(null);
  const [loading, setLoading] = useState(true);

  const loadUserProfile = useCallback(
    async (activeUser: User | null) => {
      if (!activeUser) {
        setProfile(null);
        return;
      }

      const { data, error } = await supabase
        .from("profiles")
        .select("id, first_name, last_name, avatar_url, created_at")
        .eq("id", activeUser.id)
        .maybeSingle();

      if (error || !data) {
        setProfile(null);
        return;
      }

      // If Google OAuth provided metadata fields missing in the trigger-created profile,
      // sync only via update on the user's existing row (never insert a duplicate).
      const meta = (activeUser.user_metadata || {}) as Record<string, unknown>;
      const metaFirst =
        (typeof meta.first_name === "string" && meta.first_name) ||
        (typeof meta.given_name === "string" && meta.given_name) ||
        (typeof meta.full_name === "string" ? meta.full_name.split(" ")[0] : "") ||
        "";
      const metaLast =
        (typeof meta.last_name === "string" && meta.last_name) ||
        (typeof meta.family_name === "string" && meta.family_name) ||
        (typeof meta.full_name === "string" ? meta.full_name.split(" ").slice(1).join(" ") : "") ||
        "";
      const metaAvatar =
        (typeof meta.avatar_url === "string" && meta.avatar_url) ||
        (typeof meta.picture === "string" && meta.picture) ||
        "";

      const patch: Record<string, string> = {};
      if (!data.first_name && metaFirst) patch.first_name = metaFirst;
      if (!data.last_name && metaLast) patch.last_name = metaLast;
      if (!data.avatar_url && metaAvatar) patch.avatar_url = metaAvatar;

      if (Object.keys(patch).length > 0) {
        const { data: updated } = await supabase
          .from("profiles")
          .update(patch)
          .eq("id", activeUser.id)
          .select("id, first_name, last_name, avatar_url, created_at")
          .maybeSingle();
        if (updated) {
          setProfile(updated as UserProfile);
          return;
        }
      }

      setProfile(data as UserProfile);
    },
    [supabase]
  );

  // Attach verified Supabase access token automatically on browser fetches targeting API_BASE_URL
  useEffect(() => {
    if (typeof window === "undefined") return;
    const originalFetch = window.fetch.bind(window);
    const apiPrefix = API_BASE_URL.replace(/\/$/, "");

    window.fetch = async (input: RequestInfo | URL, init?: RequestInit): Promise<Response> => {
      const targetUrl =
        typeof input === "string"
          ? input
          : input instanceof URL
            ? input.toString()
            : input.url;

      if (!targetUrl.startsWith(apiPrefix)) {
        return originalFetch(input, init);
      }

      const headers = new Headers(init?.headers ?? (input instanceof Request ? input.headers : undefined));
      if (!headers.has("Authorization")) {
        const token = await getAccessToken();
        if (token) {
          headers.set("Authorization", `Bearer ${token}`);
        }
      }

      return originalFetch(input, { ...init, headers });
    };

    return () => {
      window.fetch = originalFetch;
    };
  }, []);

  // Hydrate initial verified user & subscribe to auth state updates across tabs
  useEffect(() => {
    let active = true;

    const init = async () => {
      try {
        const {
          data: { user: verifiedUser },
        } = await supabase.auth.getUser();
        if (!active) return;
        setUser(verifiedUser ?? null);
        syncDeviceSessionOwnership(verifiedUser?.id ?? null);
        await loadUserProfile(verifiedUser ?? null);
      } finally {
        if (active) setLoading(false);
      }
    };

    init();

    const {
      data: { subscription },
    } = supabase.auth.onAuthStateChange(
      async (event: AuthChangeEvent, session: Session | null) => {
      if (!active) return;
      const nextUser = session?.user ?? null;
      setUser(nextUser);
      syncDeviceSessionOwnership(nextUser?.id ?? null);

      if (nextUser) {
        await loadUserProfile(nextUser);
      } else {
        setProfile(null);
      }

      if (event === "SIGNED_OUT" && pathname?.startsWith("/get-started")) {
        router.replace("/login");
        router.refresh();
      }
    });

    return () => {
      active = false;
      subscription.unsubscribe();
    };
  }, [supabase, loadUserProfile, pathname, router]);

  const refreshProfile = useCallback(async () => {
    const {
      data: { user: verifiedUser },
    } = await supabase.auth.getUser();
    setUser(verifiedUser ?? null);
    await loadUserProfile(verifiedUser ?? null);
  }, [supabase, loadUserProfile]);

  const updateProfile = useCallback(
    async ({ first_name, last_name }: { first_name: string; last_name: string }) => {
      if (!user) return { error: "Not authenticated" };
      const cleanFirst = first_name.trim();
      const cleanLast = last_name.trim();
      const { data, error } = await supabase
        .from("profiles")
        .update({ first_name: cleanFirst, last_name: cleanLast })
        .eq("id", user.id)
        .select("id, first_name, last_name, avatar_url, created_at")
        .single();

      if (error) {
        return { error: error.message };
      }
      setProfile(data as UserProfile);
      await supabase.auth.updateUser({
        data: { first_name: cleanFirst, last_name: cleanLast },
      });
      return {};
    },
    [supabase, user]
  );

  const signOut = useCallback(async () => {
    syncDeviceSessionOwnership(null);
    await supabase.auth.signOut();
    setUser(null);
    setProfile(null);
    router.push("/login");
    router.refresh();
  }, [supabase, router]);

  const meta = (user?.user_metadata || {}) as Record<string, unknown>;
  const resolvedFirst =
    profile?.first_name ||
    (typeof meta.first_name === "string" ? meta.first_name : "") ||
    (typeof meta.given_name === "string" ? meta.given_name : "");
  const resolvedLast =
    profile?.last_name ||
    (typeof meta.last_name === "string" ? meta.last_name : "") ||
    (typeof meta.family_name === "string" ? meta.family_name : "");

  const displayName =
    [resolvedFirst, resolvedLast].filter(Boolean).join(" ").trim() ||
    (typeof meta.full_name === "string" && meta.full_name) ||
    user?.email?.split("@")[0] ||
    "ALOA Member";

  const avatarUrl =
    profile?.avatar_url ||
    (typeof meta.avatar_url === "string" && meta.avatar_url) ||
    (typeof meta.picture === "string" && meta.picture) ||
    null;

  const initials =
    [resolvedFirst?.[0], resolvedLast?.[0]]
      .filter(Boolean)
      .join("")
      .toUpperCase() ||
    displayName.slice(0, 2).toUpperCase();

  return (
    <AuthContext.Provider
      value={{
        user,
        profile,
        loading,
        displayName,
        avatarUrl,
        initials,
        refreshProfile,
        updateProfile,
        signOut,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
}

/**
 * Access current verified user, `public.profiles` data, and logout actions.
 */
export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) {
    throw new Error("useAuth must be used inside <AuthProvider />");
  }
  return ctx;
}
