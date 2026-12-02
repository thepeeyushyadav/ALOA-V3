import { NextResponse, type NextRequest } from "next/server";
import { createServerClient } from "@supabase/ssr";
import { getSupabasePublicConfig } from "@/lib/supabase/env";

const PROTECTED_PREFIXES = ["/get-started"];
const AUTH_GUEST_ONLY_ROUTES = ["/login", "/signup", "/forgot-password"];

function matchesPrefix(pathname: string, prefix: string): boolean {
  return pathname === prefix || pathname.startsWith(`${prefix}/`);
}

/**
 * Sanitizes internal redirect paths so open redirects to external origins are blocked.
 */
function sanitizeRedirectPath(raw: string | null): string {
  if (!raw || !raw.startsWith("/") || raw.startsWith("//") || raw.startsWith("/\\")) {
    return "/get-started";
  }
  return raw;
}

/**
 * Refreshes Supabase SSR cookies on every matched request and enforces
 * server-side authentication on protected workspace routes.
 */
export async function middleware(request: NextRequest) {
  let response = NextResponse.next({ request });

  const { url, publishableKey } = getSupabasePublicConfig();

  const supabase = createServerClient(url, publishableKey, {
    cookies: {
      getAll() {
        return request.cookies.getAll();
      },
      setAll(cookiesToSet) {
        cookiesToSet.forEach(({ name, value }) => {
          request.cookies.set(name, value);
        });
        response = NextResponse.next({ request });
        cookiesToSet.forEach(({ name, value, options }) => {
          response.cookies.set(name, value, options);
        });
      },
    },
  });

  // Always verify user integrity with Supabase Auth server rather than trusting unverified cookie claims.
  const {
    data: { user },
  } = await supabase.auth.getUser();

  const { pathname, search } = request.nextUrl;
  const isProtected = PROTECTED_PREFIXES.some((prefix) => matchesPrefix(pathname, prefix));

  if (isProtected && !user) {
    const loginUrl = request.nextUrl.clone();
    loginUrl.pathname = "/login";
    loginUrl.search = "";
    loginUrl.searchParams.set("redirectTo", `${pathname}${search}`);
    return NextResponse.redirect(loginUrl);
  }

  const isGuestOnly = AUTH_GUEST_ONLY_ROUTES.some((route) => pathname === route);
  if (isGuestOnly && user) {
    const destination = sanitizeRedirectPath(request.nextUrl.searchParams.get("redirectTo"));
    const redirectUrl = request.nextUrl.clone();
    redirectUrl.pathname = destination.split("?")[0] || "/get-started";
    redirectUrl.search = destination.includes("?") ? `?${destination.split("?")[1]}` : "";
    return NextResponse.redirect(redirectUrl);
  }

  return response;
}

export const config = {
  matcher: [
    "/((?!_next/static|_next/image|favicon\\.ico|sitemap\\.xml|robots\\.txt|images/|auth-images/|radar-images/|videos/|screenshots/|.*\\.(?:svg|png|jpg|jpeg|gif|webp|mp4|woff2?)$).*)",
  ],
};
