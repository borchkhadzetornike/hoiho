import { type ReactNode } from "react";

import { Sidebar } from "@/components/shell/Sidebar";
import { Topbar } from "@/components/shell/Topbar";
import { cn } from "@/lib/cn";

export interface AppShellProps {
  /** User name, displayed in the topbar avatar. */
  userName?: string | null;
  /** Optional centre region in the topbar (search, etc.). */
  topbarSlot?: ReactNode;
  /** Page content. */
  children: ReactNode;
  className?: string;
}

/**
 * Standard app chrome: fixed sidebar (left, 256px) + sticky topbar + scrolling
 * content area. Use as the wrapper inside `(authed)/layout.tsx`.
 *
 * The Sidebar is a Client Component and owns its own active-state via
 * `usePathname` — AppShell no longer threads a `currentPath` prop.
 */
export function AppShell({
  userName = null,
  topbarSlot,
  children,
  className,
}: AppShellProps) {
  return (
    <div className={cn("min-h-screen flex bg-background text-on-surface", className)}>
      <Sidebar />
      <div className="flex-1 ml-64 flex flex-col min-h-screen">
        <Topbar userName={userName}>{topbarSlot}</Topbar>
        <main className="flex-1 bg-surface-dim p-6 md:p-10">{children}</main>
      </div>
    </div>
  );
}
