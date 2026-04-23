import { cookies } from "next/headers";
import Link from "next/link";
import { notFound, redirect } from "next/navigation";

import { QueryRunner } from "@/components/queries/QueryRunner";
import { Badge } from "@/components/ui/Badge";
import { ApiError, getCluster } from "@/lib/api-client";
import { resolveUser } from "@/lib/auth-server";

export const metadata = {
  title: "Query — hoiho",
};

export default async function QueryPage({
  params,
  searchParams,
}: {
  params: Promise<{ id: string }>;
  searchParams: Promise<{ sql?: string }>;
}) {
  const me = await resolveUser();
  if (!me) redirect("/login");
  if (me.must_change_password) redirect("/change-password");

  const { id } = await params;
  const { sql: initialSql } = await searchParams;
  const cookieHeader = (await cookies()).toString();
  let cluster;
  try {
    cluster = await getCluster(id, cookieHeader);
  } catch (err) {
    if (err instanceof ApiError && err.status === 404) {
      notFound();
    }
    throw err;
  }

  return (
    <div className="mx-auto max-w-5xl">
      <div className="flex items-center justify-between gap-4">
        <div>
          <p className="text-xs uppercase tracking-widest text-on-surface-variant">
            <Link href="/clusters" className="hover:text-on-surface">
              Clusters
            </Link>{" "}
            /{" "}
            <Link
              href={`/clusters/${cluster.id}/edit`}
              className="hover:text-on-surface"
            >
              {cluster.name}
            </Link>
          </p>
          <h1 className="mt-1 font-headline text-3xl font-bold text-on-surface tracking-tight">
            Query
          </h1>
          <p className="mt-2 text-on-surface-variant text-sm">
            SELECT-only against {cluster.ro_url} as <code>{cluster.ro_user}</code>.
            Parser blocks INSERT/UPDATE/DELETE/DDL/SYSTEM. SHOW and EXPLAIN
            deferred — use <code>system.*</code> tables instead.
          </p>
        </div>
        <Badge tone={cluster.is_active ? "ok" : "warn"}>
          {cluster.is_active ? "active" : "inactive"}
        </Badge>
      </div>

      {cluster.is_active ? (
        <div className="mt-8">
          <QueryRunner
            clusterId={cluster.id}
            clusterName={cluster.name}
            initialSql={initialSql}
          />
        </div>
      ) : (
        <p className="mt-8 text-sm text-on-surface-variant">
          This cluster is soft-deleted. Reactivate it on the edit page before
          running queries.
        </p>
      )}
    </div>
  );
}
