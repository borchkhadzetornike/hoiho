import { cookies } from "next/headers";
import Link from "next/link";
import { notFound, redirect } from "next/navigation";

import { Badge } from "@/components/ui/Badge";
import { Card } from "@/components/ui/Card";
import { Icon } from "@/lib/icon";
import {
  ApiError,
  getCluster,
  listTables,
  type TableSummaryOut,
} from "@/lib/api-client";
import { resolveUser } from "@/lib/auth-server";

export const metadata = {
  title: "Tables — hoiho",
};

export default async function DatabasePage({
  params,
}: {
  params: Promise<{ id: string; db: string }>;
}) {
  const me = await resolveUser();
  if (!me) redirect("/login");
  if (me.must_change_password) redirect("/change-password");

  const { id, db } = await params;
  const cookieHeader = (await cookies()).toString();

  let cluster;
  try {
    cluster = await getCluster(id, cookieHeader);
  } catch (err) {
    if (err instanceof ApiError && err.status === 404) notFound();
    throw err;
  }

  let tables: TableSummaryOut[] = [];
  let loadError: string | null = null;
  try {
    const res = await listTables(cluster.id, db, cookieHeader);
    tables = res.tables;
  } catch (err) {
    if (err instanceof ApiError && err.status === 400) {
      // Invalid identifier — caught by validate_identifier on the backend.
      // Render as a 404 from the user's POV; the URL is malformed for our
      // routing.
      notFound();
    }
    loadError = err instanceof Error ? err.message : "Could not load tables.";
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
        <Link
          href={`/clusters/${cluster.id}/schema`}
          className="hover:text-on-surface"
        >
          Schema
        </Link>
        {" / "}
        <span className="text-on-surface">{db}</span>
      </nav>

      <h1 className="mt-1 font-headline text-3xl font-bold text-on-surface tracking-tight">
        {db}
      </h1>
      <p className="mt-2 text-on-surface-variant text-sm">
        {tables.length} {tables.length === 1 ? "table" : "tables"}
      </p>

      {loadError ? (
        <Card surface="low" className="mt-8 p-6">
          <p role="alert" className="text-sm text-error">
            {loadError}
          </p>
        </Card>
      ) : tables.length === 0 ? (
        <Card surface="low" className="mt-8 p-10 text-center">
          <p className="text-on-surface">No tables in this database.</p>
        </Card>
      ) : (
        <Card surface="low" className="mt-8 p-2 overflow-hidden">
          <div className="overflow-x-auto">
            <table className="hoiho-data-table">
              <thead>
                <tr>
                  <th>Name</th>
                  <th>Engine</th>
                  <th className="text-right">Rows</th>
                  <th className="text-right">Bytes</th>
                  <th>Comment</th>
                  <th />
                </tr>
              </thead>
              <tbody>
                {tables.map((t) => (
                  <tr key={t.name}>
                    <td>
                      <Link
                        href={`/clusters/${cluster.id}/schema/${encodeURIComponent(db)}/${encodeURIComponent(t.name)}`}
                        className="text-on-surface hover:text-primary-container font-bold"
                      >
                        {t.name}
                      </Link>
                    </td>
                    <td>
                      <Badge tone="neutral">{t.engine}</Badge>
                    </td>
                    <td className="text-right">{formatCount(t.total_rows)}</td>
                    <td className="text-right">{formatBytes(t.total_bytes)}</td>
                    <td className="max-w-xs truncate">{t.comment ?? ""}</td>
                    <td className="text-right">
                      <Link
                        href={`/clusters/${cluster.id}/schema/${encodeURIComponent(db)}/${encodeURIComponent(t.name)}`}
                        aria-label={`View ${t.name}`}
                      >
                        <Icon
                          name="chevron_right"
                          className="text-on-surface-variant"
                        />
                      </Link>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>
      )}
    </div>
  );
}

function formatCount(n: number | null | undefined): string {
  if (n === null || n === undefined) return "—";
  return n.toLocaleString();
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
