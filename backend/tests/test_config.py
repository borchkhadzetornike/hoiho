"""Tests for the Settings loader — especially HOIHO_ALLOWED_ORIGINS parsing.

The ``NoDecode`` annotation on ``Settings.allowed_origins`` prevents
pydantic-settings from JSON-decoding the raw env value before our
comma-split validator runs. These tests pin that behaviour so a future
refactor can't silently re-break it. See also the inline comment in
``hoiho/config.py``.
"""

from __future__ import annotations

import pytest

from hoiho.config import Settings


def _build_settings(monkeypatch: pytest.MonkeyPatch, origins_value: str) -> Settings:
    """Instantiate a fresh ``Settings()`` with a controlled env.

    All required variables are set via ``monkeypatch.setenv`` so each test is
    isolated — pytest reverts the env to its pre-test state on teardown. The
    ``lru_cache`` on ``get_settings()`` is untouched because we construct
    ``Settings()`` directly.
    """
    monkeypatch.setenv("HOIHO_DATABASE_URL", "postgresql+psycopg://x:x@h:5432/d")
    monkeypatch.setenv("HOIHO_SECRET_KEY", "test-secret-key-not-for-production")
    monkeypatch.setenv("HOIHO_DB_ENCRYPTION_KEY", "test-db-encryption-key")
    monkeypatch.setenv("HOIHO_INITIAL_SUPERUSER_EMAIL", "admin@example.test")
    monkeypatch.setenv("HOIHO_INITIAL_SUPERUSER_PASSWORD", "test-password-1234")
    monkeypatch.setenv("HOIHO_ALLOWED_ORIGINS", origins_value)
    return Settings()  # type: ignore[call-arg]


def test_allowed_origins_parses_comma_separated(monkeypatch: pytest.MonkeyPatch) -> None:
    """Two origins, comma-separated, split into a list of two."""
    settings = _build_settings(monkeypatch, "http://a,http://b")
    assert settings.allowed_origins == ["http://a", "http://b"]


def test_allowed_origins_single_value_regression(monkeypatch: pytest.MonkeyPatch) -> None:
    """Regression: a single origin (no comma) must parse to a one-element list.

    Earlier, ``list[str]`` fields in pydantic-settings triggered JSON-decoding
    of the raw env string, so a value like ``http://localhost:3000`` (not
    valid JSON) raised ``SettingsError`` at ``Settings()`` construction.
    ``NoDecode`` on the field prevents that. Removing ``NoDecode`` (or a
    behaviour change in a future pydantic-settings major) will fail this
    test immediately.
    """
    settings = _build_settings(monkeypatch, "http://localhost:3000")
    assert settings.allowed_origins == ["http://localhost:3000"]
