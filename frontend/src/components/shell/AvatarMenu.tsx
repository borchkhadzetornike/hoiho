"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";

import { Avatar } from "@/components/ui/Avatar";
import { cn } from "@/lib/cn";
import { logout } from "@/lib/api-client";

export interface AvatarMenuProps {
  email: string;
}

/**
 * Top-bar avatar + dropdown. Clicking the avatar opens a menu with:
 *   - the signed-in email (read-only, identifies who you are)
 *   - Profile link (to `/me`)
 *   - Change password link (to `/change-password`)
 *   - Sign out — hits `/auth/logout`, redirects to `/login` regardless of
 *     server response (the user asked to leave; don't get in the way).
 *
 * Accessibility:
 *   - `aria-haspopup="menu"` + `aria-expanded` on the trigger.
 *   - `role="menu"` container; each item is a `menuitem`.
 *   - Escape closes and returns focus to the trigger.
 *   - Outside-click closes.
 *   - No fancy arrow-key navigation in v1 — Tab / Shift-Tab between items
 *     is enough for the four-entry menu.
 */
export function AvatarMenu({ email }: AvatarMenuProps) {
  const router = useRouter();
  const [open, setOpen] = useState(false);
  const [loggingOut, setLoggingOut] = useState(false);
  const triggerRef = useRef<HTMLButtonElement>(null);
  const menuRef = useRef<HTMLDivElement>(null);

  // Close on outside click.
  useEffect(() => {
    if (!open) return;
    function onDown(event: MouseEvent) {
      const target = event.target as Node | null;
      if (!target) return;
      if (menuRef.current?.contains(target)) return;
      if (triggerRef.current?.contains(target)) return;
      setOpen(false);
    }
    document.addEventListener("mousedown", onDown);
    return () => document.removeEventListener("mousedown", onDown);
  }, [open]);

  // Escape closes + returns focus to the trigger.
  useEffect(() => {
    if (!open) return;
    function onKey(event: KeyboardEvent) {
      if (event.key === "Escape") {
        event.preventDefault();
        setOpen(false);
        triggerRef.current?.focus();
      }
    }
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [open]);

  async function onSignOut() {
    setLoggingOut(true);
    try {
      await logout();
    } catch {
      // Even on failure, the user asked to leave. Clear their client
      // state and send them to /login.
    }
    router.replace("/login");
    router.refresh();
  }

  return (
    <div className="relative ml-2">
      <button
        ref={triggerRef}
        type="button"
        onClick={() => setOpen((v) => !v)}
        aria-haspopup="menu"
        aria-expanded={open}
        aria-label="Account menu"
        className={cn(
          "rounded-full outline-none",
          "focus-visible:ring-2 focus-visible:ring-primary-container",
        )}
      >
        <Avatar name={email} size="sm" />
      </button>

      {open ? (
        <div
          ref={menuRef}
          role="menu"
          aria-label="Account"
          className={cn(
            "absolute right-0 top-full mt-2 min-w-[14rem] z-50",
            "rounded-md bg-surface-container-high text-on-surface",
            "shadow-[0_10px_40px_rgba(0,0,0,0.4)] ring-1 ring-outline-variant/30",
            "py-1",
          )}
        >
          <div className="px-4 py-2 border-b border-outline-variant/20">
            <div className="text-xs uppercase tracking-widest text-on-surface-variant">
              Signed in as
            </div>
            <div className="mt-0.5 text-sm font-mono text-on-surface truncate">
              {email}
            </div>
          </div>

          <Link
            href="/me"
            role="menuitem"
            onClick={() => setOpen(false)}
            className="block px-4 py-2 text-sm hover:bg-surface-container-highest/50 focus:bg-surface-container-highest/50 focus:outline-none"
          >
            Profile
          </Link>
          <Link
            href="/change-password"
            role="menuitem"
            onClick={() => setOpen(false)}
            className="block px-4 py-2 text-sm hover:bg-surface-container-highest/50 focus:bg-surface-container-highest/50 focus:outline-none"
          >
            Change password
          </Link>

          <div className="border-t border-outline-variant/20 my-1" />

          <button
            type="button"
            role="menuitem"
            onClick={onSignOut}
            disabled={loggingOut}
            className="block w-full text-left px-4 py-2 text-sm hover:bg-surface-container-highest/50 focus:bg-surface-container-highest/50 focus:outline-none disabled:opacity-50"
          >
            {loggingOut ? "Signing out…" : "Sign out"}
          </button>
        </div>
      ) : null}
    </div>
  );
}
