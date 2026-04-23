import { cookies } from "next/headers";
import Link from "next/link";
import { notFound, redirect } from "next/navigation";

import { PanelError } from "@/components/overview/PanelError";
import { Badge, type BadgeTone } from "@/components/ui/Badge";
import { Card } from "@/components/ui/Card";
import {
  ApiError,
  getCluster,
  getClusterOverview,
  type NodeRow,
  type OverviewOut,
  type ProcessRow,
  type ReplicationSummary,
  type ResourcesSummary,
} from "@/lib/api-client";
import { resolveUser } from "@/lib/auth-server";

export const metadata = {
  title: "Cluster overview — hoiho",
};

// L2 panels are a live system.* read; serving a cached RSC here is actively
// misleading for the operator. Force-dynamic matches /fleet.
export const dynamic = "force-dynamic";

export default async function OverviewPage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const me = await resolveUser();
  if (!me) redirect("/login");
  if (me.must_change_password) redirect("/change-password");

  const { id } = await params;
  const cookieHeader = (await cookies()).toString();

  let cluster;
  try {
    cluster = await getCluster(id, cookieHeader);
  } catch (err) {
    if (err instanceof ApiError && err.status === 404) notFound();
    throw err;
  }

  let overview: OverviewOut | null = null;
  let loadError: string | null = null;
  try {
    overview = await getClusterOverview(cluster.id, cookieHeader);
  } catch (err) {
    loadError = err instanceof Error ? err.message : "Could not load overview.";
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
        <span className="text-on-surface">Overview</span>
      </nav>

      <div className="mt-1 flex items-start justify-between gap-4 flex-wrap">
        <div>
          <h1 className="font-headline text-3xl font-bold text-on-surface tracking-tight">
            {cluster.name}
          </h1>
          <p className="mt-2 text-on-surface-variant text-sm">
            {cluster.ro_url} · read-only as <code>{cluster.ro_user}</code>
          </p>
        </div>
        <div className="flex items-center gap-2">
          <Link
            href={`/clusters/${cluster.id}/schema`}
            className="text-sm text-on-surface-variant hover:text-on-surface"
          >
            Schema
          </Link>
          <span className="text-on-surface-variant/40">·</span>
          <Link
            href={`/clusters/${cluster.id}/query`}
            className="text-sm text-on-surface-variant hover:text-on-surface"
          >
            Query
          </Link>
        </div>
      </div>

      {loadError ? (
        <Card surface="low" className="mt-8 p-6">
          <p role="alert" className="text-sm text-error">
            {loadError}
          </p>
        </Card>
      ) : overview ? (
        <div className="mt-8 grid gap-4 grid-cols-1 lg:grid-cols-2">
          <ResourcesPanel
            resources={overview.resources}
            error={overview.resources_error}
          />
          <ReplicationPanel
            replication={overview.replication}
            error={overview.replication_error}
          />
          <NodesPanel
            clusterId={overview.cluster_id}
            nodes={overview.nodes}
            error={overview.nodes_error}
            className="lg:col-span-2"
          />
          <ProcessesPanel
            processes={overview.processes}
            error={overview.processes_error}
            className="lg:col-span-2"
          />
        </div>
      ) : null}
    </div>
  );
}

// ---------- panels ----------

function ResourcesPanel({
  resources,
  error,
}: {
  resources: ResourcesSummary | null | undefined;
  error: string | null | undefined;
}) {
  return (
    <Card surface="low" className="p-5">
      <h2 className="font-headline text-lg font-bold text-on-surface">Resources</h2>
      <p className="mt-1 text-xs text-on-surface-variant">
        System metrics from <code>system.asynchronous_metrics</code> + <code>system.metrics</code>.
      </p>
      <div className="mt-4">
        {error ? (
          <PanelError error={error} />
        ) : resources ? (
          <dl className="grid grid-cols-2 gap-x-3 gap-y-2 text-sm">
            <dt className="text-on-surface-variant">Uptime</dt>
            <dd className="text-on-surface font-mono text-right">
              {formatDuration(resources.uptime_secs)}
            </dd>
            <dt className="text-on-surface-variant">Memory resident</dt>
            <dd className="text-on-surface font-mono text-right">
              {formatBytes(resources.memory_resident_bytes)}
            </dd>
            <dt className="text-on-surface-variant">Load (1 min)</dt>
            <dd className="text-on-surface font-mono text-right">
              {resources.load_1min !== null && resources.load_1min !== undefined
                ? resources.load_1min.toFixed(2)
                : "—"}
            </dd>
            <dt className="text-on-surface-variant">Disk used</dt>
            <dd className="text-on-surface font-mono text-right">
              {formatDiskUsage(
                resources.disk_total_bytes,
                resources.disk_available_bytes,
              )}
            </dd>
            <dt className="text-on-surface-variant">Queries running</dt>
            <dd className="text-on-surface font-mono text-right">
              {resources.queries_running ?? "—"}
            </dd>
          </dl>
        ) : null}
      </div>
    </Card>
  );
}

function ReplicationPanel({
  replication,
  error,
}: {
  replication: ReplicationSummary | null | undefined;
  error: string | null | undefined;
}) {
  return (
    <Card surface="low" className="p-5">
      <h2 className="font-headline text-lg font-bold text-on-surface">Replication</h2>
      <p className="mt-1 text-xs text-on-surface-variant">
        Cross-replica health signals. All zero on a standalone cluster.
      </p>
      <div className="mt-4">
        {error ? (
          <PanelError error={error} />
        ) : replication ? (
          <dl className="grid grid-cols-2 gap-x-3 gap-y-2 text-sm">
            <dt className="text-on-surface-variant">Readonly replicas</dt>
            <dd
              className={`font-mono text-right ${
                (replication.readonly_replicas ?? 0) > 0 ? "text-status-warn" : "text-on-surface"
              }`}
            >
              {replication.readonly_replicas ?? 0}
            </dd>
            <dt className="text-on-surface-variant">Queue size</dt>
            <dd className="text-on-surface font-mono text-right">
              {replication.queue_size ?? 0}
            </dd>
            <dt className="text-on-surface-variant">Queue max retries</dt>
            <dd
              className={`font-mono text-right ${
                (replication.queue_max_num_tries ?? 0) >= 10
                  ? "text-status-warn"
                  : "text-on-surface"
              }`}
            >
              {replication.queue_max_num_tries ?? 0}
            </dd>
            <dt className="text-on-surface-variant">Stuck mutations</dt>
            <dd
              className={`font-mono text-right ${
                (replication.stuck_mutations ?? 0) > 0 ? "text-status-warn" : "text-on-surface"
              }`}
            >
              {replication.stuck_mutations ?? 0}
            </dd>
          </dl>
        ) : null}
      </div>
    </Card>
  );
}

function NodesPanel({
  clusterId,
  nodes,
  error,
  className,
}: {
  clusterId: string;
  nodes: NodeRow[] | null | undefined;
  error: string | null | undefined;
  className?: string;
}) {
  return (
    <Card surface="low" className={`p-5 ${className ?? ""}`}>
      <h2 className="font-headline text-lg font-bold text-on-surface">Nodes</h2>
      <p className="mt-1 text-xs text-on-surface-variant">
        From <code>system.clusters</code>. Click a host for node detail.
      </p>
      <div className="mt-4">
        {error ? (
          <PanelError error={error} />
        ) : nodes && nodes.length === 0 ? (
          <p className="text-sm text-on-surface-variant">No cluster rows reported.</p>
        ) : nodes ? (
          <div className="overflow-x-auto">
            <table className="hoiho-data-table">
              <thead>
                <tr>
                  <th>Cluster</th>
                  <th className="text-right">Shard</th>
                  <th className="text-right">Replica</th>
                  <th>Host</th>
                  <th>Address</th>
                  <th className="text-right">Port</th>
                  <th className="text-center">Local</th>
                  <th />
                </tr>
              </thead>
              <tbody>
                {nodes.map((n, i) => (
                  <tr key={`${n.cluster}-${n.shard_num}-${n.replica_num}-${i}`}>
                    <td>{n.cluster}</td>
                    <td className="text-right">{n.shard_num}</td>
                    <td className="text-right">{n.replica_num}</td>
                    <td>
                      <Link
                        href={`/clusters/${clusterId}/nodes/${encodeURIComponent(n.host_name)}`}
                        className="text-on-surface hover:text-primary-container font-bold"
                      >
                        {n.host_name}
                      </Link>
                    </td>
                    <td>{n.host_address}</td>
                    <td className="text-right">{n.port}</td>
                    <td className="text-center">{n.is_local ? "✓" : ""}</td>
                    <td className="text-right">
                      <Link
                        href={`/clusters/${clusterId}/nodes/${encodeURIComponent(n.host_name)}`}
                        className="text-on-surface-variant hover:text-on-surface"
                        aria-label={`Open ${n.host_name}`}
                      >
                        →
                      </Link>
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

function ProcessesPanel({
  processes,
  error,
  className,
}: {
  processes: ProcessRow[] | null | undefined;
  error: string | null | undefined;
  className?: string;
}) {
  return (
    <Card surface="low" className={`p-5 ${className ?? ""}`}>
      <h2 className="font-headline text-lg font-bold text-on-surface">
        Active queries
      </h2>
      <p className="mt-1 text-xs text-on-surface-variant">
        From <code>system.processes</code>. hoiho&apos;s own metadata reads filtered out.
      </p>
      <div className="mt-4">
        {error ? (
          <PanelError error={error} />
        ) : processes && processes.length === 0 ? (
          <p className="text-sm text-on-surface-variant">No active queries.</p>
        ) : processes ? (
          <div className="overflow-x-auto">
            <table className="hoiho-data-table">
              <thead>
                <tr>
                  <th>Query ID</th>
                  <th>User</th>
                  <th className="text-right">Elapsed</th>
                  <th>Query</th>
                </tr>
              </thead>
              <tbody>
                {processes.map((p) => (
                  <tr key={p.query_id}>
                    <td className="font-mono text-[0.65rem] break-all">
                      {p.query_id}
                    </td>
                    <td>
                      <Badge tone={userTone(p.user)}>{p.user}</Badge>
                    </td>
                    <td className="text-right">{p.elapsed_sec.toFixed(2)}s</td>
                    <td className="max-w-md break-all">{p.query}</td>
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

// ---------- helpers ----------

function userTone(user: string): BadgeTone {
  // hoiho_ro is the "us" user — lighter tone.
  return user.startsWith("hoiho_") ? "secondary" : "neutral";
}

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
