import Link, { type LinkProps } from "next/link";
import { type ReactNode } from "react";

import { Chip } from "@/components/ui/Chip";
import { Icon } from "@/lib/icon";
import { cn } from "@/lib/cn";

export interface NavItemProps extends Omit<LinkProps, "children"> {
  /** Material Symbols glyph name. */
  icon: string;
  /** Visible label. */
  label: string;
  /** Active = current route. Highlights the row + adds a 4px right accent bar. */
  active?: boolean;
  /** Disabled = "Coming soon". Renders a non-interactive row with a "Soon" chip. */
  disabled?: boolean;
  className?: string;
  children?: ReactNode;
}

/**
 * Sidebar nav row. When `disabled`, returns a styled `<div>` (not an anchor) with
 * a "Soon" chip — explicitly non-clickable, no hover, no cursor pointer.
 */
export function NavItem({
  icon,
  label,
  active = false,
  disabled = false,
  className,
  ...rest
}: NavItemProps) {
  if (disabled) {
    return (
      <div
        aria-disabled="true"
        className={cn(
          "flex items-center gap-3 px-4 py-3 rounded-md select-none",
          "text-on-surface-variant/40",
          className,
        )}
      >
        <Icon name={icon} className="text-base" />
        <span className="font-medium text-sm flex-1">{label}</span>
        <Chip muted className="text-[0.625rem] uppercase tracking-wider">
          Soon
        </Chip>
      </div>
    );
  }

  return (
    <Link
      {...rest}
      aria-current={active ? "page" : undefined}
      className={cn(
        "flex items-center gap-3 px-4 py-3 rounded-md transition-colors",
        active
          ? "bg-primary-container/10 text-primary-container font-bold border-r-4 border-primary-container"
          : "text-on-surface-variant hover:text-on-surface hover:bg-surface-container-highest/40",
        className,
      )}
    >
      <Icon name={icon} className="text-base" />
      <span className="font-medium text-sm">{label}</span>
    </Link>
  );
}
