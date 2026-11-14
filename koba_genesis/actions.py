"""Durable lifecycle records for paid bridge actions.

GENESIS spends resources before it emits an action.  The bridge then either
applies, rejects, or never confirms that action.  This ledger makes that gap
explicit and audit-friendly without pretending that a local receipt is a server
acknowledgement.
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from enum import StrEnum
from pathlib import Path
from typing import Any

ACTION_SCHEMA_VERSION = 1
ACTION_EVENT_KINDS = {
    "base_upgrade_chosen",
    "base_expansion_chosen",
    "craft_decided",
    "gear_crafted",
}


class ActionState(StrEnum):
    PROPOSED = "proposed"
    DISPATCHED = "dispatched"
    APPLIED = "applied"
    REJECTED = "rejected"
    EXPIRED = "expired"
    DEAD_LETTER = "dead_letter"


TERMINAL_STATES = {
    ActionState.APPLIED,
    ActionState.REJECTED,
    ActionState.EXPIRED,
    ActionState.DEAD_LETTER,
}


@dataclass(slots=True)
class ActionRecord:
    command_id: str
    tick: int
    ai_id: str
    server_id: str
    kind: str
    target: str
    quantity: int
    costs: dict[str, float] = field(default_factory=dict)
    state: ActionState = ActionState.PROPOSED
    created_tick: int = 0
    updated_tick: int = 0
    attempts: int = 0
    reason: str = ""
    detail: str = ""
    base_before: str = ""
    base_after: str = ""
    upgrade_path: tuple[str, ...] = ()
    crafted_items: dict[str, int] = field(default_factory=dict)
    placement: str = ""

    @classmethod
    def from_event(cls, event: Any) -> ActionRecord:
        payload = dict(getattr(event, "payload", {}) or {})
        command_id = str(getattr(event, "command_id", "") or payload.get("command_id", ""))
        if not command_id:
            raise ValueError("action event has no command_id")
        quantity = int(payload.get("quantity", 1) or 1)
        costs = {
            str(resource): float(amount)
            for resource, amount in dict(payload.get("costs", {}) or {}).items()
        }
        ai_id = str(payload.get("ai_id", "") or getattr(event, "actor", ""))
        return cls(
            command_id=command_id,
            tick=int(getattr(event, "tick", 0) or 0),
            ai_id=ai_id,
            server_id=str(getattr(event, "server_id", "") or ""),
            kind=str(getattr(event, "kind", "") or ""),
            target=str(getattr(event, "target", "") or ""),
            quantity=quantity,
            costs=costs,
            created_tick=int(getattr(event, "tick", 0) or 0),
            updated_tick=int(getattr(event, "tick", 0) or 0),
            reason=str(payload.get("reason", "") or ""),
            base_before=str(payload.get("base_before", "") or ""),
            upgrade_path=tuple(str(tier) for tier in payload.get("upgrade_path", ()) or ()),
        )

    def as_dict(self) -> dict[str, Any]:
        return {
            "command_id": self.command_id,
            "tick": self.tick,
            "ai_id": self.ai_id,
            "server_id": self.server_id,
            "kind": self.kind,
            "target": self.target,
            "quantity": self.quantity,
            "costs": dict(self.costs),
            "state": self.state.value,
            "created_tick": self.created_tick,
            "updated_tick": self.updated_tick,
            "attempts": self.attempts,
            "reason": self.reason,
            "detail": self.detail,
            "base_before": self.base_before,
            "base_after": self.base_after,
            "upgrade_path": list(self.upgrade_path),
            "crafted_items": dict(self.crafted_items),
            "placement": self.placement,
        }

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> ActionRecord:
        return cls(
            command_id=str(raw.get("command_id", "")),
            tick=int(raw.get("tick", 0)),
            ai_id=str(raw.get("ai_id", "")),
            server_id=str(raw.get("server_id", "")),
            kind=str(raw.get("kind", "")),
            target=str(raw.get("target", "")),
            quantity=max(1, int(raw.get("quantity", 1))),
            costs={str(key): float(value) for key, value in dict(raw.get("costs", {})).items()},
            state=ActionState(str(raw.get("state", ActionState.PROPOSED))),
            created_tick=int(raw.get("created_tick", 0)),
            updated_tick=int(raw.get("updated_tick", 0)),
            attempts=max(0, int(raw.get("attempts", 0))),
            reason=str(raw.get("reason", "")),
            detail=str(raw.get("detail", "")),
            base_before=str(raw.get("base_before", "")),
            base_after=str(raw.get("base_after", "")),
            upgrade_path=tuple(str(tier) for tier in raw.get("upgrade_path", ()) or ()),
            crafted_items={
                str(key): int(value)
                for key, value in dict(raw.get("crafted_items", {})).items()
            },
            placement=str(raw.get("placement", "")),
        )


class ActionLedger:
    """A small durable state machine with no network or game-server coupling."""

    def __init__(
        self,
        path: str | Path | None = None,
        *,
        ttl_ticks: int = 12,
        max_attempts: int = 3,
        max_records: int = 10000,
    ) -> None:
        self.path = Path(path) if path else None
        self.ttl_ticks = max(1, int(ttl_ticks))
        self.max_attempts = max(1, int(max_attempts))
        self.max_records = max(100, int(max_records))
        self.records: dict[str, ActionRecord] = {}
        self.load()

    def load(self) -> None:
        if self.path is None or not self.path.exists():
            return
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return
        if not isinstance(raw, (dict, list)):
            return
        if isinstance(raw, list):
            rows = raw
        else:
            if int(raw.get("schema_version", 0)) != ACTION_SCHEMA_VERSION:
                return
            rows = raw.get("records", [])
        for row in rows:
            if not isinstance(row, dict):
                continue
            try:
                record = ActionRecord.from_dict(row)
            except (TypeError, ValueError):
                continue
            if record.command_id:
                self.records[record.command_id] = record

    def _persist(self) -> None:
        if self.path is None:
            return
        self.path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "schema_version": ACTION_SCHEMA_VERSION,
            "records": [record.as_dict() for record in self.records.values()],
        }
        temporary = self.path.with_suffix(self.path.suffix + ".tmp")
        temporary.write_text(json.dumps(payload, indent=2, sort_keys=True), encoding="utf-8")
        os.replace(temporary, self.path)

    def persist(self) -> None:
        """Persist reconciliation details after a state transition."""
        self._persist()

    def _trim(self) -> None:
        if len(self.records) <= self.max_records:
            return
        terminal = sorted(
            (
                record
                for record in self.records.values()
                if record.state in TERMINAL_STATES
            ),
            key=lambda record: (record.updated_tick, record.command_id),
        )
        for record in terminal[: max(0, len(self.records) - self.max_records)]:
            self.records.pop(record.command_id, None)

    def propose(self, event: Any) -> ActionRecord:
        record = ActionRecord.from_event(event)
        existing = self.records.get(record.command_id)
        if existing is not None:
            return existing
        self.records[record.command_id] = record
        self._trim()
        self._persist()
        return record

    def dispatch(self, command_id: str, tick: int | None = None) -> ActionRecord:
        record = self._require(command_id)
        if record.state in TERMINAL_STATES:
            return record
        if record.state is ActionState.PROPOSED:
            record.state = ActionState.DISPATCHED
            record.attempts += 1
            record.updated_tick = int(tick if tick is not None else record.updated_tick)
            self._persist()
        return record

    def applied(
        self,
        command_id: str,
        *,
        tick: int | None = None,
        base_tier: str = "",
        crafted_items: dict[str, int] | None = None,
        placement: str = "",
        detail: str = "",
    ) -> ActionRecord:
        record = self._require(command_id)
        if record.state in TERMINAL_STATES:
            return record
        record.state = ActionState.APPLIED
        record.updated_tick = int(tick if tick is not None else record.updated_tick)
        if base_tier:
            record.base_after = base_tier
        if crafted_items:
            record.crafted_items = {
                str(key): int(value) for key, value in crafted_items.items()
            }
        if placement:
            record.placement = placement
        record.detail = detail
        self._persist()
        return record

    def rejected(
        self,
        command_id: str,
        *,
        tick: int | None = None,
        reason: str = "",
        detail: str = "",
    ) -> ActionRecord:
        record = self._require(command_id)
        if record.state in TERMINAL_STATES:
            return record
        record.state = ActionState.REJECTED
        record.updated_tick = int(tick if tick is not None else record.updated_tick)
        record.reason = reason or record.reason
        record.detail = detail
        self._persist()
        return record

    def dead_letter(
        self,
        command_id: str,
        *,
        tick: int | None = None,
        detail: str = "",
    ) -> ActionRecord:
        record = self._require(command_id)
        if record.state in TERMINAL_STATES and record.state is not ActionState.DEAD_LETTER:
            return record
        record.state = ActionState.DEAD_LETTER
        record.updated_tick = int(tick if tick is not None else record.updated_tick)
        record.detail = detail
        self._persist()
        return record

    def expire(self, tick: int) -> list[ActionRecord]:
        expired: list[ActionRecord] = []
        for record in self.records.values():
            if record.state in TERMINAL_STATES:
                continue
            if tick - record.updated_tick < self.ttl_ticks:
                continue
            if record.attempts >= self.max_attempts:
                record.state = ActionState.DEAD_LETTER
                record.detail = "retry_budget_exhausted"
            else:
                record.state = ActionState.EXPIRED
                record.detail = "acknowledgement_timeout"
            record.updated_tick = tick
            expired.append(record)
        if expired:
            self._persist()
        return expired

    def retryable(self) -> list[ActionRecord]:
        return [
            record
            for record in self.records.values()
            if record.state in {ActionState.PROPOSED, ActionState.DISPATCHED}
            and record.attempts < self.max_attempts
        ]

    def pending(self) -> list[ActionRecord]:
        return [
            record
            for record in self.records.values()
            if record.state not in TERMINAL_STATES
        ]

    def dead_letters(self) -> list[ActionRecord]:
        return [
            record
            for record in self.records.values()
            if record.state is ActionState.DEAD_LETTER
        ]

    def terminal(self) -> list[ActionRecord]:
        return [
            record
            for record in self.records.values()
            if record.state in TERMINAL_STATES
        ]

    def summary(self) -> dict[str, Any]:
        counts = {state.value: 0 for state in ActionState}
        for record in self.records.values():
            counts[record.state.value] += 1
        return {
            "schema_version": ACTION_SCHEMA_VERSION,
            "total": len(self.records),
            "states": counts,
            "pending": len(self.pending()),
            "retryable": len(self.retryable()),
            "dead_letters": len(self.dead_letters()),
            "path": str(self.path) if self.path else None,
        }

    def _require(self, command_id: str) -> ActionRecord:
        record = self.records.get(command_id)
        if record is None:
            raise KeyError(f"unknown command_id: {command_id}")
        return record
