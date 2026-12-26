"use client";

import { useState, useEffect, useRef } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { Menu, X, LogOut, LayoutGrid, Check, Pencil } from "lucide-react";
import { toast } from "sonner";
import { useAuth } from "@/components/auth/AuthProvider";
import DeviceStatusBadge from "@/components/DeviceStatusBadge";

export interface NavbarProps {
  variant?: "light" | "dark";
}

const navLinks = [
  { label: "Home", href: "/" },
  { label: "Features", href: "/features" },
  { label: "Pricing", href: "/pricing" },
  { label: "How It Works", href: "/how-it-works" },
  { label: "Docs", href: "/docs" },
];

export default function Navbar({ variant }: NavbarProps) {
  const [mobileOpen, setMobileOpen] = useState(false);
  const [menuOpen, setMenuOpen] = useState(false);
  const [editingProfile, setEditingProfile] = useState(false);
  const [editFirst, setEditFirst] = useState("");
  const [editLast, setEditLast] = useState("");
  const [savingProfile, setSavingProfile] = useState(false);
  const [scrolled, setScrolled] = useState(false);
  const menuRef = useRef<HTMLDivElement>(null);
  const pathname = usePathname();
  const { user, profile, loading, displayName, avatarUrl, initials, updateProfile, signOut } =
    useAuth();

  useEffect(() => {
    const onOutside = (e: MouseEvent) => {
      if (menuRef.current && !menuRef.current.contains(e.target as Node)) {
        setMenuOpen(false);
        setEditingProfile(false);
      }
    };
    document.addEventListener("mousedown", onOutside);
    return () => document.removeEventListener("mousedown", onOutside);
  }, []);

  const handleOpenEdit = () => {
    const meta = (user?.user_metadata || {}) as Record<string, unknown>;
    setEditFirst(
      profile?.first_name ||
        (typeof meta.first_name === "string" ? meta.first_name : "") ||
        ""
    );
    setEditLast(
      profile?.last_name ||
        (typeof meta.last_name === "string" ? meta.last_name : "") ||
        ""
    );
    setEditingProfile(true);
  };

  const handleSaveProfile = async (e: React.FormEvent) => {
    e.preventDefault();
    setSavingProfile(true);
    const res = await updateProfile({ first_name: editFirst, last_name: editLast });
    setSavingProfile(false);
    if (res.error) {
      toast.error(res.error);
      return;
    }
    toast.success("Profile updated");
    setEditingProfile(false);
  };

  useEffect(() => {
    const handleScroll = () => {
      setScrolled(window.scrollY > 24);
    };

    window.addEventListener("scroll", handleScroll, { passive: true });
    handleScroll();
    return () => window.removeEventListener("scroll", handleScroll);
  }, []);

  // Variant resolution:
  // If explicitly passed, use it.
  // Otherwise, default to "light" for "/" (homepage), and "dark" for all other pages.
  const isDark = variant !== undefined ? variant === "dark" : pathname !== "/";
  const inWorkspace = Boolean(pathname && pathname.startsWith("/get-started"));

  // Active logic: match current pathname to link href (strip hash for comparison)
  const isLinkActive = (href: string) => {
    const hrefPath = href.split("#")[0]; // strip #hash
    if (hrefPath === "/") return pathname === "/";
    return pathname === hrefPath || pathname.startsWith(hrefPath + "/");
  };

  return (
    <nav
      className={`relative z-50 flex flex-col transition-colors duration-300 ${
        scrolled
          ? isDark
            ? "bg-black/80 backdrop-blur-md border-b border-white/[0.08]"
            : "bg-white/80 backdrop-blur-md border-b border-neutral-200/80 shadow-sm"
          : "bg-transparent"
      }`}
    >
      {/* Main bar */}
      <div className="flex flex-row items-center justify-between px-5 py-4 md:px-12 md:py-6">
        {/* Left: Logo + desktop links */}
        <div className="flex flex-row items-center gap-12">
          {/* Logo */}
          <Link
            href="/"
            className="select-none transition-opacity hover:opacity-80"
          >
            {/* eslint-disable-next-line @next/next/no-img-element */}
            <img
              src={
                isDark
                  ? "/images/Logo/aloa-v3-mark-dark-transparent.png"
                  : "/images/Logo/aloa-v3-mark-dark.png"
              }
              alt="ALOA V3"
              style={{
                height: 36,
                width: 36,
                objectFit: isDark ? "contain" : "cover",
                borderRadius: isDark ? undefined : "50%",
              }}
            />
          </Link>

          {/* Desktop nav links */}
          <div className="hidden md:flex flex-row items-center gap-7">
            {navLinks.map((link) => {
              const isActive = isLinkActive(link.href);

              return (
                <Link
                  key={link.label}
                  href={link.href}
                  className={`text-sm transition-colors duration-200 ${
                    isDark
                      ? isActive
                        ? "text-white border-b border-blue-400 pb-0.5 font-medium"
                        : "text-slate-300 hover:text-white"
                      : isActive
                        ? "text-neutral-900 border-b-2 border-neutral-900 pb-0.5 font-semibold"
                        : "text-neutral-700 hover:text-neutral-950 font-medium"
                  }`}
                >
                  {link.label}
                </Link>
              );
            })}
          </div>
        </div>

        {/* Right: Device pairing + Auth actions + Mobile hamburger */}
        <div className="flex items-center gap-3">
          {!loading && user && inWorkspace && (
            <div className="hidden md:block">
              <DeviceStatusBadge variant={isDark ? "dark" : "light"} />
            </div>
          )}
          {!loading && user ? (
            <div ref={menuRef} className="relative hidden md:block">
              <button
                type="button"
                onClick={() => setMenuOpen((v) => !v)}
                className={`flex items-center gap-2.5 rounded-full border pl-1.5 pr-3.5 py-1 text-sm transition-colors ${
                  isDark
                    ? "border-white/15 bg-white/[0.04] text-white hover:bg-white/[0.09]"
                    : "border-neutral-300 bg-white/90 text-neutral-900 hover:bg-neutral-100 shadow-xs"
                }`}
              >
                {avatarUrl ? (
                  // eslint-disable-next-line @next/next/no-img-element
                  <img
                    src={avatarUrl}
                    alt={displayName}
                    referrerPolicy="no-referrer"
                    className="h-7 w-7 rounded-full object-cover"
                  />
                ) : (
                  <span
                    className={`flex h-7 w-7 items-center justify-center rounded-full text-[11px] font-semibold ${
                      isDark ? "bg-white text-black" : "bg-neutral-950 text-white"
                    }`}
                  >
                    {initials}
                  </span>
                )}
                <span className="max-w-[140px] truncate text-[13px] font-medium">
                  {displayName}
                </span>
              </button>

              {menuOpen && (
                <div
                  className={`absolute right-0 mt-2 w-72 rounded-2xl border p-3.5 shadow-2xl backdrop-blur-xl ${
                    isDark
                      ? "border-white/10 bg-[#121214]/95 text-white"
                      : "border-neutral-200 bg-white text-neutral-900"
                  }`}
                >
                  <div className="flex items-center gap-3 pb-3 border-b border-current/10">
                    {avatarUrl ? (
                      // eslint-disable-next-line @next/next/no-img-element
                      <img
                        src={avatarUrl}
                        alt={displayName}
                        referrerPolicy="no-referrer"
                        className="h-10 w-10 rounded-full object-cover shrink-0"
                      />
                    ) : (
                      <span
                        className={`flex h-10 w-10 shrink-0 items-center justify-center rounded-full text-xs font-semibold ${
                          isDark ? "bg-white text-black" : "bg-neutral-950 text-white"
                        }`}
                      >
                        {initials}
                      </span>
                    )}
                    <div className="min-w-0 flex-1">
                      <p className="text-sm font-medium truncate">{displayName}</p>
                      <p className={`text-xs truncate ${isDark ? "text-neutral-400" : "text-neutral-500"}`}>
                        {user.email}
                      </p>
                    </div>
                  </div>

                  {editingProfile ? (
                    <form onSubmit={handleSaveProfile} className="mt-3 space-y-2">
                      <input
                        value={editFirst}
                        onChange={(e) => setEditFirst(e.target.value)}
                        placeholder="First Name"
                        className={`w-full rounded-lg border px-2.5 py-1.5 text-xs outline-none ${
                          isDark
                            ? "border-white/15 bg-black/40 text-white"
                            : "border-neutral-300 bg-neutral-50 text-neutral-900"
                        }`}
                      />
                      <input
                        value={editLast}
                        onChange={(e) => setEditLast(e.target.value)}
                        placeholder="Last Name"
                        className={`w-full rounded-lg border px-2.5 py-1.5 text-xs outline-none ${
                          isDark
                            ? "border-white/15 bg-black/40 text-white"
                            : "border-neutral-300 bg-neutral-50 text-neutral-900"
                        }`}
                      />
                      <div className="flex items-center justify-end gap-1.5 pt-1">
                        <button
                          type="button"
                          onClick={() => setEditingProfile(false)}
                          className="rounded-lg px-2.5 py-1 text-xs text-neutral-400 hover:text-current"
                        >
                          Cancel
                        </button>
                        <button
                          type="submit"
                          disabled={savingProfile}
                          className={`inline-flex items-center gap-1 rounded-lg px-3 py-1 text-xs font-medium ${
                            isDark ? "bg-white text-black" : "bg-neutral-950 text-white"
                          }`}
                        >
                          <Check size={12} />
                          Save
                        </button>
                      </div>
                    </form>
                  ) : (
                    <div className="mt-2 flex flex-col gap-1">
                      <Link
                        href="/get-started"
                        onClick={() => setMenuOpen(false)}
                        className={`flex items-center gap-2.5 rounded-xl px-2.5 py-2 text-xs font-medium transition-colors ${
                          isDark ? "hover:bg-white/[0.06]" : "hover:bg-neutral-100"
                        }`}
                      >
                        <LayoutGrid size={14} />
                        <span>Open Workspace</span>
                      </Link>
                      <button
                        type="button"
                        onClick={handleOpenEdit}
                        className={`flex items-center gap-2.5 rounded-xl px-2.5 py-2 text-xs font-medium transition-colors text-left ${
                          isDark ? "hover:bg-white/[0.06]" : "hover:bg-neutral-100"
                        }`}
                      >
                        <Pencil size={14} />
                        <span>Edit Profile</span>
                      </button>
                      <button
                        type="button"
                        onClick={() => {
                          setMenuOpen(false);
                          void signOut();
                        }}
                        className="flex items-center gap-2.5 rounded-xl px-2.5 py-2 text-xs font-medium text-rose-500 hover:bg-rose-500/10 transition-colors text-left"
                      >
                        <LogOut size={14} />
                        <span>Log out</span>
                      </button>
                    </div>
                  )}
                </div>
              )}
            </div>
          ) : (
            <div className="hidden md:flex items-center gap-2.5">
              <Link
                href="/login"
                className={`px-3.5 py-2 text-sm rounded-full transition-colors duration-200 ${
                  isDark
                    ? "text-slate-300 hover:text-white hover:bg-white/[0.06]"
                    : "text-neutral-700 hover:text-neutral-950 font-medium hover:bg-neutral-100/80"
                }`}
              >
                Log in
              </Link>
              <Link
                href="/signup"
                className={`px-4 py-2 text-sm font-medium rounded-full transition-all duration-200 ${
                  isDark
                    ? "bg-white text-black hover:bg-neutral-200"
                    : "bg-neutral-950 text-white hover:bg-neutral-800 shadow-sm"
                }`}
              >
                Sign up
              </Link>
            </div>
          )}

          {/* Mobile hamburger */}
          <button
            className={`flex md:hidden items-center justify-center w-10 h-10 rounded-full border transition-colors ${
              isDark
                ? "border-white/10 text-neutral-300 hover:border-white/20 hover:text-white bg-white/[0.02]"
                : "border-neutral-300 text-neutral-700 hover:border-neutral-400 hover:text-neutral-950 bg-neutral-100"
            }`}
            onClick={() => setMobileOpen((v) => !v)}
            aria-label="Toggle menu"
          >
            {mobileOpen ? <X size={18} /> : <Menu size={18} />}
          </button>
        </div>
      </div>

      {/* Mobile dropdown */}
      {mobileOpen && (
        <div
          className={`md:hidden flex flex-col gap-4 px-5 pb-5 backdrop-blur-md ${
            isDark
              ? "bg-[#0A0A0A]/95 border-b border-white/[0.06]"
              : "bg-white/95 border-b border-neutral-200 shadow-lg"
          }`}
        >
          {navLinks.map((link) => {
            const isActive = isLinkActive(link.href);

            return (
              <Link
                key={link.label}
                href={link.href}
                onClick={() => setMobileOpen(false)}
                className={`text-sm transition-colors py-1 ${
                  isDark
                    ? isActive
                      ? "text-white font-medium"
                      : "text-neutral-400 hover:text-white"
                    : isActive
                      ? "text-neutral-900 font-semibold"
                      : "text-neutral-700 hover:text-neutral-950 font-medium"
                }`}
              >
                {link.label}
              </Link>
            );
          })}

          <div
            className={`mt-1 pt-3 border-t flex items-center gap-3 ${
              isDark ? "border-white/10" : "border-neutral-200"
            }`}
          >
            {!loading && user ? (
              <div className="w-full space-y-2.5">
                {inWorkspace && (
                  <div className="flex justify-center">
                    <DeviceStatusBadge variant={isDark ? "dark" : "light"} />
                  </div>
                )}
                <div className="flex items-center gap-3">
                  <Link
                    href="/get-started"
                    onClick={() => setMobileOpen(false)}
                    className={`flex-1 flex items-center justify-center gap-2 py-2.5 text-sm rounded-full border transition-colors ${
                      isDark
                        ? "border-white/15 text-white hover:bg-white/5"
                        : "border-neutral-300 text-neutral-900 hover:bg-neutral-100 font-medium"
                    }`}
                  >
                    <span className="truncate max-w-[140px]">{displayName}</span>
                  </Link>
                  <button
                    type="button"
                    onClick={() => {
                      setMobileOpen(false);
                      void signOut();
                    }}
                    className="flex-1 text-center py-2.5 text-sm font-medium rounded-full bg-rose-600 text-white hover:bg-rose-500 transition-colors"
                  >
                    Log out
                  </button>
                </div>
              </div>
            ) : (
              <>
                <Link
                  href="/login"
                  onClick={() => setMobileOpen(false)}
                  className={`flex-1 text-center py-2.5 text-sm rounded-full border transition-colors ${
                    isDark
                      ? "border-white/15 text-slate-200 hover:bg-white/5"
                      : "border-neutral-300 text-neutral-800 hover:bg-neutral-100 font-medium"
                  }`}
                >
                  Log in
                </Link>
                <Link
                  href="/signup"
                  onClick={() => setMobileOpen(false)}
                  className={`flex-1 text-center py-2.5 text-sm font-medium rounded-full transition-colors ${
                    isDark
                      ? "bg-white text-black hover:bg-neutral-200"
                      : "bg-neutral-950 text-white hover:bg-neutral-800"
                  }`}
                >
                  Sign up
                </Link>
              </>
            )}
          </div>
        </div>
      )}
    </nav>
  );
}
