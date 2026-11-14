"""Executable adapter-contract checks and a tiny mock bridge.

These checks are intentionally dependency-free so a third-party adapter can run
them before connecting to a live server.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

SNAPSHOT_SCHEMA_VERSION = 1
EVENT_SCHEMA_VERSION = 1
ACTION_KINDS = {
    "base_upgrade_chosen",
    "base_expansion_chosen",
    "craft_decided",
    "gear_crafted",
}
REQUIRED_SNAPSHOT_KEYS = {"schema_version", "generated_tick", "servers", "players"}
REQUIRED_PLAYER_KEYS = {
    "ai_player_id",
    "server_id",
    "status",
    "declared_ai",
    "base_position",
}


def validate_event(event: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    if not isinstance(event, dict):
        return ["event must be an object"]
    if not isinstance(event.get("kind"), str) or not event["kind"]:
        errors.append("event.kind must be a non-empty string")
    if not isinstance(event.get("tick"), int):
        errors.append("event.tick must be an integer")
    if "payload" in event and not isinstance(event["payload"], dict):
        errors.append("event.payload must be an object")
    if event.get("kind") in ACTION_KINDS:
        if not event.get("command_id"):
            errors.append("action event needs command_id")
        payload = event.get("payload") or {}
        if not payload.get("ai_id") and not event.get("actor"):
            errors.append("action event needs ai_id or actor")
        if not payload.get("costs"):
            errors.append("action event needs deducted costs")
        if event.get("payload", {}).get("declared_ai") is not True:
            errors.append("action event must declare declared_ai=true")
    if event.get("auth") is not None:
        auth = event["auth"]
        if not isinstance(auth, dict):
            errors.append("event.auth must be an object")
        else:
            for key in ("version", "issued_at", "expires_at", "nonce", "signature"):
                if key not in auth:
                    errors.append(f"event.auth missing {key}")
    return errors


def validate_snapshot(snapshot: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    if not isinstance(snapshot, dict):
        return ["snapshot must be an object"]
    missing = REQUIRED_SNAPSHOT_KEYS.difference(snapshot)
    if missing:
        errors.append(f"snapshot missing {sorted(missing)}")
    if snapshot.get("schema_version") != SNAPSHOT_SCHEMA_VERSION:
        errors.append(f"snapshot schema_version must be {SNAPSHOT_SCHEMA_VERSION}")
    if not isinstance(snapshot.get("players"), list):
        errors.append("snapshot.players must be an array")
    else:
        for index, player in enumerate(snapshot["players"]):
            if not isinstance(player, dict):
                errors.append(f"player[{index}] must be an object")
                continue
            missing = REQUIRED_PLAYER_KEYS.difference(player)
            if missing:
                errors.append(f"player[{index}] missing {sorted(missing)}")
    if not isinstance(snapshot.get("servers"), list):
        errors.append("snapshot.servers must be an array")
    return errors


@dataclass(slots=True)
class ConformanceReport:
    ok: bool
    errors: list[str] = field(default_factory=list)
    checked: int = 0

    def as_dict(self) -> dict[str, Any]:
        return {"ok": self.ok, "errors": list(self.errors), "checked": self.checked}


def check_adapter_payload(snapshot: dict[str, Any], events: list[dict[str, Any]]) -> ConformanceReport:
    errors = validate_snapshot(snapshot)
    for index, event in enumerate(events):
        errors.extend(f"event[{index}]: {error}" for error in validate_event(event))
    return ConformanceReport(ok=not errors, errors=errors, checked=1 + len(events))


class MockBridge:
    """An adapter-shaped recorder; useful in contract tests and examples."""

    def __init__(self, *, signing_secret: str = "") -> None:
        self.signing_secret = signing_secret
        self.snapshots: list[dict[str, Any]] = []
        self.events: list[dict[str, Any]] = []
        self.report: ConformanceReport | None = None

    def publish(self, snapshot: dict[str, Any], events: list[dict[str, Any]]) -> dict[str, Any]:
        self.report = check_adapter_payload(snapshot, events)
        self.snapshots.append(snapshot)
        self.events.extend(events)
        return {
            "ok": self.report.ok,
            "snapshots": len(self.snapshots),
            "events": len(self.events),
            "errors": list(self.report.errors),
        }
