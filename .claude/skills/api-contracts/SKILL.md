---
name: api-contracts
description: Use when changing any FastAPI route signature, Pydantic request/response model, or frontend code that talks to the backend. Covers the OpenAPI → `@hey-api/openapi-ts` generated TS client pipeline that keeps backend and frontend types in lockstep, plus versioning conventions and the pre-merge checklist for a contract change.
---

# API contracts

The backend is the source of truth for API shape. The frontend consumes a **generated** TypeScript client. Changes to types flow in one direction: FastAPI → OpenAPI → TS.

## Pipeline

```
Pydantic models + FastAPI routes
         │
         ▼
  /openapi.json  (auto, at runtime)
         │
         │  @hey-api/openapi-ts  (dev-time codegen)
         ▼
frontend/src/lib/api/   (checked-in generated client — classes + fetch methods)
```

- Backend serves `/openapi.json` (FastAPI free).
- At dev time or in CI, `pnpm run generate-api` regenerates `frontend/src/lib/api/`.
- The generated directory **is** committed. CI verifies it's in sync.
- Rationale for tool choice: ADR-0004.

## Conventions

### Pydantic models

- Request: `<Thing>In`. Response: `<Thing>Out` (or just the noun).
- Every field: `Field(..., description="…")` — descriptions flow into TS JSDoc.
- `model_config = ConfigDict(extra="forbid")` on request models. Unknown fields → 422.
- Precise types: `Annotated[int, Field(ge=…, le=…)]`.

### Route signatures

- Every route declares `response_model=`. Drives generated client return types.
- All params typed. No `**kwargs`.
- Error responses documented via `responses={…}` where shape matters:

```python
from fastapi import status

@router.get(
    "/clusters/{cluster_id}/databases",
    response_model=DatabaseList,
    responses={
        status.HTTP_404_NOT_FOUND: {"description": "cluster not found"},
        status.HTTP_400_BAD_REQUEST: {"description": "invalid cluster id"},
    },
)
async def list_databases(...): ...
```

### Errors

One consistent envelope. FastAPI's default is `{"detail": …}` — keep it. Enrich `detail` with a `code` for frontend branching:

```python
raise HTTPException(
    status_code=400,
    detail={"code": "NOT_READ_ONLY", "message": "Only SELECT statements are permitted."},
)
```

Frontend narrows on `code`, not the human message.

## Versioning

- Internal API, single deployment. No `/v1` prefix in v1.
- **Breaking changes** are allowed but coordinated: update backend + regenerate client + update every caller in the same change.
- **Additive changes** (new fields, new endpoints) are free.
- Removing or renaming a field IS a breaking change. Verify with `Grep` before the diff lands.

## Generating the client (`@hey-api/openapi-ts`)

Config lives at `frontend/openapi-ts.config.ts`:

```ts
import { defineConfig } from "@hey-api/openapi-ts";

export default defineConfig({
  input: "http://localhost:8000/openapi.json",
  output: "src/lib/api",
  // fetch-based client by default
});
```

Dev dependency (pin exact — breaking changes in hey-api can force regen churn):

```bash
pnpm --filter frontend add -D -E @hey-api/openapi-ts
```

Regen command in `frontend/package.json`:

```json
{
  "scripts": {
    "generate-api": "openapi-ts"
  }
}
```

Usage:

```bash
# Backend must be running at localhost:8000 first
pnpm --filter frontend run generate-api
```

CI step: regenerate and fail if `frontend/src/lib/api/` drifts. That's what keeps the generated file honest.

## Using the generated client

The generated client exposes typed methods (function per operation), input params as typed objects, and discriminated response types:

```tsx
// Server Component
import { getClusterDatabases } from "@/lib/api";

export default async function Page({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  const data = await getClusterDatabases({ path: { id } });  // typed
  return <DatabaseList databases={data.databases} />;
}
```

```tsx
// Client Component with TanStack Query
"use client";
import { useQuery } from "@tanstack/react-query";
import { getFleetSummary } from "@/lib/api";

export function FleetTable() {
  const { data } = useQuery({
    queryKey: ["fleet"],
    queryFn: () => getFleetSummary(),
    refetchInterval: 10_000,
  });
  // ...
}
```

## When to hand-write a request function

Almost never. One exception: server-sent events or streaming endpoints that hey-api doesn't model well — put those in `frontend/src/lib/streaming.ts` by hand with explicit types.

## Checklist for a contract change

- [ ] Update Pydantic model(s).
- [ ] Update FastAPI route(s).
- [ ] `uv run pytest backend/tests/api` — passes (or updated).
- [ ] Regenerate `frontend/src/lib/api/` with the backend running at :8000.
- [ ] Update every frontend caller (TS tells you where).
- [ ] `pnpm --filter frontend exec tsc --noEmit` clean.
- [ ] User-facing surface change? Note it in `docs/journal.md`.
