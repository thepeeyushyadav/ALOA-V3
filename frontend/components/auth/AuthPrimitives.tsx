"use client";

import { forwardRef, useEffect, useState, type InputHTMLAttributes } from "react";
import Link from "next/link";
import { AnimatePresence, motion } from "framer-motion";
import { Eye, EyeOff, Loader2, X } from "lucide-react";
import { OTPInput, REGEXP_ONLY_DIGITS } from "input-otp";
import { AUTH_OTP_LENGTH } from "@/lib/auth-config";

export interface PillInputProps extends InputHTMLAttributes<HTMLInputElement> {
  label: string;
  error?: string;
  enablePasswordToggle?: boolean;
  onPrivacyFocusChange?: (focused: boolean) => void;
}

/**
 * Monochrome pill input matching the auth design system with
 * animated visibility icon toggle and inline validation slide-in.
 */
export const PillInput = forwardRef<HTMLInputElement, PillInputProps>(
  (
    {
      label,
      error,
      type = "text",
      enablePasswordToggle = false,
      onPrivacyFocusChange,
      onFocus,
      onBlur,
      className = "",
      id,
      ...props
    },
    ref
  ) => {
    const [visible, setVisible] = useState(false);
    const inputId = id || props.name || label.toLowerCase().replace(/\s+/g, "-");
    const resolvedType = enablePasswordToggle
      ? visible
        ? "text"
        : "password"
      : type;

    return (
      <div className="flex flex-col gap-1.5">
        <label
          htmlFor={inputId}
          className="text-[12.5px] font-normal tracking-[-0.01em] text-neutral-900 select-none"
        >
          {label}
        </label>

        <div className="relative group">
          <input
            ref={ref}
            id={inputId}
            type={resolvedType}
            onFocus={(e) => {
              onPrivacyFocusChange?.(true);
              onFocus?.(e);
            }}
            onBlur={(e) => {
              onPrivacyFocusChange?.(false);
              onBlur?.(e);
            }}
            className={`h-[46px] w-full rounded-full border bg-white px-5 text-[13.5px] text-neutral-900 placeholder:text-neutral-400 transition-all duration-200 focus:outline-none ${
              enablePasswordToggle ? "pr-12" : ""
            } ${
              error
                ? "border-rose-500 focus:border-rose-600"
                : "border-neutral-200 hover:border-neutral-300 focus:border-neutral-900"
            } ${className}`}
            {...props}
          />

          {enablePasswordToggle && (
            <button
              type="button"
              tabIndex={-1}
              aria-label={visible ? "Hide password" : "Show password"}
              onClick={() => setVisible((prev) => !prev)}
              className="absolute right-4 top-1/2 -translate-y-1/2 p-1 text-neutral-600 hover:text-neutral-950 transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-neutral-400 rounded-full"
            >
              <AnimatePresence mode="wait" initial={false}>
                <motion.span
                  key={visible ? "shown" : "hidden"}
                  initial={{ opacity: 0, scale: 0.72, rotate: -12 }}
                  animate={{ opacity: 1, scale: 1, rotate: 0 }}
                  exit={{ opacity: 0, scale: 0.72, rotate: 12 }}
                  transition={{ duration: 0.16 }}
                  className="flex items-center justify-center"
                >
                  {visible ? <Eye size={16} strokeWidth={1.75} /> : <EyeOff size={16} strokeWidth={1.75} />}
                </motion.span>
              </AnimatePresence>
            </button>
          )}
        </div>

        <AnimatePresence>
          {error && (
            <motion.p
              initial={{ opacity: 0, y: -4, height: 0 }}
              animate={{ opacity: 1, y: 0, height: "auto" }}
              exit={{ opacity: 0, y: -4, height: 0 }}
              transition={{ duration: 0.18 }}
              className="pl-2 text-[11.5px] text-rose-600 font-medium"
            >
              {error}
            </motion.p>
          )}
        </AnimatePresence>
      </div>
    );
  }
);

PillInput.displayName = "PillInput";

interface PillSubmitButtonProps {
  label: string;
  loading?: boolean;
  disabled?: boolean;
}

/**
 * Full-width black pill action button with specular sweep hover and spring tap feel.
 */
export function PillSubmitButton({
  label,
  loading = false,
  disabled = false,
}: PillSubmitButtonProps) {
  return (
    <motion.button
      type="submit"
      disabled={disabled || loading}
      whileHover={{ scale: loading ? 1 : 1.01 }}
      whileTap={{ scale: loading ? 1 : 0.985 }}
      transition={{ type: "spring", stiffness: 450, damping: 28 }}
      className="group relative h-[48px] w-full overflow-hidden rounded-full bg-black px-6 text-[13.5px] font-medium text-white shadow-[0_8px_22px_-8px_rgba(0,0,0,0.45)] transition-colors hover:bg-neutral-900 disabled:opacity-65 disabled:cursor-not-allowed focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-neutral-900 focus-visible:ring-offset-2"
    >
      {/* Subtle diagonal glint sweep across pill on hover */}
      <span
        aria-hidden
        className="pointer-events-none absolute inset-y-0 -left-1/2 w-1/2 -skew-x-12 bg-gradient-to-r from-transparent via-white/15 to-transparent opacity-0 transition-all duration-700 group-hover:left-[120%] group-hover:opacity-100"
      />

      <span className="relative z-10 flex items-center justify-center gap-2">
        {loading ? (
          <>
            <Loader2 size={16} className="animate-spin" />
            <span>Processing...</span>
          </>
        ) : (
          <span>{label}</span>
        )}
      </span>
    </motion.button>
  );
}

interface AnimatedTermsRowProps {
  checked: boolean;
  onChange: (next: boolean) => void;
  onOpenTerms?: () => void;
  error?: string;
}

/**
 * Square dark rounded checkbox with spring-drawn checkmark and direct new-tab links
 * to Terms of Service and Privacy Policy so form inputs stay preserved.
 */
export function AnimatedTermsRow({
  checked,
  onChange,
  error,
}: AnimatedTermsRowProps) {
  return (
    <div className="flex flex-col gap-1">
      <div className="flex items-center gap-2.5">
        <button
          type="button"
          role="checkbox"
          aria-checked={checked}
          aria-label="Agree to Terms of Service and Privacy Policy"
          onClick={() => onChange(!checked)}
          className={`flex h-4 w-4 shrink-0 items-center justify-center rounded-[4px] border transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-neutral-800 ${
            checked
              ? "border-black bg-black"
              : error
                ? "border-rose-500 bg-white"
                : "border-neutral-300 bg-white hover:border-neutral-500"
          }`}
        >
          <AnimatePresence>
            {checked && (
              <motion.svg
                width="10"
                height="8"
                viewBox="0 0 11 9"
                fill="none"
                initial={{ opacity: 0, scale: 0.6 }}
                animate={{ opacity: 1, scale: 1 }}
                exit={{ opacity: 0, scale: 0.6 }}
                transition={{ duration: 0.16 }}
              >
                <motion.path
                  d="M1.5 4.6L4.2 7.3L9.5 1.8"
                  stroke="white"
                  strokeWidth="1.8"
                  strokeLinecap="round"
                  strokeLinejoin="round"
                  initial={{ pathLength: 0 }}
                  animate={{ pathLength: 1 }}
                  transition={{ duration: 0.22, ease: "easeOut" }}
                />
              </motion.svg>
            )}
          </AnimatePresence>
        </button>

        <span className="text-[12px] text-neutral-600 select-none">
          I agree to the{" "}
          <Link
            href="/terms-of-service"
            target="_blank"
            rel="noopener noreferrer"
            className="font-semibold text-neutral-950 underline underline-offset-2 hover:text-neutral-700 transition-colors"
          >
            Terms &amp; Condition
          </Link>{" "}
          &amp;{" "}
          <Link
            href="/privacy-policy"
            target="_blank"
            rel="noopener noreferrer"
            className="font-semibold text-neutral-950 underline underline-offset-2 hover:text-neutral-700 transition-colors"
          >
            Privacy Policy
          </Link>
        </span>
      </div>

      <AnimatePresence>
        {error && (
          <motion.p
            initial={{ opacity: 0, y: -3 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0 }}
            className="text-[11.5px] text-rose-600 font-medium"
          >
            {error}
          </motion.p>
        )}
      </AnimatePresence>
    </div>
  );
}

interface SocialAuthRowProps {
  onProviderClick: (provider: "google" | "facebook") => void;
  disabled?: boolean;
}

/**
 * Horizontal divider ("or") followed by Google and Facebook OAuth pill buttons.
 */
export function SocialAuthRow({ onProviderClick, disabled = false }: SocialAuthRowProps) {
  return (
    <div className="flex flex-col gap-4 pt-1">
      <div className="flex items-center gap-3">
        <div className="h-px flex-1 bg-neutral-200/80" />
        <span className="text-[12px] text-neutral-400 lowercase">or</span>
        <div className="h-px flex-1 bg-neutral-200/80" />
      </div>

      <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
        <motion.button
          type="button"
          disabled={disabled}
          onClick={() => onProviderClick("google")}
          whileHover={{ y: -1, scale: 1.01 }}
          whileTap={{ scale: 0.985 }}
          transition={{ type: "spring", stiffness: 450, damping: 28 }}
          className="flex h-[44px] items-center justify-center gap-2 whitespace-nowrap rounded-full border border-neutral-200/90 bg-white px-4 text-[12px] font-normal text-neutral-800 transition-colors hover:border-neutral-400 hover:bg-neutral-50/80 disabled:opacity-60"
        >
          <svg width="16" height="16" viewBox="0 0 24 24" aria-hidden>
            <path
              fill="#EA4335"
              d="M12 10.2v3.9h5.4c-.2 1.3-1.6 3.9-5.4 3.9-3.3 0-5.9-2.7-5.9-6s2.7-6 5.9-6c1.9 0 3.1.8 3.8 1.5l2.6-2.5C16.7 3.5 14.5 2.5 12 2.5 6.8 2.5 2.5 6.8 2.5 12s4.3 9.5 9.5 9.5c5.5 0 9.1-3.9 9.1-9.3 0-.6-.1-1.1-.2-1.6H12z"
            />
            <path
              fill="#34A853"
              d="M3.6 7.5l3.2 2.3C7.7 7.7 9.7 6 12 6c1.9 0 3.1.8 3.8 1.5l2.6-2.5C16.7 3.5 14.5 2.5 12 2.5c-3.7 0-6.9 2.1-8.4 5z"
            />
            <path
              fill="#FBBC05"
              d="M12 21.5c2.4 0 4.5-.8 6-2.2l-2.9-2.4c-.8.5-1.8.9-3.1.9-2.4 0-4.4-1.6-5.1-3.8l-3.2 2.5c1.5 3 4.6 5 8.3 5z"
            />
            <path
              fill="#4285F4"
              d="M21.1 12.2c0-.6-.1-1.1-.2-1.6H12v3.9h5.4c-.3 1.2-1 2.2-2.1 2.8l2.9 2.4c1.7-1.6 2.9-4 2.9-7.5z"
            />
          </svg>
          <span>Continue with Google</span>
        </motion.button>

        <motion.button
          type="button"
          disabled={disabled}
          onClick={() => onProviderClick("facebook")}
          whileHover={{ y: -1, scale: 1.01 }}
          whileTap={{ scale: 0.985 }}
          transition={{ type: "spring", stiffness: 450, damping: 28 }}
          className="flex h-[44px] items-center justify-center gap-2 whitespace-nowrap rounded-full border border-neutral-200/90 bg-white px-4 text-[12px] font-normal text-neutral-800 transition-colors hover:border-neutral-400 hover:bg-neutral-50/80 disabled:opacity-60"
        >
          <svg width="16" height="16" viewBox="0 0 24 24" aria-hidden>
            <circle cx="12" cy="12" r="10" fill="#1877F2" />
            <path
              d="M15.1 12.8l.4-2.6h-2.5V8.5c0-.7.3-1.4 1.5-1.4h1.1V4.9s-1-.2-2-.2c-2 0-3.3 1.2-3.3 3.4v2H8v2.6h2.3V20h2.7v-7.2h2.1z"
              fill="#FFFFFF"
            />
          </svg>
          <span>Continue with Facebook</span>
        </motion.button>
      </div>
    </div>
  );
}

interface OtpPillFieldProps {
  value: string;
  onChange: (value: string) => void;
  onResend: () => void;
  length?: number;
  error?: string;
  shakeKey?: number;
}

/**
 * Interactive OTP pill box group using `input-otp` with animated focus halo glide,
 * spring digit entrance, paste-anywhere support, and live resend countdown.
 */
export function OtpPillField({
  value,
  onChange,
  onResend,
  length = AUTH_OTP_LENGTH,
  error,
  shakeKey = 0,
}: OtpPillFieldProps) {
  const [secondsLeft, setSecondsLeft] = useState(24);

  useEffect(() => {
    if (secondsLeft <= 0) return;
    const timer = window.setInterval(() => {
      setSecondsLeft((s) => (s > 0 ? s - 1 : 0));
    }, 1000);
    return () => window.clearInterval(timer);
  }, [secondsLeft]);

  const handleResendClick = () => {
    if (secondsLeft > 0) return;
    setSecondsLeft(30);
    onResend();
  };

  const formattedTime = `00:${String(secondsLeft).padStart(2, "0")}`;

  return (
    <div className="flex flex-col gap-2.5">
      <motion.div
        key={shakeKey}
        animate={shakeKey > 0 ? { x: [0, -7, 7, -5, 5, 0] } : { x: 0 }}
        transition={{ duration: 0.36 }}
      >
        <OTPInput
          maxLength={length}
          pattern={REGEXP_ONLY_DIGITS}
          value={value}
          onChange={onChange}
          containerClassName="group flex w-full items-center justify-between gap-2 sm:gap-2.5"
          render={({ slots }) => (
            <>
              {slots.map((slot, idx) => (
                <div
                  key={idx}
                  className={`relative flex h-[44px] sm:h-[46px] flex-1 items-center justify-center rounded-full border text-[15px] font-normal transition-colors duration-200 ${
                    slot.isActive
                      ? "border-neutral-950 text-neutral-950"
                      : slot.char
                        ? "border-neutral-400 text-neutral-950"
                        : "border-neutral-200 text-neutral-400"
                  }`}
                >
                  {slot.isActive && (
                    <motion.span
                      layoutId="auth-otp-active-ring"
                      transition={{ type: "spring", stiffness: 520, damping: 36 }}
                      className="pointer-events-none absolute -inset-px rounded-full border border-neutral-950"
                    />
                  )}

                  {slot.char ? (
                    <motion.span
                      key={`${idx}-${slot.char}`}
                      initial={{ scale: 0.72, opacity: 0.4 }}
                      animate={{ scale: 1, opacity: 1 }}
                      transition={{ type: "spring", stiffness: 500, damping: 24 }}
                    >
                      {slot.char}
                    </motion.span>
                  ) : slot.hasFakeCaret ? (
                    <motion.span
                      animate={{ opacity: [1, 0, 1] }}
                      transition={{ duration: 0.95, repeat: Infinity }}
                      className="h-4 w-px bg-neutral-900"
                    />
                  ) : (
                    <span className="text-neutral-300 text-[13px]">0</span>
                  )}
                </div>
              ))}
            </>
          )}
        />
      </motion.div>

      <div className="flex items-center justify-between gap-2 px-1">
        <div className="min-h-[16px]">
          {error && (
            <span className="text-[11.5px] text-rose-600 font-medium">{error}</span>
          )}
        </div>
        {secondsLeft > 0 ? (
          <p className="text-[11.5px] text-neutral-500">
            Resend Code in <strong className="font-semibold text-neutral-950">{formattedTime}</strong>
          </p>
        ) : (
          <button
            type="button"
            onClick={handleResendClick}
            className="text-[11.5px] font-semibold text-neutral-950 underline underline-offset-2 hover:text-neutral-700 transition-colors"
          >
            Resend Code
          </button>
        )}
      </div>
    </div>
  );
}

interface TermsDialogProps {
  open: boolean;
  onClose: () => void;
  onAccept: () => void;
}

/**
 * Clean monochrome modal presenting ALOA V3 Terms & Conditions when clicked from auth forms.
 */
export function TermsDialog({ open, onClose, onAccept }: TermsDialogProps) {
  return (
    <AnimatePresence>
      {open && (
        <motion.div
          className="fixed inset-0 z-50 flex items-center justify-center bg-black/55 p-4 backdrop-blur-sm"
          initial={{ opacity: 0 }}
          animate={{ opacity: 1 }}
          exit={{ opacity: 0 }}
          onClick={onClose}
        >
          <motion.div
            initial={{ opacity: 0, scale: 0.94, y: 12 }}
            animate={{ opacity: 1, scale: 1, y: 0 }}
            exit={{ opacity: 0, scale: 0.95, y: 10 }}
            transition={{ type: "spring", stiffness: 360, damping: 28 }}
            onClick={(e) => e.stopPropagation()}
            className="w-full max-w-md rounded-3xl bg-white p-6 sm:p-7 shadow-2xl border border-neutral-100"
          >
            <div className="flex items-center justify-between mb-4">
              <h2 className="text-lg font-medium tracking-tight text-neutral-950">
                ALOA V3 Terms &amp; Conditions
              </h2>
              <button
                type="button"
                onClick={onClose}
                aria-label="Close Terms dialog"
                className="rounded-full p-1.5 text-neutral-500 hover:bg-neutral-100 hover:text-neutral-950 transition-colors"
              >
                <X size={18} />
              </button>
            </div>

            <div className="space-y-3 text-[13px] leading-relaxed text-neutral-600 max-h-60 overflow-y-auto pr-1">
              <p>
                By creating or accessing an ALOA V3 account, you authorize cloud synchronization of
                preferences, resume profiles, and session telemetry powered by Supabase once active
                credentials are connected.
              </p>
              <p>
                Local system automation commands execute strictly under your explicit trigger. You
                remain responsible for reviewing generated plans, code edits, and deployments.
              </p>
              <p>
                Your account credentials and recovery tokens are encrypted in transit and never shared
                with unauthorized third parties.
              </p>
            </div>

            <div className="mt-6 flex items-center justify-end gap-2.5">
              <button
                type="button"
                onClick={onClose}
                className="rounded-full border border-neutral-200 px-4 py-2 text-[12.5px] font-medium text-neutral-700 hover:bg-neutral-50 transition-colors"
              >
                Close
              </button>
              <button
                type="button"
                onClick={() => {
                  onAccept();
                  onClose();
                }}
                className="rounded-full bg-black px-5 py-2 text-[12.5px] font-medium text-white hover:bg-neutral-800 transition-colors"
              >
                Agree &amp; Continue
              </button>
            </div>
          </motion.div>
        </motion.div>
      )}
    </AnimatePresence>
  );
}
