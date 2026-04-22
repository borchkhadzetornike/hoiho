import { cookies } from "next/headers";
import { cache } from "react";

import { getMe, type MeOut } from "@/lib/api-client";

/**
 * Server-only: resolve the current user from the session cookie, or null if
 * there is no valid session. Wrapped in React `cache()` so the (authed) layout
 * guard and the individual page that calls `requireUser()` share a single
 * backend round-trip per request.
 */
export const resolveUser = cache(async (): Promise<MeOut | null> => {
  const cookieHeader = (await cookies()).toString();
  if (!cookieHeader) return null;
  try {
    return await getMe(cookieHeader);
  } catch {
    return null;
  }
});
