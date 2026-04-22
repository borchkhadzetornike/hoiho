import { forwardRef, type HTMLAttributes } from "react";

import { cn } from "@/lib/cn";

export type CardSurface =
  | "lowest"
  | "low"
  | "default"
  | "high"
  | "highest"
  | "glass";

export interface CardProps extends HTMLAttributes<HTMLDivElement> {
  surface?: CardSurface;
}

const surfaceClasses: Record<CardSurface, string> = {
  lowest: "bg-surface-container-lowest",
  low: "bg-surface-container-low",
  default: "bg-surface-container",
  high: "bg-surface-container-high",
  highest: "bg-surface-container-highest",
  glass:
    "bg-surface-variant/40 backdrop-blur-[20px] shadow-[0_10px_40px_rgba(0,0,0,0.4)]",
};

export const Card = forwardRef<HTMLDivElement, CardProps>(function Card(
  { surface = "default", className, ...rest },
  ref,
) {
  return (
    <div
      ref={ref}
      className={cn(
        "rounded-xl",
        surfaceClasses[surface],
        className,
      )}
      {...rest}
    />
  );
});
