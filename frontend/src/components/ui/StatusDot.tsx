import { type HTMLAttributes } from "react";

import { cn } from "@/lib/cn";

export type StatusTone = "ok" | "warn" | "error" | "primary" | "muted";

export interface StatusDotProps extends Omit<HTMLAttributes<HTMLSpanElement>, "aria-label"> {
  tone?: StatusTone;
  /** Required accessible label, since the dot is the only visible signal. */
  label: string;
  pulse?: boolean;
}

const toneClasses: Record<StatusTone, string> = {
  ok: "bg-status-ok",
  warn: "bg-status-warn",
  error: "bg-error",
  primary: "bg-primary-container",
  muted: "bg-on-surface-variant/40",
};

export function StatusDot({
  tone = "ok",
  label,
  pulse = false,
  className,
  ...rest
}: StatusDotProps) {
  return (
    <span
      role="img"
      aria-label={label}
      className={cn(
        "inline-block w-1.5 h-1.5 rounded-full",
        toneClasses[tone],
        pulse && "animate-pulse",
        className,
      )}
      {...rest}
    />
  );
}
