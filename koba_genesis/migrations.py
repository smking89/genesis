"""Versioned state migration entry points.

The simulator writes a schema version with every state file.  Old versions are
migrated in memory before the typed decoder sees them; an unknown version is a
hard failure rather than a best-effort load.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

CURRENT_STATE_SCHEMA_VERSION = 1
Migration = Callable[[dict[str, Any]], dict[str, Any]]


def _migrate_unversioned(payload: dict[str, Any]) -> dict[str, Any]:
    migrated = dict(payload)
    migrated["schema_version"] = 1
    migrated.setdefault("tick_number", 0)
    migrated.setdefault("identities", {})
    migrated.setdefault("states", {})
    return migrated


MIGRATIONS: dict[int, Migration] = {0: _migrate_unversioned}


def migrate_state(payload: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(payload, dict):
        raise ValueError("state root must be an object")
    try:
        version = int(payload.get("schema_version", 0))
    except (TypeError, ValueError) as exc:
        raise ValueError("state schema_version must be an integer") from exc
    if version > CURRENT_STATE_SCHEMA_VERSION:
        raise ValueError(
            f"unsupported KOBA GENESIS state schema {version}; "
            f"latest is {CURRENT_STATE_SCHEMA_VERSION}"
        )
    migrated = dict(payload)
    while version < CURRENT_STATE_SCHEMA_VERSION:
        migration = MIGRATIONS.get(version)
        if migration is None:
            raise ValueError(f"no migration from state schema {version}")
        migrated = migration(migrated)
        version = int(migrated["schema_version"])
    return migrated
