"""Small building blocks for retention, leases and scale diagnostics."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True, slots=True)
class RetentionPolicy:
    max_events: int = 1000
    max_actions: int = 10000
    max_telemetry_batches: int = 500

    def trim(self, events: list[Any]) -> list[Any]:
        limit = max(1, int(self.max_events))
        return events[-limit:]


@dataclass(slots=True)
class Lease:
    ai_id: str
    server_id: str
    expires_tick: int
    owner: str = ""


class IdentityLeaseRegistry:
    """Prevent two bridge hosts from owning the same simulated AI."""

    def __init__(self) -> None:
        self._leases: dict[str, Lease] = {}

    def acquire(
        self,
        ai_id: str,
        server_id: str,
        *,
        tick: int,
        ttl_ticks: int = 1,
        owner: str = "",
    ) -> bool:
        self.expire(tick)
        current = self._leases.get(ai_id)
        if current is not None and current.server_id != server_id:
            return False
        self._leases[ai_id] = Lease(
            ai_id=ai_id,
            server_id=server_id,
            expires_tick=tick + max(1, int(ttl_ticks)),
            owner=owner,
        )
        return True

    def release(self, ai_id: str, *, server_id: str | None = None) -> bool:
        current = self._leases.get(ai_id)
        if current is None:
            return False
        if server_id is not None and current.server_id != server_id:
            return False
        del self._leases[ai_id]
        return True

    def expire(self, tick: int) -> list[Lease]:
        expired = [lease for lease in self._leases.values() if lease.expires_tick < tick]
        for lease in expired:
            self._leases.pop(lease.ai_id, None)
        return expired

    def owner_of(self, ai_id: str) -> str | None:
        lease = self._leases.get(ai_id)
        return lease.server_id if lease else None

    def as_dict(self) -> dict[str, Any]:
        return {
            "leases": len(self._leases),
            "by_server": {
                server_id: sum(1 for lease in self._leases.values() if lease.server_id == server_id)
                for server_id in sorted({lease.server_id for lease in self._leases.values()})
            },
        }


@dataclass(slots=True)
class ScaleCounters:
    ticks: int = 0
    events: int = 0
    actions_proposed: int = 0
    actions_applied: int = 0
    actions_rejected: int = 0
    receipts_written: int = 0

    def as_dict(self) -> dict[str, int]:
        return {
            "ticks": self.ticks,
            "events": self.events,
            "actions_proposed": self.actions_proposed,
            "actions_applied": self.actions_applied,
            "actions_rejected": self.actions_rejected,
            "receipts_written": self.receipts_written,
        }


def prometheus_lines(
    *,
    counters: dict[str, int],
    action_states: dict[str, int] | None = None,
    hardware: dict[str, Any] | None = None,
) -> list[str]:
    lines: list[str] = []
    for key, value in sorted(counters.items()):
        lines.append(f"koba_genesis_{key} {int(value)}")
    for key, value in sorted((action_states or {}).items()):
        lines.append(f'koba_genesis_action_state{{state="{key}"}} {int(value)}')
    if hardware:
        for key in ("cpu_percent", "ram_percent", "fps", "entity_count"):
            if key in hardware and hardware[key] is not None:
                lines.append(f"koba_genesis_host_{key} {float(hardware[key])}")
    return lines


def aggregate_retention(telemetry: Iterable[Any], policy: RetentionPolicy) -> list[Any]:
    return policy.trim(list(telemetry))
