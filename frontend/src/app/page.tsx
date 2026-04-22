import { redirect } from "next/navigation";

/**
 * Root route. The authed shell lives under `(authed)/`; the design-system
 * gallery lives at `/design-system`. Sending `/` to `/me` keeps a single
 * canonical landing for signed-in users. Unauthenticated users bounce to
 * `/login` via the `(authed)` layout guard on the next hop.
 */
export default function Home() {
  redirect("/me");
}
