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
  return (
    <header
      className={cn(
        "flex items-center justify-between px-6 w-full sticky top-0 z-30",
        "bg-background h-16",
        className,
      )}
    >
      <div className="flex items-center gap-8 flex-1">
        <div className="text-xl font-bold text-primary-container uppercase tracking-widest font-headline">
          hoiho
        </div>
        {children}
      </div>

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
