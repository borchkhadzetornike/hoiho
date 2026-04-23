import { cookies } from "next/headers";
import Link from "next/link";
import { notFound, redirect } from "next/navigation";

import { Badge } from "@/components/ui/Badge";
import { Card } from "@/components/ui/Card";
import { Icon } from "@/lib/icon";
import {
  ApiError,
  getCluster,
  listDatabases,
  type DatabaseOut,
} from "@/lib/api-client";
import { resolveUser } from "@/lib/auth-server";

export const metadata = {
  title: "Schema — hoiho",
};

export default async function SchemaRootPage({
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

  let databases: DatabaseOut[] = [];
  let loadError: string | null = null;
  try {
    const res = await listDatabases(cluster.id, cookieHeader);
    databases = res.databases;
  } catch (err) {
    loadError = err instanceof Error ? err.message : "Could not load databases.";
  }

  return (
    <div className="mx-auto max-w-5xl">
      <nav className="text-xs uppercase tracking-widest text-on-surface-variant">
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
        <span className="text-on-surface">Schema</span>
      </nav>

      <h1 className="mt-1 font-headline text-3xl font-bold text-on-surface tracking-tight">
        Databases
      </h1>
      <p className="mt-2 text-on-surface-variant text-sm">
        {cluster.ro_url} as <code>{cluster.ro_user}</code>. Read-only.
      </p>

      {loadError ? (
        <Card surface="low" className="mt-8 p-6">
          <p role="alert" className="text-sm text-error">
            {loadError}
          </p>
        </Card>
      ) : databases.length === 0 ? (
        <Card surface="low" className="mt-8 p-10 text-center">
          <Icon name="database" className="text-4xl text-on-surface-variant" />
          <p className="mt-3 text-on-surface">No databases visible.</p>
          <p className="mt-1 text-sm text-on-surface-variant">
            Check the <code>hoiho_ro</code> user&apos;s grants on the cluster.
          </p>
        </Card>
      ) : (
        <ul className="mt-8 flex flex-col gap-3" aria-label="databases">
          {databases.map((d) => (
            <li key={d.name}>
              <Link
                href={`/clusters/${cluster.id}/schema/${encodeURIComponent(d.name)}`}
                className="block"
              >
                <Card
                  surface="low"
                  className="p-5 flex items-center justify-between gap-4 hover:bg-surface-container-highest/30 transition-colors"
                >
                  <div className="min-w-0">
                    <div className="flex items-center gap-2 flex-wrap">
                      <span className="font-headline text-lg font-bold text-on-surface truncate">
                        {d.name}
                      </span>
                      <Badge tone="neutral">{d.engine}</Badge>
                    </div>
                    {d.uuid ? (
                      <p className="mt-1 text-xs font-mono text-on-surface-variant/70 truncate">
                        {d.uuid}
                      </p>
                    ) : null}
                  </div>
                  <Icon
                    name="chevron_right"
                    className="text-on-surface-variant shrink-0"
                  />
                </Card>
              </Link>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
