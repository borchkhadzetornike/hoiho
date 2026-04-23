import { Badge } from "@/components/ui/Badge";

export interface PanelErrorProps {
  error: string;
}

/**
 * Per-panel error state for the overview / node-detail pages. The
 * surrounding page keeps rendering; this Panel just says "that one
 * panel's probe failed, here's the scrubbed error". Named separately
 * so the pattern is obvious at call sites.
 */
export function PanelError({ error }: PanelErrorProps) {
  return (
    <div className="flex items-start gap-3">
      <Badge tone="error">error</Badge>
      <p role="alert" className="text-xs text-error font-mono break-words flex-1">
        {error}
      </p>
    </div>
  );
}
