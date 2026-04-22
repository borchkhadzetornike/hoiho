"""Application settings.

Pydantic v2 BaseSettings with env prefix ``HOIHO_``. Each variable is documented
in ``skills/devops-deploy``. Use ``get_settings()`` to fetch a cached instance.
"""

from __future__ import annotations

from functools import lru_cache
from typing import Annotated

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime configuration sourced from the environment."""

    model_config = SettingsConfigDict(
        env_prefix="HOIHO_",
        env_file=None,
        case_sensitive=False,
        extra="ignore",
    )

    # --- Required ---------------------------------------------------------

    database_url: str = Field(
        ...,
        description="Postgres DSN, e.g. postgresql+psycopg://user:pass@host:5432/db",
    )
    secret_key: str = Field(
        ...,
        description="Session cookie signing key (32+ bytes base64).",
    )
    db_encryption_key: str = Field(
        ...,
        description="Fernet key used to encrypt cluster ro_password at rest.",
    )
    initial_superuser_email: str = Field(
        ...,
        description="Seeded on startup if no superuser exists.",
    )
    initial_superuser_password: str = Field(
        ...,
        min_length=12,
        description="Seeded password; user is forced to change on first login.",
    )
    # ``NoDecode`` prevents pydantic-settings from JSON-decoding the raw env
    # value (which it would otherwise do for any ``list[str]`` field) — our
    # validator below splits a comma-separated string instead. Regression pin
    # lives in ``tests/test_config.py``.
    allowed_origins: Annotated[list[str], NoDecode] = Field(
        ...,
        description="CORS allowlist, comma-separated in env.",
    )

    # --- Optional with sensible defaults ---------------------------------

    cookie_secure: bool = Field(
        default=True,
        description="Secure flag on the session cookie. Disable only for local HTTP dev.",
    )
    login_rate_limit: str = Field(
        default="5/15minutes",
        description="slowapi rule string for the login endpoint.",
    )
    fleet_cluster_timeout_secs: int = Field(
        default=2,
        description="Per-cluster timeout (seconds) when fanning out the fleet summary.",
    )
    max_query_runtime: int = Field(
        default=30,
        description="ClickHouse max_execution_time in seconds for user queries.",
    )
    skip_migrations: bool = Field(
        default=False,
        description="Skip `alembic upgrade head` on container start when true.",
    )
    log_level: str = Field(
        default="INFO",
        description="Python logging level, e.g. DEBUG / INFO / WARNING.",
    )

    @field_validator("allowed_origins", mode="before")
    @classmethod
    def _parse_origins(cls, value: object) -> object:
        """Allow a comma-separated env string or an explicit list."""
        if isinstance(value, str):
            return [item.strip() for item in value.split(",") if item.strip()]
        return value


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return a cached :class:`Settings` instance."""
    return Settings()  # type: ignore[call-arg]
