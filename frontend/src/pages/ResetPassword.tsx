import { useEffect, useState } from "react";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import type { z } from "zod";
import { AuthLayout } from "@/layouts/AuthLayout";
import { Button } from "@/components/ui/Button";
import { Field, Input } from "@/components/ui/Field";
import { useToast } from "@/contexts/ToastContext";
import { authApi } from "@/services/api";
import { errorMessage } from "@/services/http";
import { resetSchema } from "@/utils/validation";

type Values = z.infer<typeof resetSchema>;

const CODE_SECONDS = 5 * 60;

function formatClock(total: number): string {
  const m = Math.floor(total / 60);
  const s = total % 60;
  return `${m}:${String(s).padStart(2, "0")}`;
}

export default function ResetPassword() {
  const [params] = useSearchParams();
  const navigate = useNavigate();
  const toast = useToast();
  const [formError, setFormError] = useState<string | null>(null);
  const [secondsLeft, setSecondsLeft] = useState(CODE_SECONDS);
  const [resending, setResending] = useState(false);
  const {
    register,
    handleSubmit,
    getValues,
    trigger,
    formState: { errors, isSubmitting },
  } = useForm<Values>({
    resolver: zodResolver(resetSchema),
    defaultValues: { email: params.get("email") ?? "" },
  });

  useEffect(() => {
    if (secondsLeft <= 0) return;
    const id = window.setTimeout(() => setSecondsLeft((s) => s - 1), 1000);
    return () => window.clearTimeout(id);
  }, [secondsLeft]);

  const onSubmit = handleSubmit(async ({ email, otp, password }) => {
    setFormError(null);
    try {
      await authApi.resetPassword({ email, otp, new_password: password });
      toast.success("Password updated. Please sign in.");
      navigate("/login", { replace: true });
    } catch (e) {
      setFormError(errorMessage(e));
    }
  });

  const resend = async () => {
    setFormError(null);
    if (!(await trigger("email"))) return;
    setResending(true);
    try {
      await authApi.forgotPassword(getValues("email"));
      setSecondsLeft(CODE_SECONDS);
      toast.success("If the account exists, a new code is on its way.");
    } catch (e) {
      setFormError(errorMessage(e));
    } finally {
      setResending(false);
    }
  };

  const expired = secondsLeft <= 0;

  return (
    <AuthLayout
      title="Enter your code"
      subtitle="Type the 6-digit code we emailed you and choose a new password."
      footer={
        <Link to="/login" className="text-accent hover:underline">
          Back to sign in
        </Link>
      }
    >
      <form onSubmit={onSubmit} className="space-y-4" noValidate>
        {formError && (
          <p role="alert" className="text-sm text-danger">
            {formError}
          </p>
        )}
        <Field label="Email" error={errors.email?.message}>
          {(p) => <Input type="email" autoComplete="email" {...p} {...register("email")} />}
        </Field>
        <Field label="6-digit code" error={errors.otp?.message}>
          {(p) => (
            <Input
              inputMode="numeric"
              autoComplete="one-time-code"
              maxLength={6}
              placeholder="123456"
              {...p}
              {...register("otp")}
            />
          )}
        </Field>
        <p role="timer" className={expired ? "text-sm text-danger" : "text-sm text-muted"}>
          {expired ? "Code expired. Request a new one." : `Code expires in ${formatClock(secondsLeft)}`}
        </p>
        <Field label="New password" error={errors.password?.message}>
          {(p) => <Input type="password" autoComplete="new-password" {...p} {...register("password")} />}
        </Field>
        <Field label="Confirm password" error={errors.confirm?.message}>
          {(p) => <Input type="password" autoComplete="new-password" {...p} {...register("confirm")} />}
        </Field>
        <Button type="submit" className="w-full" loading={isSubmitting} disabled={expired}>
          Verify and update password
        </Button>
        <Button type="button" variant="ghost" className="w-full" loading={resending} onClick={resend}>
          Resend code
        </Button>
      </form>
    </AuthLayout>
  );
}
