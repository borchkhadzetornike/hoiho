import { type ReactNode } from "react";

import { Avatar } from "@/components/ui/Avatar";
import { Button } from "@/components/ui/Button";
import { Icon } from "@/lib/icon";
import { cn } from "@/lib/cn";

export interface TopbarProps {
  /** Currently signed-in user's display name; null = unauthenticated stub. */
  userName?: string | null;
  /** Optional centre region (e.g. search input). */
  children?: ReactNode;
  className?: string;
}

export function Topbar({ userName, children, className }: TopbarProps) {
  // Sidebar owns product identity; top bar deliberately doesn't repeat the
  // "hoiho" wordmark. Left slot is free for `children` (optional per-page
  // content) — otherwise the space lets the right-side utility controls
  // breathe. See polish-1 journal entry for the navigation-model decision.
  return (
    <header
      className={cn(
        "flex items-center justify-between px-6 w-full sticky top-0 z-30",
        "bg-background h-16",
        className,
      )}
    >
      <div className="flex items-center gap-8 flex-1 min-w-0">{children}</div>

      <div className="flex items-center gap-2">
        <Button variant="icon" aria-label="Notifications">
          <Icon name="notifications" />
        </Button>
        <Button variant="icon" aria-label="Settings">
          <Icon name="settings" />
        </Button>
        {userName ? (
          <Avatar name={userName} size="sm" className="ml-2" />
        ) : (
          <Avatar name="?" size="sm" className="ml-2" />
        )}
      </div>
    </header>
  );
}
