import { cookies } from "next/headers";
import { redirect } from "next/navigation";

import { QueryHistoryList } from "@/components/queries/QueryHistoryList";
import { Card } from "@/components/ui/Card";
import { listQueries } from "@/lib/api-client";
import { resolveUser } from "@/lib/auth-server";

export const metadata = {
  title: "Query history — hoiho",
};

const PAGE_SIZE = 50;

export default async function QueriesPage({
  searchParams,
}: {
  searchParams: Promise<{ offset?: string; cluster_id?: string }>;
}) {
  const me = await resolveUser();
  if (!me) redirect("/login");
  if (me.must_change_password) redirect("/change-password");

  const { offset: offsetParam, cluster_id: clusterIdParam } = await searchParams;
  const offset = clamp(parseInt(offsetParam ?? "0", 10) || 0, 0, 1_000_000);
  const cookieHeader = (await cookies()).toString();

  let history;
  let loadError: string | null = null;
  try {
    history = await listQueries({
      cookieHeader,
      clusterId: clusterIdParam,
      limit: PAGE_SIZE,
      offset,
    });
  } catch (err) {
    loadError = err instanceof Error ? err.message : "Could not load history.";
    history = null;
  }

  const isSuperuser = me.role === "superuser";

  return (
    <div className="mx-auto max-w-5xl">
      <h1 className="font-headline text-3xl font-bold text-on-surface tracking-tight">
        Query history
      </h1>
      <p className="mt-2 text-on-surface-variant text-sm">
        {isSuperuser
          ? "All queries across all users (superuser view)."
          : "Your queries. Other users' queries aren't visible — see ADR / journal for the privacy default."}
      </p>

      {loadError ? (
        <Card surface="low" className="mt-8 p-6">
          <p role="alert" className="text-sm text-error">
            {loadError}
          </p>
        </Card>
      ) : history && history.queries.length === 0 && offset === 0 ? (
        <Card surface="low" className="mt-8 p-10 text-center">
          <p className="text-on-surface">No queries yet.</p>
          <p className="mt-1 text-sm text-on-surface-variant">
            Run one from a cluster&apos;s Query tab and it&apos;ll show up here.
          </p>
        </Card>
      ) : history ? (
        <div className="mt-8">
          <QueryHistoryList
            initial={history}
            pageSize={PAGE_SIZE}
            clusterId={clusterIdParam ?? null}
          />
        </div>
      ) : null}
    </div>
  );
}

function clamp(n: number, lo: number, hi: number): number {
  return Math.max(lo, Math.min(hi, n));
}
