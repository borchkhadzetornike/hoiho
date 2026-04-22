import { useId, type ReactNode } from "react";

import { cn } from "@/lib/cn";
import { Label } from "@/components/ui/Label";

export interface FormFieldProps {
  /** Label text displayed above the control. */
  label: string;
  /**
   * Optional helper text shown below (muted). Overridden by `error` when
   * present. `undefined` is accepted so callers can pass form state directly
   * without conditional spreads (react-hook-form's `errors.x?.message` has
   * type `string | undefined`).
   */
  hint?: string | undefined;
  /** Validation error message; when set, the control is styled as invalid and announced to AT. */
  error?: string | undefined;
  /** Visual emphasis of the label. Default: `default` (mixed-case). */
  labelVariant?: "default" | "emphasized";
  /** If the field isn't required, we say so discreetly at the label. */
  optional?: boolean;
  /** Additional class applied to the outer wrapper. */
  className?: string;
  /**
   * The control. Receives:
   *   - `id`: unique id, links label via htmlFor.
   *   - `aria-describedby`: points at hint / error element.
   *   - `aria-invalid`: true when `error` is set.
   * Pass these through to your input element.
   */
  children: (props: {
    id: string;
    "aria-describedby": string | undefined;
    "aria-invalid": true | undefined;
    invalid: boolean;
  }) => ReactNode;
}

/**
 * Accessible form-control wrapper. Ties `<Label>` → control → hint/error via
 * `htmlFor` + `aria-describedby`. Render-prop API so callers pass the inner
 * control directly without wrapping it in an extra element.
 */
export function FormField({
  label,
  hint,
  error,
  labelVariant = "default",
  optional = false,
  className,
  children,
}: FormFieldProps) {
  const id = useId();
  const describedById = hint || error ? `${id}-desc` : undefined;
  const invalid = Boolean(error);

  return (
    <div className={cn("flex flex-col gap-2", className)}>
      <Label htmlFor={id} variant={labelVariant}>
        {label}
        {optional ? <span className="ml-1 text-on-surface-variant">(optional)</span> : null}
      </Label>
      {children({
        id,
        "aria-describedby": describedById,
        "aria-invalid": invalid ? true : undefined,
        invalid,
      })}
      {(hint || error) && (
        <p
          id={describedById}
          className={cn(
            "text-xs",
            invalid ? "text-error" : "text-on-surface-variant",
          )}
          role={invalid ? "alert" : undefined}
        >
          {error ?? hint}
        </p>
      )}
    </div>
  );
}
