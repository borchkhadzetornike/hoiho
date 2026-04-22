"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";

import { Button } from "@/components/ui/Button";
import { Spinner } from "@/components/ui/Spinner";
import { logout } from "@/lib/api-client";

export function LogoutButton() {
  const router = useRouter();
  const [busy, setBusy] = useState(false);

  async function onClick() {
    setBusy(true);
    try {
      await logout();
    } catch {
      // Even on failure, the user wanted out — clear client state and send
      // them to /login. The session row is rolled off on the next request if
      // the cookie still exists.
    }
    router.replace("/login");
    router.refresh();
  }

  return (
    <Button variant="secondary" onClick={onClick} disabled={busy}>
      {busy ? <Spinner size="sm" label="Signing out" /> : null}
      <span>Sign out</span>
    </Button>
  );
}
