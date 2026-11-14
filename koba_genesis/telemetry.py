"""KobaCore telemetry transport for public-visibility GENESIS events.

The simulation writes one atomic JSON batch per publish into an inbox.  The
companion Oxide plugin (``plugin/KobaGenesisBridge.cs``) claims those files,
calls ``KobaCore.PublishLiveEvent`` and archives them.  A file drop is used
because a game server may run behind NAT and already shares a data directory
with the operator tooling.
"""

from __future__ import annotations

import json
import os
import re
import time
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any


@dataclass(slots=True)
class KobaCoreReceipt:
    ok: bool
    batch_id: str
    path: str
    events: int
    dropped: int = 0

    def as_dict(self) -> dict[str, Any]:
        return {
            "ok": self.ok,
            "batch_id": self.batch_id,
            "path": self.path,
            "events": self.events,
            "dropped": self.dropped,
        }


def event_name(source_kind: str) -> str:
    """Return the stable KobaCore event name for a simulation event kind."""
    cleaned = re.sub(r"[^A-Z0-9]+", "_", source_kind.upper()).strip("_")
    return f"GENESIS_{cleaned or 'EVENT'}"


LEGACY_EVENT_PREFIXES = ("KOBA_ETERNAL_", "KOBA_GENESIS_")
PRIMARY_EVENT_PREFIX = "GENESIS_"


def event_aliases(source_kind: str) -> list[str]:
    """Return legacy names that consumers may still use for this event."""
    canonical = event_name(source_kind)
    suffix = canonical[len(PRIMARY_EVENT_PREFIX) :]
    return [f"{prefix}{suffix}" for prefix in LEGACY_EVENT_PREFIXES]


def canonical_event_name(value: str) -> str:
    """Normalize a legacy event name to the current GENESIS prefix."""
    for prefix in LEGACY_EVENT_PREFIXES:
        if value.startswith(prefix):
            return f"{PRIMARY_EVENT_PREFIX}{value[len(prefix) :]}"
    return value


def build_batch(
    snapshot: dict[str, Any],
    events: list[dict[str, Any]],
    *,
    namespace: str = "koba_genesis",
    max_events: int = 500,
    published_at: str | None = None,
) -> dict[str, Any]:
    public = [event for event in events if event.get("visibility") == "public"]
    selected = public[: max(1, int(max_events))]
    dropped = max(0, len(public) - len(selected))
    tick = int(snapshot.get("generated_tick", 0))
    published = published_at or datetime.now(UTC).isoformat()
    batch_id = f"{tick:08d}-{time.time_ns()}"
    return {
        "schema_version": 1,
        "source": "koba_genesis",
        "namespace": namespace,
        "batch_id": batch_id,
        "published_at": published,
        "snapshot": {
            "tick": tick,
            "servers": len(snapshot.get("servers", [])),
            "players": len(snapshot.get("players", [])),
            "online_ai": sum(int(server.get("online_ai", 0)) for server in snapshot.get("servers", [])),
            "society": snapshot.get("society", {}),
        },
        "events": [
            {
                "event": event_name(str(event.get("source_kind") or event.get("kind") or "event")),
                "event_aliases": event_aliases(
                    str(event.get("source_kind") or event.get("kind") or "event")
                ),
                "event_type": str(event.get("source_kind") or event.get("kind") or "event"),
                "tick": int(event.get("tick", tick)),
                "actor": str(event.get("actor", "")),
                "target": str(event.get("target", "")),
                "server_id": str(event.get("server_id", "")),
                "zone_id": str(event.get("zone_id", "")),
                "payload": event.get("payload") or {},
                "visibility": "public",
            }
            for event in selected
        ],
        "dropped_events": dropped,
    }


@dataclass(slots=True)
class KobaCoreTelemetrySink:
    """Write public-visibility telemetry batches for the KobaCore Oxide bridge."""

    inbox: Path
    namespace: str = "koba_genesis"
    max_events: int = 500
    max_batches: int = 200

    def publish(
        self,
        snapshot: dict[str, Any],
        events: list[dict[str, Any]],
        *,
        published_at: str | None = None,
    ) -> KobaCoreReceipt:
        batch = build_batch(
            snapshot,
            events,
            namespace=self.namespace,
            max_events=self.max_events,
            published_at=published_at,
        )
        self.inbox.mkdir(parents=True, exist_ok=True)
        target = self.inbox / f"batch-{batch['batch_id']}.json"
        temporary = target.with_suffix(".json.tmp")
        temporary.write_text(json.dumps(batch, indent=2, sort_keys=True), encoding="utf-8")
        os.replace(temporary, target)
        if self.max_batches > 0:
            batches = sorted(self.inbox.glob("batch-*.json"))
            for stale in batches[: -self.max_batches]:
                stale.unlink(missing_ok=True)
        return KobaCoreReceipt(
            ok=True,
            batch_id=str(batch["batch_id"]),
            path=str(target),
            events=len(batch["events"]),
            dropped=int(batch["dropped_events"]),
        )
