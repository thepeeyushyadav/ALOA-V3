"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { toast } from "sonner";
import AuthShell from "@/components/auth/AuthShell";
import {
  AnimatedTermsRow,
  PillInput,
  PillSubmitButton,
  SocialAuthRow,
  TermsDialog,
} from "@/components/auth/AuthPrimitives";
import { useAuth } from "@/components/auth/AuthProvider";
import { saveAuthDraft } from "@/lib/auth-demo";
import { createSupabaseBrowserClient } from "@/lib/supabase/client";

const loginSchema = z.object({
  email: z.string().trim().email("Enter a valid email address"),
  password: z.string().min(1, "Password is required"),
  agreeTerms: z.boolean().refine((val) => val, {
    message: "Please agree to the Terms & Condition",
  }),
});

type LoginFormValues = z.infer<typeof loginSchema>;

function sanitizeRedirectTarget(raw: string | null): string {
  if (!raw || !raw.startsWith("/") || raw.startsWith("//") || raw.startsWith("/\\")) {
    return "/get-started";
  }
  return raw;
}

/**
 * Log in route (`/login`) wired to Supabase password sign-in, unverified resend, and Google OAuth.
 */
export default function LoginPage() {
  const router = useRouter();
  const { refreshProfile } = useAuth();
  const [isPrivacyActive, setIsPrivacyActive] = useState(false);
  const [activityPulse, setActivityPulse] = useState(0);
  const [termsOpen, setTermsOpen] = useState(false);
  const [redirectTo, setRedirectTo] = useState("/get-started");
  const [unverifiedEmail, setUnverifiedEmail] = useState<string | null>(null);
  const [resending, setResending] = useState(false);
  const [oauthBusy, setOauthBusy] = useState(false);

  useEffect(() => {
    const params = new URLSearchParams(window.location.search);
    setRedirectTo(sanitizeRedirectTarget(params.get("redirectTo")));
    const callbackError = params.get("error");
    if (callbackError) {
      toast.error(callbackError);
    }
  }, []);

  const {
    register,
    handleSubmit,
    watch,
    setValue,
    setError,
    formState: { errors, isSubmitting },
  } = useForm<LoginFormValues>({
    resolver: zodResolver(loginSchema),
    defaultValues: {
      email: "",
      password: "",
      agreeTerms: true,
    },
  });

  const agreeTerms = watch("agreeTerms");
  const bumpActivity = () => setActivityPulse((c) => c + 1);

  const onSubmit = async (values: LoginFormValues) => {
    setUnverifiedEmail(null);
    const supabase = createSupabaseBrowserClient();
    const { error } = await supabase.auth.signInWithPassword({
      email: values.email,
      password: values.password,
    });

    if (error) {
      const msg = error.message.toLowerCase();
      if (msg.includes("email not confirmed")) {
        setUnverifiedEmail(values.email);
        setError("email", {
          message: "Please verify your email address before logging in.",
        });
        toast.error("Your email is not verified yet.");
        return;
      }

      if (msg.includes("invalid login credentials")) {
        setError("password", { message: "Incorrect email or password." });
        toast.error("Invalid email or password.");
        return;
      }

      toast.error(error.message);
      return;
    }

    await refreshProfile();
    toast.success("Welcome back to ALOA V3!");
    router.replace(redirectTo);
    router.refresh();
  };

  const handleVerifyUnconfirmed = async () => {
    if (!unverifiedEmail) return;
    setResending(true);
    const supabase = createSupabaseBrowserClient();
    const { error } = await supabase.auth.resend({
      type: "signup",
      email: unverifiedEmail,
    });
    setResending(false);

    if (error) {
      toast.error(error.message);
      return;
    }

    saveAuthDraft({ email: unverifiedEmail, purpose: "signup" });
    toast.success("Verification OTP sent to your email.");
    router.push(`/verify?purpose=signup&email=${encodeURIComponent(unverifiedEmail)}`);
  };

  const handleSocial = async (provider: "google" | "facebook") => {
    if (provider === "facebook") {
      toast.info("Facebook OAuth is not enabled yet. Please continue with Google or Email.");
      return;
    }

    setOauthBusy(true);
    try {
      const supabase = createSupabaseBrowserClient();
      const { error } = await supabase.auth.signInWithOAuth({
        provider: "google",
        options: {
          redirectTo: `${window.location.origin}/auth/callback?next=${encodeURIComponent(redirectTo)}`,
        },
      });
      if (error) {
        toast.error(error.message);
        setOauthBusy(false);
      }
    } catch {
      toast.error("Unable to start Google sign-in right now.");
      setOauthBusy(false);
    }
  };

  return (
    <AuthShell
      screen="login"
      title="Log in"
      isPrivacyActive={isPrivacyActive}
      activityPulse={activityPulse}
      subtitle={
        <p>
          Don&apos;t have an account?{" "}
          <Link
            href="/signup"
            className="font-semibold text-neutral-950 underline underline-offset-2 hover:text-neutral-700 transition-colors"
          >
            Create an Account
          </Link>
        </p>
      }
    >
      <form onSubmit={handleSubmit(onSubmit)} className="flex flex-col gap-4" noValidate>
        <div className="flex flex-col gap-1.5">
          <PillInput
            label="Email Address"
            type="email"
            placeholder="john52martinez@gmail.com"
            autoComplete="email"
            error={errors.email?.message}
            onInput={bumpActivity}
            {...register("email")}
          />
          {unverifiedEmail && (
            <button
              type="button"
              disabled={resending}
              onClick={handleVerifyUnconfirmed}
              className="self-start pl-2 text-[11.5px] font-semibold text-neutral-950 underline underline-offset-2 hover:text-neutral-700 disabled:opacity-60"
            >
              {resending ? "Sending verification code..." : "Resend verification code & verify email"}
            </button>
          )}
        </div>

        <div className="flex flex-col gap-2">
          <PillInput
            label="Password"
            placeholder="Password"
            autoComplete="current-password"
            enablePasswordToggle
            onPrivacyFocusChange={setIsPrivacyActive}
            error={errors.password?.message}
            onInput={bumpActivity}
            {...register("password")}
          />

          <div className="flex justify-end pr-1">
            <Link
              href="/forgot-password"
              className="text-[11.5px] font-semibold text-neutral-950 underline underline-offset-2 hover:text-neutral-700 transition-colors"
            >
              Forgot Password?
            </Link>
          </div>
        </div>

        <div className="pt-1 flex flex-col gap-3.5">
          <PillSubmitButton label="Log in" loading={isSubmitting || oauthBusy} />
          <AnimatedTermsRow
            checked={agreeTerms}
            onChange={(next) => setValue("agreeTerms", next, { shouldValidate: true })}
            onOpenTerms={() => setTermsOpen(true)}
            error={errors.agreeTerms?.message}
          />
        </div>

        <SocialAuthRow onProviderClick={handleSocial} disabled={isSubmitting || oauthBusy} />
      </form>

      <TermsDialog
        open={termsOpen}
        onClose={() => setTermsOpen(false)}
        onAccept={() => setValue("agreeTerms", true, { shouldValidate: true })}
      />
    </AuthShell>
  );
}
