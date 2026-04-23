import { type ReactNode } from "react";

import { cn } from "@/lib/cn";

export interface PageHeaderProps {
  /** H1 content for the page. */
  title: ReactNode;
  /** Optional second-line context paragraph. */
  description?: ReactNode;
  /** Right-rail actions (buttons, links). Rendered on one row with the title. */
  actions?: ReactNode;
  className?: string;
}

/**
 * Standard page header: title + optional description + optional actions.
 *
 * Layout rule: **actions are vertically aligned with the title's midline,
 * not the description.** The description lives on its own row below, so a
 * long or wrapping description never pushes the button down or misaligns
 * it. `flex-wrap` on the title row is deliberate — if both title and
 * actions are long on a narrow viewport, the actions drop below rather
 * than overflow.
 *
 * Extracted in the polish-1 pass (list pages /clusters /fleet /queries
 * all shared the pattern; rule of three). Breadcrumb-heavy pages like
 * the cluster-overview / node-detail / schema pages are NOT refactored
 * to this component because they carry multi-level nav above the title
 * and out-of-scope for polish-1.
 */
export function PageHeader({
  title,
  description,
  actions,
  className,
}: PageHeaderProps) {
  return (
    <header className={cn("flex flex-col gap-2", className)}>
      <div className="flex items-center justify-between gap-4 flex-wrap">
        <h1 className="font-headline text-3xl font-bold text-on-surface tracking-tight min-w-0">
          {title}
        </h1>
        {actions ? <div className="shrink-0">{actions}</div> : null}
      </div>
      {description ? (
        <p className="text-on-surface-variant text-sm">{description}</p>
      ) : null}
    </header>
  );
}
