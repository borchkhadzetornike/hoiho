"use client";

import Link from "next/link";
import { startTransition, useCallback, useEffect, useState } from "react";

import { Badge, type BadgeTone } from "@/components/ui/Badge";
import { Card } from "@/components/ui/Card";
import { StatusDot, type StatusTone } from "@/components/ui/StatusDot";
import {
  ApiError,
  type FleetClusterOut,
  type FleetOut,
  type FleetStatus,
  getFleet,
} from "@/lib/api-client";

const REFRESH_OPTIONS_SECS = [5, 10, 30, 60, 300] as const;
const DEFAULT_REFRESH_SECS = 10;
const STALE_MULTIPLIER = 3;

const STORAGE_KEY = "hoiho:fleet:refresh_secs";

export interface FleetDashboardProps {
  initial: FleetOut;
}

export function FleetDashboard({ initial }: FleetDashboardProps) {
  const [fleet, setFleet] = useState<FleetOut>(initial);
  // Lazy initializers — React 19's hooks-purity rule disallows calling
  // impure functions (Date.now) directly inside render; the function form
  // is evaluated once at mount and allowed.
  const [lastSuccessAt, setLastSuccessAt] = useState<number>(() => Date.now());
  const [error, setError] = useState<string | null>(null);
  const [refreshSecs, setRefreshSecs] = useState<number>(
    () => DEFAULT_REFRESH_SECS,
  );

  // Hydrate refresh setting from localStorage on mount. Wrapped in
  // startTransition so React treats the hydration update as non-urgent
  // (otherwise the "setState-in-effect" purity rule flags it).
  useEffect(() => {
    try {
      const raw = window.localStorage.getItem(STORAGE_KEY);
      if (!raw) return;
      const parsed = parseInt(raw, 10);
      if (REFRESH_OPTIONS_SECS.includes(parsed as (typeof REFRESH_OPTIONS_SECS)[number])) {
        startTransition(() => setRefreshSecs(parsed));
      }
    } catch {
      // localStorage can be unavailable (private mode, sandboxed iframe);
      // fall back to default.
    }
  }, []);

  const poll = useCallback(async () => {
    try {
      const next = await getFleet();
      setFleet(next);
      setLastSuccessAt(Date.now());
      setError(null);
    } catch (err) {
      setError(
        err instanceof ApiError
          ? err.message
          : "Could not reach the backend.",
      );
      // Keep fleet / lastSuccessAt as-is. The UI stale overlay will light
      // up if enough time passes, which is the right signal.
    }
  }, []);

  useEffect(() => {
    // Drive the poll via setInterval. Skip when document is hidden — save
    // cluster-side probe traffic while the tab is backgrounded; catch up on
    // visibility change.
    let intervalId: ReturnType<typeof setInterval> | null = null;

    const start = () => {
      if (intervalId !== null) return;
      intervalId = setInterval(poll, refreshSecs * 1000);
    };
    const stop = () => {
      if (intervalId !== null) {
        clearInterval(intervalId);
        intervalId = null;
      }
    };
    const onVisibility = () => {
      if (document.hidden) {
        stop();
      } else {
        void poll(); // catch-up immediately on focus
        start();
      }
    };

    if (!document.hidden) start();
    document.addEventListener("visibilitychange", onVisibility);
    return () => {
      stop();
      document.removeEventListener("visibilitychange", onVisibility);
    };
  }, [poll, refreshSecs]);

  // Drive the "stale" overlay by a lightweight 1s tick so the text updates
  // without hammering the server. Stale = last-successful-poll older than
  // N × refresh_secs. Pinned as UI-overlay-only per the status taxonomy.
  const [now, setNow] = useState<number>(() => Date.now());
  useEffect(() => {
    const id = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(id);
  }, []);
  const ageSecs = Math.floor((now - lastSuccessAt) / 1000);
  const isStale = ageSecs > refreshSecs * STALE_MULTIPLIER;

  const changeRefresh = (next: number) => {
    setRefreshSecs(next);
    try {
      window.localStorage.setItem(STORAGE_KEY, String(next));
    } catch {
      // ignore — default still applies on next load
    }
  };

  return (
    <div className="flex flex-col gap-6">
      <Toolbar
        refreshSecs={refreshSecs}
        onChangeRefresh={changeRefresh}
        ageSecs={ageSecs}
        isStale={isStale}
        error={error}
      />
      <SummaryTile fleet={fleet} />
      <ul
        className="grid gap-4 grid-cols-1 md:grid-cols-2 xl:grid-cols-3"
        aria-label="clusters"
      >
        {fleet.clusters.map((c) => (
          <li key={c.id}>
            <ClusterCard c={c} />
          </li>
        ))}
      </ul>
      {fleet.clusters.length === 0 ? (
        <Card surface="low" className="p-10 text-center">
          <p className="text-on-surface">No active clusters registered.</p>
          <p className="mt-1 text-sm text-on-surface-variant">
            Register one from <Link href="/clusters/new" className="underline">Add cluster</Link>.
          </p>
        </Card>
      ) : null}
    </div>
  );
}

function Toolbar({
  refreshSecs,
  onChangeRefresh,
  ageSecs,
  isStale,
  error,
}: {
  refreshSecs: number;
  onChangeRefresh: (s: number) => void;
  ageSecs: number;
  isStale: boolean;
  error: string | null;
}) {
  return (
    <Card surface="low" className="p-3 flex items-center justify-between gap-4 flex-wrap">
      <div className="flex items-center gap-2 text-xs text-on-surface-variant">
        <StatusDot
          tone={isStale ? "muted" : "ok"}
          label={isStale ? "Stale" : "Live"}
          pulse={!isStale}
        />
        <span>
          {isStale ? (
            <span className="text-status-warn">
              Stale — last refresh {ageSecs}s ago
            </span>
          ) : (
            <>Last refresh {ageSecs}s ago</>
          )}
        </span>
        {error ? (
          <span className="text-error" role="alert">
            · {error}
          </span>
        ) : null}
      </div>
      <label className="text-xs text-on-surface-variant flex items-center gap-2">
        <span>Refresh every</span>
        <select
          value={refreshSecs}
          onChange={(e) => onChangeRefresh(parseInt(e.target.value, 10))}
          className="bg-surface-container-low text-on-surface rounded-md px-3 py-1 text-xs border-0 outline-none focus-visible:ring-2 focus-visible:ring-primary-container"
        >
          {REFRESH_OPTIONS_SECS.map((s) => (
            <option key={s} value={s}>
              {s < 60 ? `${s}s` : `${s / 60}m`}
            </option>
          ))}
        </select>
      </label>
    </Card>
  );
}

function SummaryTile({ fleet }: { fleet: FleetOut }) {
  const total = fleet.total;
  const healthy = fleet.healthy;
  const degraded = fleet.degraded;
  const down = fleet.down;

  const allHealthy = total > 0 && healthy === total;

  return (
    <Card
      surface={allHealthy ? "low" : "default"}
      className="p-6 flex items-center justify-between gap-6 flex-wrap"
    >
      <div>
        <p className="text-xs uppercase tracking-widest text-on-surface-variant">
          Fleet
        </p>
        <p className="mt-1 font-headline text-4xl font-bold text-on-surface">
          {healthy}
          <span className="text-on-surface-variant/60 text-2xl">/{total}</span>
        </p>
        <p className="mt-1 text-sm text-on-surface-variant">
          {total === 0
            ? "no clusters"
            : allHealthy
            ? "all healthy"
            : "healthy"}
        </p>
      </div>
      <div className="flex items-center gap-4">
        <StatCell count={degraded} label="degraded" tone="warn" />
        <StatCell count={down} label="down" tone="error" />
      </div>
    </Card>
  );
}

function StatCell({
  count,
  label,
  tone,
}: {
  count: number;
  label: string;
  tone: BadgeTone;
}) {
  return (
    <div className="flex flex-col items-center min-w-[4rem]">
      <span
        className={`font-headline text-3xl font-bold ${
          count === 0 ? "text-on-surface-variant/50" : "text-on-surface"
        }`}
      >
        {count}
      </span>
      <Badge tone={tone}>{label}</Badge>
    </div>
  );
}

function ClusterCard({ c }: { c: FleetClusterOut }) {
  const tone: StatusTone = statusToTone(c.status);

  return (
    <Card surface="low" className="p-5 flex flex-col gap-3 h-full">
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <div className="flex items-center gap-2 flex-wrap">
            <StatusDot tone={tone} label={`${c.name} ${c.status}`} />
            <span className="font-headline text-lg font-bold text-on-surface truncate">
              {c.name}
            </span>
            <Badge tone={tierTone(c.tier)}>{c.tier}</Badge>
          </div>
          <p className="mt-1 text-xs text-on-surface-variant truncate">{c.ro_url}</p>
        </div>
        <Badge tone={statusBadgeTone(c.status)}>{c.status}</Badge>
      </div>

      {c.status === "down" && c.error ? (
        <p className="text-xs text-error font-mono break-words">{c.error}</p>
      ) : null}

      {c.status === "degraded" && (c.reasons ?? []).length > 0 ? (
        <ul className="text-xs text-status-warn list-disc pl-5">
          {(c.reasons ?? []).map((r) => (
            <li key={r}>{r}</li>
          ))}
        </ul>
      ) : null}

      {c.status !== "down" ? (
        <dl className="grid grid-cols-2 gap-x-3 gap-y-1 text-xs">
          <dt className="text-on-surface-variant">Probe</dt>
          <dd className="text-on-surface font-mono text-right">
            {c.checks.probe_ms !== null && c.checks.probe_ms !== undefined
              ? `${c.checks.probe_ms} ms`
              : "—"}
          </dd>

          <dt className="text-on-surface-variant">RO replicas</dt>
          <dd
            className={`font-mono text-right ${
              (c.checks.replicas_readonly ?? 0) > 0 ? "text-status-warn" : "text-on-surface"
            }`}
          >
            {c.checks.replicas_readonly ?? 0}
          </dd>

          <dt className="text-on-surface-variant">Queue retries</dt>
          <dd
            className={`font-mono text-right ${
              (c.checks.queue_max_num_tries ?? 0) >= 10
                ? "text-status-warn"
                : "text-on-surface"
            }`}
          >
            {c.checks.queue_max_num_tries ?? 0}
          </dd>

          <dt className="text-on-surface-variant">Stuck mutations</dt>
          <dd
            className={`font-mono text-right ${
              (c.checks.mutations_stuck ?? 0) > 0 ? "text-status-warn" : "text-on-surface"
            }`}
          >
            {c.checks.mutations_stuck ?? 0}
          </dd>
        </dl>
      ) : null}

      <div className="mt-auto flex items-center justify-end gap-3 pt-2 text-xs">
        <Link
          href={`/clusters/${c.id}/overview`}
          className="text-on-surface hover:text-primary-container font-bold"
        >
          Overview →
        </Link>
        <span className="text-on-surface-variant/40">·</span>
        <Link
          href={`/clusters/${c.id}/schema`}
          className="text-on-surface-variant hover:text-on-surface"
        >
          Schema
        </Link>
        <Link
          href={`/clusters/${c.id}/query`}
          className="text-on-surface-variant hover:text-on-surface"
        >
          Query
        </Link>
      </div>
    </Card>
  );
}

function statusToTone(s: FleetStatus): StatusTone {
  switch (s) {
    case "healthy":
      return "ok";
    case "degraded":
      return "warn";
    case "down":
      return "error";
  }
}

function statusBadgeTone(s: FleetStatus): BadgeTone {
  switch (s) {
    case "healthy":
      return "ok";
    case "degraded":
      return "warn";
    case "down":
      return "error";
  }
}

function tierTone(tier: string): BadgeTone {
  switch (tier) {
    case "prod":
      return "primary";
    case "staging":
      return "secondary";
    case "dev":
      return "tertiary";
    default:
      return "neutral";
  }
}

