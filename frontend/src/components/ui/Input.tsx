import { forwardRef, type InputHTMLAttributes } from "react";

import { cn } from "@/lib/cn";

export interface InputProps extends InputHTMLAttributes<HTMLInputElement> {
  invalid?: boolean;
}

export const Input = forwardRef<HTMLInputElement, InputProps>(function Input(
  { className, type = "text", invalid = false, ...rest },
  ref,
) {
  return (
    <input
      ref={ref}
      type={type}
      aria-invalid={invalid || undefined}
      className={cn(
        "w-full bg-surface-container-low text-on-surface",
        "rounded-md px-4 py-2 text-sm",
        "border-0 outline-none",
        "placeholder:text-on-surface-variant/60",
        "focus-visible:ring-2 focus-visible:ring-primary-container focus-visible:ring-offset-0",
        "disabled:opacity-50 disabled:cursor-not-allowed",
        "transition-colors",
        invalid &&
          "ring-1 ring-error focus-visible:ring-error focus-visible:ring-2",
        className,
      )}
      {...rest}
    />
  );
});
