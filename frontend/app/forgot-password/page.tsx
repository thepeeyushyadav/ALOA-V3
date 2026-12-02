"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { toast } from "sonner";
import AuthShell from "@/components/auth/AuthShell";
import { PillInput, PillSubmitButton } from "@/components/auth/AuthPrimitives";
import { saveAuthDraft } from "@/lib/auth-demo";
import { createSupabaseBrowserClient } from "@/lib/supabase/client";

const forgotSchema = z.object({
  email: z.string().trim().email("Enter the email linked to your account"),
});

type ForgotFormValues = z.infer<typeof forgotSchema>;

/**
 * Forgot Password route (`/forgot-password`) triggering Supabase OTP recovery dispatch.
 */
export default function ForgotPasswordPage() {
  const router = useRouter();
  const [activityPulse, setActivityPulse] = useState(0);

  const {
    register,
    handleSubmit,
    formState: { errors, isSubmitting },
  } = useForm<ForgotFormValues>({
    resolver: zodResolver(forgotSchema),
    defaultValues: {
      email: "",
    },
  });

  const onSubmit = async (values: ForgotFormValues) => {
    const supabase = createSupabaseBrowserClient();
    const { error } = await supabase.auth.resetPasswordForEmail(values.email, {
      redirectTo: `${window.location.origin}/auth/callback?next=/reset-password`,
    });

    if (error) {
      toast.error(error.message);
      return;
    }

    saveAuthDraft({
      email: values.email,
      purpose: "recovery",
    });
    toast.success("Recovery verification code sent to your email.");
    router.push(`/verify?purpose=recovery&email=${encodeURIComponent(values.email)}`);
  };

  return (
    <AuthShell
      screen="forgot-password"
      title="Forgot Password"
      activityPulse={activityPulse}
      subtitle={<p>We&apos;ll send a verification code to your email address</p>}
    >
      <form onSubmit={handleSubmit(onSubmit)} className="flex flex-col gap-5" noValidate>
        <PillInput
          label="Email Address"
          type="email"
          placeholder="john52martinez@gmail.com"
          autoComplete="email"
          error={errors.email?.message}
          onInput={() => setActivityPulse((c) => c + 1)}
          {...register("email")}
        />

        <div className="pt-1">
          <PillSubmitButton label="Send Verification Code" loading={isSubmitting} />
        </div>
      </form>
    </AuthShell>
  );
}
