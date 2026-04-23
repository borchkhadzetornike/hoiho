import { cookies } from "next/headers";
import Link from "next/link";
import { notFound, redirect } from "next/navigation";

import { PanelError } from "@/components/overview/PanelError";
import { Badge } from "@/components/ui/Badge";
import { Card } from "@/components/ui/Card";
import {
  ApiError,
  getCluster,
  getNodeDetail,
  type ErrorRow,
  type MergeRow,
  type NodeDetailOut,
  type NodeMetrics,
  type ReplicationQueueRow,
} from "@/lib/api-client";
import { resolveUser } from "@/lib/auth-server";

export const metadata = {
  title: "Node — hoiho",
};

export const dynamic = "force-dynamic";

export default async function NodePage({
  params,
}: {
  params: Promise<{ id: string; host: string }>;
}) {
  const me = await resolveUser();
  if (!me) redirect("/login");
  if (me.must_change_password) redirect("/change-password");

  const { id, host } = await params;
  const cookieHeader = (await cookies()).toString();

  let cluster;
  try {
    cluster = await getCluster(id, cookieHeader);
  } catch (err) {
    if (err instanceof ApiError && err.status === 404) notFound();
    throw err;
  }

  let detail: NodeDetailOut | null = null;
  let loadError: string | null = null;
  try {
    detail = await getNodeDetail(cluster.id, host, cookieHeader);
  } catch (err) {
    if (err instanceof ApiError && (err.status === 400 || err.status === 404)) {
      notFound();
    }
    loadError = err instanceof Error ? err.message : "Could not load node detail.";
  }

  return (
    <div className="mx-auto max-w-6xl">
      <nav className="text-xs uppercase tracking-widest text-on-surface-variant">
        <Link href="/fleet" className="hover:text-on-surface">
          Fleet
        </Link>
        {" / "}
        <Link href="/clusters" className="hover:text-on-surface">
          Clusters
        </Link>
        {" / "}
        <Link
          href={`/clusters/${cluster.id}/edit`}
          className="hover:text-on-surface"
        >
          {cluster.name}
        </Link>
        {" / "}
        <Link
          href={`/clusters/${cluster.id}/overview`}
          className="hover:text-on-surface"
        >
          Overview
        </Link>
        {" / "}
        <span className="text-on-surface">{host}</span>
      </nav>

      <div className="mt-1 flex items-start justify-between gap-4 flex-wrap">
        <div>
          <h1 className="font-headline text-3xl font-bold text-on-surface tracking-tight">
            {host}
          </h1>
          {detail ? (
            <div className="mt-2 flex items-center gap-2 text-sm text-on-surface-variant">
              <Badge tone={detail.is_local_replica ? "ok" : "warn"}>
                {detail.is_local_replica ? "connected replica" : "remote replica"}
              </Badge>
              {!detail.is_local_replica ? (
                <span>
                  · showing the connected replica&apos;s data — multi-replica routing is v2
                </span>
              ) : null}
            </div>
          ) : null}
        </div>
      </div>

      {loadError ? (
        <Card surface="low" className="mt-8 p-6">
          <p role="alert" className="text-sm text-error">
            {loadError}
          </p>
        </Card>
      ) : detail ? (
        <div className="mt-8 grid gap-4 grid-cols-1 lg:grid-cols-2">
          <MetricsPanel metrics={detail.metrics} error={detail.metrics_error} />
          <ErrorsPanel
            errors={detail.recent_errors}
            error={detail.recent_errors_error}
          />
          <MergesPanel
            merges={detail.merges}
            error={detail.merges_error}
            className="lg:col-span-2"
          />
          <QueuePanel
            queue={detail.replication_queue}
            error={detail.replication_queue_error}
            className="lg:col-span-2"
          />
        </div>
      ) : null}
    </div>
  );
}

// ---------- panels ----------

function MetricsPanel({
  metrics,
  error,
}: {
  metrics: NodeMetrics | null | undefined;
  error: string | null | undefined;
}) {
  return (
    <Card surface="low" className="p-5">
      <h2 className="font-headline text-lg font-bold text-on-surface">Metrics</h2>
      <p className="mt-1 text-xs text-on-surface-variant">
        From <code>system.asynchronous_metrics</code>.
      </p>
      <div className="mt-4">
        {error ? (
          <PanelError error={error} />
        ) : metrics ? (
          <dl className="grid grid-cols-2 gap-x-3 gap-y-2 text-sm">
            <dt className="text-on-surface-variant">Uptime</dt>
            <dd className="text-on-surface font-mono text-right">
              {formatDuration(metrics.uptime_secs)}
            </dd>
            <dt className="text-on-surface-variant">Memory resident</dt>
            <dd className="text-on-surface font-mono text-right">
              {formatBytes(metrics.memory_resident_bytes)}
            </dd>
            <dt className="text-on-surface-variant">Load (1 min)</dt>
            <dd className="text-on-surface font-mono text-right">
              {metrics.load_1min !== null && metrics.load_1min !== undefined
                ? metrics.load_1min.toFixed(2)
                : "—"}
            </dd>
            <dt className="text-on-surface-variant">Disk used</dt>
            <dd className="text-on-surface font-mono text-right">
              {formatDiskUsage(metrics.disk_total_bytes, metrics.disk_available_bytes)}
            </dd>
          </dl>
        ) : null}
      </div>
    </Card>
  );
}

function ErrorsPanel({
  errors,
  error,
}: {
  errors: ErrorRow[] | null | undefined;
  error: string | null | undefined;
}) {
  return (
    <Card surface="low" className="p-5">
      <h2 className="font-headline text-lg font-bold text-on-surface">Recent errors</h2>
      <p className="mt-1 text-xs text-on-surface-variant">
        Top-10 non-zero entries from <code>system.errors</code>.
      </p>
      <div className="mt-4">
        {error ? (
          <PanelError error={error} />
        ) : errors && errors.length === 0 ? (
          <p className="text-sm text-on-surface-variant">No errors recorded.</p>
        ) : errors ? (
          <div className="overflow-x-auto">
            <table className="hoiho-data-table">
              <thead>
                <tr>
                  <th>Name</th>
                  <th className="text-right">Count</th>
                  <th>Last message</th>
                </tr>
              </thead>
              <tbody>
                {errors.map((e) => (
                  <tr key={`${e.name}-${e.code}-${e.remote ? "r" : "l"}`}>
                    <td>
                      <span className="font-bold">{e.name}</span>
                      <span className="hoiho-data-table__sub">code {e.code}</span>
                    </td>
                    <td
                      className={`text-right font-mono ${
                        e.value > 0 ? "text-status-warn" : "text-on-surface"
                      }`}
                    >
                      {e.value}
                    </td>
                    <td className="max-w-md break-all">
                      {e.last_error_message || "—"}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : null}
      </div>
    </Card>
  );
}

function MergesPanel({
  merges,
  error,
  className,
}: {
  merges: MergeRow[] | null | undefined;
  error: string | null | undefined;
  className?: string;
}) {
  return (
    <Card surface="low" className={`p-5 ${className ?? ""}`}>
      <h2 className="font-headline text-lg font-bold text-on-surface">Active merges</h2>
      <p className="mt-1 text-xs text-on-surface-variant">
        From <code>system.merges</code>. Empty on a quiet cluster.
      </p>
      <div className="mt-4">
        {error ? (
          <PanelError error={error} />
        ) : merges && merges.length === 0 ? (
          <p className="text-sm text-on-surface-variant">No merges in progress.</p>
        ) : merges ? (
          <div className="overflow-x-auto">
            <table className="hoiho-data-table">
              <thead>
                <tr>
                  <th>Database</th>
                  <th>Table</th>
                  <th className="text-right">Elapsed</th>
                  <th className="text-right">Progress</th>
                  <th className="text-right">Parts</th>
                  <th className="text-right">Read</th>
                </tr>
              </thead>
              <tbody>
                {merges.map((m, i) => (
                  <tr key={`${m.database}.${m.table}-${i}`}>
                    <td>{m.database}</td>
                    <td>{m.table}</td>
                    <td className="text-right">{m.elapsed_sec.toFixed(1)}s</td>
                    <td className="text-right">{(m.progress * 100).toFixed(0)}%</td>
                    <td className="text-right">{m.num_parts ?? "—"}</td>
                    <td className="text-right">
                      {formatBytes(m.bytes_read_uncompressed)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : null}
      </div>
    </Card>
  );
}

function QueuePanel({
  queue,
  error,
  className,
}: {
  queue: ReplicationQueueRow[] | null | undefined;
  error: string | null | undefined;
  className?: string;
}) {
  return (
    <Card surface="low" className={`p-5 ${className ?? ""}`}>
      <h2 className="font-headline text-lg font-bold text-on-surface">
        Replication queue
      </h2>
      <p className="mt-1 text-xs text-on-surface-variant">
        From <code>system.replication_queue</code>, sorted by retry count desc.
      </p>
      <div className="mt-4">
        {error ? (
          <PanelError error={error} />
        ) : queue && queue.length === 0 ? (
          <p className="text-sm text-on-surface-variant">Queue is empty.</p>
        ) : queue ? (
          <div className="overflow-x-auto">
            <table className="hoiho-data-table">
              <thead>
                <tr>
                  <th>Type</th>
                  <th>Database</th>
                  <th>Table</th>
                  <th className="text-right">Tries</th>
                  <th>Last attempt</th>
                  <th>Last exception</th>
                </tr>
              </thead>
              <tbody>
                {queue.map((q, i) => (
                  <tr key={`${q.type}-${i}`}>
                    <td>{q.type}</td>
                    <td>{q.database ?? "—"}</td>
                    <td>{q.table ?? "—"}</td>
                    <td
                      className={`text-right ${
                        q.num_tries >= 10 ? "text-status-warn font-bold" : ""
                      }`}
                    >
                      {q.num_tries}
                    </td>
                    <td>{q.last_attempt_time ?? "—"}</td>
                    <td className="max-w-md break-all">
                      {q.last_exception ?? ""}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : null}
      </div>
    </Card>
  );
}

// ---------- helpers (same as overview) ----------

function formatBytes(n: number | null | undefined): string {
  if (n === null || n === undefined) return "—";
  if (n < 1024) return `${n} B`;
  const units = ["KB", "MB", "GB", "TB", "PB"];
  let v = n / 1024;
  let i = 0;
  while (v >= 1024 && i < units.length - 1) {
    v /= 1024;
    i++;
  }
  return `${v.toFixed(v >= 10 ? 0 : 1)} ${units[i]}`;
}

function formatDuration(secs: number | null | undefined): string {
  if (secs === null || secs === undefined) return "—";
  const d = Math.floor(secs / 86400);
  const h = Math.floor((secs % 86400) / 3600);
  const m = Math.floor((secs % 3600) / 60);
  if (d > 0) return `${d}d ${h}h`;
  if (h > 0) return `${h}h ${m}m`;
  return `${m}m`;
}

function formatDiskUsage(
  total: number | null | undefined,
  available: number | null | undefined,
): string {
  if (total === null || total === undefined) return "—";
  if (available === null || available === undefined) return "—";
  const used = total - available;
  const pct = Math.round((used / total) * 100);
  return `${formatBytes(used)} / ${formatBytes(total)} (${pct}%)`;
}
