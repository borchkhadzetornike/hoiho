"""Alembic async env — reads ``HOIHO_DATABASE_URL`` at boot.

Based on the stock ``alembic init -t async`` template, adapted per ADR-0003 and
``skills/python-backend`` § "Alembic (async)".
"""

from __future__ import annotations

import asyncio
import os
from logging.config import fileConfig
from typing import cast

from alembic import context
from sqlalchemy import Connection, pool
from sqlalchemy.ext.asyncio import async_engine_from_config

from hoiho.db.base import Base
import hoiho.db.models  # noqa: F401 — ensure models are registered on metadata

config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

# Pull the DSN from the environment — never hardcoded in alembic.ini.
database_url = os.environ.get("HOIHO_DATABASE_URL")
if not database_url:
    raise RuntimeError(
        "HOIHO_DATABASE_URL must be set for Alembic to run. "
        "Example: postgresql+psycopg://hoiho:hoiho@localhost:5432/hoiho"
    )
config.set_main_option("sqlalchemy.url", database_url)

target_metadata = Base.metadata


def do_run_migrations(connection: Connection) -> None:
    """Configure the context against an open connection and run."""
    context.configure(
        connection=connection,
        target_metadata=target_metadata,
        compare_type=True,
    )
    with context.begin_transaction():
        context.run_migrations()


async def run_async_migrations() -> None:
    """Build an async engine, run migrations, dispose."""
    section = config.get_section(config.config_ini_section) or {}
    connectable = async_engine_from_config(
        cast(dict[str, str], section),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )
    async with connectable.connect() as connection:
        await connection.run_sync(do_run_migrations)
    await connectable.dispose()


def run_migrations_offline() -> None:
    """Run migrations without a DB connection (emit SQL to stdout)."""
    context.configure(
        url=config.get_main_option("sqlalchemy.url"),
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True,
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    """Run migrations against a live async DB."""
    asyncio.run(run_async_migrations())


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
