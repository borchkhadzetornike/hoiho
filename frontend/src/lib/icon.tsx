import type { HTMLAttributes } from "react";

import { cn } from "@/lib/cn";

type IconBase = {
  /** Material Symbols glyph name, e.g. "dns", "security", "arrow_forward". */
  name: string;
  className?: string;
};

/**
 * Decorative icon — aria-hidden. Use when visible adjacent text already
 * conveys meaning (e.g. a nav row with `<Icon name="dns" /> Clusters`).
 */
type DecorativeIconProps = IconBase & {
  label?: never;
};

/**
 * Meaningful icon — exposes an accessible label. Use when the icon stands
 * alone (icon-only buttons, status-only badges, etc.).
 */
type LabelledIconProps = IconBase & {
  label: string;
};

export type IconProps = (DecorativeIconProps | LabelledIconProps) &
  Omit<HTMLAttributes<HTMLSpanElement>, "aria-label" | "aria-hidden" | "role" | "children">;

/**
 * Material Symbols Outlined wrapper.
 *
 * - No `label` prop → aria-hidden (decorative).
 * - `label` prop → role="img" + aria-label (meaningful).
 *
 * Always use this instead of writing `<span class="material-symbols-outlined">`
 * by hand — the wrapper enforces the accessibility contract.
 */
export function Icon(props: IconProps) {
  const { name, className, ...rest } = props;

  if ("label" in props && props.label !== undefined) {
    // Strip `label` out of spread props so it doesn't land as a raw HTML
    // attribute on the <span>.
    const { label, ...htmlRest } = rest as LabelledIconProps &
      HTMLAttributes<HTMLSpanElement>;
    void label;
    return (
      <span
        className={cn("material-symbols-outlined", className)}
        role="img"
        aria-label={props.label}
        {...htmlRest}
      >
        {name}
      </span>
    );
  }

  return (
    <span
      className={cn("material-symbols-outlined", className)}
      aria-hidden="true"
      {...(rest as HTMLAttributes<HTMLSpanElement>)}
    >
      {name}
    </span>
  );
}
