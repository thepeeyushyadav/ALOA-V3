"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { motion } from "framer-motion";
import confetti from "canvas-confetti";
import { toast } from "sonner";
import AuthShell from "@/components/auth/AuthShell";
import { PillInput, PillSubmitButton } from "@/components/auth/AuthPrimitives";
import { createSupabaseBrowserClient } from "@/lib/supabase/client";

const resetSchema = z
  .object({
    password: z.string().min(8, "Use at least 8 characters"),
    confirmPassword: z.string().min(1, "Confirm your new password"),
  })
  .refine((data) => data.password === data.confirmPassword, {
    message: "Passwords do not match",
    path: ["confirmPassword"],
  });

type ResetFormValues = z.infer<typeof resetSchema>;

function computeStrengthScore(password: string): number {
  let score = 0;
  if (password.length >= 8) score += 1;
  if (/[A-Z]/.test(password) && /[a-z]/.test(password)) score += 1;
  if (/\d/.test(password)) score += 1;
  if (/[^A-Za-z0-9]/.test(password)) score += 1;
  return score;
}

/**
 * Reset Password route (`/reset-password`) completing Supabase recovery updates cleanly.
 */
export default function ResetPasswordPage() {
  const router = useRouter();
  const [isPrivacyActive, setIsPrivacyActive] = useState(false);
  const [activityPulse, setActivityPulse] = useState(0);
  const [sessionMissing, setSessionMissing] = useState(false);

  useEffect(() => {
    const checkRecoverySession = async () => {
      const supabase = createSupabaseBrowserClient();
      const {
        data: { user },
      } = await supabase.auth.getUser();
      if (!user) {
        setSessionMissing(true);
      }
    };
    void checkRecoverySession();
  }, []);

  const {
    register,
    handleSubmit,
    watch,
    setError,
    formState: { errors, isSubmitting },
  } = useForm<ResetFormValues>({
    resolver: zodResolver(resetSchema),
    defaultValues: {
      password: "",
      confirmPassword: "",
    },
  });

  const passwordVal = watch("password");
  const strength = computeStrengthScore(passwordVal);
  const bumpActivity = () => setActivityPulse((c) => c + 1);

  const onSubmit = async (values: ResetFormValues) => {
    const supabase = createSupabaseBrowserClient();
    const { error } = await supabase.auth.updateUser({
      password: values.password,
    });

    if (error) {
      if (error.message.toLowerCase().includes("session")) {
        setSessionMissing(true);
      }
      setError("password", { message: error.message });
      toast.error(error.message);
      return;
    }

    confetti({
      particleCount: 60,
      spread: 65,
      origin: { y: 0.6 },
      colors: ["#000000", "#38BDF8", "#FB923C", "#FFFFFF"],
    });

    await supabase.auth.signOut();
    toast.success("Password updated! Sign in with your new credentials.");
    router.replace("/login");
    router.refresh();
  };

  return (
    <AuthShell
      screen="reset-password"
      title="Reset Password"
      isPrivacyActive={isPrivacyActive}
      activityPulse={activityPulse}
      subtitle={<p>Your new password must be different from your previous passwords.</p>}
    >
      <form onSubmit={handleSubmit(onSubmit)} className="flex flex-col gap-4" noValidate>
        {sessionMissing && (
          <p className="rounded-2xl border border-amber-200 bg-amber-50 px-4 py-2.5 text-[12px] text-amber-900">
            Recovery session expired or missing.{" "}
            <Link href="/forgot-password" className="font-semibold underline">
              Request a new verification code
            </Link>
            .
          </p>
        )}

        <div className="flex flex-col gap-2">
          <PillInput
            label="New Password"
            placeholder="New Password"
            autoComplete="new-password"
            enablePasswordToggle
            onPrivacyFocusChange={setIsPrivacyActive}
            error={errors.password?.message}
            onInput={bumpActivity}
            {...register("password")}
          />

          {/* Subtle minimal strength meter that reveals only while typing */}
          {passwordVal.length > 0 && (
            <motion.div
              initial={{ opacity: 0, height: 0 }}
              animate={{ opacity: 1, height: "auto" }}
              className="flex items-center gap-1.5 px-2 pt-0.5"
            >
              {[1, 2, 3, 4].map((step) => (
                <span
                  key={step}
                  className={`h-1 flex-1 rounded-full transition-colors duration-300 ${
                    strength >= step
                      ? strength >= 3
                        ? "bg-neutral-900"
                        : "bg-neutral-500"
                      : "bg-neutral-200"
                  }`}
                />
              ))}
            </motion.div>
          )}
        </div>

        <PillInput
          label="Confirm Password"
          placeholder="Confirm Password"
          autoComplete="new-password"
          enablePasswordToggle
          onPrivacyFocusChange={setIsPrivacyActive}
          error={errors.confirmPassword?.message}
          onInput={bumpActivity}
          {...register("confirmPassword")}
        />

        <div className="pt-2">
          <PillSubmitButton label="Reset Password" loading={isSubmitting} />
        </div>
      </form>
    </AuthShell>
  );
}
