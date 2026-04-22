---
name: testing
description: Use when writing, reviewing, or running tests in hoiho — backend (pytest + pytest-asyncio, httpx, testcontainers for Postgres AND ClickHouse) or frontend (Vitest, React Testing Library, Playwright). Load before adding any new test. Core principle: test behaviour, not implementation. Don't mock what you can run for real.
---

# Testing

The cost of a bad test is higher than of no test. A bad test locks in implementation details and breaks on every refactor. A good test describes behaviour and catches regressions.

## Core principle

> Test behaviour, not implementation.

- **Behaviour:** "When I POST a query with `UPDATE`, I get a 400 with code `NOT_READ_ONLY`."
- **Implementation:** "`parse_query()` calls `_check_top_level_keyword()` which calls `_normalize()`."

Prefer the first. Survives refactors.

## Backend: pytest

### Layout

```
backend/tests/
├── conftest.py               # shared fixtures (settings, ASGI client, PG container, CH container)
├── unit/                     # pure functions, no I/O
├── api/                      # ASGI tests via httpx.AsyncClient
├── db/                       # ORM / migration tests against a real Postgres container
└── integration/              # real ClickHouse via testcontainers
```

### API tests — no running server

```python
import pytest
from httpx import AsyncClient, ASGITransport
from hoiho.main import app


@pytest.fixture
async def client():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as c:
        yield c


async def test_login_wrong_password_is_rate_limited(client):
    for _ in range(5):
        r = await client.post("/auth/login", json={"email": "x@y", "password": "wrong-password"})
        assert r.status_code == 401
    r = await client.post("/auth/login", json={"email": "x@y", "password": "wrong-password"})
    assert r.status_code == 429
```

No uvicorn, no real sockets. `pytest-asyncio` with `asyncio_mode = "auto"` — no decorations needed.

### Postgres — real, via testcontainers

Don't mock our own DB. Session-scoped fixture brings up Postgres once and runs migrations:

```python
from testcontainers.postgres import PostgresContainer
from alembic.config import Config
from alembic import command
from sqlalchemy.ext.asyncio import create_async_engine


@pytest.fixture(scope="session")
def postgres_url():
    with PostgresContainer("postgres:16-alpine") as pg:
        # testcontainers exposes a sync URL; convert to SQLA 2.0 async psycopg 3 form
        raw = pg.get_connection_url()
        async_url = raw.replace("postgresql+psycopg2://", "postgresql+psycopg://")
        # run migrations once
        cfg = Config("alembic.ini")
        cfg.set_main_option("sqlalchemy.url", async_url)
        command.upgrade(cfg, "head")
        yield async_url


@pytest.fixture
async def db_session(postgres_url, monkeypatch):
    monkeypatch.setenv("HOIHO_DATABASE_URL", postgres_url)
    # ... yield an AsyncSession bound to a per-test transaction (rolled back at end)
```

Per-test isolation via a transaction that's rolled back at teardown — faster than truncating tables.

### ClickHouse — real, via testcontainers

```python
from testcontainers.clickhouse import ClickHouseContainer


@pytest.fixture(scope="session")
def clickhouse():
    with ClickHouseContainer("clickhouse/clickhouse-server:26.3") as ch:
        # seed via init SQL or client.command after start;
        # provision two users for slice 5: hoiho_ro (SELECT only) and hoiho_rw (with INSERT).
        yield ch
```

- Session-scoped — boot is expensive.
- Integration tests requiring Docker may be skipped locally if Docker isn't running; CI has it.

### What to mock (and what not to)

- **Mock:** external HTTP (e.g. future OIDC IdP), anything hitting the public internet, anything with real side effects outside the test's scope.
- **Do not mock:** Postgres (testcontainers), ClickHouse (testcontainers), FastAPI internals, argon2, Fernet, your own code.

### Async gotchas

- Every async test is `async def`.
- `httpx.AsyncClient` with `ASGITransport`, not FastAPI's sync `TestClient`.
- `expire_on_commit=False` on the session factory — without it, attribute access after commit triggers implicit I/O, which can deadlock in async tests.

## Special cases worth flagging now

### `must_change_password` persistence (slice 2)

- Write a test that sets `must_change_password=true`, creates a session, then simulates a "crashed" client (just drop the client without calling change-password). Re-login and assert the flag is still true, and that the change-password endpoint is the only non-logout route the user can hit successfully.
- Why: a happy-path test that just *tests the change flow* won't catch a bug where the flag is cleared on login success.

### "Test connection" grant audit (slice 5)

- Two users in the testcontainer ClickHouse: `hoiho_ro` (`GRANT SELECT ON *.* TO hoiho_ro`) and `hoiho_rw` (same plus `GRANT INSERT ON default.* TO hoiho_rw`).
- Assert: connecting as `hoiho_ro` passes all three checks (TCP, auth, grant-audit).
- Assert: connecting as `hoiho_rw` passes TCP + auth but the grant-audit check returns a failure listing the `INSERT` grant specifically.

### Fleet-aggregator timeouts (slice 6)

- Spin up a real cluster + a bogus host (`host.invalid` with a low `connect_timeout`).
- Assert: aggregator returns 200 with the real cluster as healthy and the bogus one as `down`/`degraded` — **never a 5xx**, never an unhandled exception.
- Cover: per-cluster timeout configurable via `HOIHO_FLEET_CLUSTER_TIMEOUT_SECS`, default 2.

### Encryption round-trip (slice 4)

- Fernet round-trip: encrypt a cluster `ro_password`, persist, read back, decrypt, assert equality.
- Change the key, assert that decryption with the old key fails and the app refuses to start rather than silently corrupting.

## Frontend: Vitest + RTL

### Layout

- `vitest.config.ts` at `frontend/`.
- Colocated `*.test.tsx` next to the component; `__tests__/` at `frontend/src/__tests__/` for shared utilities.

### What to test

- **Components:** render + assert visible behaviour. User types → request fires. API errors → visible message.
- **Hooks:** only if non-trivial. Don't test hooks that wrap a single `useQuery`.
- **Pure utilities:** input → output.

### RTL rules

- Query by role/label/text — `getByRole("button", { name: /run/i })`. Not by class name. Not by `data-testid` unless nothing else works.
- `userEvent` > `fireEvent`.
- No `waitFor` of implementation details — wait for visible outcomes.

```tsx
test("login form rejects passwords under 12 chars client-side", async () => {
  const user = userEvent.setup();
  render(<LoginForm />);
  await user.type(screen.getByLabelText(/email/i), "admin@example.com");
  await user.type(screen.getByLabelText(/password/i), "tooshort");
  await user.click(screen.getByRole("button", { name: /sign in/i }));
  expect(screen.getByText(/at least 12 characters/i)).toBeInTheDocument();
});
```

### E2E: Playwright

- One project, Chromium only on CI.
- Golden-path flows only. The brief's end-to-end flow is the E2E north star — slice 9 wires it up.
- Seed state via the API in `beforeEach`, not by clicking through the UI.

## What we do NOT do

- **Snapshot tests for logic.** Snapshots are fine for small stable visual components. Not a substitute for real assertions.
- **Testing internal function names.** Breaks on refactor.
- **`expect(true).toBe(true)` placeholders.**
- **Heavy self-mocking.** If you're mocking three of your own modules to test a fourth, the fourth is doing too much.

## When the task is a bug fix

1. Reproduce: failing test encoding the bug.
2. Fix.
3. Confirm the test passes.

No fix lands without a regression test.
