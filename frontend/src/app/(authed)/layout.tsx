import { redirect } from "next/navigation";
import { type ReactNode } from "react";

import { AppShell } from "@/components/shell/AppShell";
import { resolveUser } from "@/lib/auth-server";

/**
 * Server-Component auth guard for every route under `(authed)/`. On a missing
 * or expired session cookie, redirects to `/login`.
 *
 * must_change_password is enforced on individual pages (e.g. `/me` redirects
 * to `/change-password`) rather than here, so `/change-password` itself
 * doesn't get caught in a redirect loop.
 */
export default async function AuthedLayout({ children }: { children: ReactNode }) {
  const me = await resolveUser();
  if (!me) redirect("/login");

  return (
    <AppShell userName={me.email} currentPath="/">
      {children}
    </AppShell>
  );
}
