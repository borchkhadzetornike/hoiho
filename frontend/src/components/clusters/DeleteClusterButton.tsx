"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";

import { Button } from "@/components/ui/Button";
import { Spinner } from "@/components/ui/Spinner";
import { ApiError, deleteCluster } from "@/lib/api-client";

export interface DeleteClusterButtonProps {
  clusterId: string;
  clusterName: string;
}

/**
 * Confirms with `window.confirm` — deliberately blunt. A nicer modal lands
 * when the design system grows one (see ``docs/design-system.md`` §
 * deferred primitives).
 */
export function DeleteClusterButton({
  clusterId,
  clusterName,
}: DeleteClusterButtonProps) {
  const router = useRouter();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function onClick() {
    if (!window.confirm(`Soft-delete cluster "${clusterName}"?`)) return;
    setBusy(true);
    setError(null);
    try {
      await deleteCluster(clusterId);
    } catch (err) {
      setError(
        err instanceof ApiError
          ? err.message
          : "Could not delete cluster. Try again in a moment.",
      );
      setBusy(false);
      return;
    }
    router.replace("/clusters");
    router.refresh();
  }

  return (
    <div className="flex flex-col items-end gap-2">
      <Button variant="destructive" onClick={onClick} disabled={busy}>
        {busy ? <Spinner size="sm" label="Deleting" /> : null}
        <span>Soft-delete</span>
      </Button>
      {error ? (
        <p role="alert" className="text-xs text-error">
          {error}
        </p>
      ) : null}
    </div>
  );
}
