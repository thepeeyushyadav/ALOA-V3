"use client";

import { useEffect, useState, type FormEvent } from "react";
import { useRouter } from "next/navigation";
import confetti from "canvas-confetti";
import { toast } from "sonner";
import AuthShell from "@/components/auth/AuthShell";
import { OtpPillField, PillSubmitButton } from "@/components/auth/AuthPrimitives";
import { useAuth } from "@/components/auth/AuthProvider";
import { AUTH_OTP_LENGTH } from "@/lib/auth-config";
import {
  maskEmailAddress,
  readAuthDraft,
  saveAuthDraft,
  type AuthFlowPurpose,
} from "@/lib/auth-demo";
import { createSupabaseBrowserClient } from "@/lib/supabase/client";

/**
 * OTP Verification Code route (`/verify`) supporting Supabase 6-digit email confirmation and password recovery.
 */
export default function VerifyCodePage() {
  const router = useRouter();
  const { refreshProfile } = useAuth();
  const [code, setCode] = useState("");
  const [error, setError] = useState<string | undefined>();
  const [shakeKey, setShakeKey] = useState(0);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [rawEmail, setRawEmail] = useState("");
  const [maskedEmail, setMaskedEmail] = useState("....martinez@gmail.com");
  const [purpose, setPurpose] = useState<AuthFlowPurpose>("recovery");

  useEffect(() => {
    const params = new URLSearchParams(window.location.search);
    const qEmail = params.get("email")?.trim();
    const qPurpose = params.get("purpose");
    const draft = readAuthDraft();

    const resolvedEmail = qEmail || draft.email;
    const resolvedPurpose: AuthFlowPurpose =
      qPurpose === "signup"
        ? "signup"
        : qPurpose === "recovery"
          ? "recovery"
          : draft.purpose;

    if (qEmail) {
      saveAuthDraft({ ...draft, email: resolvedEmail, purpose: resolvedPurpose });
    }

    setRawEmail(resolvedEmail);
    setMaskedEmail(maskEmailAddress(resolvedEmail));
    setPurpose(resolvedPurpose);
  }, []);

  const handleOtpChange = (next: string) => {
    setCode(next);
    if (error) setError(undefined);
  };

  const handleResend = async () => {
    if (!rawEmail) {
      toast.error("Missing email address — go back and enter your email.");
      return;
    }
    const supabase = createSupabaseBrowserClient();

    if (purpose === "signup") {
      const { error: resendErr } = await supabase.auth.resend({
        type: "signup",
        email: rawEmail,
      });
      if (resendErr) {
        toast.error(resendErr.message);
        return;
      }
      toast.success("Fresh verification code sent to your inbox.");
    } else {
      const { error: resetErr } = await supabase.auth.resetPasswordForEmail(rawEmail, {
        redirectTo: `${window.location.origin}/auth/callback?next=/reset-password`,
      });
      if (resetErr) {
        toast.error(resetErr.message);
        return;
      }
      toast.success("Fresh recovery code sent to your inbox.");
    }
  };

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    if (code.length < AUTH_OTP_LENGTH) {
      setError(`Please enter all ${AUTH_OTP_LENGTH} digits`);
      setShakeKey((k) => k + 1);
      return;
    }

    if (!rawEmail) {
      setError("Email context missing. Please restart from signup or forgot password.");
      setShakeKey((k) => k + 1);
      return;
    }

    setIsSubmitting(true);
    const supabase = createSupabaseBrowserClient();

    try {
      if (purpose === "signup") {
        let verifyRes = await supabase.auth.verifyOtp({
          email: rawEmail,
          token: code,
          type: "email",
        });

        // Some GoTrue signup configurations classify newly registered confirmation tokens strictly under `signup`.
        if (verifyRes.error) {
          const fallbackRes = await supabase.auth.verifyOtp({
            email: rawEmail,
            token: code,
            type: "signup",
          });
          if (!fallbackRes.error) {
            verifyRes = fallbackRes;
          }
        }

        if (verifyRes.error) {
          setError(verifyRes.error.message);
          setShakeKey((k) => k + 1);
          toast.error(verifyRes.error.message);
          return;
        }
      } else {
        const { error: recErr } = await supabase.auth.verifyOtp({
          email: rawEmail,
          token: code,
          type: "recovery",
        });

        if (recErr) {
          setError(recErr.message);
          setShakeKey((k) => k + 1);
          toast.error(recErr.message);
          return;
        }
      }

      await refreshProfile();
      confetti({
        particleCount: 55,
        spread: 62,
        origin: { y: 0.62 },
        colors: ["#111111", "#22D3EE", "#F472B6", "#FFFFFF"],
      });

      if (purpose === "signup") {
        toast.success("Email verified! Welcome to ALOA V3.");
        router.replace("/get-started");
        router.refresh();
      } else {
        toast.success("Code verified — enter your new password.");
        router.replace("/reset-password");
      }
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <AuthShell
      screen="verify"
      title="Verification Code"
      backHref={purpose === "signup" ? "/signup" : "/forgot-password"}
      activityPulse={code.length}
      subtitle={
        <p>
          We sent you verification code on{" "}
          <strong className="font-semibold text-neutral-950">{maskedEmail}</strong>
        </p>
      }
    >
      <form onSubmit={handleSubmit} className="flex flex-col gap-5" noValidate>
        <OtpPillField
          value={code}
          onChange={handleOtpChange}
          onResend={handleResend}
          length={AUTH_OTP_LENGTH}
          error={error}
          shakeKey={shakeKey}
        />

        <div className="pt-1">
          <PillSubmitButton label="Verify Code" loading={isSubmitting} />
        </div>
      </form>
    </AuthShell>
  );
}
