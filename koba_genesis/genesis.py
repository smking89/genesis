"""Genesis layer: personality, emotion, memory and adaptive decision making."""

from __future__ import annotations

import math
import random
from collections.abc import Iterable
from dataclasses import dataclass, field

from .models import (
    CompanionProgress,
    Decision,
    EmotionState,
    Memory,
    Personality,
    PlayerTacticProfile,
)


@dataclass(slots=True)
class DecisionResult:
    decision: Decision
    scores: dict[Decision, float]
    confidence: float


@dataclass(slots=True)
class GenesisAgent:
    npc_id: str
    seed: int
    personality: Personality = field(default_factory=Personality)
    emotions: EmotionState = field(default_factory=EmotionState)
    memories: list[Memory] = field(default_factory=list)
    player_profiles: dict[str, PlayerTacticProfile] = field(default_factory=dict)
    companion: CompanionProgress = field(default_factory=CompanionProgress)
    religion_id: str | None = None
    piety: float = 0.3
    zealotry: float = 0.1
    trauma: float = 0.0
    dream_count: int = 0
    last_dream_tick: int = -1
    history: list[str] = field(default_factory=list)

    @classmethod
    def from_seed(cls, npc_id: str, seed: int) -> GenesisAgent:
        rng = random.Random(seed)
        personality = Personality(
            bravery=rng.uniform(0.15, 0.9),
            empathy=rng.uniform(0.1, 0.95),
            superstition=rng.uniform(0.0, 0.9),
            aggression=rng.uniform(0.05, 0.95),
            logic=rng.uniform(0.15, 0.95),
            discipline=rng.uniform(0.1, 0.95),
            curiosity=rng.uniform(0.1, 0.95),
            trauma_sensitivity=rng.uniform(0.1, 0.9),
        )
        emotions = EmotionState(
            fear=rng.uniform(0.02, 0.3),
            anger=rng.uniform(0.0, 0.25),
            loyalty=rng.uniform(0.25, 0.85),
            confidence=rng.uniform(0.35, 0.75),
            attachment=rng.uniform(0.1, 0.55),
        )
        return cls(npc_id=npc_id, seed=seed, personality=personality, emotions=emotions)

    # ------------------------------------------------------------------
    # Memory
    # ------------------------------------------------------------------
    def remember(
        self,
        tick: int,
        kind: str,
        summary: str,
        *,
        intensity: float = 0.5,
        valence: float = 0.0,
        tags: Iterable[str] = (),
    ) -> Memory:
        memory = Memory(
            id=f"{self.npc_id}:mem:{len(self.memories) + 1}",
            tick=int(tick),
            kind=kind,
            summary=summary,
            intensity=min(1.0, max(0.0, float(intensity))),
            valence=min(1.0, max(-1.0, float(valence))),
            tags=tuple(tags),
        )
        self.memories.append(memory)
        return memory

    def recall(self, *, tags: Iterable[str] = (), limit: int = 5, tick: int = 0) -> list[Memory]:
        wanted = set(tags)
        scored: list[tuple[float, Memory]] = []
        for memory in self.memories:
            overlap = len(wanted & set(memory.tags)) if wanted else 0
            if wanted and overlap == 0:
                continue
            age = max(0, tick - memory.tick)
            recency = 1.0 / (1.0 + age / 24.0)
            score = memory.intensity * (0.7 + recency * 0.3) + overlap * 0.2
            scored.append((score, memory))
        scored.sort(key=lambda item: (-item[0], item[1].tick, item[1].id))
        return [memory for _, memory in scored[: max(1, limit)]]

    def consolidate_memories(self, tick: int, keep: int = 64) -> int:
        """Drop weak old memories and decay trauma that has not been reinforced."""
        if len(self.memories) > keep:
            self.memories.sort(
                key=lambda memory: (
                    memory.intensity * (1.0 / (1.0 + max(0, tick - memory.tick) / 48.0)),
                    memory.tick,
                ),
                reverse=True,
            )
            del self.memories[keep:]
        self.trauma = max(0.0, self.trauma * 0.995 - 0.002)
        return len(self.memories)

    # ------------------------------------------------------------------
    # Emotion and learning
    # ------------------------------------------------------------------
    def apply_event(
        self,
        kind: str,
        intensity: float,
        *,
        valence: float = 0.0,
        tick: int = 0,
        summary: str = "",
        tags: Iterable[str] = (),
    ) -> Memory:
        strength = min(1.0, max(0.0, float(intensity)))
        fear, anger, loyalty, guilt, confidence, attachment = (
            self.emotions.fear,
            self.emotions.anger,
            self.emotions.loyalty,
            self.emotions.guilt,
            self.emotions.confidence,
            self.emotions.attachment,
        )
        if kind in {"raid", "death", "disaster", "nightmare", "ambush"}:
            fear += 0.28 * strength
            anger += 0.20 * strength if kind != "nightmare" else 0.10 * strength
            confidence -= 0.12 * strength
            self.trauma = min(1.0, self.trauma + 0.20 * strength * self.personality.trauma_sensitivity)
        if kind in {"betrayal", "theft", "crime"}:
            anger += 0.25 * strength
            loyalty -= 0.18 * strength
            guilt += 0.05 * strength if kind == "betrayal" else 0.0
        if kind in {"victory", "rescue", "alliance", "ritual"}:
            confidence += 0.16 * strength
            loyalty += 0.08 * strength
            attachment += 0.07 * strength
            fear -= 0.10 * strength
        if kind in {"grief", "execution"}:
            attachment -= 0.12 * strength
            confidence -= 0.08 * strength
        if kind == "gift":
            attachment += 0.12 * strength
            loyalty += 0.10 * strength
        if kind == "ritual":
            self.piety = min(1.0, self.piety + 0.03 * strength)
            self.zealotry = min(1.0, self.zealotry + 0.02 * strength * self.personality.superstition)
        if kind == "betrayal":
            self.personality.empathy -= 0.01 * strength
            self.personality.aggression += 0.01 * strength
        if kind in {"victory", "rescue"}:
            self.personality.bravery += 0.006 * strength
            self.personality.discipline += 0.004 * strength
        self.emotions = EmotionState(
            fear=fear,
            anger=anger,
            loyalty=loyalty,
            guilt=guilt,
            confidence=confidence,
            attachment=attachment,
        ).clamped()
        self.personality = self.personality.clamped()
        memory = self.remember(
            tick,
            kind,
            summary or kind,
            intensity=strength,
            valence=valence,
            tags=tuple(set(tags) | {kind}),
        )
        self.history.append(f"{tick}:{kind}:{memory.summary}")
        del self.history[:-100]
        return memory

    def decay(self) -> None:
        e = self.emotions
        self.emotions = EmotionState(
            fear=e.fear * 0.97,
            anger=e.anger * 0.94,
            loyalty=e.loyalty * 0.999 + 0.001 * 0.5,
            guilt=e.guilt * 0.96,
            confidence=e.confidence * 0.985 + 0.015 * 0.5,
            attachment=e.attachment * 0.995,
        ).clamped()

    def sleep(self, tick: int) -> Memory | None:
        """Process unresolved fear into a nightmare and next-day reactivity."""
        if self.last_dream_tick == tick:
            return None
        self.last_dream_tick = tick
        risk = min(1.0, self.emotions.fear * 0.55 + self.trauma * 0.55)
        if risk < 0.42:
            return None
        rng = random.Random(f"{self.seed}:{tick}:dream")
        if rng.random() > risk:
            return None
        self.dream_count += 1
        self.emotions.fear = min(1.0, self.emotions.fear + 0.10)
        self.emotions.anger = min(1.0, self.emotions.anger + 0.06)
        self.emotions.confidence = max(0.0, self.emotions.confidence - 0.05)
        self.trauma = min(1.0, self.trauma + 0.04)
        return self.remember(
            tick,
            "nightmare",
            "A nightmare replays an old loss; the day starts tense.",
            intensity=0.45,
            valence=-0.7,
            tags=("nightmare", "trauma"),
        )

    # ------------------------------------------------------------------
    # Decisions
    # ------------------------------------------------------------------
    def decide(
        self,
        *,
        threat: float = 0.3,
        ally_need: float = 0.0,
        authority: float = 0.2,
        opportunity: float = 0.2,
        target_trust: float = 0.5,
        target_is_player: bool = False,
    ) -> DecisionResult:
        p, e = self.personality, self.emotions
        recent_fear = sum(m.intensity for m in self.recall(tags=("trauma",), limit=3)) / 3.0
        scores = {
            Decision.FIGHT: (
                p.aggression * 0.75
                + e.confidence * 0.45
                + p.bravery * 0.35
                - e.fear * 0.85
                - threat * 0.65
                - recent_fear * 0.25
            ),
            Decision.FLEE: (
                e.fear * 1.0
                + p.trauma_sensitivity * threat * 0.55
                + (1.0 - p.bravery) * 0.35
                - e.confidence * 0.25
            ),
            Decision.OBEY: (
                p.discipline * 0.8
                + e.loyalty * 0.55
                + authority * 0.45
                - e.anger * 0.35
                - p.aggression * 0.1
            ),
            Decision.BETRAY: (
                e.anger * 0.85
                + (1.0 - e.loyalty) * 0.4
                + opportunity * 0.55
                + p.aggression * 0.2
                - p.empathy * target_trust * 0.6
                - p.discipline * 0.25
            ),
            Decision.PROTECT: (
                p.empathy * 0.75
                + e.attachment * 0.55
                + ally_need * 0.65
                + e.loyalty * 0.25
                - e.fear * 0.35
                - (0.15 if target_is_player else 0.0)
            ),
        }
        winner = max(scores, key=lambda choice: (scores[choice], -list(scores).index(choice)))
        ordered = sorted(scores.values(), reverse=True)
        margin = ordered[0] - ordered[1] if len(ordered) > 1 else ordered[0]
        confidence = min(1.0, max(0.05, 0.5 + margin * 0.45))
        return DecisionResult(decision=winner, scores=scores, confidence=confidence)

    # ------------------------------------------------------------------
    # Player learning / companion progression
    # ------------------------------------------------------------------
    def observe_player(
        self,
        player_id: str,
        action: str,
        *,
        weapon: str | None = None,
        intensity: float = 1.0,
    ) -> PlayerTacticProfile:
        profile = self.player_profiles.get(player_id)
        if profile is None:
            profile = PlayerTacticProfile(player_id=player_id)
            self.player_profiles[player_id] = profile
        profile.observations += 1
        step = max(0.005, 0.035 * min(1.0, max(0.05, intensity)))
        if action in {"push", "rush", "engage"}:
            profile.aggression = min(1.0, profile.aggression + step)
        elif action in {"camp", "sneak", "ambush"}:
            profile.stealth = min(1.0, profile.stealth + step)
        elif action in {"reload", "reload_cancel", "weapon_swap"}:
            profile.reload_habit = min(1.0, profile.reload_habit + step)
        elif action in {"strafe", "crouch", "jump"}:
            profile.movement = min(1.0, profile.movement + step)
        elif action in {"flank", "rotate"}:
            profile.flanking = min(1.0, profile.flanking + step)
        elif action in {"retreat", "disengage"}:
            profile.retreat_timing = min(1.0, profile.retreat_timing + step)
        if weapon:
            profile.preferred_weapon = weapon
        return profile

    def counterplay(self, player_id: str) -> list[str]:
        profile = self.player_profiles.get(player_id)
        if profile is None:
            return ["Hold cover and gather information before committing."]
        plan: list[str] = []
        if profile.aggression > 0.62:
            plan.append("Pre-aim the next corner and punish the push.")
        if profile.reload_habit > 0.6:
            plan.append("Pressure the reload window instead of resetting the fight.")
        if profile.flanking > 0.6:
            plan.append("Watch the flank route and leave a fallback trap.")
        if profile.retreat_timing > 0.65:
            plan.append("Cut the retreat lane before the first shot.")
        if profile.stealth > 0.62:
            plan.append("Use sound and light discipline; avoid open sightlines.")
        if not plan:
            plan.append("Mirror their spacing and force a mid-range trade.")
        return plan

    def award_companion_xp(self, amount: int) -> int:
        return self.companion.add_xp(amount)

    def dream_pressure(self) -> float:
        return min(1.0, self.emotions.fear * 0.5 + self.trauma * 0.5)

    def emotional_contagion(self, source: EmotionState, strength: float = 0.1) -> None:
        blend = min(0.5, max(0.0, strength))
        self.emotions = EmotionState(
            fear=self.emotions.fear * (1 - blend) + source.fear * blend,
            anger=self.emotions.anger * (1 - blend) + source.anger * blend,
            loyalty=self.emotions.loyalty * (1 - blend) + source.loyalty * blend,
            guilt=self.emotions.guilt * (1 - blend) + source.guilt * blend,
            confidence=self.emotions.confidence * (1 - blend) + source.confidence * blend,
            attachment=self.emotions.attachment * (1 - blend) + source.attachment * blend,
        ).clamped()

    def utility(self, decision: Decision, context: dict[str, float]) -> float:
        """Expose the raw utility for inspection and tests."""
        return self.decide(
            threat=context.get("threat", 0.3),
            ally_need=context.get("ally_need", 0.0),
            authority=context.get("authority", 0.2),
            opportunity=context.get("opportunity", 0.2),
            target_trust=context.get("target_trust", 0.5),
            target_is_player=bool(context.get("target_is_player", 0.0)),
        ).scores[decision]

    def sanity(self) -> float:
        """A bounded check used by health endpoints and the demo."""
        return math.fsum(
            (
                self.emotions.fear,
                self.emotions.anger,
                self.emotions.loyalty,
                self.emotions.confidence,
            )
        )
