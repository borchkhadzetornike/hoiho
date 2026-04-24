import { cn } from "@/lib/cn";
import type { MetricTone } from "@/lib/fleet-thresholds";

export interface SparklineProps {
  /** Oldest-first series. ``null`` = failed probe; rendered as a gap. */
  values: (number | null)[];
  /** Tone of the current (right-most) value; drives the stroke colour. */
  tone: MetricTone;
  width?: number;
  height?: number;
  /** Native tooltip text. Browsers render ``\n`` as a newline. */
  title?: string;
}

/**
 * Minimal inline SVG sparkline. Line only, no axes, no library.
 *
 * Null values break the polyline — the path resumes with a new ``M``
 * segment at the next non-null point. Two rules matter for an operator
 * glancing at 20 clusters:
 *
 *  1. A line that ends in the red zone is red. ``stroke=currentColor``
 *     picks up the tone-driven text colour.
 *  2. A missing reading is visible, not silently coalesced to zero.
 */
export function Sparkline({
  values,
  tone,
  width = 80,
  height = 16,
  title,
}: SparklineProps) {
  if (values.length < 2) return null;
  const nonNull = values.filter((v): v is number => v !== null);
  if (nonNull.length === 0) return null;

  const min = Math.min(...nonNull);
  const max = Math.max(...nonNull);
  // Clamp the denominator: a flat series (all values equal) shouldn't
  // divide by zero; render it as a straight line in the middle.
  const range = max - min || 1;
  const padY = 2;
  const plotH = height - padY * 2;
  const step = width / (values.length - 1);

  let d = "";
  let startNewSegment = true;
  for (let i = 0; i < values.length; i += 1) {
    const v = values[i];
    if (v === null || v === undefined) {
      startNewSegment = true;
      continue;
    }
    const x = i * step;
    // Centre flat series on the midline; otherwise scale into [padY, height-padY].
    const y =
      max === min ? height / 2 : padY + plotH - ((v - min) / range) * plotH;
    d += `${startNewSegment ? "M" : "L"}${x.toFixed(1)} ${y.toFixed(1)} `;
    startNewSegment = false;
  }

  if (!d) return null;

  return (
    <svg
      width={width}
      height={height}
      viewBox={`0 0 ${width} ${height}`}
      className={cn("inline-block shrink-0", toneClass(tone))}
      aria-hidden="true"
    >
      {title ? <title>{title}</title> : null}
      <path
        d={d}
        fill="none"
        stroke="currentColor"
        strokeWidth={1}
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  );
}

function toneClass(tone: MetricTone): string {
  switch (tone) {
    case "danger":
      return "text-error";
    case "warn":
      return "text-status-warn";
    case "quiet":
      return "text-on-surface-variant/60";
  }
}

/**
 * Build a native-title tooltip string for the sparkline. Newest-last so
 * it reads chronologically. Age is approximate — we don't ship real
 * per-point timestamps to the client, we estimate from the refresh
 * cadence, which is close enough for "10s ago vs. 2m ago" resolution.
 */
export function sparklineTitle(
  values: (number | null)[],
  unit: string,
  refreshSecs: number,
): string {
  if (values.length === 0) return "";
  const n = values.length;
  const lines: string[] = [];
  for (let i = 0; i < n; i += 1) {
    const v = values[i];
    const ageSecs = (n - 1 - i) * refreshSecs;
    const age =
      ageSecs === 0
        ? "now"
        : ageSecs < 60
          ? `${ageSecs}s ago`
          : `${Math.round(ageSecs / 60)}m ago`;
    const valueStr = v === null || v === undefined ? "—" : `${v}${unit}`;
    lines.push(`${valueStr} (${age})`);
  }
  return lines.join("\n");
}
