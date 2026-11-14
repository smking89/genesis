"""Human-like Rust chat generation and tick-based delivery for GENESIS.

The simulation stays deterministic: no wall-clock sleeps are used.  Chat is
queued against simulation ticks, coalesced by event id, and released by the
service on a later tick.
"""

from __future__ import annotations

import math
import random
from collections.abc import Iterable
from dataclasses import dataclass, field, replace
from string import Formatter
from typing import Any

from .models import GenesisEvent

GRID_CELL_SIZE = 146.3
_ALPHABET = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"

# Buckets are intentionally short and lowercase.  The renderer applies style,
# typos and context-specific placeholders after selection.
CHAT_TEMPLATES: dict[str, tuple[str, ...]] = {
    "kill": (
        "gg",
        "gf",
        "wp",
        "nice shot",
        "bro is using an eoka in 2026 lmfao",
        "that was close",
    ),
    "death": (
        "back in a sec",
        "lost my kit again",
        "they were stacked",
        "bruh he was one hp",
    ),
    "raid": (
        "need two more for a push",
        "they are holed up at {monument}",
        "anyone got spare boom",
        "raid at {grid}, sound like heavy explosives",
        "who is holding {monument} right now?",
    ),
    "trade": (
        "selling scrap at the outpost",
        "anyone need low grade",
        "good trade",
        "hmu if you need {resource}",
    ),
    "ritual": (
        "the chant carried across the valley",
        "that was strange",
        "the sky changed",
    ),
    "greet": (
        "o/",
        "hey",
        "yo {player_name}",
        "anyone seen {target_name}?",
        "anyone building near {grid}?",
        "who is at {monument}?",
    ),
    "help": (
        "need a hand at the coast",
        "drop a marker and i'll come",
        "i can spare some meds",
        "anyone got extra metal frags? i'm hurting",
    ),
    "conflict": (
        "{target_name} shot first",
        "remember that",
        "we are not done",
        "nice scripting bro",
        "reported",
        "bro has zero game sense",
    ),
    "grudge": (
        "i remember what you did {target_name}",
        "this debt is not forgotten",
        "we will settle this",
        "bro really thought he could {offense}",
    ),
    "upkeep": (
        "upkeep is eating my base alive",
        "anyone got extra metal frags? i'm hurting",
        "need a base partner for next wipe, hmu",
    ),
    "location": (
        "who is controlling {monument} right now?",
        "{grid} grid is completely toxic",
        "raid at {grid}, sound like heavy explosives",
    ),
    "salt": (
        "{target_name} is actually dogwater",
        "bro {target_name} really just did that",
        "nice scripting bro",
        "reported",
        "bro has zero game sense",
        "imagine roofcamping at this point in the wipe",
        "wow nice doorcamp buddy",
    ),
    "post_combat": (
        "ggrr",
        "wow nice doorcamp buddy",
        "gf",
        "that was close",
    ),
}

_MOOD_BUCKETS: dict[str, tuple[str, ...]] = {
    "angry": ("salt", "post_combat"),
    "vengeful": ("salt", "grudge"),
    "excited": ("post_combat",),
    "stressed": ("upkeep",),
    "grieving": ("death",),
    "generous": ("trade", "help"),
}

_QWERTY_NEIGHBORS: dict[str, str] = {
    "a": "qwsz",
    "b": "vghn",
    "c": "xdfv",
    "d": "ersfxc",
    "e": "wsdr",
    "f": "rtgvcd",
    "g": "tyhbvf",
    "h": "yujnbg",
    "i": "ujko",
    "j": "uikmnh",
    "k": "ijlm",
    "l": "okp",
    "m": "njk",
    "n": "bhjm",
    "o": "iklp",
    "p": "ol",
    "q": "wa",
    "r": "edft",
    "s": "wedxza",
    "t": "rfgy",
    "u": "yhji",
    "v": "cfgb",
    "w": "qase",
    "x": "zsdc",
    "y": "tghu",
    "z": "asx",
}


def rust_grid(x: float, z: float, world_size: int = 4000) -> str:
    """Map Rust world coordinates to a grid label such as ``N13``."""
    world_size = int(world_size)
    if world_size <= 0:
        raise ValueError("world_size must be positive")
    cell = GRID_CELL_SIZE
    half = world_size / 2.0
    shifted_x = float(x) + half
    shifted_z = half - float(z)
    max_index = max(0, int(world_size / cell))
    col = max(0, min(max_index, int(shifted_x / cell)))
    row = max(0, min(max_index, int(shifted_z / cell)))
    return f"{_grid_column(col)}{row}"


translate_coordinates_to_rust_grid = rust_grid


def _grid_column(index: int) -> str:
    value = max(0, int(index)) + 1
    letters = ""
    while value:
        value, remainder = divmod(value - 1, len(_ALPHABET))
        letters = _ALPHABET[remainder] + letters
    return letters


def _template_fields(template: str) -> set[str]:
    return {
        field_name
        for _, field_name, _, _ in Formatter().parse(template)
        if field_name and not field_name.isdigit()
    }


def _available(template: str, context: dict[str, Any]) -> bool:
    return all(context.get(field_name) not in (None, "") for field_name in _template_fields(template))


def select_chat_template(
    event: str,
    *,
    profile: Any,
    mood: str,
    context: dict[str, Any],
    rng: random.Random,
) -> str | None:
    """Pick a context-appropriate template, falling back to the event bucket."""
    toxicity = float(getattr(profile, "toxicity_level", 0.0))
    helpfulness = float(getattr(profile, "helpfulness_level", 0.0))
    if mood in {"angry", "vengeful"}:
        # Angry players overwhelmingly post salt or fight recaps, even when the
        # underlying event was a raid or a location callout.
        buckets = ["salt", "post_combat"]
        if mood == "vengeful":
            buckets.append("grudge")
    elif mood == "generous":
        buckets = ["trade", "help"]
    else:
        buckets = [event] if event in CHAT_TEMPLATES else []
        buckets.extend(_MOOD_BUCKETS.get(mood, ()))
    if toxicity > 0.65 and event in {"kill", "death", "conflict", "raid"}:
        buckets.append("salt")
    if helpfulness > 0.7 and event in {"raid", "help"}:
        buckets.append("help")
    if not buckets:
        buckets.append("greet")

    choices: list[str] = []
    for bucket in dict.fromkeys(buckets):
        choices.extend(CHAT_TEMPLATES.get(bucket, ()))
    usable = [template for template in choices if _available(template, context)]
    if not usable:
        usable = [template for template in CHAT_TEMPLATES["greet"] if _available(template, context)]
    return rng.choice(usable) if usable else None


def format_chat(template: str, context: dict[str, Any]) -> str:
    """Format a template without leaking unresolved placeholders into chat."""

    class _Values(dict[str, Any]):
        def __missing__(self, key: str) -> str:
            return ""

    return template.format_map(_Values(context)).strip()


def apply_qwerty_typos(text: str, *, rng: random.Random, error_rate: float) -> str:
    """Apply deterministic QWERTY-neighbour slips to lowercase chat."""
    if error_rate <= 0.0 or not text:
        return text
    chars = list(text)
    for index, char in enumerate(chars):
        if char not in _QWERTY_NEIGHBORS or rng.random() >= error_rate:
            continue
        if rng.random() < 0.8:
            chars[index] = rng.choice(_QWERTY_NEIGHBORS[char])
        else:
            chars[index] = ""
    result = "".join(chars)
    return result if result.strip() else text


def add_chat_noise(text: str, *, rng: random.Random, chance: float = 0.08) -> str:
    """Occasionally stretch a letter or add Rust-chat punctuation spam."""
    if not text or rng.random() >= chance:
        return text
    letters = [char for char in text if char.isalpha()]
    if letters and rng.random() < 0.5:
        letter = rng.choice(letters)
        return text.replace(letter, letter * 3, 1)
    return text.rstrip(".!?") + rng.choice(("??", "!!", "..."))


class QWERTYTypoGenerator:
    """Small compatibility wrapper for callers that prefer a generator object."""

    def __init__(self, seed: int | str = 0) -> None:
        self.rng = random.Random(seed)

    def introduce_typos(self, text: str, error_rate: float = 0.05) -> str:
        return apply_qwerty_typos(text, rng=self.rng, error_rate=error_rate)


@dataclass(slots=True)
class QueuedChat:
    event: GenesisEvent
    release_tick: int
    event_id: str
    priority: int = 1


@dataclass(slots=True)
class ChatConcurrencyFilter:
    """Cap replies to one logical incident so chat is not flooded."""

    max_replies_per_event: int = 1
    active_event_claims: dict[str, int] = field(default_factory=dict)

    def claim(self, event_id: str) -> bool:
        if not event_id:
            return True
        count = self.active_event_claims.get(event_id, 0)
        if count >= self.max_replies_per_event:
            return False
        self.active_event_claims[event_id] = count + 1
        return True

    try_claim_event_response = claim

    def prune(self, pending_event_ids: Iterable[str]) -> None:
        pending = set(pending_event_ids)
        self.active_event_claims = {
            event_id: count for event_id, count in self.active_event_claims.items() if event_id in pending
        }


@dataclass(slots=True)
class DelayedChatQueue:
    """Store chat until a later simulation tick; never sleeps the engine."""

    seconds_per_tick: float = 60.0
    min_delay_ticks: int = 1
    queue: list[QueuedChat] = field(default_factory=list)

    def delay_ticks(self, event: GenesisEvent) -> int:
        text = str(event.payload.get("message", ""))
        rng = random.Random(f"{event.actor}:{event.tick}:{text}")
        total_seconds = rng.uniform(1.5, 3.2) + len(text) * 0.035
        return max(self.min_delay_ticks, math.ceil(total_seconds / max(0.01, self.seconds_per_tick)))

    def calculate_typing_delay_in_ticks(self, text: str) -> int:
        rng = random.Random(text)
        total_seconds = rng.uniform(1.5, 3.2) + len(text) * 0.035
        return max(self.min_delay_ticks, math.ceil(total_seconds / max(0.01, self.seconds_per_tick)))

    def enqueue(
        self,
        event: GenesisEvent,
        *,
        current_tick: int,
        event_id: str,
        priority: int = 1,
        force_ticks: int | None = None,
    ) -> QueuedChat:
        delay = self.delay_ticks(event) if force_ticks is None else max(1, int(force_ticks))
        queued = QueuedChat(
            event=event,
            release_tick=int(current_tick) + delay,
            event_id=event_id,
            priority=int(priority),
        )
        self.queue.append(queued)
        return queued

    def release(self, current_tick: int) -> list[GenesisEvent]:
        ready = [queued for queued in self.queue if current_tick >= queued.release_tick]
        self.queue = [queued for queued in self.queue if current_tick < queued.release_tick]
        ready.sort(key=lambda queued: (queued.release_tick, -queued.priority, queued.event_id))
        return [replace(queued.event, tick=int(current_tick)) for queued in ready]

    extract_ready_messages = release

    def interrupt(self, agent_ids: Iterable[str]) -> int:
        interrupted = {str(agent_id) for agent_id in agent_ids if agent_id}
        if not interrupted:
            return 0
        before = len(self.queue)
        self.queue = [
            queued
            for queued in self.queue
            if queued.event.actor not in interrupted
            and str(queued.event.payload.get("ai_id", "")) not in interrupted
        ]
        return before - len(self.queue)


@dataclass(slots=True)
class ChatPipeline:
    """Coalesce, delay, prioritize and release chat events for the bridge."""

    queue: DelayedChatQueue = field(default_factory=DelayedChatQueue)
    filter: ChatConcurrencyFilter = field(default_factory=ChatConcurrencyFilter)

    def submit(self, event: GenesisEvent, *, current_tick: int) -> QueuedChat | None:
        if event.kind != "chat" or event.visibility != "public":
            return None
        event_id = str(
            event.payload.get("event_id")
            or f"{event.tick}:{event.server_id}:{event.zone_id}:{event.target}:{event.kind}"
        )
        if not self.filter.claim(event_id):
            return None
        priority = int(event.payload.get("priority", 1) or 1)
        if priority >= 3:
            self.queue.queue = [
                queued
                for queued in self.queue.queue
                if not (queued.event.actor == event.actor and queued.priority < 3)
            ]
        queued = self.queue.enqueue(
            event,
            current_tick=current_tick,
            event_id=event_id,
            priority=priority,
            force_ticks=1 if priority >= 3 else None,
        )
        self.filter.prune(queued_event_ids(self.queue.queue))
        return queued

    def release(self, current_tick: int) -> list[GenesisEvent]:
        ready = self.queue.release(current_tick)
        self.filter.prune(queued_event_ids(self.queue.queue))
        return ready

    def interrupt(self, agent_ids: Iterable[str]) -> int:
        count = self.queue.interrupt(agent_ids)
        self.filter.prune(queued_event_ids(self.queue.queue))
        return count

    def summary(self) -> dict[str, Any]:
        return {
            "pending": len(self.queue.queue),
            "claimed_events": len(self.filter.active_event_claims),
        }


def queued_event_ids(queue: list[QueuedChat]) -> set[str]:
    return {queued.event_id for queued in queue}
