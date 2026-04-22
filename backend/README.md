# hoiho backend

FastAPI + SQLAlchemy 2.0 async + psycopg 3 + Alembic. Managed with `uv`.

Slice 0 scaffold — see `docs/status.md` at the repo root for current state.

## Local dev

```bash
uv sync
uv run uvicorn hoiho.main:app --reload
```

## Migrations

```bash
uv run alembic upgrade head
uv run alembic revision --autogenerate -m "short message"
```

## Tests

```bash
uv run pytest
```
