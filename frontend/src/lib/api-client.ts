/**
 * Thin wrapper over the `@hey-api/openapi-ts`-generated SDK in `./api`.
 *
 * ADR-0004 committed to a generated TS client; slices 2-8 shipped a
 * hand-rolled one instead. Slice 9 ran `pnpm run generate-api` and
 * rewired the call sites through this wrapper. The wrapper preserves
 * the historic function names (`login`, `getMe`, `getCluster`, …) so
 * call sites didn't need to change, but every network call goes through
 * the generated SDK in `@/lib/api`.
 *
 * Design:
 *
 * - The generated client is configured ONCE at module load. Base URL
 *   picks server-vs-browser the same way as before; `credentials:
 *   "include"` stays so the HttpOnly session cookie keeps attaching to
 *   browser-side calls.
 * - Each historic function is a 3-line wrapper that calls the generated
 *   SDK function with `{body, path, headers}`, translates the hey-api
 *   `{data, error, response}` union into `(value | throw ApiError)`.
 * - `ApiError` is preserved verbatim — call sites narrow on `.code` /
 *   `.status` and the error messages map to user-facing text.
 * - Historic type aliases (`ClusterOut`, `QueryOut`, …) re-export the
 *   generated shapes so call sites that imported them still work.
 *
 * Regeneration note: `client.gen.ts` hardcodes `baseUrl: 'http://localhost:8000'`
 * at generation time. The runtime `setConfig` call here overrides that
 * with the env-driven value, but if you ever regenerate, the in-file
 * default is whatever the backend reported at generate time — harmless
 * because runtime `setConfig` wins.
 */

import { client } from "@/lib/api/client.gen";
import * as sdk from "@/lib/api/sdk.gen";
import type {
  ChangePasswordIn as GenChangePasswordIn,
  CheckOut as GenCheckOut,
  ClusterCreateIn as GenClusterCreateIn,
  ClusterListOut as GenClusterListOut,
  ClusterOut as GenClusterOut,
  ClusterUpdateIn as GenClusterUpdateIn,
  DatabaseOut as GenDatabaseOut,
  DatabasesOut as GenDatabasesOut,
  ErrorRow as GenErrorRow,
  FleetChecks as GenFleetChecks,
  FleetClusterOut as GenFleetClusterOut,
  FleetOut as GenFleetOut,
  FleetRecentChange as GenFleetRecentChange,
  FleetRollups as GenFleetRollups,
  HoihoApiQueriesColumnOut as GenQueryColumn,
  HoihoApiSchemaColumnOut as GenSchemaColumn,
  LoginIn as GenLoginIn,
  LoginOut as GenLoginOut,
  LogoutOut as GenLogoutOut,
  MeOut as GenMeOut,
  MergeRow as GenMergeRow,
  NodeDetailOut as GenNodeDetailOut,
  NodeMetrics as GenNodeMetrics,
  NodeRow as GenNodeRow,
  OverviewOut as GenOverviewOut,
  ProcessRow as GenProcessRow,
  QueryIn as GenQueryIn,
  QueryOut as GenQueryOut,
  QueryRunOut as GenQueryRunOut,
  QueryRunsOut as GenQueryRunsOut,
  ReplicationQueueRow as GenReplicationQueueRow,
  ReplicationSummary as GenReplicationSummary,
  ResourcesSummary as GenResourcesSummary,
  TableDetailOut as GenTableDetailOut,
  TableSummaryOut as GenTableSummaryOut,
  TablesOut as GenTablesOut,
  TestConnectionOut as GenTestConnectionOut,
} from "@/lib/api/types.gen";

// ---------- client configuration ----------

function baseUrl(): string {
  if (typeof window === "undefined") {
    return process.env.NEXT_PUBLIC_API_URL ?? "http://backend:8000";
  }
  return process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";
}

// Configure once at module load. `credentials: "include"` is the
// browser-side HttpOnly-cookie-attacher; server-side calls forward the
// cookie via explicit `headers` per call.
client.setConfig({
  baseUrl: baseUrl(),
  credentials: "include",
});

// ---------- error handling ----------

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

type SdkResult<T> = {
  data?: T | undefined;
  error?: unknown;
  response?: Response;
};

type ErrorEnvelope = {
  detail?: { code?: string; message?: string } | string;
};

function toApiError(res: SdkResult<unknown>): ApiError {
  const status = res.response?.status ?? 0;
  const envelope = res.error as ErrorEnvelope | undefined;
  let code = "UNKNOWN";
  let message = res.response?.statusText ?? "Request failed";
  if (envelope && typeof envelope === "object" && envelope.detail) {
    if (typeof envelope.detail === "string") {
      message = envelope.detail;
    } else {
      code = envelope.detail.code ?? code;
      message = envelope.detail.message ?? message;
    }
  }
  return new ApiError(status, code, message);
}

async function unwrap<T>(promise: Promise<SdkResult<T>>): Promise<T> {
  let res: SdkResult<T>;
  try {
    res = await promise;
  } catch (err) {
    throw new ApiError(
      0,
      "NETWORK_ERROR",
      err instanceof Error ? err.message : "network call failed",
    );
  }
  if (res.error !== undefined && res.error !== null) {
    throw toApiError(res);
  }
  return res.data as T;
}

function cookieHeaders(
  cookieHeader?: string | undefined,
): Record<string, string> | undefined {
  return cookieHeader ? { cookie: cookieHeader } : undefined;
}

// ---------- auth ----------

export type MeOut = GenMeOut;

export async function login(input: GenLoginIn): Promise<GenLoginOut> {
  return unwrap(sdk.loginAuthLoginPost({ body: input }));
}

export async function logout(): Promise<GenLogoutOut> {
  return unwrap(sdk.logoutAuthLogoutPost());
}

export async function getMe(cookieHeader?: string): Promise<MeOut> {
  return unwrap(sdk.meMeGet({ headers: cookieHeaders(cookieHeader) }));
}

export async function changePassword(
  input: GenChangePasswordIn,
): Promise<{ ok?: boolean }> {
  return unwrap(sdk.changePasswordMeChangePasswordPost({ body: input }));
}

// ---------- clusters ----------

export type ClusterTier = "dev" | "staging" | "prod" | "other";
export type ClusterOut = GenClusterOut;
export type ClusterListOut = GenClusterListOut;
export type ClusterCreateIn = GenClusterCreateIn;
export type ClusterUpdateIn = GenClusterUpdateIn;
export type CheckOut = GenCheckOut;
export type TestConnectionOut = GenTestConnectionOut;

export async function listClusters(cookieHeader?: string): Promise<ClusterListOut> {
  return unwrap(
    sdk.listClustersClustersGet({ headers: cookieHeaders(cookieHeader) }),
  );
}

export async function getCluster(
  id: string,
  cookieHeader?: string,
): Promise<ClusterOut> {
  return unwrap(
    sdk.getClusterClustersClusterIdGet({
      path: { cluster_id: id },
      headers: cookieHeaders(cookieHeader),
    }),
  );
}

export async function createCluster(input: ClusterCreateIn): Promise<ClusterOut> {
  return unwrap(sdk.createClusterClustersPost({ body: input }));
}

export async function updateCluster(
  id: string,
  input: ClusterUpdateIn,
): Promise<ClusterOut> {
  return unwrap(
    sdk.updateClusterClustersClusterIdPatch({
      path: { cluster_id: id },
      body: input,
    }),
  );
}

export async function deleteCluster(id: string): Promise<ClusterOut> {
  return unwrap(
    sdk.deleteClusterClustersClusterIdDelete({ path: { cluster_id: id } }),
  );
}

export async function testConnection(id: string): Promise<TestConnectionOut> {
  return unwrap(
    sdk.testConnectionClustersClusterIdTestConnectionPost({
      path: { cluster_id: id },
    }),
  );
}

// ---------- queries ----------

export type QueryColumn = GenQueryColumn;
export type QueryOut = GenQueryOut;

export async function runQuery(
  clusterId: string,
  sql: string,
): Promise<QueryOut> {
  const body: GenQueryIn = { sql };
  return unwrap(
    sdk.runQueryClustersClusterIdQueryPost({
      path: { cluster_id: clusterId },
      body,
    }),
  );
}

// ---------- query history ----------

export type QueryRunStatus = "executed" | "rejected" | "failed";
export type QueryRunOut = GenQueryRunOut;
export type QueryRunsOut = GenQueryRunsOut;

export async function listQueries(
  opts: {
    clusterId?: string | undefined;
    limit?: number | undefined;
    offset?: number | undefined;
    cookieHeader?: string | undefined;
  } = {},
): Promise<QueryRunsOut> {
  const query: Record<string, string | number> = {};
  if (opts.clusterId) query.cluster_id = opts.clusterId;
  if (opts.limit !== undefined) query.limit = opts.limit;
  if (opts.offset !== undefined) query.offset = opts.offset;
  return unwrap(
    sdk.listQueriesQueriesGet({
      query,
      headers: cookieHeaders(opts.cookieHeader),
    }),
  );
}

// ---------- schema browser ----------

export type DatabaseOut = GenDatabaseOut;
export type DatabasesOut = GenDatabasesOut;
export type TableSummaryOut = GenTableSummaryOut;
export type TablesOut = GenTablesOut;
export type SchemaColumnOut = GenSchemaColumn;
export type TableDetailOut = GenTableDetailOut;

export async function listDatabases(
  clusterId: string,
  cookieHeader?: string,
): Promise<DatabasesOut> {
  return unwrap(
    sdk.listDatabasesClustersClusterIdDatabasesGet({
      path: { cluster_id: clusterId },
      headers: cookieHeaders(cookieHeader),
    }),
  );
}

export async function listTables(
  clusterId: string,
  db: string,
  cookieHeader?: string,
): Promise<TablesOut> {
  return unwrap(
    sdk.listTablesClustersClusterIdDatabasesDbTablesGet({
      path: { cluster_id: clusterId, db },
      headers: cookieHeaders(cookieHeader),
    }),
  );
}

export async function getTable(
  clusterId: string,
  db: string,
  table: string,
  cookieHeader?: string,
): Promise<TableDetailOut> {
  return unwrap(
    sdk.getTableClustersClusterIdDatabasesDbTablesTableGet({
      path: { cluster_id: clusterId, db, table },
      headers: cookieHeaders(cookieHeader),
    }),
  );
}

// ---------- fleet ----------

export type FleetStatus = "healthy" | "degraded" | "down";
export type FleetChecks = GenFleetChecks;
export type FleetClusterOut = GenFleetClusterOut;
export type FleetOut = GenFleetOut;
export type FleetRecentChange = GenFleetRecentChange;
export type FleetRollups = GenFleetRollups;

export async function getFleet(cookieHeader?: string): Promise<FleetOut> {
  return unwrap(
    sdk.fleetFleetGet({ headers: cookieHeaders(cookieHeader) }),
  );
}

// ---------- cluster overview (L2) ----------

export type NodeRow = GenNodeRow;
export type ReplicationSummary = GenReplicationSummary;
export type ProcessRow = GenProcessRow;
export type ResourcesSummary = GenResourcesSummary;
export type OverviewOut = GenOverviewOut;

export async function getClusterOverview(
  clusterId: string,
  cookieHeader?: string,
): Promise<OverviewOut> {
  return unwrap(
    sdk.clusterOverviewClustersClusterIdOverviewGet({
      path: { cluster_id: clusterId },
      headers: cookieHeaders(cookieHeader),
    }),
  );
}

// ---------- node detail (L3) ----------

export type MergeRow = GenMergeRow;
export type ReplicationQueueRow = GenReplicationQueueRow;
export type ErrorRow = GenErrorRow;
export type NodeMetrics = GenNodeMetrics;
export type NodeDetailOut = GenNodeDetailOut;

export async function getNodeDetail(
  clusterId: string,
  host: string,
  cookieHeader?: string,
): Promise<NodeDetailOut> {
  return unwrap(
    sdk.nodeDetailClustersClusterIdNodesHostGet({
      path: { cluster_id: clusterId, host },
      headers: cookieHeaders(cookieHeader),
    }),
  );
}
