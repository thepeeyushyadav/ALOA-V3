import { NextResponse, type NextRequest } from "next/server";
import { createServerClient } from "@supabase/ssr";
import { type EmailOtpType } from "@supabase/supabase-js";
import { getSupabasePublicConfig } from "@/lib/supabase/env";

function sanitizeNextPath(raw: string | null): string {
  if (!raw || !raw.startsWith("/") || raw.startsWith("//") || raw.startsWith("/\\")) {
    return "/get-started";
  }
  return raw;
}

function isTrustedForwardedHost(hostHeader: string): boolean {
  const host = hostHeader.split(":")[0].toLowerCase();
  return (
    host === "aloav3.com" ||
    host === "www.aloav3.com" ||
    host === "localhost" ||
    host === "127.0.0.1" ||
    host.endsWith(".vercel.app")
  );
}

function resolveOrigin(request: NextRequest): string {
  const { origin } = new URL(request.url);
  const forwardedHost = request.headers.get("x-forwarded-host");
  const forwardedProto = request.headers.get("x-forwarded-proto") === "http" ? "http" : "https";
  if (process.env.NODE_ENV !== "development" && forwardedHost && isTrustedForwardedHost(forwardedHost)) {
    return `${forwardedProto}://${forwardedHost}`;
  }
  return origin;
}

/**
 * Handles Google OAuth PKCE code exchange and email verification/recovery callbacks
 * on both `http://localhost:3000/auth/callback` and `https://www.aloav3.com/auth/callback`.
 */
export async function GET(request: NextRequest) {
  const requestUrl = new URL(request.url);
  const code = requestUrl.searchParams.get("code");
  const tokenHash = requestUrl.searchParams.get("token_hash");
  const otpType = requestUrl.searchParams.get("type") as EmailOtpType | null;
  const oauthError = requestUrl.searchParams.get("error_description") || requestUrl.searchParams.get("error");
  const nextPath = sanitizeNextPath(
    otpType === "recovery" && !requestUrl.searchParams.get("next")
      ? "/reset-password"
      : requestUrl.searchParams.get("next")
  );

  const baseOrigin = resolveOrigin(request);

  if (oauthError) {
    return NextResponse.redirect(
      `${baseOrigin}/login?error=${encodeURIComponent(oauthError)}`
    );
  }

  const targetUrl = `${baseOrigin}${nextPath}`;
  let redirectResponse = NextResponse.redirect(targetUrl);

  const { url, publishableKey } = getSupabasePublicConfig();
  const cookiesToApply: Array<{
    name: string;
    value: string;
    options?: Parameters<NextResponse["cookies"]["set"]>[2];
  }> = [];

  const supabase = createServerClient(url, publishableKey, {
    cookies: {
      getAll() {
        return request.cookies.getAll();
      },
      setAll(cookiesToSet) {
        cookiesToSet.forEach(({ name, value, options }) => {
          cookiesToApply.push({ name, value, options });
        });
      },
    },
  });

  if (code) {
    const { error } = await supabase.auth.exchangeCodeForSession(code);
    if (!error) {
      redirectResponse = NextResponse.redirect(targetUrl);
      cookiesToApply.forEach(({ name, value, options }) => {
        redirectResponse.cookies.set(name, value, options);
      });
      return redirectResponse;
    }
    return NextResponse.redirect(
      `${baseOrigin}/login?error=${encodeURIComponent(error.message)}`
    );
  }

  if (tokenHash && otpType) {
    const { error } = await supabase.auth.verifyOtp({
      type: otpType,
      token_hash: tokenHash,
    });
    if (!error) {
      redirectResponse = NextResponse.redirect(targetUrl);
      cookiesToApply.forEach(({ name, value, options }) => {
        redirectResponse.cookies.set(name, value, options);
      });
      return redirectResponse;
    }
    return NextResponse.redirect(
      `${baseOrigin}/login?error=${encodeURIComponent(error.message)}`
    );
  }

  return NextResponse.redirect(`${baseOrigin}/login?error=Missing+authorization+code`);
}
