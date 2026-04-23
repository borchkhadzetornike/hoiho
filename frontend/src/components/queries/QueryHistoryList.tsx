"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useState } from "react";

import { Badge, type BadgeTone } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { Card } from "@/components/ui/Card";
import { Icon } from "@/lib/icon";
import { type QueryRunOut, type QueryRunsOut } from "@/lib/api-client";

export interface QueryHistoryListProps {
  initial: QueryRunsOut;
  pageSize: number;
  clusterId: string | null;
}

export function QueryHistoryList({
  initial,
  pageSize,
  clusterId,
}: QueryHistoryListProps) {
  const router = useRouter();
  const searchParams = useSearchParams();
  const [expanded, setExpanded] = useState<string | null>(null);

  function navigateOffset(newOffset: number) {
    const params = new URLSearchParams(searchParams.toString());
    if (newOffset === 0) {
      params.delete("offset");
    } else {
      params.set("offset", String(newOffset));
    }
    const qs = params.toString();
    router.push(qs ? `/queries?${qs}` : "/queries");
  }

  const { queries, total, offset } = initial;
  const page = Math.floor(offset / pageSize) + 1;
  const totalPages = Math.max(1, Math.ceil(total / pageSize));
  const hasPrev = offset > 0;
  const hasNext = offset + pageSize < total;

  return (
    <div className="flex flex-col gap-3">
      <div className="flex items-center justify-between gap-3 text-sm text-on-surface-variant">
        <span>
          {total} {total === 1 ? "query" : "queries"}
          {clusterId ? " for this cluster" : ""} · page {page} of {totalPages}
        </span>
        <div className="flex gap-2">
          <Button
            variant="secondary"
            size="sm"
            disabled={!hasPrev}
            onClick={() => navigateOffset(Math.max(0, offset - pageSize))}
          >
            <Icon name="arrow_back" />
            <span>Newer</span>
          </Button>
          <Button
            variant="secondary"
            size="sm"
            disabled={!hasNext}
            onClick={() => navigateOffset(offset + pageSize)}
          >
            <span>Older</span>
            <Icon name="arrow_forward" />
          </Button>
        </div>
      </div>

      <ul className="flex flex-col gap-2" aria-label="query history">
        {queries.map((q) => (
          <li key={q.id}>
            <HistoryRow
              q={q}
              expanded={expanded === q.id}
              onToggle={() => setExpanded(expanded === q.id ? null : q.id)}
            />
          </li>
        ))}
      </ul>
    </div>
  );
}

function HistoryRow({
  q,
  expanded,
  onToggle,
}: {
  q: QueryRunOut;
  expanded: boolean;
  onToggle: () => void;
}) {
  const reRunHref =
    q.cluster_id && q.sql
      ? `/clusters/${q.cluster_id}/query?sql=${encodeURIComponent(q.sql)}`
      : null;

  return (
    <Card surface="low" className="p-4">
      <div className="flex items-start justify-between gap-3">
        <button
          type="button"
          onClick={onToggle}
          className="flex-1 text-left min-w-0"
          aria-expanded={expanded}
        >
          <div className="flex items-center gap-2 flex-wrap">
            <Badge tone={statusTone(q.status)}>{q.status}</Badge>
            {q.cluster_name ? (
              <span className="text-sm font-bold text-on-surface truncate">
                {q.cluster_name}
              </span>
            ) : (
              <span className="text-sm text-on-surface-variant italic">
                cluster removed
              </span>
            )}
            <span className="text-xs text-on-surface-variant">
              {formatAt(q.at)}
            </span>
            {q.actor_email ? (
              <span className="text-xs text-on-surface-variant/70">
                · {q.actor_email}
              </span>
            ) : null}
          </div>
          <p className="mt-1 text-xs font-mono text-on-surface-variant truncate">
            {q.sql ?? "(no SQL recorded)"}
          </p>
          <p className="mt-1 text-xs text-on-surface-variant/70">
            {q.status === "executed" ? (
              <>
                {q.duration_ms ?? 0} ms · {q.row_count ?? 0} rows
                {q.truncated ? " · truncated" : ""}
              </>
            ) : q.status === "rejected" ? (
              <>{q.reason ?? "rejected"}</>
            ) : (
              <>{q.error ?? "failed"}</>
            )}
          </p>
        </button>
        {reRunHref ? (
          <Link
            href={reRunHref}
            className="text-sm text-on-surface-variant hover:text-on-surface inline-flex items-center gap-1 shrink-0"
            aria-label="Re-run this query"
          >
            <Icon name="play_arrow" />
            <span>Re-run</span>
          </Link>
        ) : null}
      </div>

      {expanded && q.sql ? (
        <pre className="mt-3 text-xs font-mono whitespace-pre-wrap break-words bg-surface-container-lowest rounded-md p-3 text-on-surface">
          {q.sql}
          {q.sql_truncated ? "\n\n— truncated to 2000 chars in audit log —" : ""}
        </pre>
      ) : null}
    </Card>
  );
}

function statusTone(status: QueryRunOut["status"]): BadgeTone {
  switch (status) {
    case "executed":
      return "ok";
    case "rejected":
      return "warn";
    case "failed":
      return "error";
  }
}

function formatAt(iso: string): string {
  try {
    return new Date(iso).toLocaleString();
  } catch {
    return iso;
  }
}
