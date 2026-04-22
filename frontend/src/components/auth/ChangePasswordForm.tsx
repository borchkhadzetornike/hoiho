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
import { ApiError, changePassword } from "@/lib/api-client";

const schema = z
  .object({
    current_password: z.string().min(1, "Enter your current password."),
    new_password: z
      .string()
      .min(12, "New password must be at least 12 characters.")
      .max(200),
    confirm_password: z.string().min(1, "Re-enter the new password."),
  })
  .refine((v) => v.new_password === v.confirm_password, {
    path: ["confirm_password"],
    message: "Passwords don't match.",
  })
  .refine((v) => v.new_password !== v.current_password, {
    path: ["new_password"],
    message: "New password must differ from the current one.",
  });

type FormValues = z.infer<typeof schema>;

export function ChangePasswordForm({ forced }: { forced: boolean }) {
  const router = useRouter();
  const [formError, setFormError] = useState<string | null>(null);

  const {
    register,
    handleSubmit,
    setError,
    formState: { errors, isSubmitting },
  } = useForm<FormValues>({
    resolver: zodResolver(schema),
    defaultValues: { current_password: "", new_password: "", confirm_password: "" },
  });

  const onSubmit = handleSubmit(async (values) => {
    setFormError(null);
    try {
      await changePassword({
        current_password: values.current_password,
        new_password: values.new_password,
      });
    } catch (err) {
      if (err instanceof ApiError) {
        if (err.code === "INVALID_CURRENT_PASSWORD") {
          setError("current_password", { message: "Current password is incorrect." });
          return;
        }
        if (err.code === "PASSWORD_UNCHANGED") {
          setError("new_password", {
            message: "New password must differ from the current one.",
          });
          return;
        }
        setFormError(err.message || "Could not change password.");
        return;
      }
      setFormError("Could not change password. Try again in a moment.");
      return;
    }

    router.replace("/me");
    router.refresh();
  });

  return (
    <form noValidate onSubmit={onSubmit} className="flex flex-col gap-5">
      <FormField
        label="Current password"
        error={errors.current_password?.message}
      >
        {(p) => (
          <Input
            {...p}
            type="password"
            autoComplete="current-password"
            autoFocus
            {...register("current_password")}
          />
        )}
      </FormField>

      <FormField
        label="New password"
        hint="At least 12 characters. Use a passphrase you can remember."
        error={errors.new_password?.message}
      >
        {(p) => (
          <Input
            {...p}
            type="password"
            autoComplete="new-password"
            {...register("new_password")}
          />
        )}
      </FormField>

      <FormField
        label="Confirm new password"
        error={errors.confirm_password?.message}
      >
        {(p) => (
          <Input
            {...p}
            type="password"
            autoComplete="new-password"
            {...register("confirm_password")}
          />
        )}
      </FormField>

      {formError ? (
        <p role="alert" className="text-sm text-error">
          {formError}
        </p>
      ) : null}

      <Button type="submit" size="lg" disabled={isSubmitting}>
        {isSubmitting ? <Spinner size="sm" label="Saving" /> : null}
        <span>{forced ? "Set new password" : "Change password"}</span>
      </Button>
    </form>
  );
}
