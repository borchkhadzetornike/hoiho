/**
 * Minimal slice-2 API client.
 *
 * Hand-rolled on purpose — `@hey-api/openapi-ts` (ADR-0004) generates into
 * `src/lib/api/` and should replace this file the first time the generated
 * client is committed. The shapes here mirror what the generator will emit
 * so consumers don't have to rewrite call sites. See `skills/api-contracts`.
 *
 * Contract: cookies are included via `credentials: "include"` because our
 * session cookie is HttpOnly and the browser must attach it automatically.
 */

export type MeOut = {
  id: string;
  email: string;
  role: "superuser" | "user" | string;
  is_active: boolean;
  must_change_password: boolean;
  last_login_at: string | null;
  created_at: string;
};

/**
 * Thrown when the server returns a non-2xx with a JSON body matching our
 * standard envelope: `detail: { code, message }`. Call sites narrow on `.code`.
 */
export class ApiError extends Error {
  readonly status: number;
  readonly code: string;

  constructor(status: number, code: string, message: string) {
    super(message);
    this.status = status;
    this.code = code;
    this.name = "ApiError";
  }
}

function baseUrl(): string {
  // NEXT_PUBLIC_API_URL drives both browser-side and server-side fetches.
  // In compose: backend service is reachable at http://backend:8000 from the
  // frontend container; browser fetches use http://localhost:8000 (or the
  // public URL in production).
  if (typeof window === "undefined") {
    return process.env.NEXT_PUBLIC_API_URL ?? "http://backend:8000";
  }
  return process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";
}

async function parseError(res: Response): Promise<never> {
  let code = "UNKNOWN";
  let message = res.statusText;
  try {
    const body = (await res.json()) as { detail?: { code?: string; message?: string } };
    if (body.detail) {
      code = body.detail.code ?? code;
      message = body.detail.message ?? message;
    }
  } catch {
    // no json body; keep defaults
  }
  throw new ApiError(res.status, code, message);
}

async function jsonFetch<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${baseUrl()}${path}`, {
    credentials: "include",
    ...init,
    headers: {
      "content-type": "application/json",
      ...(init?.headers ?? {}),
    },
  });
  if (!res.ok) await parseError(res);
  return (await res.json()) as T;
}

// ---------- auth ----------

export async function login(input: { email: string; password: string }): Promise<{ ok: true }> {
  return jsonFetch<{ ok: true }>("/auth/login", {
    method: "POST",
    body: JSON.stringify(input),
  });
}

export async function logout(): Promise<{ ok: true }> {
  return jsonFetch<{ ok: true }>("/auth/logout", { method: "POST" });
}

// ---------- me ----------

export async function getMe(cookieHeader?: string): Promise<MeOut> {
  return jsonFetch<MeOut>("/me", {
    headers: cookieHeader ? { cookie: cookieHeader } : {},
  });
}

export async function changePassword(input: {
  current_password: string;
  new_password: string;
}): Promise<{ ok: true }> {
  return jsonFetch<{ ok: true }>("/me/change-password", {
    method: "POST",
    body: JSON.stringify(input),
  });
}

// ---------- clusters ----------

export type ClusterTier = "dev" | "staging" | "prod" | "other";

export type ClusterOut = {
  id: string;
  name: string;
  tier: string;
  ro_url: string;
  ro_user: string;
  notes: string | null;
  is_active: boolean;
  created_by: string;
  created_at: string;
  updated_at: string;
};

export type ClusterListOut = {
  clusters: ClusterOut[];
};

export type ClusterCreateIn = {
  name: string;
  tier: ClusterTier;
  ro_url: string;
  ro_user: string;
  ro_password: string;
  notes?: string | null;
};

export type ClusterUpdateIn = Partial<{
  name: string;
  tier: ClusterTier;
  ro_url: string;
  ro_user: string;
  ro_password: string;
  notes: string | null;
  is_active: boolean;
}>;

export type CheckOut = { ok: boolean; detail: string };
export type TestConnectionOut = {
  ok: boolean;
  tcp: CheckOut;
  auth: CheckOut;
  grants: CheckOut;
};

export async function listClusters(cookieHeader?: string): Promise<ClusterListOut> {
  return jsonFetch<ClusterListOut>("/clusters", {
    headers: cookieHeader ? { cookie: cookieHeader } : {},
  });
}

export async function getCluster(
  id: string,
  cookieHeader?: string,
): Promise<ClusterOut> {
  return jsonFetch<ClusterOut>(`/clusters/${id}`, {
    headers: cookieHeader ? { cookie: cookieHeader } : {},
  });
}

export async function createCluster(input: ClusterCreateIn): Promise<ClusterOut> {
  return jsonFetch<ClusterOut>("/clusters", {
    method: "POST",
    body: JSON.stringify(input),
  });
}

export async function updateCluster(
  id: string,
  input: ClusterUpdateIn,
): Promise<ClusterOut> {
  return jsonFetch<ClusterOut>(`/clusters/${id}`, {
    method: "PATCH",
    body: JSON.stringify(input),
  });
}

export async function deleteCluster(id: string): Promise<ClusterOut> {
  return jsonFetch<ClusterOut>(`/clusters/${id}`, { method: "DELETE" });
}

export async function testConnection(id: string): Promise<TestConnectionOut> {
  return jsonFetch<TestConnectionOut>(`/clusters/${id}/test-connection`, {
    method: "POST",
  });
}

// ---------- queries ----------

export type QueryColumn = { name: string; type: string };

export type QueryOut = {
  columns: QueryColumn[];
  rows: unknown[][];
  row_count: number;
  duration_ms: number;
  query_id: string;
  truncated: boolean;
};

export async function runQuery(
  clusterId: string,
  sql: string,
): Promise<QueryOut> {
  return jsonFetch<QueryOut>(`/clusters/${clusterId}/query`, {
    method: "POST",
    body: JSON.stringify({ sql }),
  });
}

// ---------- query history ----------

export type QueryRunStatus = "executed" | "rejected" | "failed";

export type QueryRunOut = {
  id: string;
  at: string;
  actor_user_id: string;
  actor_email: string | null;
  cluster_id: string | null;
  cluster_name: string | null;
  query_id: string | null;
  sql: string | null;
  sql_truncated: boolean;
  status: QueryRunStatus;
  duration_ms: number | null;
  row_count: number | null;
  truncated: boolean | null;
  error: string | null;
  reason: string | null;
};

export type QueryRunsOut = {
  queries: QueryRunOut[];
  total: number;
  limit: number;
  offset: number;
};

export async function listQueries(
  opts: {
    clusterId?: string | undefined;
    limit?: number | undefined;
    offset?: number | undefined;
    cookieHeader?: string | undefined;
  } = {},
): Promise<QueryRunsOut> {
  const params = new URLSearchParams();
  if (opts.clusterId) params.set("cluster_id", opts.clusterId);
  if (opts.limit !== undefined) params.set("limit", String(opts.limit));
  if (opts.offset !== undefined) params.set("offset", String(opts.offset));
  const qs = params.toString();
  return jsonFetch<QueryRunsOut>(`/queries${qs ? `?${qs}` : ""}`, {
    headers: opts.cookieHeader ? { cookie: opts.cookieHeader } : {},
  });
}

// ---------- schema browser ----------

export type DatabaseOut = { name: string; engine: string; uuid: string | null };
export type DatabasesOut = { databases: DatabaseOut[] };

export type TableSummaryOut = {
  name: string;
  engine: string;
  total_rows: number | null;
  total_bytes: number | null;
  comment: string | null;
};
export type TablesOut = { database: string; tables: TableSummaryOut[] };

export type SchemaColumnOut = {
  name: string;
  type: string;
  default_kind: string | null;
  default_expression: string | null;
  comment: string | null;
  is_in_primary_key: boolean;
  is_in_partition_key: boolean;
  is_in_sorting_key: boolean;
};

export type TableDetailOut = {
  database: string;
  name: string;
  engine: string;
  comment: string | null;
  create_table_query: string;
  total_rows: number | null;
  total_bytes: number | null;
  columns: SchemaColumnOut[];
};

export async function listDatabases(
  clusterId: string,
  cookieHeader?: string,
): Promise<DatabasesOut> {
  return jsonFetch<DatabasesOut>(`/clusters/${clusterId}/databases`, {
    headers: cookieHeader ? { cookie: cookieHeader } : {},
  });
}

export async function listTables(
  clusterId: string,
  db: string,
  cookieHeader?: string,
): Promise<TablesOut> {
  return jsonFetch<TablesOut>(
    `/clusters/${clusterId}/databases/${encodeURIComponent(db)}/tables`,
    {
      headers: cookieHeader ? { cookie: cookieHeader } : {},
    },
  );
}

export async function getTable(
  clusterId: string,
  db: string,
  table: string,
  cookieHeader?: string,
): Promise<TableDetailOut> {
  return jsonFetch<TableDetailOut>(
    `/clusters/${clusterId}/databases/${encodeURIComponent(db)}/tables/${encodeURIComponent(table)}`,
    {
      headers: cookieHeader ? { cookie: cookieHeader } : {},
    },
  );
}

// ---------- fleet ----------

export type FleetStatus = "healthy" | "degraded" | "down";

export type FleetChecks = {
  replicas_readonly: number;
  queue_max_num_tries: number;
  mutations_stuck: number;
  probe_ms: number | null;
};

export type FleetClusterOut = {
  id: string;
  name: string;
  tier: string;
  ro_url: string;
  status: FleetStatus;
  checks: FleetChecks;
  error: string | null;
  reasons: string[];
  checked_at: string;
};

export type FleetOut = {
  clusters: FleetClusterOut[];
  total: number;
  healthy: number;
  degraded: number;
  down: number;
};

export async function getFleet(cookieHeader?: string): Promise<FleetOut> {
  return jsonFetch<FleetOut>("/fleet", {
    headers: cookieHeader ? { cookie: cookieHeader } : {},
  });
}

// ---------- cluster overview (L2) ----------

export type NodeRow = {
  cluster: string;
  shard_num: number;
  replica_num: number;
  host_name: string;
  host_address: string;
  port: number;
  is_local: boolean;
};

export type ReplicationSummary = {
  readonly_replicas: number;
  queue_size: number;
  queue_max_num_tries: number;
  stuck_mutations: number;
};

export type ProcessRow = {
  query_id: string;
  user: string;
  elapsed_sec: number;
  initial_query_id: string | null;
  address: string | null;
  query: string;
};

export type ResourcesSummary = {
  uptime_secs: number | null;
  memory_resident_bytes: number | null;
  load_1min: number | null;
  disk_total_bytes: number | null;
  disk_available_bytes: number | null;
  queries_running: number | null;
};

export type OverviewOut = {
  cluster_id: string;
  cluster_name: string;
  nodes: NodeRow[] | null;
  nodes_error: string | null;
  replication: ReplicationSummary | null;
  replication_error: string | null;
  processes: ProcessRow[] | null;
  processes_error: string | null;
  resources: ResourcesSummary | null;
  resources_error: string | null;
};

export async function getClusterOverview(
  clusterId: string,
  cookieHeader?: string,
): Promise<OverviewOut> {
  return jsonFetch<OverviewOut>(`/clusters/${clusterId}/overview`, {
    headers: cookieHeader ? { cookie: cookieHeader } : {},
  });
}

// ---------- node detail (L3) ----------

export type MergeRow = {
  database: string;
  table: string;
  elapsed_sec: number;
  progress: number;
  num_parts: number | null;
  bytes_read_uncompressed: number | null;
};

export type ReplicationQueueRow = {
  type: string;
  database: string | null;
  table: string | null;
  num_tries: number;
  last_attempt_time: string | null;
  last_exception: string | null;
};

export type ErrorRow = {
  name: string;
  code: number;
  value: number;
  last_error_time: string | null;
  last_error_message: string | null;
  remote: boolean;
};

export type NodeMetrics = {
  uptime_secs: number | null;
  memory_resident_bytes: number | null;
  load_1min: number | null;
  disk_total_bytes: number | null;
  disk_available_bytes: number | null;
};

export type NodeDetailOut = {
  cluster_id: string;
  cluster_name: string;
  host: string;
  is_local_replica: boolean;
  merges: MergeRow[] | null;
  merges_error: string | null;
  replication_queue: ReplicationQueueRow[] | null;
  replication_queue_error: string | null;
  recent_errors: ErrorRow[] | null;
  recent_errors_error: string | null;
  metrics: NodeMetrics | null;
  metrics_error: string | null;
};

export async function getNodeDetail(
  clusterId: string,
  host: string,
  cookieHeader?: string,
): Promise<NodeDetailOut> {
  return jsonFetch<NodeDetailOut>(
    `/clusters/${clusterId}/nodes/${encodeURIComponent(host)}`,
    {
      headers: cookieHeader ? { cookie: cookieHeader } : {},
    },
  );
}
