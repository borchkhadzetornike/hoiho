"""ORM models.

Intentionally empty for slice 0. The real tables (``users``, ``sessions``,
``clusters``, ``audit_log``) land in slice 2 with the first Alembic migration.

Alembic's ``env.py`` still imports this module so that any models added later
are registered on ``Base.metadata`` the moment they exist.
"""

from __future__ import annotations

# No models yet — see module docstring.
