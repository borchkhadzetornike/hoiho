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
