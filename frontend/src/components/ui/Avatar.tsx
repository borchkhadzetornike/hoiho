import { type HTMLAttributes } from "react";

import { cn } from "@/lib/cn";

export type AvatarSize = "sm" | "md" | "lg";

export interface AvatarProps extends Omit<HTMLAttributes<HTMLSpanElement>, "children"> {
  /** Optional image URL. If absent, initials are rendered on a tinted surface. */
  src?: string;
  /** Required for accessibility — the user's name or display label. */
  name: string;
  size?: AvatarSize;
}

const sizeClasses: Record<AvatarSize, string> = {
  sm: "h-7 w-7 text-xs",
  md: "h-9 w-9 text-sm",
  lg: "h-12 w-12 text-base",
};

function initials(name: string): string {
  const parts = name.trim().split(/\s+/);
  if (parts.length === 0) return "?";
  if (parts.length === 1) {
    const first = parts[0] ?? "";
    return first.slice(0, 2).toUpperCase();
  }
  const first = parts[0]?.[0] ?? "";
  const last = parts[parts.length - 1]?.[0] ?? "";
  return `${first}${last}`.toUpperCase();
}

export function Avatar({ src, name, size = "md", className, ...rest }: AvatarProps) {
  if (src) {
    return (
      // Avatar images are small, user-provided URLs (profile pictures later
      // uploaded); next/image's optimisation pipeline doesn't add value for
      // 32-48px thumbnails. Reconsider when we introduce uploaded avatars.
      // eslint-disable-next-line @next/next/no-img-element
      <img
        src={src}
        alt={name}
        className={cn(
          "inline-block rounded-full object-cover bg-surface-container-highest",
          sizeClasses[size],
          className,
        )}
        {...(rest as HTMLAttributes<HTMLImageElement>)}
      />
    );
  }
  return (
    <span
      role="img"
      aria-label={name}
      className={cn(
        "inline-flex items-center justify-center rounded-full",
        "bg-surface-container-highest text-primary font-headline font-bold",
        sizeClasses[size],
        className,
      )}
      {...rest}
    >
      {initials(name)}
    </span>
  );
}
