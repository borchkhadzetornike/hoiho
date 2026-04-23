"use client";

import { useState } from "react";

import { Button } from "@/components/ui/Button";
import { Card } from "@/components/ui/Card";
import { StatusDot } from "@/components/ui/StatusDot";
import { Spinner } from "@/components/ui/Spinner";
import { Icon } from "@/lib/icon";
import { ApiError, testConnection, type TestConnectionOut } from "@/lib/api-client";

export interface TestConnectionPanelProps {
  clusterId: string;
}

export function TestConnectionPanel({ clusterId }: TestConnectionPanelProps) {
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState<TestConnectionOut | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function run() {
    setBusy(true);
    setError(null);
    try {
      setResult(await testConnection(clusterId));
    } catch (err) {
      setError(
        err instanceof ApiError
          ? err.message
          : "Probe failed to start. Check the backend logs.",
      );
      setResult(null);
    } finally {
      setBusy(false);
    }
  }

  return (
    <Card surface="low" className="p-6">
      <div className="flex items-center justify-between gap-4">
        <div>
          <h2 className="font-headline text-lg font-bold text-on-surface">
            Connection probe
          </h2>
          <p className="mt-1 text-sm text-on-surface-variant">
            Three checks: TCP, auth, grants. Grants must be SELECT-only.
          </p>
        </div>
        <Button onClick={run} disabled={busy}>
          {busy ? <Spinner size="sm" label="Probing" /> : <Icon name="bolt" />}
          <span>Run probe</span>
        </Button>
      </div>

      {error ? (
        <p role="alert" className="mt-4 text-sm text-error">
          {error}
        </p>
      ) : null}

      {result ? (
        <ul className="mt-5 flex flex-col gap-3" aria-label="probe results">
          <CheckRow name="TCP reachable" check={result.tcp} />
          <CheckRow name="Authentication" check={result.auth} />
          <CheckRow name="Grants (SELECT-only)" check={result.grants} />
        </ul>
      ) : null}
    </Card>
  );
}

function CheckRow({
  name,
  check,
}: {
  name: string;
  check: { ok: boolean; detail: string };
}) {
  return (
    <li className="flex items-start gap-3">
      <StatusDot
        tone={check.ok ? "ok" : "error"}
        label={check.ok ? `${name} passed` : `${name} failed`}
        className="mt-1.5 shrink-0"
      />
      <div className="min-w-0">
        <p className="text-sm font-bold text-on-surface">{name}</p>
        <p className="text-xs text-on-surface-variant break-words">{check.detail}</p>
      </div>
    </li>
  );
}
