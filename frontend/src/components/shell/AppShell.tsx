import { type ReactNode } from "react";

import { Sidebar } from "@/components/shell/Sidebar";
import { Topbar } from "@/components/shell/Topbar";
import { cn } from "@/lib/cn";

export interface AppShellProps {
  /** Path of the current page (used to highlight the active sidebar item). */
  currentPath?: string;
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
 */
export function AppShell({
  currentPath = "/",
  userName = null,
  topbarSlot,
  children,
  className,
}: AppShellProps) {
  return (
    <div className={cn("min-h-screen flex bg-background text-on-surface", className)}>
      <Sidebar currentPath={currentPath} />
      <div className="flex-1 ml-64 flex flex-col min-h-screen">
        <Topbar userName={userName}>{topbarSlot}</Topbar>
        <main className="flex-1 bg-surface-dim p-6 md:p-10">{children}</main>
      </div>
    </div>
  );
}
