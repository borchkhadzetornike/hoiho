/**
 * Per-card metric thresholds for the fleet view.
 *
 * These are v1 defaults — picked in the fleet-improvement pass and
 * pinned in docs/journal.md under "Fleet improvement pass — Group 2".
 * They live in the frontend so a future operator can tune a UI-only
 * policy without touching the backend. If/when a cluster-specific
 * override story appears, promote to config.
 *
 * Rules (from the pass brief):
 *
 * - probeMs:          quiet < 100, warn 100-500, danger > 500
 * - replicas (RO):    quiet 0,     danger > 0
 * - queueRetries:     quiet < 5,   warn 5-20,   danger > 20
 * - stuckMutations:   quiet 0,     danger > 0
 *
 * No icons, no badges — only the value colour changes. Keep it quiet.
 */

export type MetricTone = "quiet" | "warn" | "danger";

export const FLEET_THRESHOLDS = {
  probeMs: { warn: 100, danger: 500 },
  queueRetries: { warn: 5, danger: 20 },
} as const;

export function probeTone(probeMs: number | null | undefined): MetricTone {
  if (probeMs === null || probeMs === undefined) return "quiet";
  if (probeMs > FLEET_THRESHOLDS.probeMs.danger) return "danger";
  if (probeMs >= FLEET_THRESHOLDS.probeMs.warn) return "warn";
  return "quiet";
}

export function readonlyReplicasTone(count: number | null | undefined): MetricTone {
  return (count ?? 0) > 0 ? "danger" : "quiet";
}

export function queueRetriesTone(retries: number | null | undefined): MetricTone {
  const r = retries ?? 0;
  if (r > FLEET_THRESHOLDS.queueRetries.danger) return "danger";
  if (r >= FLEET_THRESHOLDS.queueRetries.warn) return "warn";
  return "quiet";
}

export function stuckMutationsTone(count: number | null | undefined): MetricTone {
  return (count ?? 0) > 0 ? "danger" : "quiet";
}
