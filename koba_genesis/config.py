"""JSON-backed configuration for KOBA GENESIS.

The simulation code must not own operator-editable settings.  This module validates
the JSON once and hands typed objects to the engine, so a malformed schedule or
boost cap fails before a single AI player is seeded.
"""

from __future__ import annotations

import json
import random
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .models import BeliefSystem, CraftingRecipe, Faction, ScheduleProfile, ServerRecord

DEFAULT_CONFIG_PATH = Path(__file__).with_name("config") / "default_world.json"

DEFAULT_BELIEF_SYSTEMS: dict[str, BeliefSystem] = {
    "stewardship": BeliefSystem(
        "stewardship",
        "Wonder Tree Stewardship",
        ("protect the living grove", "honour fair trade"),
        ("the grove remembers", "a fair deal is a strong root"),
        ("roleplay", "vanilla"),
        ("hardcore",),
    ),
    "orbital_science": BeliefSystem(
        "orbital_science",
        "Orbital Preservation",
        ("preserve knowledge", "reclaim the sky"),
        ("the orbit is a library", "progress survives the frost"),
        ("vanilla",),
        ("roleplay",),
    ),
    "temple_mysticism": BeliefSystem(
        "temple_mysticism",
        "Temple Mysticism",
        ("read the dunes", "share the fortune"),
        ("the sand keeps every secret", "fortune favours the patient"),
        ("roleplay",),
        ("hardcore",),
    ),
    "industrial_deterrence": BeliefSystem(
        "industrial_deterrence",
        "Industrial Deterrence",
        ("hold the line", "never kneel"),
        ("the furnace does not forgive", "strength is the only border"),
        ("hardcore",),
        ("roleplay",),
    ),
}

DEFAULT_FACTIONS: dict[str, Faction] = {
    "aethelgard": Faction(
        "aethelgard", "Aethelgard Concord", "stewardship", "aethelgard_capital", ("na-main",),
        "Honourable trade and stewardship of the Wonder Tree.",
    ),
    "cryos": Faction(
        "cryos", "Cryos-9 Observers", "orbital_science", "cryos_frontier", ("asia-rp",),
        "Scientific progress and preservation of orbital technology.",
    ),
    "solaris": Faction(
        "solaris", "Solaris Dune Nomads", "temple_mysticism", "solaris_bazaar", ("na-seed",),
        "Temple mysticism, fortune and the desert nomad code.",
    ),
    "obsidian": Faction(
        "obsidian", "Obsidian Dominion", "industrial_deterrence", "obsidian_capital", ("eu-hardcore",),
        "Industrial might, nuclear deterrence and strict isolationism.",
    ),
}

DEFAULT_RECIPES: dict[str, CraftingRecipe] = {
    "ammo.rifle": CraftingRecipe("ammo.rifle", "ammo", {"metal_fragments": 10, "sulfur": 5, "scrap": 2}, 64),
    "syringe.medical": CraftingRecipe("syringe.medical", "medical", {"metal_fragments": 5, "scrap": 10}, 8),
    "explosive.satchel": CraftingRecipe("explosive.satchel", "raid", {"metal_fragments": 20, "sulfur": 50, "scrap": 10}, 8),
    "explosive.timed": CraftingRecipe("explosive.timed", "raid", {"metal_fragments": 30, "sulfur": 100, "scrap": 20}, 4),
    "door.hinged.metal": CraftingRecipe("door.hinged.metal", "defense", {"metal_fragments": 150, "wood": 50}, 4),
    "autoturret": CraftingRecipe("autoturret", "defense", {"hqm": 50, "metal_fragments": 100, "scrap": 25}, 2),
    "rifle.ak": CraftingRecipe("rifle.ak", "weapon", {"hqm": 50, "metal_fragments": 100, "scrap": 25}, 2),
    "smg.thompson": CraftingRecipe("smg.thompson", "weapon", {"hqm": 25, "metal_fragments": 75, "scrap": 15}, 2),
    "tool.hammer": CraftingRecipe("tool.hammer", "tool", {"wood": 100, "metal_fragments": 25}, 2),
}


def _range(raw: dict[str, Any], key: str, fallback: tuple[float, float]) -> tuple[float, float]:
    value = raw.get(key, fallback)
    if not isinstance(value, list) or len(value) != 2:
        raise ValueError(f"player_defaults range {key!r} must be [low, high]")
    low, high = float(value[0]), float(value[1])
    if high < low:
        raise ValueError(f"player_defaults range {key!r} has high < low")
    return low, high


@dataclass(slots=True)
class GenesisConfig:
    schedules: dict[str, ScheduleProfile]
    servers: tuple[ServerRecord, ...]
    regions: tuple[str, ...]
    player_names: tuple[str, ...]
    schedule_order: tuple[str, ...]
    chat_styles: tuple[str, ...]
    boost_levels: dict[int, tuple[int, int]]
    daily_play_minutes: tuple[float, float]
    migration_frequency: tuple[float, float]
    activity_ranges: dict[str, tuple[float, float]]
    error_ranges: dict[str, tuple[float, float]]
    chat_ranges: dict[str, tuple[float, float]]
    belief_systems: dict[str, BeliefSystem] = field(default_factory=dict)
    factions: dict[str, Faction] = field(default_factory=dict)
    crafting_recipes: dict[str, CraftingRecipe] = field(default_factory=lambda: dict(DEFAULT_RECIPES))
    upkeep_buffer: dict[str, float] = field(
        default_factory=lambda: {name: 0.0 for name in ("wood", "stone", "metal_fragments", "hqm", "scrap", "sulfur")}
    )
    family_surnames: tuple[str, ...] = ("Ashford", "Voss", "Kael", "Mire", "Orin", "Thorne")
    return_to_base_timeout_ticks: int = 3
    show_ai_tag: bool = False

    @classmethod
    def load(cls, path: str | Path | None = None) -> GenesisConfig:
        config_path = Path(path) if path else DEFAULT_CONFIG_PATH
        try:
            raw = json.loads(config_path.read_text(encoding="utf-8"))
        except FileNotFoundError as exc:
            raise ValueError(f"GENESIS configuration not found: {config_path}") from exc
        except json.JSONDecodeError as exc:
            raise ValueError(f"GENESIS configuration is not valid JSON: {config_path}: {exc}") from exc
        if not isinstance(raw, dict):
            raise ValueError("GENESIS configuration root must be an object")

        schedules_raw = raw.get("schedules")
        if not isinstance(schedules_raw, dict) or not schedules_raw:
            raise ValueError("GENESIS configuration needs a non-empty schedules object")
        schedules: dict[str, ScheduleProfile] = {}
        for schedule_id, value in schedules_raw.items():
            if not isinstance(value, dict):
                raise ValueError(f"schedule {schedule_id!r} must be an object")
            windows = value.get("active_windows", [[0, 1440]])
            if not isinstance(windows, list) or not windows:
                raise ValueError(f"schedule {schedule_id!r} needs active_windows")
            parsed_windows: list[tuple[int, int]] = []
            for window in windows:
                if not isinstance(window, list) or len(window) != 2:
                    raise ValueError(f"schedule {schedule_id!r} window must be [start, end]")
                start, end = int(window[0]), int(window[1])
                if not (0 <= start < 24 * 60 and end > start and end <= 27 * 60):
                    raise ValueError(f"schedule {schedule_id!r} window is out of range")
                parsed_windows.append((start, end))
            days = tuple(int(day) for day in value.get("active_days", [0, 1, 2, 3, 4, 5, 6]))
            if not days or any(day < 0 or day > 6 for day in days):
                raise ValueError(f"schedule {schedule_id!r} has an invalid active_days entry")
            schedules[schedule_id] = ScheduleProfile(
                id=schedule_id,
                name=str(value.get("name", schedule_id)),
                active_days=days,
                active_windows=tuple(parsed_windows),
                max_daily_play_minutes=max(1, int(value.get("max_daily_play_minutes", 180))),
                random_offset_minutes=max(0, int(value.get("random_offset_minutes", 30))),
            )

        boost_raw = raw.get("boost_levels", {})
        if not isinstance(boost_raw, dict):
            raise ValueError("boost_levels must be an object")
        boost_levels: dict[int, tuple[int, int]] = {}
        for level, value in boost_raw.items():
            if int(level) < 0 or int(level) > 5:
                raise ValueError(f"boost level {level!r} is outside 0..5")
            if not isinstance(value, list) or len(value) != 2:
                raise ValueError(f"boost level {level!r} must be [minimum, maximum]")
            minimum, maximum = int(value[0]), int(value[1])
            if minimum < 0 or maximum < minimum:
                raise ValueError(f"boost level {level!r} has invalid bounds")
            boost_levels[int(level)] = (minimum, maximum)
        for level in range(6):
            boost_levels.setdefault(level, (0, 0) if level == 0 else (5 * level, 15 * level))

        servers_raw = raw.get("servers")
        if not isinstance(servers_raw, list) or not servers_raw:
            raise ValueError("GENESIS configuration needs at least one server")
        servers: list[ServerRecord] = []
        seen: set[str] = set()
        for value in servers_raw:
            if not isinstance(value, dict):
                raise ValueError("each server must be an object")
            server_id = str(value.get("id", "")).strip()
            if not server_id or server_id in seen:
                raise ValueError(f"server id is missing or duplicated: {server_id!r}")
            seen.add(server_id)
            boost_level = int(value.get("boost_level", 0))
            if not 0 <= boost_level <= 5:
                raise ValueError(f"server {server_id!r} boost_level must be 0..5")
            configured_cap = value.get("max_ai_players", None)
            max_ai_players: int | None = None
            if configured_cap is not None:
                max_ai_players = int(configured_cap)
                if max_ai_players < 0:
                    raise ValueError(f"server {server_id!r} max_ai_players must be >= 0 or null")
            configured_slots = value.get("server_max_slots", None)
            server_max_slots: int | None = None
            if configured_slots is not None:
                server_max_slots = int(configured_slots)
                if server_max_slots < 0:
                    raise ValueError(f"server {server_id!r} server_max_slots must be >= 0 or null")
            servers.append(
                ServerRecord.from_boost(
                    id=server_id,
                    name=str(value.get("name", server_id)),
                    region=str(value.get("region", "NA")).upper(),
                    boost_level=boost_level,
                    tags=tuple(str(tag) for tag in value.get("tags", [])),
                    real_player_count=int(value.get("real_player_count", 0)),
                    server_max_slots=server_max_slots,
                    max_ai_players=max_ai_players,
                    subscription_tier=str(value.get("subscription_tier", "standard")),
                    ping_ms=int(value.get("ping_ms", 40)),
                    ranges=boost_levels,
                )
            )

        names = tuple(str(name) for name in raw.get("player_names", []))
        regions = tuple(str(region).upper() for region in raw.get("regions", []))
        schedule_order = tuple(str(name) for name in raw.get("schedule_order", list(schedules)))
        if not names or not regions:
            raise ValueError("GENESIS configuration needs player_names and regions")
        if any(name not in schedules for name in schedule_order):
            raise ValueError("schedule_order references an unknown schedule")
        defaults = raw.get("player_defaults", {})
        if not isinstance(defaults, dict):
            raise ValueError("player_defaults must be an object")
        activity = defaults.get("activity", {})
        errors = defaults.get("error", {})
        chat = defaults.get("chat", {})
        if not all(isinstance(section, dict) for section in (activity, errors, chat)):
            raise ValueError("player_defaults.activity/error/chat must be objects")
        beliefs_raw = raw.get("belief_systems", {})
        if not isinstance(beliefs_raw, dict):
            raise ValueError("belief_systems must be an object")
        beliefs: dict[str, BeliefSystem] = {}
        for belief_id, value in beliefs_raw.items():
            if not isinstance(value, dict):
                raise ValueError(f"belief system {belief_id!r} must be an object")
            beliefs[str(belief_id)] = BeliefSystem(
                id=str(belief_id),
                name=str(value.get("name", belief_id)),
                tenets=tuple(str(item) for item in value.get("tenets", [])),
                chat_topics=tuple(str(item) for item in value.get("chat_topics", [])),
                trusted_tags=tuple(str(item) for item in value.get("trusted_tags", [])),
                distrusted_tags=tuple(str(item) for item in value.get("distrusted_tags", [])),
            )
        if not beliefs:
            beliefs = dict(DEFAULT_BELIEF_SYSTEMS)

        factions_raw = raw.get("factions", {})
        if not isinstance(factions_raw, dict):
            raise ValueError("factions must be an object")
        factions: dict[str, Faction] = {}
        for faction_id, value in factions_raw.items():
            if not isinstance(value, dict):
                raise ValueError(f"faction {faction_id!r} must be an object")
            belief_id = str(value.get("belief_id", ""))
            if belief_id not in beliefs:
                raise ValueError(f"faction {faction_id!r} references unknown belief {belief_id!r}")
            factions[str(faction_id)] = Faction(
                id=str(faction_id),
                name=str(value.get("name", faction_id)),
                belief_id=belief_id,
                home_zone_id=str(value.get("home_zone_id", "")),
                server_ids=tuple(str(item) for item in value.get("server_ids", [])),
                creed=str(value.get("creed", "")),
            )
        if not factions:
            factions = dict(DEFAULT_FACTIONS)

        recipes_raw = raw.get("crafting_recipes", {})
        if not isinstance(recipes_raw, dict):
            raise ValueError("crafting_recipes must be an object")
        recipes: dict[str, CraftingRecipe] = {}
        for shortname, value in recipes_raw.items():
            if not isinstance(value, dict):
                raise ValueError(f"crafting recipe {shortname!r} must be an object")
            raw_costs = value.get("costs", value.get("resource_costs", {}))
            if not isinstance(raw_costs, dict):
                raise ValueError(f"crafting recipe {shortname!r} costs must be an object")
            costs = {
                {"metal": "metal_fragments", "high_quality_metal": "hqm"}.get(
                    str(resource), str(resource)
                ): max(0.0, float(amount))
                for resource, amount in raw_costs.items()
            }
            if not costs:
                raise ValueError(f"crafting recipe {shortname!r} needs at least one resource cost")
            recipes[str(shortname)] = CraftingRecipe(
                shortname=str(shortname),
                category=str(value.get("category", "utility")),
                costs=costs,
                max_batch=max(1, int(value.get("max_batch", value.get("max_batch_size", 1)))),
            )
        if not recipes:
            recipes = dict(DEFAULT_RECIPES)

        buffer_raw = raw.get("upkeep_buffer", raw.get("crafting_upkeep_buffer", {}))
        if not isinstance(buffer_raw, dict):
            raise ValueError("upkeep_buffer must be an object")
        upkeep_buffer = {
            {"metal": "metal_fragments", "high_quality_metal": "hqm"}.get(
                str(resource), str(resource)
            ): max(0.0, float(amount))
            for resource, amount in buffer_raw.items()
        }
        for resource in ("wood", "stone", "metal_fragments", "hqm", "scrap", "sulfur"):
            upkeep_buffer.setdefault(resource, 0.0)

        family_surnames = tuple(str(item) for item in raw.get("family_surnames", []))
        if not family_surnames:
            family_surnames = ("Ashford", "Voss", "Kael", "Mire", "Orin", "Thorne")
        return cls(
            schedules=schedules,
            servers=tuple(servers),
            regions=regions,
            player_names=names,
            schedule_order=schedule_order,
            chat_styles=tuple(str(style) for style in defaults.get("chat_styles", ["short"])),
            boost_levels=boost_levels,
            daily_play_minutes=_range(defaults, "daily_play_minutes", (120.0, 255.0)),
            migration_frequency=_range(defaults, "migration_frequency", (7.0, 11.0)),
            activity_ranges={
                key: _range(activity, key, (0.0, 1.0))
                for key in (
                    "aggression_level",
                    "risk_tolerance",
                    "building_interest",
                    "raiding_interest",
                    "social_interest",
                    "trade_interest",
                )
            },
            error_ranges={
                key: _range(errors, key, (0.0, 0.1))
                for key in (
                    "aim_error_rate",
                    "movement_error_rate",
                    "building_error_rate",
                    "timing_error_rate",
                    "decision_error_rate",
                    "navigation_error_rate",
                )
            },
            chat_ranges={
                key: _range(chat, key, (0.0, 1.0))
                for key in (
                    "talkativeness",
                    "toxicity_level",
                    "humor_level",
                    "helpfulness_level",
                )
            },
            belief_systems=beliefs,
            factions=factions,
            crafting_recipes=recipes,
            upkeep_buffer=upkeep_buffer,
            family_surnames=family_surnames,
            return_to_base_timeout_ticks=max(0, int(raw.get("return_to_base_timeout_ticks", 3))),
            show_ai_tag=bool(raw.get("show_ai_tag", False)),
        )

    def sample(
        self,
        ranges: dict[str, tuple[float, float]],
        key: str,
        rng: random.Random,
    ) -> float:
        low, high = ranges[key]
        return rng.uniform(low, high)

    def schedule_for(self, index: int) -> ScheduleProfile:
        return self.schedules[self.schedule_order[index % len(self.schedule_order)]]
