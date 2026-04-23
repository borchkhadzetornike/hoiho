import { redirect } from "next/navigation";

import { ClusterForm } from "@/components/clusters/ClusterForm";
import { Card } from "@/components/ui/Card";
import { resolveUser } from "@/lib/auth-server";

export const metadata = {
  title: "New cluster — hoiho",
};

export default async function NewClusterPage() {
  const me = await resolveUser();
  if (!me) redirect("/login");
  if (me.must_change_password) redirect("/change-password");
  // Server-side gate. The backend re-checks; this is just to spare a regular
  // user the form they couldn't submit anyway.
  if (me.role !== "superuser") redirect("/clusters");

  return (
    <div className="mx-auto max-w-xl">
      <h1 className="font-headline text-3xl font-bold text-on-surface tracking-tight">
        Register a cluster
      </h1>
      <p className="mt-2 text-on-surface-variant">
        Provide a read-only ClickHouse credential. The probe verifies SELECT-only
        grants before any query is ever issued.
      </p>

      <Card surface="low" className="mt-8 p-6">
        <ClusterForm />
      </Card>
    </div>
  );
}
