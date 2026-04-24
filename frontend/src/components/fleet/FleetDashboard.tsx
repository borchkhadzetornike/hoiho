"use client";

import Link from "next/link";
import {
  type ReactNode,
  startTransition,
  useCallback,
  useEffect,
  useState,
} from "react";

import { Badge, type BadgeTone } from "@/components/ui/Badge";
import { Card } from "@/components/ui/Card";
import { StatusDot, type StatusTone } from "@/components/ui/StatusDot";
import { cn } from "@/lib/cn";
import {
  ApiError,
  type FleetClusterOut,
  type FleetOut,
  type FleetRecentChange,
  type FleetRollups,
  type FleetStatus,
  getFleet,
} from "@/lib/api-client";
import {
  type MetricTone,
  probeTone,
  queueRetriesTone,
  readonlyReplicasTone,
  stuckMutationsTone,
} from "@/lib/fleet-thresholds";
import { Sparkline, sparklineTitle } from "@/components/fleet/Sparkline";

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
      <RecentChangesSection changes={fleet.recent_changes ?? []} />
      <ClusterSections clusters={fleet.clusters} refreshSecs={refreshSecs} />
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
  // The backend always emits rollups (default_factory), but the hey-api
  // schema marks the field optional since it has a default. Guard with a
  // zeroed fallback so the UI is defensible against an older backend.
  const rollups: FleetRollups = fleet.rollups ?? {
    active_queries: 0,
    nodes: 0,
    bytes_on_disk: 0,
    stuck_mutations: 0,
  };

  const allHealthy = total > 0 && healthy === total;

  return (
    <Card
      surface={allHealthy ? "low" : "default"}
      className="p-6 flex flex-col gap-5"
    >
      <div className="flex items-center justify-between gap-6 flex-wrap">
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
      </div>
      {total > 0 ? <RollupStrip rollups={rollups} /> : null}
    </Card>
  );
}

/**
 * Fleet-wide operational rollups. Sums across clusters whose probe
 * succeeded; down clusters contribute 0. "Any stuck" gets a danger tint
 * because a non-zero stuck-mutation count is always worth an operator
 * glance — matches the per-card treatment (1.3).
 */
function RollupStrip({ rollups }: { rollups: FleetRollups }) {
  const stuck = rollups.stuck_mutations ?? 0;
  return (
    <div className="grid grid-cols-2 md:grid-cols-4 gap-3 text-on-surface">
      <RollupTile label="Active queries" value={String(rollups.active_queries ?? 0)} />
      <RollupTile label="Nodes" value={String(rollups.nodes ?? 0)} />
      <RollupTile label="Data under mgmt" value={formatBytes(rollups.bytes_on_disk ?? 0)} />
      <RollupTile
        label="Stuck mutations"
        value={String(stuck)}
        tone={stuck > 0 ? "danger" : "quiet"}
      />
    </div>
  );
}

function RollupTile({
  label,
  value,
  tone = "quiet",
}: {
  label: string;
  value: string;
  tone?: MetricTone;
}) {
  return (
    <div
      className={cn(
        "rounded-md border border-outline-variant/40 bg-surface-container-low px-3 py-2",
        tone === "danger" && "border-error/40 bg-error/10",
        tone === "warn" && "border-status-warn/40 bg-status-warn/5",
      )}
    >
      <p className="text-[10px] uppercase tracking-wider text-on-surface-variant">
        {label}
      </p>
      <p className={cn("mt-0.5 font-mono tabular-nums text-xl font-bold", toneText(tone))}>
        {value}
      </p>
    </div>
  );
}

/**
 * Humanise a byte count for the rollup tile. Binary units (1 KiB = 1024)
 * match ClickHouse's own formatReadableSize — operators who cross-check
 * won't see a drift between the two.
 */
function formatBytes(n: number): string {
  if (n <= 0) return "0 B";
  const units = ["B", "KiB", "MiB", "GiB", "TiB", "PiB"] as const;
  let i = 0;
  let v = n;
  while (v >= 1024 && i < units.length - 1) {
    v /= 1024;
    i += 1;
  }
  const precision = v >= 100 || i === 0 ? 0 : v >= 10 ? 1 : 2;
  return `${v.toFixed(precision)} ${units[i]}`;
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

// ---------- recent changes ----------

/**
 * Last N committed status transitions, from the audit_log projection on
 * the /fleet response. Renders above the cluster grid so overnight
 * changes are the first thing an operator sees.
 *
 * Empty state is a one-line reassurance rather than hiding the section:
 * "No status changes in the last 24 hours" tells the operator the
 * aggregator is watching and hasn't seen anything transition — absence
 * of a section could be read as "feature broken".
 */
function RecentChangesSection({ changes }: { changes: FleetRecentChange[] }) {
  return (
    <section aria-label="Recent changes">
      <h2 className="text-xs uppercase tracking-widest text-on-surface-variant mb-2">
        Recent changes
        {changes.length > 0 ? (
          <span className="ml-2 text-on-surface-variant/50">
            · {changes.length}
          </span>
        ) : null}
      </h2>
      {changes.length === 0 ? (
        <Card surface="low" className="p-3 text-xs text-on-surface-variant">
          No status changes in the last 24 hours.
        </Card>
      ) : (
        <Card surface="low" className="p-0 overflow-hidden">
          <ul className="divide-y divide-outline-variant/30">
            {changes.map((c, i) => (
              <li key={`${c.at}-${c.cluster_id}-${i}`}>
                <RecentChangeRow change={c} />
              </li>
            ))}
          </ul>
        </Card>
      )}
    </section>
  );
}

function RecentChangeRow({ change }: { change: FleetRecentChange }) {
  return (
    <div className="flex items-center gap-3 px-3 py-2 text-xs">
      <Link
        href={`/clusters/${change.cluster_id}/overview`}
        className="font-bold text-on-surface hover:text-primary-container truncate max-w-[14rem]"
      >
        {change.cluster_name}
      </Link>
      <span className="flex items-center gap-1 font-mono tabular-nums">
        <span className={statusText(change.from_status)}>
          {change.from_status}
        </span>
        <span className="text-on-surface-variant/50">→</span>
        <span className={statusText(change.to_status)}>{change.to_status}</span>
      </span>
      <span className="ml-auto text-on-surface-variant">
        {formatTimeAgo(change.at)}
      </span>
    </div>
  );
}

function statusText(s: FleetStatus): string {
  switch (s) {
    case "healthy":
      return "text-status-ok";
    case "degraded":
      return "text-status-warn";
    case "down":
      return "text-error";
  }
}

function formatTimeAgo(iso: string): string {
  const then = Date.parse(iso);
  if (Number.isNaN(then)) return "just now";
  const secs = Math.max(0, Math.floor((Date.now() - then) / 1000));
  if (secs < 60) return `${secs}s ago`;
  const mins = Math.floor(secs / 60);
  if (mins < 60) return `${mins} min ago`;
  const hours = Math.floor(mins / 60);
  if (hours < 24) return `${hours}h ago`;
  const days = Math.floor(hours / 24);
  return `${days}d ago`;
}

// ---------- env grouping ----------

// Render order: prod first (visually heaviest), then staging, then dev,
// then any custom tier in alphabetical order. Empty groups are skipped.
// If everything is in a single group, we render without headings so the
// grouping doesn't draw attention to something that isn't there.
const TIER_ORDER: Record<string, number> = { prod: 0, staging: 1, dev: 2 };

function ClusterSections({
  clusters,
  refreshSecs,
}: {
  clusters: FleetClusterOut[];
  refreshSecs: number;
}) {
  const groups = groupByTier(clusters);

  if (groups.length === 0) return null;

  // Single-group: render a flat grid without headings (grouping would
  // just add noise).
  if (groups.length === 1) {
    return (
      <ul
        className="grid gap-3 grid-cols-1 md:grid-cols-2 xl:grid-cols-3"
        aria-label="clusters"
      >
        {groups[0]!.clusters.map((c) => (
          <li key={c.id}>
            <ClusterCard c={c} refreshSecs={refreshSecs} />
          </li>
        ))}
      </ul>
    );
  }

  return (
    <div className="flex flex-col gap-6" aria-label="clusters">
      {groups.map((g) => (
        <section key={g.tier} aria-label={g.tier}>
          <h2 className="text-xs uppercase tracking-widest text-on-surface-variant mb-2">
            {g.tier}
            <span className="ml-2 text-on-surface-variant/50">
              · {g.clusters.length}
            </span>
          </h2>
          <ul className="grid gap-3 grid-cols-1 md:grid-cols-2 xl:grid-cols-3">
            {g.clusters.map((c) => (
              <li key={c.id}>
                <ClusterCard c={c} refreshSecs={refreshSecs} />
              </li>
            ))}
          </ul>
        </section>
      ))}
    </div>
  );
}

function groupByTier(
  clusters: FleetClusterOut[],
): { tier: string; clusters: FleetClusterOut[] }[] {
  const buckets = new Map<string, FleetClusterOut[]>();
  for (const c of clusters) {
    const existing = buckets.get(c.tier);
    if (existing) {
      existing.push(c);
    } else {
      buckets.set(c.tier, [c]);
    }
  }
  return [...buckets.entries()]
    .map(([tier, clusters]) => ({ tier, clusters }))
    .sort((a, b) => tierRank(a.tier) - tierRank(b.tier) || a.tier.localeCompare(b.tier));
}

function tierRank(tier: string): number {
  // Unknown tiers sort after the canonical three, alphabetically among
  // themselves (Infinity means equal; the tie-breaker above falls back
  // to localeCompare).
  return TIER_ORDER[tier] ?? Number.POSITIVE_INFINITY;
}

// ---------- card ----------

function ClusterCard({
  c,
  refreshSecs,
}: {
  c: FleetClusterOut;
  refreshSecs: number;
}) {
  const tone: StatusTone = statusToTone(c.status);
  const probeSeries = c.probe_ms_history ?? [];
  const queueSeries = c.queue_retries_history ?? [];
  const probeColor = probeTone(c.checks.probe_ms);
  const queueColor = queueRetriesTone(c.checks.queue_max_num_tries);

  return (
    <Card
      surface="low"
      className={cn(
        "p-4 flex flex-col gap-2 h-full",
        cardStatusTint(c.status),
      )}
    >
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <div className="flex items-center gap-2 flex-wrap">
            <StatusDot tone={tone} label={`${c.name} ${c.status}`} />
            <span className="font-headline text-base font-bold text-on-surface truncate">
              {c.name}
            </span>
            <Badge tone={tierTone(c.tier)}>{c.tier}</Badge>
          </div>
          <p className="mt-0.5 text-xs text-on-surface-variant truncate">
            {c.ro_url}
          </p>
        </div>
        <Badge tone={statusBadgeTone(c.status)}>{c.status}</Badge>
      </div>

      {c.status === "down" && c.error ? (
        <p className="text-xs text-error font-mono break-words line-clamp-2">
          {c.error}
        </p>
      ) : null}

      {c.status === "degraded" && (c.reasons ?? []).length > 0 ? (
        <ul className="text-xs text-status-warn list-disc pl-5">
          {(c.reasons ?? []).map((r) => (
            <li key={r}>{r}</li>
          ))}
        </ul>
      ) : null}

      {c.status !== "down" ? (
        // Metrics in a 2x2 grid, dense gaps. Each cell is label (small,
        // muted) over value (bold, right-aligned). Half the vertical
        // height of the previous 4-row dl list. Tone is driven by the
        // thresholds module (see @/lib/fleet-thresholds). Probe + Queue
        // retries get an inline sparkline — the line's colour tracks the
        // current value's tone so a spike into the red zone ends red.
        <div className="grid grid-cols-2 gap-x-3 gap-y-1 text-xs">
          <MetricCell
            label="Probe"
            value={formatProbe(c.checks.probe_ms)}
            tone={probeColor}
            sparkline={
              <Sparkline
                values={probeSeries}
                tone={probeColor}
                width={44}
                height={14}
                title={sparklineTitle(probeSeries, "ms", refreshSecs)}
              />
            }
          />
          <MetricCell
            label="RO replicas"
            value={String(c.checks.replicas_readonly ?? 0)}
            tone={readonlyReplicasTone(c.checks.replicas_readonly)}
          />
          <MetricCell
            label="Retries"
            value={String(c.checks.queue_max_num_tries ?? 0)}
            tone={queueColor}
            sparkline={
              <Sparkline
                values={queueSeries}
                tone={queueColor}
                width={44}
                height={14}
                title={sparklineTitle(queueSeries, "", refreshSecs)}
              />
            }
          />
          <MetricCell
            label="Stuck muts"
            value={String(c.checks.mutations_stuck ?? 0)}
            tone={stuckMutationsTone(c.checks.mutations_stuck)}
          />
        </div>
      ) : null}

      <div className="mt-auto flex items-center justify-end gap-3 pt-1 text-xs">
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

function MetricCell({
  label,
  value,
  tone = "quiet",
  sparkline,
}: {
  label: string;
  value: string;
  tone?: MetricTone;
  sparkline?: ReactNode;
}) {
  return (
    <div className="flex items-center justify-between gap-2 min-w-0">
      <span className="text-on-surface-variant whitespace-nowrap truncate">
        {label}
      </span>
      <span className="flex items-center gap-1.5 min-w-0 shrink-0">
        {sparkline}
        <span className={cn("font-mono tabular-nums", toneText(tone))}>
          {value}
        </span>
      </span>
    </div>
  );
}

function toneText(tone: MetricTone): string {
  switch (tone) {
    case "danger":
      return "text-error";
    case "warn":
      return "text-status-warn";
    case "quiet":
      return "text-on-surface";
  }
}

function formatProbe(probeMs: number | null | undefined): string {
  if (probeMs === null || probeMs === undefined) return "—";
  return `${probeMs} ms`;
}

/**
 * Status-based visual hierarchy: problem clusters visually dominate so a
 * 20-card fleet list surfaces the one degraded cluster at a glance. Uses
 * token colours only (status-warn, error); no new palette.
 */
function cardStatusTint(status: FleetStatus): string {
  switch (status) {
    case "healthy":
      return "";
    case "degraded":
      return "ring-1 ring-status-warn/40 bg-status-warn/5";
    case "down":
      return "ring-2 ring-error/50 bg-error/10";
  }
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

