"""Resource-backed autonomous building and crafting choices.

There are no time-based upgrades in this module. Every action is selected from
resources the AI or its clan has actually gathered, and the exact cost is spent
before the bridge receives the command.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from .config import GenesisConfig
from .models import AIPlayerState, CraftingRecipe, GenesisEvent
from .network import NetworkBrain

RESOURCE_NAMES = ("wood", "stone", "metal_fragments", "hqm", "scrap", "sulfur")
BASE_TIERS = ("twig", "wood", "stone", "metal", "armored")
BASE_NEXT = {
    "twig": "wood",
    "wood": "stone",
    "stone": "metal",
    "metal": "armored",
}
BASE_CORE_COSTS: dict[str, dict[str, float]] = {
    "twig": {"wood": 100.0},
    "wood": {"wood": 150.0, "stone": 100.0},
    "stone": {"stone": 250.0, "metal_fragments": 100.0},
    "metal": {"metal_fragments": 250.0, "hqm": 50.0},
    "armored": {},
}
DOOR_TIERS = ("wood", "metal", "garage")
DOOR_COSTS: dict[str, dict[str, float]] = {
    "wood": {"wood": 100.0, "metal_fragments": 50.0},
    "metal": {"metal_fragments": 150.0, "hqm": 25.0},
    "garage": {"metal_fragments": 200.0, "hqm": 50.0},
}
BASE_EXPANSIONS: tuple[tuple[str, dict[str, float]], ...] = (
    ("base.expansion.honeycomb", {"wood": 200.0, "stone": 150.0}),
    ("base.expansion.outer_wall", {"wood": 300.0, "stone": 200.0}),
)


@dataclass(slots=True)
class ResourceAction:
    kind: str
    target: str
    costs: dict[str, float] = field(default_factory=dict)
    item_shortname: str = ""
    quantity: int = 1
    reason: str = ""
    upgrade_path: tuple[str, ...] = ()
    base_before: str = ""

    def as_dict(self) -> dict[str, Any]:
        return {
            "kind": self.kind,
            "target": self.target,
            "costs": dict(self.costs),
            "item_shortname": self.item_shortname,
            "quantity": self.quantity,
            "reason": self.reason,
            "upgrade_path": list(self.upgrade_path),
            "base_before": self.base_before,
        }


class AutonomyPlanner:
    """Choose one affordable resource action per AI per tick."""

    def __init__(self, config: GenesisConfig, brain: NetworkBrain) -> None:
        self.config = config
        self.brain = brain

    def _available(self, player_id: str) -> dict[str, float]:
        return self.brain.available_resources(player_id)

    def _affordable(self, pool: dict[str, float], costs: dict[str, float], multiplier: int = 1) -> bool:
        return all(pool.get(resource, 0.0) >= amount * multiplier for resource, amount in costs.items())

    def _budgeted(self, player_id: str) -> dict[str, float]:
        pool = self._available(player_id)
        buffer = self.config.upkeep_buffer
        return {
            resource: max(0.0, float(pool.get(resource, 0.0)) - float(buffer.get(resource, 0.0)))
            for resource in RESOURCE_NAMES
        }

    def _defense_priority(self, state: AIPlayerState, tick: int) -> bool:
        if state.mood.primary in {"vengeful", "angry", "stressed", "grieving"}:
            return True
        if any(grudge.severity > 0 for grudge in state.grudges.values()):
            return True
        return state.last_attacked_tick >= 0 and tick - state.last_attacked_tick <= 6

    def _builder_priority(self, player_id: str, online_members: int) -> bool:
        profile = self.brain.activity_profiles.get(player_id)
        if profile is not None and profile.building_interest >= 0.6:
            return True
        return online_members > 1

    def _clan_supplier(self, player_id: str, online_members: int) -> bool:
        return online_members > 1

    def _combat_priority(self, player_id: str) -> bool:
        profile = self.brain.activity_profiles.get(player_id)
        return profile is not None and profile.aggression_level >= 0.65

    def _base_upgrade(self, player_id: str, state: AIPlayerState, tick: int, *, defensive: bool) -> ResourceAction | None:
        if not state.has_base:
            return None
        budget = self._budgeted(player_id)
        door_first = state.mood.primary in {"stressed", "grieving"} or (
            state.last_attacked_tick >= 0 and tick - state.last_attacked_tick <= 6
        )
        if defensive and door_first and state.door_tier in {"wood", "metal"}:
            target_door = "metal" if state.door_tier == "wood" else "garage"
            costs = DOOR_COSTS[target_door]
            if self._affordable(budget, costs):
                return ResourceAction(
                    "base_upgrade",
                    f"base.door.{target_door}",
                    dict(costs),
                    reason="defensive_door_upgrade",
                )
        current = state.base_tier if state.base_tier in BASE_NEXT else "twig"
        next_tier = BASE_NEXT.get(current)
        if next_tier is None:
            return None
        recommended = self.brain.build_learner.recommend_sequence()
        if recommended:
            for index, tier in enumerate(recommended[:-1]):
                if tier == current:
                    candidate = recommended[index + 1]
                    if candidate in BASE_TIERS and BASE_TIERS.index(candidate) > BASE_TIERS.index(current):
                        next_tier = candidate
                    break
        path = self._core_path(current, next_tier)
        costs = self._path_costs(current, path)
        if costs and self._affordable(budget, costs):
            return ResourceAction(
                "base_upgrade",
                f"base.core.{next_tier}",
                dict(costs),
                reason="defensive_core_upgrade" if defensive else "core_upgrade",
                upgrade_path=path,
                base_before=current,
            )
        if defensive and state.door_tier in {"wood", "metal"}:
            target_door = "metal" if state.door_tier == "wood" else "garage"
            costs = DOOR_COSTS[target_door]
            if self._affordable(budget, costs):
                return ResourceAction(
                    "base_upgrade",
                    f"base.door.{target_door}",
                    dict(costs),
                    reason="defensive_door_upgrade",
                )
        return None

    def _core_path(self, current: str, target: str) -> tuple[str, ...]:
        """Return every tier passed by a core upgrade, including the target."""
        if current not in BASE_TIERS or target not in BASE_TIERS:
            return ()
        start = BASE_TIERS.index(current)
        end = BASE_TIERS.index(target)
        if end <= start:
            return ()
        return BASE_TIERS[start + 1 : end + 1]

    def _path_costs(self, current: str, path: tuple[str, ...]) -> dict[str, float]:
        """Charge every skipped tier so a learned sequence cannot underpay."""
        costs: dict[str, float] = {}
        # Cost table keys are the tier you are upgrading *from*.
        for tier in (current, *path[:-1]):
            for resource, amount in BASE_CORE_COSTS.get(tier, {}).items():
                costs[resource] = costs.get(resource, 0.0) + float(amount)
        return costs

    def _expansion(self, player_id: str, state: AIPlayerState) -> ResourceAction | None:
        if not state.has_base:
            return None
        budget = self._budgeted(player_id)
        for target, costs in BASE_EXPANSIONS:
            if self._affordable(budget, costs):
                return ResourceAction("base_expansion", target, dict(costs), reason="builder_growth")
        return None

    def _recipes(self, category: str) -> list[CraftingRecipe]:
        return [
            recipe
            for recipe in self.config.crafting_recipes.values()
            if recipe.category == category
        ]

    def _target_tier(self, player_id: str) -> str:
        for grudge in self.brain.active_grudges(player_id, minimum=1.0):
            target = self.brain.states.get(grudge.target_id)
            if target is not None:
                return target.base_tier
        return ""

    def _craft(self, player_id: str, state: AIPlayerState, tick: int, *, online_members: int) -> ResourceAction | None:
        budget = self._budgeted(player_id)
        mood = state.mood.primary
        has_grudge = any(grudge.severity > 0 for grudge in state.grudges.values())
        recently_hit = state.last_attacked_tick >= 0 and tick - state.last_attacked_tick <= 6
        profile = self.brain.activity_profiles.get(player_id)
        clan_supplier = self._clan_supplier(player_id, online_members)
        if has_grudge or mood == "vengeful":
            categories = ("raid", "weapon", "ammo", "medical")
            reason = "vengeful_grudge"
        elif mood in {"stressed", "grieving"} or recently_hit:
            categories = ("defense", "medical", "ammo")
            reason = "recent_attack_defense"
        elif clan_supplier:
            categories = ("ammo", "medical", "defense")
            reason = "clan_supply"
        elif profile is not None and profile.aggression_level >= 0.65:
            categories = ("weapon", "ammo", "raid")
            reason = "aggressive_loadout"
        else:
            categories = ("ammo", "medical", "tool")
            reason = "general_supply"
        for category in categories:
            for recipe in sorted(self._recipes(category), key=lambda item: (item.shortname, item.max_batch)):
                if not recipe.costs:
                    continue
                max_by_resources = recipe.max_batch
                for resource, cost in recipe.costs.items():
                    if cost <= 0:
                        continue
                    max_by_resources = min(
                        max_by_resources,
                        int(max(0.0, budget.get(resource, 0.0)) // float(cost)),
                    )
                if max_by_resources < 1:
                    continue
                desired = 1
                if clan_supplier:
                    desired = max(desired, min(recipe.max_batch, online_members))
                if has_grudge or mood == "vengeful":
                    tier_number = {"twig": 0, "wood": 1, "stone": 2, "metal": 3, "armored": 4}.get(
                        self._target_tier(player_id),
                        0,
                    )
                    desired = max(desired, min(recipe.max_batch, 1 + tier_number))
                quantity = max(1, min(max_by_resources, desired))
                return ResourceAction(
                    "gear_craft",
                    recipe.shortname,
                    dict(recipe.costs),
                    item_shortname=recipe.shortname,
                    quantity=quantity,
                    reason=reason,
                )
        return None

    def choose(
        self,
        player_id: str,
        *,
        tick: int,
        online_members: int = 1,
    ) -> ResourceAction | None:
        state = self.brain.states.get(player_id)
        if state is None or state.current_status.value != "online":
            return None
        if not any(float(value) > 0 for value in self._available(player_id).values()):
            return None
        defensive = self._defense_priority(state, tick)
        if defensive:
            action = self._base_upgrade(player_id, state, tick, defensive=True)
            if action is not None:
                return self._commit(player_id, state, action, tick)
        if self._builder_priority(player_id, online_members):
            if self.brain.build_learner.recommend() is not None:
                action = self._base_upgrade(player_id, state, tick, defensive=False)
                if action is not None:
                    return self._commit(player_id, state, action, tick)
            action = self._expansion(player_id, state)
            if action is not None:
                return self._commit(player_id, state, action, tick)
        if not defensive:
            if self._combat_priority(player_id):
                action = self._craft(player_id, state, tick, online_members=online_members)
                if action is not None:
                    return self._commit(player_id, state, action, tick)
            action = self._base_upgrade(player_id, state, tick, defensive=False)
            if action is not None:
                return self._commit(player_id, state, action, tick)
        action = self._craft(player_id, state, tick, online_members=online_members)
        if action is not None:
            return self._commit(player_id, state, action, tick)
        return None

    def _commit(
        self,
        player_id: str,
        state: AIPlayerState,
        action: ResourceAction,
        tick: int,
    ) -> ResourceAction | None:
        multiplier = action.quantity if action.kind == "gear_craft" else 1
        if not self._affordable(self._available(player_id), action.costs, multiplier):
            return None
        if not self.brain.spend_resources(player_id, action.costs, multiplier=multiplier):
            return None
        state.last_decision_tick = tick
        if action.kind == "base_upgrade":
            if ".door." in action.target:
                state.door_tier = action.target.rsplit(".", 1)[-1]
            else:
                tier = action.target.rsplit(".", 1)[-1]
                path = action.upgrade_path or self._core_path(state.base_tier, tier)
                state.base_tier = tier
                state.base_upgrade_order = (*state.base_upgrade_order, *path)
            state.last_upgrade_tick = tick
        elif action.kind == "base_expansion":
            state.honeycomb_count += 1 if "honeycomb" in action.target else 0
        elif action.kind == "gear_craft":
            state.inventory[action.item_shortname] = (
                state.inventory.get(action.item_shortname, 0) + action.quantity
            )
            state.last_craft_tick = tick
        return action

    def event_for(self, player_id: str, action: ResourceAction, tick: int, server_id: str = "") -> GenesisEvent:
        command_id = (
            f"{server_id or '-'}:{tick}:{player_id}:"
            f"{action.kind}:{action.target}:{action.quantity}"
        )
        if action.kind == "base_upgrade":
            kind = "base_upgrade_chosen"
            payload = {
                "ai_id": player_id,
                "target": action.target,
                "target_piece": action.target,
                "costs": dict(action.costs),
                "reason": action.reason,
                "upgrade_path": list(action.upgrade_path),
                "base_before": action.base_before,
                "command_id": command_id,
            }
        elif action.kind == "base_expansion":
            kind = "base_expansion_chosen"
            payload = {
                "ai_id": player_id,
                "target": action.target,
                "target_piece": action.target,
                "costs": dict(action.costs),
                "reason": action.reason,
                "command_id": command_id,
            }
        else:
            kind = "gear_crafted"
            payload = {
                "ai_id": player_id,
                "item": action.item_shortname,
                "item_shortname": action.item_shortname,
                "quantity": action.quantity,
                "unit_cost": dict(action.costs),
                "costs": {
                    resource: amount * action.quantity
                    for resource, amount in action.costs.items()
                },
                "reason": action.reason,
                "command_id": command_id,
            }
        return GenesisEvent(
            tick=tick,
            kind=kind,
            actor=player_id,
            target=action.target,
            server_id=server_id,
            payload=payload,
            visibility="public",
            command_id=command_id,
        )
