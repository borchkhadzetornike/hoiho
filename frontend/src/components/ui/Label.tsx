import { forwardRef, type LabelHTMLAttributes } from "react";

import { cn } from "@/lib/cn";

export type LabelVariant = "default" | "emphasized";

export interface LabelProps extends LabelHTMLAttributes<HTMLLabelElement> {
  variant?: LabelVariant;
}

const variantClasses: Record<LabelVariant, string> = {
  default: "text-sm font-medium text-on-surface",
  emphasized: "text-xs uppercase tracking-widest font-bold text-on-surface-variant",
};

export const Label = forwardRef<HTMLLabelElement, LabelProps>(function Label(
  { variant = "default", className, ...rest },
  ref,
) {
  return (
    <label
      ref={ref}
      className={cn("inline-block", variantClasses[variant], className)}
      {...rest}
    />
  );
});
