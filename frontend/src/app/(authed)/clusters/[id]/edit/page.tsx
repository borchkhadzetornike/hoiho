import { cookies } from "next/headers";
import { notFound, redirect } from "next/navigation";

import { ClusterForm } from "@/components/clusters/ClusterForm";
import { DeleteClusterButton } from "@/components/clusters/DeleteClusterButton";
import { TestConnectionPanel } from "@/components/clusters/TestConnectionPanel";
import { Card } from "@/components/ui/Card";
import { ApiError, getCluster } from "@/lib/api-client";
import { resolveUser } from "@/lib/auth-server";

export const metadata = {
  title: "Edit cluster — hoiho",
};

export default async function EditClusterPage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const me = await resolveUser();
  if (!me) redirect("/login");
  if (me.must_change_password) redirect("/change-password");
  if (me.role !== "superuser") redirect("/clusters");

  const { id } = await params;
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
    <div className="mx-auto max-w-xl">
      <h1 className="font-headline text-3xl font-bold text-on-surface tracking-tight">
        {cluster.name}
      </h1>
      <p className="mt-2 text-on-surface-variant">
        Edit the registered credential, run the connection probe, or soft-delete.
      </p>

      <div className="mt-8 flex flex-col gap-6">
        <Card surface="low" className="p-6">
          <ClusterForm initial={cluster} />
        </Card>

        <TestConnectionPanel clusterId={cluster.id} />

        <Card surface="low" className="p-6 flex items-center justify-between gap-4">
          <div>
            <h2 className="font-headline text-lg font-bold text-on-surface">
              Soft-delete
            </h2>
            <p className="mt-1 text-sm text-on-surface-variant">
              Sets <code>is_active = false</code>. Audit log retains the row.
            </p>
          </div>
          <DeleteClusterButton clusterId={cluster.id} clusterName={cluster.name} />
        </Card>
      </div>
    </div>
  );
}
