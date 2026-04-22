# syntax=docker/dockerfile:1.7

# -------- Stage 1: builder --------
FROM python:3.12-slim AS builder

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_LINK_MODE=copy \
    UV_PROJECT_ENVIRONMENT=/app/.venv

# Install uv (static binary via the official installer's published image).
COPY --from=ghcr.io/astral-sh/uv:0.9.0 /uv /uvx /usr/local/bin/

WORKDIR /app

# Install dependencies first for a cacheable layer.
# `uv.lock` is optional in slice 0 (it's generated on first `uv sync`); once committed,
# `--frozen` will pin builds. The fallback keeps the build working until the lock exists.
COPY pyproject.toml ./
COPY uv.lock* ./
RUN --mount=type=cache,target=/root/.cache/uv \
    if [ -f uv.lock ]; then \
        uv sync --frozen --no-install-project --no-dev; \
    else \
        uv sync --no-install-project --no-dev; \
    fi

# Copy source and install the project itself.
# README.md is required by hatchling because pyproject.toml declares `readme = "README.md"`.
COPY README.md ./
COPY src ./src
COPY alembic.ini ./alembic.ini
COPY alembic ./alembic
RUN --mount=type=cache,target=/root/.cache/uv \
    if [ -f uv.lock ]; then \
        uv sync --frozen --no-dev; \
    else \
        uv sync --no-dev; \
    fi


# -------- Stage 2: runtime --------
FROM python:3.12-slim AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PATH="/app/.venv/bin:${PATH}"

WORKDIR /app

# Copy the built venv and source.
COPY --from=builder /app/.venv /app/.venv
COPY --from=builder /app/src /app/src
COPY --from=builder /app/alembic /app/alembic
COPY --from=builder /app/alembic.ini /app/alembic.ini

# The src layout means the venv has `hoiho` installed; set PYTHONPATH as a belt-and-braces
# fallback for tools that don't use the venv's site-packages directly (e.g. alembic scripts
# expecting `prepend_sys_path = .`).
ENV PYTHONPATH=/app/src

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=3s --start-period=10s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8000/healthz').read()" || exit 1

# Entrypoint: run migrations (unless skipped) then start uvicorn.
CMD ["/bin/sh", "-c", "if [ \"${HOIHO_SKIP_MIGRATIONS:-false}\" != \"true\" ]; then alembic upgrade head; fi && exec uvicorn hoiho.main:app --host 0.0.0.0 --port 8000"]
