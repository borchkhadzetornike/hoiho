import { cookies } from "next/headers";
import { redirect } from "next/navigation";

import { FleetDashboard } from "@/components/fleet/FleetDashboard";
import { Card } from "@/components/ui/Card";
import { getFleet, type FleetOut } from "@/lib/api-client";
import { resolveUser } from "@/lib/auth-server";

export const metadata = {
  title: "Fleet — hoiho",
};

// Slice 7 reads live cluster state on every request; Next's default RSC
// cache would serve a stale response within the same second of navigation.
// Opt out so every navigation gets a fresh baseline — the client-side
// polling takes over after hydration.
export const dynamic = "force-dynamic";

export default async function FleetPage() {
  const me = await resolveUser();
  if (!me) redirect("/login");
  if (me.must_change_password) redirect("/change-password");

  const cookieHeader = (await cookies()).toString();

  let initial: FleetOut | null = null;
  let loadError: string | null = null;
  try {
    initial = await getFleet(cookieHeader);
  } catch (err) {
    loadError = err instanceof Error ? err.message : "Could not load fleet.";
  }

  return (
    <div className="mx-auto max-w-6xl">
      <h1 className="font-headline text-3xl font-bold text-on-surface tracking-tight">
        Fleet
      </h1>
      <p className="mt-2 text-on-surface-variant text-sm">
        Cross-cluster status. Per-cluster probes run concurrently with a hard
        2s timeout — one slow cluster won&apos;t block the dashboard.
      </p>

      {loadError ? (
        <Card surface="low" className="mt-8 p-6">
          <p role="alert" className="text-sm text-error">
            {loadError}
          </p>
        </Card>
      ) : initial ? (
        <div className="mt-6">
          <FleetDashboard initial={initial} />
        </div>
      ) : null}
    </div>
  );
}
