import { forwardRef, type HTMLAttributes } from "react";

import { cn } from "@/lib/cn";

export interface ChipProps extends HTMLAttributes<HTMLSpanElement> {
  active?: boolean;
  /** Visually-disabled state for "Coming soon" items etc. Non-interactive. */
  muted?: boolean;
}

export const Chip = forwardRef<HTMLSpanElement, ChipProps>(function Chip(
  { active = false, muted = false, className, ...rest },
  ref,
) {
  return (
    <span
      ref={ref}
      className={cn(
        "inline-flex items-center gap-1.5 px-3 py-1 text-xs font-medium rounded-full",
        "transition-colors",
        active && "bg-primary-container text-on-primary-container",
        !active && !muted && "bg-surface-container-highest text-on-surface",
        muted && "bg-surface-container-low text-on-surface-variant/50",
        className,
      )}
      {...rest}
    />
  );
});
