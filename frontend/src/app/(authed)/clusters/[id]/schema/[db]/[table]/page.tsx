import { cookies } from "next/headers";
import Link from "next/link";
import { notFound, redirect } from "next/navigation";

import { Badge } from "@/components/ui/Badge";
import { Card } from "@/components/ui/Card";
import { Icon } from "@/lib/icon";
import { ApiError, getCluster, getTable } from "@/lib/api-client";
import { resolveUser } from "@/lib/auth-server";

export const metadata = {
  title: "Table — hoiho",
};

export default async function TablePage({
  params,
}: {
  params: Promise<{ id: string; db: string; table: string }>;
}) {
  const me = await resolveUser();
  if (!me) redirect("/login");
  if (me.must_change_password) redirect("/change-password");

  const { id, db, table } = await params;
  const cookieHeader = (await cookies()).toString();

  let cluster;
  try {
    cluster = await getCluster(id, cookieHeader);
  } catch (err) {
    if (err instanceof ApiError && err.status === 404) notFound();
    throw err;
  }

  let detail;
  try {
    detail = await getTable(cluster.id, db, table, cookieHeader);
  } catch (err) {
    if (err instanceof ApiError && (err.status === 404 || err.status === 400)) {
      notFound();
    }
    throw err;
  }

  const sampleSql = `SELECT * FROM ${db}.${table} LIMIT 10`;
  const sampleHref = `/clusters/${cluster.id}/query?sql=${encodeURIComponent(sampleSql)}`;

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
        <Link
          href={`/clusters/${cluster.id}/schema/${encodeURIComponent(db)}`}
          className="hover:text-on-surface"
        >
          {db}
        </Link>
        {" / "}
        <span className="text-on-surface">{table}</span>
      </nav>

      <div className="mt-1 flex items-start justify-between gap-4 flex-wrap">
        <div>
          <h1 className="font-headline text-3xl font-bold text-on-surface tracking-tight">
            {table}
          </h1>
          <div className="mt-2 flex items-center gap-2 flex-wrap text-sm text-on-surface-variant">
            <Badge tone="neutral">{detail.engine}</Badge>
            <span>·</span>
            <span>{formatCount(detail.total_rows)} rows</span>
            <span>·</span>
            <span>{formatBytes(detail.total_bytes)}</span>
          </div>
          {detail.comment ? (
            <p className="mt-2 text-sm text-on-surface-variant">{detail.comment}</p>
          ) : null}
        </div>
        <Link
          href={sampleHref}
          className="inline-flex items-center justify-center h-10 px-4 text-sm rounded-md bg-primary-container text-on-primary-container font-bold hover:brightness-110 active:scale-[0.98] transition-all gap-2"
        >
          <Icon name="play_arrow" />
          <span>Sample 10 rows</span>
        </Link>
      </div>

      <section className="mt-8">
        <h2 className="font-headline text-lg font-bold text-on-surface">
          Columns
        </h2>
        <p className="mt-1 text-xs text-on-surface-variant">
          {detail.columns.length} columns. PK = primary key, SK = sorting key,
          PRT = partition key.
        </p>
        <Card surface="low" className="mt-3 p-2 overflow-hidden">
          <div className="overflow-x-auto">
            <table className="hoiho-data-table">
              <thead>
                <tr>
                  <th>Name</th>
                  <th>Type</th>
                  <th>Default</th>
                  <th className="text-center">PK</th>
                  <th className="text-center">SK</th>
                  <th className="text-center">PRT</th>
                  <th>Comment</th>
                </tr>
              </thead>
              <tbody>
                {detail.columns.map((c) => (
                  <tr key={c.name}>
                    <td className="font-bold text-on-surface">{c.name}</td>
                    <td>{c.type}</td>
                    <td>
                      {c.default_kind ? (
                        <span>
                          <span className="text-on-surface-variant">
                            {c.default_kind}{" "}
                          </span>
                          {c.default_expression ?? ""}
                        </span>
                      ) : (
                        <span className="text-on-surface-variant/50">—</span>
                      )}
                    </td>
                    <td className="text-center">
                      {c.is_in_primary_key ? "✓" : ""}
                    </td>
                    <td className="text-center">
                      {c.is_in_sorting_key ? "✓" : ""}
                    </td>
                    <td className="text-center">
                      {c.is_in_partition_key ? "✓" : ""}
                    </td>
                    <td className="max-w-xs truncate">{c.comment ?? ""}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>
      </section>

      <section className="mt-8">
        <h2 className="font-headline text-lg font-bold text-on-surface">
          CREATE statement
        </h2>
        <p className="mt-1 text-xs text-on-surface-variant">
          From <code>system.tables.create_table_query</code>. SHOW CREATE
          deferred — see ADR-0008.
        </p>
        <pre className="mt-3 text-xs font-mono whitespace-pre-wrap break-words bg-surface-container-lowest rounded-md p-4 text-on-surface">
          {detail.create_table_query}
        </pre>
      </section>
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
