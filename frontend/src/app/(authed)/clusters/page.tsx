import { cookies } from "next/headers";
import Link from "next/link";
import { redirect } from "next/navigation";

import { Badge } from "@/components/ui/Badge";
import { Card } from "@/components/ui/Card";
import { Icon } from "@/lib/icon";
import { listClusters, type ClusterOut } from "@/lib/api-client";
import { resolveUser } from "@/lib/auth-server";

export const metadata = {
  title: "Clusters — hoiho",
};

export default async function ClustersPage() {
  const me = await resolveUser();
  if (!me) redirect("/login");
  if (me.must_change_password) redirect("/change-password");

  const cookieHeader = (await cookies()).toString();
  let clusters: ClusterOut[] = [];
  let loadError: string | null = null;
  try {
    const res = await listClusters(cookieHeader);
    clusters = res.clusters;
  } catch (err) {
    loadError = err instanceof Error ? err.message : "Could not load clusters.";
  }

  const isSuperuser = me.role === "superuser";

  return (
    <div className="mx-auto max-w-4xl">
      <div className="flex items-start justify-between gap-4">
        <div>
          <h1 className="font-headline text-3xl font-bold text-on-surface tracking-tight">
            Clusters
          </h1>
          <p className="mt-2 text-on-surface-variant">
            Registered ClickHouse clusters. Read-only — every credential is
            verified by the connection probe before it lands.
          </p>
        </div>
        {isSuperuser ? (
          <Link
            href="/clusters/new"
            className="inline-flex items-center justify-center h-10 px-4 text-sm rounded-md bg-primary-container text-on-primary-container font-bold hover:brightness-110 active:scale-[0.98] transition-all gap-2"
          >
            <Icon name="add" />
            <span>Add cluster</span>
          </Link>
        ) : null}
      </div>

      {loadError ? (
        <Card surface="low" className="mt-8 p-6">
          <p role="alert" className="text-sm text-error">
            {loadError}
          </p>
        </Card>
      ) : clusters.length === 0 ? (
        <Card surface="low" className="mt-8 p-10 text-center">
          <Icon name="dns" className="text-4xl text-on-surface-variant" />
          <p className="mt-3 text-on-surface">No clusters registered yet.</p>
          <p className="mt-1 text-sm text-on-surface-variant">
            {isSuperuser
              ? "Click “Add cluster” to register the first one."
              : "Ask a superuser to register one."}
          </p>
        </Card>
      ) : (
        <ul className="mt-8 flex flex-col gap-3" data-testid="cluster-list">
          {clusters.map((c) => (
            <li key={c.id}>
              <ClusterRow cluster={c} canEdit={isSuperuser} />
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

function ClusterRow({
  cluster,
  canEdit,
}: {
  cluster: ClusterOut;
  canEdit: boolean;
}) {
  return (
    <Card surface="low" className="p-5 flex items-center justify-between gap-4">
      <div className="min-w-0">
        <div className="flex items-center gap-2">
          <span className="font-headline text-lg font-bold text-on-surface truncate">
            {cluster.name}
          </span>
          <Badge tone={tierTone(cluster.tier)}>{cluster.tier}</Badge>
          {cluster.is_active ? null : <Badge tone="warn">disabled</Badge>}
        </div>
        <p className="mt-1 text-xs text-on-surface-variant truncate">
          {cluster.ro_url} · user {cluster.ro_user}
        </p>
        {cluster.notes ? (
          <p className="mt-1 text-xs text-on-surface-variant truncate">
            {cluster.notes}
          </p>
        ) : null}
      </div>
      <div className="flex items-center gap-3 shrink-0">
        <Link
          href={`/clusters/${cluster.id}/overview`}
          className="text-sm text-on-surface-variant hover:text-on-surface inline-flex items-center gap-1"
          aria-label={`Overview for ${cluster.name}`}
        >
          <Icon name="monitoring" />
          <span>Overview</span>
        </Link>
        <Link
          href={`/clusters/${cluster.id}/schema`}
          className="text-sm text-on-surface-variant hover:text-on-surface inline-flex items-center gap-1"
          aria-label={`Browse schema of ${cluster.name}`}
        >
          <Icon name="dataset" />
          <span>Schema</span>
        </Link>
        <Link
          href={`/clusters/${cluster.id}/query`}
          className="text-sm text-on-surface-variant hover:text-on-surface inline-flex items-center gap-1"
          aria-label={`Query ${cluster.name}`}
        >
          <Icon name="terminal" />
          <span>Query</span>
        </Link>
        {canEdit ? (
          <Link
            href={`/clusters/${cluster.id}/edit`}
            className="text-sm text-on-surface-variant hover:text-on-surface inline-flex items-center gap-1"
          >
            <Icon name="edit" />
            <span>Edit</span>
          </Link>
        ) : null}
      </div>
    </Card>
  );
}

function tierTone(tier: string): "primary" | "secondary" | "tertiary" | "neutral" {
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
