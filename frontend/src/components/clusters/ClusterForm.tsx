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
import {
  ApiError,
  type ClusterOut,
  type ClusterTier,
  createCluster,
  updateCluster,
} from "@/lib/api-client";

// On *create* we require ro_password; on *edit* it's optional (omit = leave
// the existing one in place). Express that with a discriminated zod schema.

const tierEnum = z.enum(["dev", "staging", "prod", "other"] as const);

const baseShape = {
  name: z.string().trim().min(1, "Name is required.").max(80),
  tier: tierEnum,
  ro_url: z
    .string()
    .trim()
    .min(1, "URL is required.")
    .max(512)
    .regex(/^https?:\/\//i, "URL must start with http:// or https://"),
  ro_user: z.string().trim().min(1, "Read user is required.").max(80),
  notes: z.string().max(500).optional(),
};

const createSchema = z.object({
  ...baseShape,
  ro_password: z.string().min(1, "Password is required.").max(500),
});

const editSchema = z.object({
  ...baseShape,
  ro_password: z.string().max(500).optional(),
});

type CreateValues = z.infer<typeof createSchema>;
type EditValues = z.infer<typeof editSchema>;
type FormValues = CreateValues | EditValues;

export interface ClusterFormProps {
  /** Existing cluster when editing; omit when creating. */
  initial?: ClusterOut;
}

export function ClusterForm({ initial }: ClusterFormProps) {
  const router = useRouter();
  const editing = Boolean(initial);
  const [formError, setFormError] = useState<string | null>(null);

  const {
    register,
    handleSubmit,
    formState: { errors, isSubmitting },
  } = useForm<FormValues>({
    resolver: zodResolver(editing ? editSchema : createSchema),
    defaultValues: {
      name: initial?.name ?? "",
      tier: (initial?.tier as ClusterTier | undefined) ?? "dev",
      ro_url: initial?.ro_url ?? "",
      ro_user: initial?.ro_user ?? "",
      notes: initial?.notes ?? "",
      ro_password: "",
    },
  });

  const onSubmit = handleSubmit(async (values) => {
    setFormError(null);
    try {
      if (initial) {
        const payload: Record<string, unknown> = {};
        // Only include changed-or-non-empty fields. ro_password sent only when
        // the user actually typed a new one.
        for (const key of ["name", "tier", "ro_url", "ro_user", "notes"] as const) {
          payload[key] = values[key] ?? null;
        }
        if ("ro_password" in values && values.ro_password) {
          payload.ro_password = values.ro_password;
        }
        await updateCluster(initial.id, payload);
      } else {
        await createCluster({
          name: values.name,
          tier: values.tier,
          ro_url: values.ro_url,
          ro_user: values.ro_user,
          ro_password: (values as CreateValues).ro_password,
          notes: values.notes ? values.notes : null,
        });
      }
    } catch (err) {
      if (err instanceof ApiError) {
        setFormError(messageForClusterError(err));
        return;
      }
      setFormError("Could not save cluster. Try again in a moment.");
      return;
    }
    router.replace("/clusters");
    router.refresh();
  });

  return (
    <form noValidate onSubmit={onSubmit} className="flex flex-col gap-5">
      <FormField label="Name" error={errors.name?.message}>
        {(p) => (
          <Input
            {...p}
            type="text"
            autoFocus={!editing}
            placeholder="prod-eu"
            {...register("name")}
          />
        )}
      </FormField>

      <FormField label="Tier" error={errors.tier?.message}>
        {(p) => (
          <select
            {...p}
            {...register("tier")}
            className="w-full bg-surface-container-low text-on-surface rounded-md px-4 py-2 text-sm border-0 outline-none focus-visible:ring-2 focus-visible:ring-primary-container"
          >
            <option value="dev">dev</option>
            <option value="staging">staging</option>
            <option value="prod">prod</option>
            <option value="other">other</option>
          </select>
        )}
      </FormField>

      <FormField
        label="Read URL"
        hint="HTTP(S) endpoint, e.g. http://clickhouse-prod:8123"
        error={errors.ro_url?.message}
      >
        {(p) => (
          <Input
            {...p}
            type="text"
            placeholder="http://clickhouse:8123"
            {...register("ro_url")}
          />
        )}
      </FormField>

      <FormField label="Read user" error={errors.ro_user?.message}>
        {(p) => (
          <Input
            {...p}
            type="text"
            placeholder="hoiho_ro"
            autoComplete="off"
            {...register("ro_user")}
          />
        )}
      </FormField>

      <FormField
        label={editing ? "New read password (leave blank to keep existing)" : "Read password"}
        hint="Stored encrypted. Probe verifies SELECT-only grants before save."
        error={errors.ro_password?.message}
      >
        {(p) => (
          <Input
            {...p}
            type="password"
            autoComplete="new-password"
            {...register("ro_password")}
          />
        )}
      </FormField>

      <FormField label="Notes" optional error={errors.notes?.message}>
        {(p) => (
          <Input
            {...p}
            type="text"
            placeholder="EU region, 6 nodes"
            {...register("notes")}
          />
        )}
      </FormField>

      {formError ? (
        <p role="alert" className="text-sm text-error">
          {formError}
        </p>
      ) : null}

      <div className="flex gap-3">
        <Button type="submit" size="lg" disabled={isSubmitting}>
          {isSubmitting ? <Spinner size="sm" label="Saving" /> : null}
          <span>{editing ? "Save changes" : "Create cluster"}</span>
        </Button>
      </div>
    </form>
  );
}

function messageForClusterError(err: ApiError): string {
  switch (err.code) {
    case "CLUSTER_NAME_TAKEN":
      return "A cluster with that name already exists.";
    case "INVALID_TIER":
      return "Tier must be one of dev / staging / prod / other.";
    case "FORBIDDEN_ROLE":
      return "Only superusers can register or edit clusters.";
    case "PASSWORD_CHANGE_REQUIRED":
      return "Change your password before continuing.";
    case "CRYPTO_ERROR":
      return "Server-side encryption failure — see HOIHO_DB_ENCRYPTION_KEY.";
    default:
      return err.message || "Could not save cluster.";
  }
}
