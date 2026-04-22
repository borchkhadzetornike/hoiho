"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { useForm } from "react-hook-form";
import { z } from "zod";

import { Button } from "@/components/ui/Button";
import { FormField } from "@/components/ui/FormField";
import { Input } from "@/components/ui/Input";
import { Spinner } from "@/components/ui/Spinner";
import { ApiError, getMe, login } from "@/lib/api-client";

const schema = z.object({
  email: z.string().trim().min(1, "Email is required.").email("Enter a valid email."),
  password: z.string().min(1, "Password is required."),
});

type FormValues = z.infer<typeof schema>;

export function LoginForm() {
  const router = useRouter();
  const [formError, setFormError] = useState<string | null>(null);

  const {
    register,
    handleSubmit,
    formState: { errors, isSubmitting },
  } = useForm<FormValues>({
    resolver: zodResolver(schema),
    defaultValues: { email: "", password: "" },
  });

  const onSubmit = handleSubmit(async (values) => {
    setFormError(null);
    try {
      await login(values);
    } catch (err) {
      if (err instanceof ApiError) {
        setFormError(messageForLoginError(err));
        return;
      }
      setFormError("Login failed. Try again in a moment.");
      return;
    }

    try {
      const me = await getMe();
      router.replace(me.must_change_password ? "/change-password" : "/me");
      router.refresh();
    } catch {
      // Login succeeded but /me failed; push to /me and let the authed layout
      // re-verify. If the cookie really didn't stick, the guard will bounce
      // back to /login with a clean error state.
      router.replace("/me");
      router.refresh();
    }
  });

  return (
    <form noValidate onSubmit={onSubmit} className="flex flex-col gap-5">
      <FormField label="Email" error={errors.email?.message}>
        {(p) => (
          <Input
            {...p}
            type="email"
            autoComplete="email"
            autoFocus
            {...register("email")}
          />
        )}
      </FormField>

      <FormField label="Password" error={errors.password?.message}>
        {(p) => (
          <Input
            {...p}
            type="password"
            autoComplete="current-password"
            {...register("password")}
          />
        )}
      </FormField>

      {formError ? (
        <p role="alert" className="text-sm text-error">
          {formError}
        </p>
      ) : null}

      <Button type="submit" size="lg" disabled={isSubmitting}>
        {isSubmitting ? <Spinner size="sm" label="Signing in" /> : null}
        <span>Sign in</span>
      </Button>
    </form>
  );
}

function messageForLoginError(err: ApiError): string {
  switch (err.code) {
    case "INVALID_CREDENTIALS":
      return "Email or password is incorrect.";
    case "ACCOUNT_DISABLED":
      return "This account has been disabled. Contact an administrator.";
    case "RATE_LIMITED":
      return "Too many attempts. Please wait 15 minutes and try again.";
    default:
      return err.message || "Login failed. Try again in a moment.";
  }
}
