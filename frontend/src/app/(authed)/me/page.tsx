import { redirect } from "next/navigation";

import { LogoutButton } from "@/components/auth/LogoutButton";
import { Badge } from "@/components/ui/Badge";
import { Card } from "@/components/ui/Card";
import { resolveUser } from "@/lib/auth-server";

export const metadata = {
  title: "Profile — hoiho",
};

export default async function MePage() {
  const me = await resolveUser();
  // The (authed) layout guard has already redirected to /login if there is no
  // session, so `me` is guaranteed here. The narrowing just keeps TS happy
  // and documents the invariant for the reader.
  if (!me) redirect("/login");
  if (me.must_change_password) redirect("/change-password");

  return (
    <div className="mx-auto max-w-2xl">
      <h1 className="font-headline text-3xl font-bold text-on-surface tracking-tight">
        Profile
      </h1>
      <p className="mt-2 text-on-surface-variant">
        Your account. More personalisation arrives in later slices.
      </p>

      <Card surface="low" className="mt-8 p-6">
        <dl className="grid grid-cols-[auto_1fr] gap-x-6 gap-y-3 text-sm">
          <dt className="text-on-surface-variant">Email</dt>
          <dd className="text-on-surface">{me.email}</dd>

          <dt className="text-on-surface-variant">Role</dt>
          <dd>
            <Badge tone={me.role === "superuser" ? "primary" : "neutral"}>{me.role}</Badge>
          </dd>

          <dt className="text-on-surface-variant">Status</dt>
          <dd>
            <Badge tone={me.is_active ? "ok" : "warn"}>
              {me.is_active ? "active" : "inactive"}
            </Badge>
          </dd>

          <dt className="text-on-surface-variant">Last signed in</dt>
          <dd className="text-on-surface">
            {me.last_login_at ? new Date(me.last_login_at).toLocaleString() : "—"}
          </dd>

          <dt className="text-on-surface-variant">Account created</dt>
          <dd className="text-on-surface">{new Date(me.created_at).toLocaleString()}</dd>
        </dl>
      </Card>

      <div className="mt-8 flex gap-3">
        <LogoutButton />
      </div>
    </div>
  );
}
