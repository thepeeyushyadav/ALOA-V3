"use client";

import { useState } from "react";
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

const signupSchema = z.object({
  firstName: z.string().trim().min(1, "First name is required"),
  lastName: z.string().trim().min(1, "Last name is required"),
  email: z.string().trim().email("Enter a valid email address"),
  password: z.string().min(8, "Use at least 8 characters"),
  agreeTerms: z.boolean().refine((val) => val, {
    message: "Please agree to the Terms & Condition",
  }),
});

type SignupFormValues = z.infer<typeof signupSchema>;

/**
 * Create an Account route (`/signup`) wired to Supabase Auth email OTP registration and Google OAuth.
 */
export default function SignupPage() {
  const router = useRouter();
  const { refreshProfile } = useAuth();
  const [isPrivacyActive, setIsPrivacyActive] = useState(false);
  const [activityPulse, setActivityPulse] = useState(0);
  const [termsOpen, setTermsOpen] = useState(false);
  const [oauthBusy, setOauthBusy] = useState(false);

  const {
    register,
    handleSubmit,
    watch,
    setValue,
    setError,
    formState: { errors, isSubmitting },
  } = useForm<SignupFormValues>({
    resolver: zodResolver(signupSchema),
    defaultValues: {
      firstName: "",
      lastName: "",
      email: "",
      password: "",
      agreeTerms: true,
    },
  });

  const agreeTerms = watch("agreeTerms");
  const bumpActivity = () => setActivityPulse((c) => c + 1);

  const onSubmit = async (values: SignupFormValues) => {
    const supabase = createSupabaseBrowserClient();
    const { data, error } = await supabase.auth.signUp({
      email: values.email,
      password: values.password,
      options: {
        data: {
          first_name: values.firstName,
          last_name: values.lastName,
        },
        emailRedirectTo: `${window.location.origin}/auth/callback?next=/get-started`,
      },
    });

    if (error) {
      if (error.message.toLowerCase().includes("already registered")) {
        setError("email", { message: "Account already exists. Try logging in instead." });
      } else if (error.message.toLowerCase().includes("password")) {
        setError("password", { message: error.message });
      }
      toast.error(error.message);
      return;
    }

    // Supabase returns empty identities when email enumeration protection hides duplicate accounts.
    if (data.user && Array.isArray(data.user.identities) && data.user.identities.length === 0) {
      setError("email", { message: "An account with this email already exists." });
      toast.error("An account with this email already exists. Please log in.");
      return;
    }

    if (data.session) {
      await refreshProfile();
      toast.success("Account created! Welcome to ALOA V3.");
      router.replace("/get-started");
      router.refresh();
      return;
    }

    saveAuthDraft({
      email: values.email,
      firstName: values.firstName,
      lastName: values.lastName,
      purpose: "signup",
    });
    toast.success("Verification code sent to your email.");
    router.push(`/verify?purpose=signup&email=${encodeURIComponent(values.email)}`);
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
          redirectTo: `${window.location.origin}/auth/callback?next=/get-started`,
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
      screen="signup"
      title="Create an Account"
      isPrivacyActive={isPrivacyActive}
      activityPulse={activityPulse}
      subtitle={
        <p>
          Already have an account?{" "}
          <Link
            href="/login"
            className="font-semibold text-neutral-950 underline underline-offset-2 hover:text-neutral-700 transition-colors"
          >
            Log in
          </Link>
        </p>
      }
    >
      <form onSubmit={handleSubmit(onSubmit)} className="flex flex-col gap-4" noValidate>
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3.5">
          <PillInput
            label="First Name"
            placeholder="John"
            autoComplete="given-name"
            error={errors.firstName?.message}
            onInput={bumpActivity}
            {...register("firstName")}
          />
          <PillInput
            label="Last Name"
            placeholder="Last Name"
            autoComplete="family-name"
            error={errors.lastName?.message}
            onInput={bumpActivity}
            {...register("lastName")}
          />
        </div>

        <PillInput
          label="Email Address"
          type="email"
          placeholder="Email Address"
          autoComplete="email"
          error={errors.email?.message}
          onInput={bumpActivity}
          {...register("email")}
        />

        <PillInput
          label="Password"
          placeholder="Password"
          autoComplete="new-password"
          enablePasswordToggle
          onPrivacyFocusChange={setIsPrivacyActive}
          error={errors.password?.message}
          onInput={bumpActivity}
          {...register("password")}
        />

        <div className="pt-1.5 flex flex-col gap-3.5">
          <PillSubmitButton label="Create Account" loading={isSubmitting || oauthBusy} />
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
