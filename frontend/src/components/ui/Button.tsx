import { forwardRef, type ButtonHTMLAttributes } from "react";

import { cn } from "@/lib/cn";

export type ButtonVariant = "primary" | "secondary" | "ghost" | "destructive" | "icon";
export type ButtonSize = "sm" | "md" | "lg";

export interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: ButtonVariant;
  size?: ButtonSize;
}

const variantClasses: Record<ButtonVariant, string> = {
  primary:
    "bg-primary-container text-on-primary-container font-bold shadow-[inset_0_1px_0_rgba(255,255,255,0.12)] hover:brightness-110 active:scale-[0.98]",
  secondary: "bg-surface-container-highest text-on-surface hover:bg-surface-bright",
  ghost:
    "text-on-surface-variant hover:bg-surface-container-highest/40 hover:text-on-surface",
  destructive:
    "bg-error/10 text-error border border-error/20 hover:bg-error hover:text-on-error transition-colors",
  icon: "text-on-surface-variant hover:bg-surface-container-highest hover:text-on-surface rounded-md p-2",
};

const sizeClasses: Record<ButtonSize, string> = {
  sm: "h-8 px-3 text-xs rounded-md",
  md: "h-10 px-4 text-sm rounded-md",
  lg: "h-12 px-6 text-sm rounded-md",
};

export const Button = forwardRef<HTMLButtonElement, ButtonProps>(function Button(
  { variant = "primary", size = "md", className, type = "button", ...rest },
  ref,
) {
  const isIcon = variant === "icon";
  return (
    <button
      ref={ref}
      type={type}
      className={cn(
        "inline-flex items-center justify-center gap-2 transition-all duration-150",
        "disabled:opacity-50 disabled:cursor-not-allowed disabled:active:scale-100",
        variantClasses[variant],
        !isIcon && sizeClasses[size],
        className,
      )}
      {...rest}
    />
  );
});
