"""Offline scenario evaluation for adaptive policy changes.

The evaluation harness runs fixed seeds and reports action, survival and ledger
metrics.  It is intentionally side-effect free: no adapter, no server and no
network.  A future canary can use the same result shape before promoting a
learner policy.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from datetime import timedelta
from pathlib import Path
from typing import Any

from .engine import GenesisEngine


@dataclass(slots=True)
class ScenarioCase:
    name: str
    seed: int = 7331
    players: int = 18
    servers: int = 4
    ticks: int = 24


@dataclass(slots=True)
class ScenarioResult:
    name: str
    seed: int
    ticks: int
    events: int = 0
    action_events: int = 0
    base_upgrades: int = 0
    crafts: int = 0
    deaths: int = 0
    raids: int = 0
    resource_total: float = 0.0
    online_final: int = 0
    metrics: dict[str, Any] = field(default_factory=dict)

    def as_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "seed": self.seed,
            "ticks": self.ticks,
            "events": self.events,
            "action_events": self.action_events,
            "base_upgrades": self.base_upgrades,
            "crafts": self.crafts,
            "deaths": self.deaths,
            "raids": self.raids,
            "resource_total": round(self.resource_total, 3),
            "online_final": self.online_final,
            "metrics": dict(self.metrics),
        }


def run_scenario(
    case: ScenarioCase,
    *,
    config_path: str | Path | None = None,
) -> ScenarioResult:
    engine = GenesisEngine.demo(
        seed=case.seed,
        players=case.players,
        servers=case.servers,
        config_path=config_path,
    )
    result = ScenarioResult(name=case.name, seed=case.seed, ticks=max(1, case.ticks))
    for tick in range(1, max(1, case.ticks) + 1):
        report = engine.tick(now=engine.start_time + timedelta(minutes=tick))
        result.events += len(report.events)
        for event in report.events:
            if event.kind == "base_upgrade_chosen":
                result.base_upgrades += 1
                result.action_events += 1
            elif event.kind in {"gear_crafted", "craft_decided"}:
                result.crafts += 1
                result.action_events += 1
            elif event.kind in {"death", "ai_died"}:
                result.deaths += 1
            elif event.kind in {"raid", "war"}:
                result.raids += 1
        result.online_final = report.online
    for state in engine.brain.states.values():
        result.resource_total += sum(float(value) for value in state.resources.values())
    result.metrics = engine.learning_summary()
    return result


def compare_results(
    baseline: ScenarioResult,
    candidate: ScenarioResult,
) -> dict[str, Any]:
    return {
        "baseline": baseline.as_dict(),
        "candidate": candidate.as_dict(),
        "delta": {
            "action_events": candidate.action_events - baseline.action_events,
            "base_upgrades": candidate.base_upgrades - baseline.base_upgrades,
            "crafts": candidate.crafts - baseline.crafts,
            "deaths": candidate.deaths - baseline.deaths,
            "resource_total": round(candidate.resource_total - baseline.resource_total, 3),
        },
        "safe_to_promote": candidate.deaths <= baseline.deaths
        and candidate.resource_total >= baseline.resource_total * 0.9,
    }


@dataclass(frozen=True, slots=True)
class CanaryPolicy:
    """Stable percentage rollout for a learner or construction policy."""

    name: str = "candidate"
    percentage: int = 0

    def enabled(self, ai_id: str) -> bool:
        if self.percentage <= 0:
            return False
        if self.percentage >= 100:
            return True
        digest = hashlib.sha256(f"{self.name}:{ai_id}".encode()).hexdigest()
        return int(digest[:8], 16) % 100 < self.percentage

    def as_dict(self) -> dict[str, Any]:
        return {"name": self.name, "percentage": self.percentage}
