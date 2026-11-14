"""Deterministic base-plan generation for the server bridge.

This is deliberately a plan, not a Rust construction client.  The adapter or
Oxide bridge still has to resolve prefabs and sockets against the target build.
The planner makes the intended piece, grade and footprint explicit so that the
bridge can reject an invalid plan before mutating the world.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

CORE_PIECES = {
    "foundation": {"prefab": "assets/prefabs/building core/foundation/foundation.prefab", "footprint": [3, 3]},
    "wall": {"prefab": "assets/prefabs/building core/wall/wall.prefab", "footprint": [3, 3]},
    "floor": {"prefab": "assets/prefabs/building core/floor/floor.prefab", "footprint": [3, 3]},
    "doorway": {"prefab": "assets/prefabs/building core/doorway/doorway.prefab", "footprint": [3, 3]},
}
GRADE_ALIASES = {
    "twig": "twigs",
    "wood": "wood",
    "stone": "stone",
    "metal": "metal",
    "armored": "top_tier",
}
DOOR_PREFABS = {
    "wood": "assets/prefabs/building/door.hinged/door.hinged.wood.prefab",
    "metal": "assets/prefabs/building/door.hinged/door.hinged.metal.prefab",
    "garage": "assets/prefabs/building/door.hinged/door.hinged.garage.prefab",
}


@dataclass(slots=True)
class ConstructionPlan:
    target: str
    piece: str
    grade: str
    prefab: str
    footprint: list[int] = field(default_factory=lambda: [3, 3])
    anchor: list[float] = field(default_factory=lambda: [0.0, 0.0, 0.0])
    socket: str = "foundation"
    valid: bool = True
    reason: str = "ok"
    upgrade_path: tuple[str, ...] = ()
    metadata: dict[str, Any] = field(default_factory=dict)

    def as_dict(self) -> dict[str, Any]:
        return {
            "target": self.target,
            "piece": self.piece,
            "grade": self.grade,
            "prefab": self.prefab,
            "footprint": list(self.footprint),
            "anchor": list(self.anchor),
            "socket": self.socket,
            "valid": self.valid,
            "reason": self.reason,
            "upgrade_path": list(self.upgrade_path),
            "metadata": dict(self.metadata),
        }


class ConstructionPlanner:
    """Plan core pieces, doors and honeycomb without touching a world."""

    def __init__(self, *, max_honeycomb: int = 64) -> None:
        self.max_honeycomb = max(1, int(max_honeycomb))

    def plan(
        self,
        target: str,
        *,
        anchor: tuple[float, float, float] | None = None,
        base_tier: str = "twig",
        honeycomb_count: int = 0,
        base_position: tuple[float, float, float] = (0.0, 0.0, 0.0),
    ) -> ConstructionPlan:
        normalized = (target or "").strip().lower()
        position = list(anchor or base_position)
        if normalized.startswith("base.core."):
            tier = normalized.rsplit(".", 1)[-1]
            if tier not in GRADE_ALIASES:
                return self._invalid(target, position, "unknown_grade")
            return ConstructionPlan(
                target=target,
                piece="foundation",
                grade=GRADE_ALIASES[tier],
                prefab=CORE_PIECES["foundation"]["prefab"],
                footprint=list(CORE_PIECES["foundation"]["footprint"]),
                anchor=position,
                socket="foundation",
                upgrade_path=tuple(GRADE_ALIASES[name] for name in ("twig", "wood", "stone", "metal", "armored")),
            )
        if normalized.startswith("base.door."):
            tier = normalized.rsplit(".", 1)[-1]
            prefab = DOOR_PREFABS.get(tier)
            if prefab is None:
                return self._invalid(target, position, "unknown_door_tier")
            return ConstructionPlan(
                target=target,
                piece="door",
                grade=GRADE_ALIASES.get(tier, "wood"),
                prefab=prefab,
                footprint=[1, 3],
                anchor=position,
                socket="doorway",
            )
        if normalized.startswith("base.expansion."):
            if honeycomb_count >= self.max_honeycomb:
                return self._invalid(target, position, "honeycomb_limit")
            return ConstructionPlan(
                target=target,
                piece="wall",
                grade=GRADE_ALIASES.get(base_tier, "twigs"),
                prefab=CORE_PIECES["wall"]["prefab"],
                footprint=list(CORE_PIECES["wall"]["footprint"]),
                anchor=position,
                socket="foundation_edge",
                metadata={"honeycomb_index": honeycomb_count + 1},
            )
        return self._invalid(target, position, "unknown_target")

    def _invalid(
        self,
        target: str,
        position: list[float],
        reason: str,
    ) -> ConstructionPlan:
        return ConstructionPlan(
            target=target,
            piece="",
            grade="",
            prefab="",
            footprint=[0, 0],
            anchor=position,
            valid=False,
            reason=reason,
        )
