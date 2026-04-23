"use client";

import { useState } from "react";

import { Badge } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { Card } from "@/components/ui/Card";
import { Spinner } from "@/components/ui/Spinner";
import { Textarea } from "@/components/ui/Textarea";
import {
  ApiError,
  type QueryOut,
  runQuery,
} from "@/lib/api-client";

export interface QueryRunnerProps {
  clusterId: string;
  clusterName: string;
  /**
   * Initial SQL to seed the editor with. Used by the "Re-run" link from
   * `/queries` — passes the historical SQL via `?sql=...`. Re-run does
   * NOT auto-execute; the user reviews then clicks Run.
   */
  initialSql?: string | undefined;
}

export function QueryRunner({
  clusterId,
  clusterName,
  initialSql,
}: QueryRunnerProps) {
  const [sql, setSql] = useState(initialSql ?? "SELECT 1");
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState<QueryOut | null>(null);
  const [error, setError] = useState<{ code: string; message: string } | null>(null);

  async function onRun() {
    if (!sql.trim()) return;
    setBusy(true);
    setError(null);
    try {
      setResult(await runQuery(clusterId, sql));
    } catch (err) {
      setResult(null);
      if (err instanceof ApiError) {
        setError({ code: err.code, message: err.message });
      } else {
        setError({
          code: "UNKNOWN",
          message: "Could not reach the backend. Try again in a moment.",
        });
      }
    } finally {
      setBusy(false);
    }
  }

  function onKeyDown(e: React.KeyboardEvent<HTMLTextAreaElement>) {
    // Cmd/Ctrl+Enter runs the query — small ergonomic win for SQL editors.
    if ((e.metaKey || e.ctrlKey) && e.key === "Enter") {
      e.preventDefault();
      onRun();
    }
  }

  return (
    <div className="flex flex-col gap-5">
      <Card surface="low" className="p-5">
        <label
          htmlFor="query-editor"
          className="text-xs uppercase tracking-widest font-bold text-on-surface-variant"
        >
          SQL ({clusterName})
        </label>
        <Textarea
          id="query-editor"
          value={sql}
          onChange={(e) => setSql(e.target.value)}
          onKeyDown={onKeyDown}
          rows={8}
          spellCheck={false}
          autoComplete="off"
          autoCorrect="off"
          autoCapitalize="off"
          className="mt-2 font-mono text-sm"
          placeholder="SELECT * FROM system.databases LIMIT 10"
        />
        <div className="mt-3 flex items-center justify-between gap-3">
          <p className="text-xs text-on-surface-variant">
            Cmd/Ctrl+Enter to run · SELECT-only · max {process.env.NEXT_PUBLIC_QUERY_TIMEOUT ?? 30}s
          </p>
          <Button onClick={onRun} disabled={busy || !sql.trim()}>
            {busy ? <Spinner size="sm" label="Running" /> : null}
            <span>Run</span>
          </Button>
        </div>
      </Card>

      {error ? (
        <Card surface="low" className="p-5 border border-error/30">
          <div className="flex items-center gap-2">
            <Badge tone="error">{error.code}</Badge>
            <h3 className="font-headline text-sm font-bold text-on-surface">
              Query failed
            </h3>
          </div>
          <p
            role="alert"
            className="mt-2 text-sm text-error font-mono break-words"
          >
            {error.message}
          </p>
        </Card>
      ) : null}

      {result ? <ResultTable result={result} /> : null}
    </div>
  );
}

function ResultTable({ result }: { result: QueryOut }) {
  return (
    <Card surface="low" className="p-5 overflow-hidden">
      <div className="flex items-center justify-between gap-3">
        <h3 className="font-headline text-sm font-bold text-on-surface">
          Result
        </h3>
        <div className="flex items-center gap-2 text-xs text-on-surface-variant">
          <Badge tone="ok">{result.row_count} rows</Badge>
          <Badge tone="neutral">{result.duration_ms} ms</Badge>
          {result.truncated ? <Badge tone="warn">truncated</Badge> : null}
        </div>
      </div>
      <p className="mt-1 text-xs text-on-surface-variant">
        query_id: <code>{result.query_id}</code>
      </p>

      {result.columns.length === 0 ? (
        <p className="mt-4 text-sm text-on-surface-variant">
          Query succeeded with no columns returned.
        </p>
      ) : (
        <div className="mt-4 overflow-x-auto">
          <table className="w-full text-xs font-mono">
            <thead>
              <tr className="border-b border-outline-variant/30">
                {result.columns.map((c) => (
                  <th
                    key={c.name}
                    className="text-left px-2 py-2 text-on-surface-variant font-bold"
                  >
                    <div>{c.name}</div>
                    <div className="text-[0.65rem] font-normal text-on-surface-variant/70">
                      {c.type}
                    </div>
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {result.rows.map((row, i) => (
                <tr
                  key={i}
                  className="border-b border-outline-variant/10 hover:bg-surface-container-highest/30"
                >
                  {row.map((cell, j) => (
                    <td
                      key={j}
                      className="px-2 py-1.5 text-on-surface align-top break-all"
                    >
                      {renderCell(cell)}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </Card>
  );
}

function renderCell(value: unknown): string {
  if (value === null || value === undefined) return "∅";
  if (typeof value === "object") {
    try {
      return JSON.stringify(value);
    } catch {
      return String(value);
    }
  }
  return String(value);
}
