"""Adaptive learning models for KOBA GENESIS.

The learners in this module only consume anonymised observations. In particular,
``UsernameLearner`` stores aggregate style counts and hashes, never raw human
names or platform identifiers.
"""

from __future__ import annotations

import hashlib
import random
import re
from collections.abc import Iterable
from dataclasses import dataclass, field
from typing import Any

from .models import GenesisEvent

_PREFIX_RE = re.compile(r"^(?P<prefix>\[[^\]\n]{1,16}\]|\([^\)\n]{1,16}\)|\{[^\}\n]{1,16}\}|<[^>\n]{1,16}>|[A-Z0-9]{2,8}[|_])")
_SUFFIX_RE = re.compile(r"(?P<suffix>[|_-][A-Za-z]{2,10})$")
_WORD_RE = re.compile(r"[A-Za-z]+")
_NUMBER_RE = re.compile(r"\d+")


def _weighted(rng: random.Random, weights: dict[str, int], fallback: str) -> str:
    if not weights:
        return fallback
    population = list(weights)
    total = sum(max(0, int(weights[item])) for item in population)
    if total <= 0:
        return fallback
    cursor = rng.randrange(total)
    for item in population:
        cursor -= max(0, int(weights[item]))
        if cursor < 0:
            return item
    return population[-1]


def _hash_name(name: str) -> str:
    return hashlib.sha256(name.strip().casefold().encode("utf-8")).hexdigest()[:32]


def _case_style(core: str) -> str:
    letters = "".join(char for char in core if char.isalpha())
    if not letters:
        return "mixed"
    if letters.isupper():
        return "upper"
    if letters.islower():
        return "lower"
    if letters[:1].isupper() and letters[1:].islower():
        return "title"
    return "mixed"


def _apply_case(core: str, style: str) -> str:
    if style == "upper":
        return core.upper()
    if style == "lower":
        return core.lower()
    if style == "title":
        return core[:1].upper() + core[1:].lower()
    return core


@dataclass(slots=True)
class UsernameLearner:
    """Learn formatting distributions without retaining raw human names."""

    observed: int = 0
    prefix_weights: dict[str, int] = field(default_factory=dict)
    suffix_weights: dict[str, int] = field(default_factory=dict)
    number_weights: dict[str, int] = field(default_factory=dict)
    case_weights: dict[str, int] = field(default_factory=dict)
    length_weights: dict[str, int] = field(default_factory=dict)
    word_count_weights: dict[str, int] = field(default_factory=dict)
    separator_weights: dict[str, int] = field(default_factory=dict)
    seen_name_hashes: set[str] = field(default_factory=set)

    def observe(self, name: str | None, *, weight: int = 1) -> bool:
        """Record one anonymised formatting observation."""
        if name is None:
            return False
        cleaned = str(name).strip()
        if not cleaned or len(cleaned) > 64:
            return False
        amount = max(1, int(weight))
        self.observed += amount
        self.seen_name_hashes.add(_hash_name(cleaned))
        remaining = cleaned
        prefix_match = _PREFIX_RE.match(remaining)
        if prefix_match:
            prefix = prefix_match.group("prefix")
            self.prefix_weights[prefix] = self.prefix_weights.get(prefix, 0) + amount
            remaining = remaining[prefix_match.end() :].strip()
        suffix_match = _SUFFIX_RE.search(remaining)
        if suffix_match:
            suffix = suffix_match.group("suffix")
            self.suffix_weights[suffix] = self.suffix_weights.get(suffix, 0) + amount
            remaining = remaining[: suffix_match.start()].strip()
        core = remaining or cleaned
        if _NUMBER_RE.search(core):
            mode = "trailing" if _NUMBER_RE.search(core) and core[-1].isdigit() else "embedded"
            self.number_weights[mode] = self.number_weights.get(mode, 0) + amount
        else:
            self.number_weights["none"] = self.number_weights.get("none", 0) + amount
        self.case_weights[_case_style(core)] = self.case_weights.get(_case_style(core), 0) + amount
        length = max(1, min(32, len(cleaned)))
        self.length_weights[str(length)] = self.length_weights.get(str(length), 0) + amount
        words = len(_WORD_RE.findall(core))
        word_count = max(1, min(4, words or 1))
        self.word_count_weights[str(word_count)] = (
            self.word_count_weights.get(str(word_count), 0) + amount
        )
        for separator in ("_", "-", "."):
            if separator in core:
                self.separator_weights[separator] = (
                    self.separator_weights.get(separator, 0) + amount
                )
        return True

    def learn(self, name: str | None, *, weight: int = 1) -> bool:
        return self.observe(name, weight=weight)

    def generate(
        self,
        seed: int = 0,
        index: int = 0,
        base_names: Iterable[str] | None = None,
        existing_names: Iterable[str] | None = None,
    ) -> str:
        """Generate a fresh handle that follows the observed style envelope."""
        bases = [str(name).strip() for name in (base_names or []) if str(name).strip()]
        if not bases:
            bases = ["Mara", "Vorn", "Kael", "Sable", "Rook", "Vesna"]
        taken = {str(name).strip().casefold() for name in (existing_names or [])}
        rng = random.Random(f"{self.observed}:{seed}:{index}:username")
        prefix_chance = min(1.0, sum(self.prefix_weights.values()) / max(1, self.observed))
        suffix_chance = min(1.0, sum(self.suffix_weights.values()) / max(1, self.observed))
        prefix = _weighted(rng, self.prefix_weights, "") if rng.random() < prefix_chance else ""
        suffix = _weighted(rng, self.suffix_weights, "") if rng.random() < suffix_chance else ""
        case = _weighted(rng, self.case_weights, "title")
        word_count = int(_weighted(rng, self.word_count_weights, "1"))
        separator = _weighted(rng, self.separator_weights, "")
        length_target = int(_weighted(rng, self.length_weights, "0"))
        first = re.sub(r"[^A-Za-z0-9]", "", rng.choice(bases)) or "Mara"
        parts = [first]
        for _ in range(max(0, word_count - 1)):
            extra = re.sub(r"[^A-Za-z0-9]", "", rng.choice(bases)) or "Vale"
            parts.append(extra)
        core = separator.join(parts) if separator else "".join(parts)
        number_mode = _weighted(rng, self.number_weights, "none")
        if number_mode == "trailing":
            core += str(rng.randint(1, 99))
        elif number_mode == "embedded":
            core = core[:2] + str(rng.randint(1, 9)) + core[2:]
        if length_target:
            core_budget = max(3, length_target - len(prefix) - len(suffix))
            core = core[:core_budget]
        core = _apply_case(core, case)
        candidate = f"{prefix}{core}{suffix}"
        for attempt in range(1, 80):
            if (
                candidate
                and candidate.casefold() not in taken
                and _hash_name(candidate) not in self.seen_name_hashes
            ):
                return candidate
            variation = random.Random(f"{seed}:{index}:retry:{attempt}")
            candidate = f"{prefix}{_apply_case(core, case)}{suffix}{variation.randint(1, 999)}"
        return f"Citizen{seed}{index}{random.Random(seed + index).randint(100, 999)}"

    def generate_username(
        self,
        seed: int = 0,
        index: int = 0,
        base_names: Iterable[str] | None = None,
        existing_names: Iterable[str] | None = None,
    ) -> str:
        return self.generate(seed, index, base_names, existing_names)

    def generate_name(
        self,
        seed: int = 0,
        index: int = 0,
        base_names: Iterable[str] | None = None,
        existing_names: Iterable[str] | None = None,
    ) -> str:
        return self.generate(seed, index, base_names, existing_names)

    def summary(self) -> dict[str, Any]:
        return {
            "observed": self.observed,
            "prefixes": sorted(self.prefix_weights, key=lambda key: (-self.prefix_weights[key], key))[:5],
            "number_styles": dict(self.number_weights),
            "case_styles": dict(self.case_weights),
            "length_styles": dict(self.length_weights),
            "word_counts": dict(self.word_count_weights),
            "unique_names_seen": len(self.seen_name_hashes),
        }


@dataclass(slots=True)
class EncounterProfile:
    key: str
    monument_id: str = ""
    island: str = ""
    gear_tier: str = ""
    attempts: int = 0
    wins: int = 0
    losses: int = 0
    kills: int = 0
    deaths: int = 0
    solo_attempts: int = 0
    solo_wins: int = 0
    group_attempts: int = 0
    group_wins: int = 0
    weapon_wins: dict[str, int] = field(default_factory=dict)
    healing_wins: dict[str, float] = field(default_factory=dict)
    route_attempts: dict[str, int] = field(default_factory=dict)
    route_wins: dict[str, int] = field(default_factory=dict)
    route_losses: dict[str, int] = field(default_factory=dict)
    last_tick: int = 0

    @property
    def success_rate(self) -> float:
        return self.wins / self.attempts if self.attempts else 0.0

    @property
    def solo_rate(self) -> float:
        return self.solo_wins / self.solo_attempts if self.solo_attempts else 0.0

    @property
    def group_rate(self) -> float:
        return self.group_wins / self.group_attempts if self.group_attempts else 0.0


@dataclass(slots=True)
class PlaystyleAdvice:
    escort_required: bool = False
    escort_score: float = 0.0
    preferred_weapon: str = ""
    preferred_route: str = ""
    healing_ratio: float = 0.5
    success_rate: float = 0.0
    confidence: float = 0.0
    samples: int = 0

    def as_dict(self) -> dict[str, Any]:
        return {
            "escort_required": self.escort_required,
            "escort_score": round(self.escort_score, 3),
            "preferred_weapon": self.preferred_weapon,
            "preferred_route": self.preferred_route,
            "healing_ratio": round(self.healing_ratio, 3),
            "success_rate": round(self.success_rate, 3),
            "confidence": round(self.confidence, 3),
            "samples": self.samples,
        }


@dataclass(slots=True)
class PlaystyleMemory:
    """Outcome memory for monuments, gear tiers, routes and weapon kits."""

    profiles: dict[str, EncounterProfile] = field(default_factory=dict)
    observations: int = 0
    last_tick: int = 0

    @staticmethod
    def make_key(monument_id: str = "", island: str = "", gear_tier: str = "") -> str:
        return f"{monument_id or 'unknown'}|{island or 'unknown'}|{gear_tier or 'tier0'}"

    def profile(
        self,
        monument_id: str = "",
        island: str = "",
        gear_tier: str = "",
    ) -> EncounterProfile:
        key = self.make_key(monument_id, island, gear_tier)
        record = self.profiles.get(key)
        if record is None:
            record = EncounterProfile(
                key=key,
                monument_id=str(monument_id),
                island=str(island),
                gear_tier=str(gear_tier),
            )
            self.profiles[key] = record
        return record

    def observe(
        self,
        kind: str,
        *,
        monument_id: str = "",
        island: str = "",
        gear_tier: str = "",
        outcome: str = "",
        group_size: int = 1,
        weapon: str = "",
        healing: float = 0.0,
        route: str = "",
        tick: int = 0,
    ) -> EncounterProfile:
        record = self.profile(monument_id, island, gear_tier)
        kind = str(kind)
        outcome = str(outcome).casefold()
        record.attempts += 1
        record.last_tick = int(tick)
        self.observations += 1
        self.last_tick = int(tick)
        grouped = int(group_size) > 1
        if grouped:
            record.group_attempts += 1
        else:
            record.solo_attempts += 1
        win = outcome in {
            "win",
            "won",
            "victory",
            "success",
            "successful",
            "survived",
            "killed",
            "human_killed",
        }
        loss = outcome in {
            "loss",
            "lost",
            "defeat",
            "retreat",
            "died",
            "death",
            "failed",
            "wiped",
        }
        if kind == "ai_killed_human":
            win = True
        elif kind == "ai_died":
            win = False
            loss = True
        elif kind in {"monument_contested", "raid_outcome"} and not (win or loss):
            win = bool(outcome in {"contested", "held"})
        if win:
            record.wins += 1
            if grouped:
                record.group_wins += 1
            else:
                record.solo_wins += 1
            if weapon:
                record.weapon_wins[weapon] = record.weapon_wins.get(weapon, 0) + 1
            if healing > 0:
                record.healing_wins[weapon or "kit"] = (
                    record.healing_wins.get(weapon or "kit", 0.0) + float(healing)
                )
        elif loss:
            record.losses += 1
            if route:
                record.route_losses[route] = record.route_losses.get(route, 0) + 1
        if kind == "ai_killed_human":
            record.kills += 1
        if kind == "ai_died":
            record.deaths += 1
        if route:
            record.route_attempts[route] = record.route_attempts.get(route, 0) + 1
            if win:
                record.route_wins[route] = record.route_wins.get(route, 0) + 1
        return record

    def record(self, kind: str, **kwargs: Any) -> EncounterProfile:
        return self.observe(kind, **kwargs)

    def record_outcome(self, kind: str, **kwargs: Any) -> EncounterProfile:
        return self.observe(kind, **kwargs)

    def observe_event(self, event: GenesisEvent) -> EncounterProfile | None:
        if event.kind not in {
            "ai_died",
            "ai_killed_human",
            "monument_contested",
            "raid_outcome",
        }:
            return None
        payload = event.payload or {}
        return self.observe(
            event.kind,
            monument_id=str(payload.get("monument_id") or payload.get("monument") or event.zone_id),
            island=str(payload.get("island") or payload.get("island_id") or ""),
            gear_tier=str(payload.get("gear_tier") or payload.get("tier") or ""),
            outcome=str(payload.get("outcome") or ""),
            group_size=int(payload.get("group_size", payload.get("members", 1)) or 1),
            weapon=str(payload.get("weapon") or payload.get("weapon_shortname") or ""),
            healing=float(payload.get("healing", payload.get("healing_ratio", 0.0)) or 0.0),
            route=str(payload.get("route") or payload.get("farming_route") or ""),
            tick=event.tick,
        )

    def _matching(
        self,
        monument_id: str = "",
        island: str = "",
        gear_tier: str = "",
    ) -> list[EncounterProfile]:
        result = []
        for record in self.profiles.values():
            if monument_id and record.monument_id != monument_id:
                continue
            if island and record.island != island:
                continue
            if gear_tier and record.gear_tier != gear_tier:
                continue
            result.append(record)
        return result

    def recommendation(
        self,
        monument_id: str = "",
        gear_tier: str = "",
        island: str = "",
    ) -> PlaystyleAdvice:
        records = self._matching(monument_id, island, gear_tier)
        if not records:
            return PlaystyleAdvice()
        attempts = sum(record.attempts for record in records)
        wins = sum(record.wins for record in records)
        solo_attempts = sum(record.solo_attempts for record in records)
        solo_wins = sum(record.solo_wins for record in records)
        group_attempts = sum(record.group_attempts for record in records)
        group_wins = sum(record.group_wins for record in records)
        solo_rate = solo_wins / solo_attempts if solo_attempts else 0.0
        group_rate = group_wins / group_attempts if group_attempts else 0.0
        escort = (
            (group_attempts >= 2 and group_rate > solo_rate + 0.10 and solo_rate < 0.55)
            or (solo_attempts >= 2 and solo_wins == 0 and group_wins > 0)
            or (solo_attempts >= 2 and solo_wins == 0)
        )
        weapon_wins: dict[str, int] = {}
        route_attempts: dict[str, int] = {}
        route_wins: dict[str, int] = {}
        route_losses: dict[str, int] = {}
        healing_values: list[float] = []
        for record in records:
            for weapon, count in record.weapon_wins.items():
                weapon_wins[weapon] = weapon_wins.get(weapon, 0) + count
            for route, count in record.route_attempts.items():
                route_attempts[route] = route_attempts.get(route, 0) + count
            for route, count in record.route_wins.items():
                route_wins[route] = route_wins.get(route, 0) + count
            for route, count in record.route_losses.items():
                route_losses[route] = route_losses.get(route, 0) + count
            healing_values.extend(record.healing_wins.values())
        weapon = max(weapon_wins, key=lambda item: (weapon_wins[item], item), default="")
        route = max(
            route_attempts,
            key=lambda item: (
                route_wins.get(item, 0) / route_attempts[item],
                route_wins.get(item, 0),
                -route_losses.get(item, 0),
                item,
            ),
            default="",
        )
        healing = min(2.0, sum(healing_values) / len(healing_values)) if healing_values else 0.5
        return PlaystyleAdvice(
            escort_required=escort,
            escort_score=round(max(0.0, group_rate - solo_rate), 3),
            preferred_weapon=weapon,
            preferred_route=route,
            healing_ratio=healing,
            success_rate=wins / attempts if attempts else 0.0,
            confidence=min(1.0, attempts / 10.0),
            samples=attempts,
        )

    def summary(self) -> dict[str, Any]:
        return {
            "observations": self.observations,
            "monuments": len({record.monument_id for record in self.profiles.values()}),
            "profiles": len(self.profiles),
            "last_tick": self.last_tick,
        }


@dataclass(slots=True)
class BaseTemplate:
    key: str
    upgrade_order: tuple[str, ...] = ()
    honeycomb_count: int = 0
    door_tier: str = ""
    observations: int = 0
    raids: int = 0
    survived: int = 0
    survival_duration: float = 0.0
    durability_score: float = 0.0
    last_tick: int = 0

    def as_dict(self) -> dict[str, Any]:
        return {
            "key": self.key,
            "upgrade_order": list(self.upgrade_order),
            "honeycomb_count": self.honeycomb_count,
            "door_tier": self.door_tier,
            "observations": self.observations,
            "raids": self.raids,
            "survived": self.survived,
            "survival_duration": round(self.survival_duration, 2),
            "durability_score": round(self.durability_score, 2),
            "last_tick": self.last_tick,
        }


@dataclass(slots=True)
class BuildLearner:
    """Score base upgrade templates by observed raid durability."""

    templates: dict[str, BaseTemplate] = field(default_factory=dict)
    observations: int = 0
    last_tick: int = 0

    @staticmethod
    def normalize_order(order: Any) -> tuple[str, ...]:
        if isinstance(order, str):
            parts = re.split(r"\s*(?:>|,|->|/)\s*", order)
        elif isinstance(order, (list, tuple)):
            parts = list(order)
        else:
            parts = []
        aliases = {
            "sheet_metal": "metal",
            "sheetmetal": "metal",
            "sheet metal": "metal",
            "hqm": "armored",
            "high_quality_metal": "armored",
        }
        normalized = []
        for part in parts:
            value = str(part).strip().casefold()
            if value:
                normalized.append(aliases.get(value, value))
        return tuple(normalized)

    def observe(
        self,
        *,
        upgrade_order: Any = (),
        upgrade_sequence: Any = None,
        honeycomb_count: int = 0,
        door_tier: str = "",
        survival_duration: float = 0.0,
        raid_duration: float | None = None,
        survived: bool = False,
        raid_survived: bool | None = None,
        raid_completed: bool = False,
        template_id: str = "",
        tick: int = 0,
    ) -> BaseTemplate:
        if upgrade_sequence is not None:
            upgrade_order = upgrade_sequence
        if raid_duration is not None:
            survival_duration = raid_duration
        if raid_survived is not None:
            survived = raid_survived
        order = self.normalize_order(upgrade_order)
        key = template_id or (">".join(order) if order else f"custom:{door_tier}:{honeycomb_count}")
        template = self.templates.get(key)
        if template is None:
            template = BaseTemplate(key=key, upgrade_order=order)
            self.templates[key] = template
        template.observations += 1
        template.last_tick = int(tick)
        if order:
            template.upgrade_order = order
        template.honeycomb_count = max(template.honeycomb_count, int(honeycomb_count))
        template.door_tier = str(door_tier) or template.door_tier
        self.observations += 1
        self.last_tick = int(tick)
        if raid_completed or survived or survival_duration > 0:
            door_score = {"wood": 10.0, "stone": 25.0, "metal": 50.0, "hqm": 75.0, "armored": 100.0}.get(
                template.door_tier.casefold(),
                0.0,
            )
            durability = float(survival_duration) + (120.0 if survived else 0.0)
            durability += min(60.0, template.honeycomb_count * 0.5) + door_score
            template.raids += 1
            if survived:
                template.survived += 1
            template.survival_duration += float(survival_duration)
            if template.raids == 1:
                template.durability_score = durability
            else:
                template.durability_score = (
                    template.durability_score * (template.raids - 1) + durability
                ) / template.raids
        return template

    def record(self, **kwargs: Any) -> BaseTemplate:
        return self.observe(**kwargs)

    def record_base(self, **kwargs: Any) -> BaseTemplate:
        return self.observe(**kwargs)

    def record_raid(self, **kwargs: Any) -> BaseTemplate:
        kwargs.setdefault("raid_completed", True)
        return self.observe(**kwargs)

    def observe_event(self, event: GenesisEvent) -> BaseTemplate | None:
        if event.kind not in {"base_observed", "raid_completed"}:
            return None
        payload = event.payload or {}
        return self.observe(
            upgrade_order=(
                payload.get("upgrade_order")
                or payload.get("upgrade_sequence")
                or payload.get("order")
                or ()
            ),
            honeycomb_count=int(payload.get("honeycomb_count", payload.get("honeycomb", 0)) or 0),
            door_tier=str(payload.get("door_tier") or payload.get("door") or ""),
            survival_duration=float(
                payload.get(
                    "survival_duration",
                    payload.get("raid_duration", payload.get("duration", 0.0)),
                )
                or 0.0
            ),
            survived=bool(payload.get("survived", payload.get("raid_survived", False))),
            raid_completed=event.kind == "raid_completed",
            template_id=str(payload.get("template_id") or ""),
            tick=event.tick,
        )

    def recommend(self, minimum_observations: int = 1) -> BaseTemplate | None:
        candidates = [
            template
            for template in self.templates.values()
            if template.observations >= max(1, int(minimum_observations))
        ]
        if not candidates:
            return None
        return max(
            candidates,
            key=lambda template: (
                template.durability_score,
                template.observations,
                template.key,
            ),
        )

    def recommend_sequence(self, minimum_observations: int = 1) -> tuple[str, ...]:
        best = self.recommend(minimum_observations)
        return best.upgrade_order if best else ()

    def summary(self) -> dict[str, Any]:
        best = self.recommend()
        return {
            "observations": self.observations,
            "templates": len(self.templates),
            "best_sequence": list(best.upgrade_order) if best else [],
            "best_score": round(best.durability_score, 2) if best else 0.0,
            "last_tick": self.last_tick,
        }
