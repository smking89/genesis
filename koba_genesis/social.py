"""Friendship, clan and social simulation for KOBA GENESIS."""

from __future__ import annotations

import random
from dataclasses import dataclass, field

from .genesis import GenesisAgent
from .models import Activity, ActivityProfile, ChatBehaviorProfile, Clan, Friendship


@dataclass(slots=True)
class SocialGraph:
    friendships: list[Friendship] = field(default_factory=list)
    rivalries: list[Friendship] = field(default_factory=list)
    clans: list[Clan] = field(default_factory=list)
    last_clan_tick: int = -1
    _friend_index: dict[tuple[str, str], Friendship] = field(default_factory=dict, repr=False)
    _adjacency: dict[str, dict[str, float]] = field(default_factory=dict, repr=False)

    def _ensure_index(self) -> None:
        if len(self._friend_index) == len(self.friendships) and self._adjacency:
            return
        self._friend_index = {}
        self._adjacency = {}
        for record in self.friendships:
            a, b = record.ai_player_id, record.friend_ai_player_id
            self._friend_index[self._key(a, b)] = record
            self._adjacency.setdefault(a, {})[b] = record.friendship_strength
            self._adjacency.setdefault(b, {})[a] = record.friendship_strength

    @staticmethod
    def _key(a: str, b: str) -> tuple[str, str]:
        return (a, b) if a <= b else (b, a)

    def _find(self, records: list[Friendship], a: str, b: str) -> Friendship | None:
        key = self._key(a, b)
        if records is self.friendships:
            self._ensure_index()
            return self._friend_index.get(key)
        for record in records:
            if self._key(record.ai_player_id, record.friend_ai_player_id) == key:
                return record
        return None

    def strength(self, a: str, b: str) -> float:
        self._ensure_index()
        return self._adjacency.get(a, {}).get(b, 0.0)

    def relationship(self, a: str, b: str) -> str:
        rival = self._find(self.rivalries, a, b)
        if rival is not None and rival.relationship_type in {"rival", "blood_enemy"}:
            return rival.relationship_type
        record = self._find(self.friendships, a, b)
        if record is not None:
            return record.relationship_type
        return rival.relationship_type if rival else "none"

    def set_relationship(self, a: str, b: str, relationship_type: str, *, tick: int = -1) -> Friendship:
        record = self._find(self.friendships, a, b)
        if record is None:
            record = self.interact(a, b, tick=tick, delta=0.0)
        record.relationship_type = str(relationship_type)
        record.last_updated_tick = tick
        record.trust = max(record.trust, min(100.0, record.friendship_strength))
        return record

    def rivalry(self, a: str, b: str) -> float:
        record = self._find(self.rivalries, a, b)
        return record.friendship_strength if record else 0.0

    def interact(
        self,
        a: str,
        b: str,
        *,
        tick: int,
        delta: float = 2.0,
        server_overlap: bool = False,
        relationship_type: str | None = None,
    ) -> Friendship:
        if a == b:
            raise ValueError("an AI player cannot befriend itself")
        if a > b:
            a, b = b, a
        record = self._find(self.friendships, a, b)
        if record is None:
            record = Friendship(
                ai_player_id=a,
                friend_ai_player_id=b,
                relationship_type=relationship_type or "friend",
            )
            self.friendships.append(record)
            self._friend_index[(a, b)] = record
        record.friendship_strength = min(100.0, max(0.0, record.friendship_strength + float(delta)))
        self._adjacency.setdefault(a, {})[b] = record.friendship_strength
        self._adjacency.setdefault(b, {})[a] = record.friendship_strength
        record.last_played_together = tick
        record.last_updated_tick = tick
        if relationship_type is not None:
            record.relationship_type = str(relationship_type)
        elif record.relationship_type == "friend" and record.friendship_strength >= 70.0:
            record.relationship_type = "best_friend"
        record.trust = max(record.trust, min(100.0, record.friendship_strength))
        if server_overlap:
            record.preferred_server_overlap_score = min(
                100.0, record.preferred_server_overlap_score + abs(float(delta)) * 0.8
            )
        return record

    def conflict(
        self,
        a: str,
        b: str,
        *,
        tick: int,
        delta: float = 4.0,
        relationship_type: str | None = None,
    ) -> Friendship:
        if a == b:
            raise ValueError("an AI player cannot rival itself")
        if a > b:
            a, b = b, a
        record = self._find(self.rivalries, a, b)
        if record is None:
            record = Friendship(ai_player_id=a, friend_ai_player_id=b)
            self.rivalries.append(record)
        record.friendship_strength = min(100.0, max(0.0, record.friendship_strength + float(delta)))
        record.last_played_together = tick
        record.last_updated_tick = tick
        record.relationship_type = relationship_type or (
            "blood_enemy" if record.friendship_strength >= 70.0 else "rival"
        )
        return record

    def friends_of(self, player_id: str, minimum: float = 1.0) -> list[str]:
        self._ensure_index()
        return sorted(
            friend
            for friend, strength in self._adjacency.get(player_id, {}).items()
            if strength >= minimum
        )

    def offline_server_pull(
        self, player_id: str, online_by_server: dict[str, set[str]], minimum: float = 20.0
    ) -> dict[str, float]:
        """Friends already online make a server more attractive to this player."""
        pull: dict[str, float] = {}
        for friend in self.friends_of(player_id, minimum=minimum):
            for server_id, players in online_by_server.items():
                if friend in players:
                    pull[server_id] = pull.get(server_id, 0.0) + min(
                        20.0, self.strength(player_id, friend) * 0.35
                    )
        return pull

    def decay(self, tick: int, rate: float = 0.015) -> None:
        for record in self.friendships:
            idle = max(0, tick - record.last_played_together)
            record.friendship_strength = max(
                0.0,
                record.friendship_strength - rate * min(30, idle),
            )
            a, b = record.ai_player_id, record.friend_ai_player_id
            self._adjacency.setdefault(a, {})[b] = record.friendship_strength
            self._adjacency.setdefault(b, {})[a] = record.friendship_strength
            record.preferred_server_overlap_score = max(
                0.0, record.preferred_server_overlap_score - rate * 0.5 * min(30, idle)
            )
        for record in self.rivalries:
            idle = max(0, tick - record.last_played_together)
            record.friendship_strength = max(0.0, record.friendship_strength - rate * 0.5 * min(30, idle))

    def form_clans(self, tick: int, *, threshold: float = 65.0, min_size: int = 3) -> list[Clan]:
        """Connected components at high mutual friendship become clans."""
        if tick == self.last_clan_tick:
            return self.clans
        self.last_clan_tick = tick
        parent: dict[str, str] = {}

        def find(node: str) -> str:
            parent.setdefault(node, node)
            while parent[node] != node:
                parent[node] = parent[parent[node]]
                node = parent[node]
            return node

        def union(a: str, b: str) -> None:
            root_a, root_b = find(a), find(b)
            if root_a != root_b:
                parent[root_b] = root_a

        for record in self.friendships:
            if record.friendship_strength >= threshold:
                union(record.ai_player_id, record.friend_ai_player_id)
        components: dict[str, list[str]] = {}
        for node in parent:
            components.setdefault(find(node), []).append(node)
        for members in sorted(components.values(), key=lambda group: sorted(group)):
            if len(members) < min_size:
                continue
            members = sorted(members)
            clan_id = f"clan:{':'.join(members)}"
            existing = next((clan for clan in self.clans if clan.clan_id == clan_id), None)
            if existing is not None:
                continue
            names = ("Iron Owls", "Ashen Pack", "Dust Choir", "Salt Circle", "Static Wolves")
            name = names[sum(ord(char) for char in clan_id) % len(names)]
            self.clans.append(
                Clan(
                    clan_id=clan_id,
                    name=name,
                    members=tuple(members),
                    primary_activity=Activity.ROAMING,
                )
            )
        return self.clans


@dataclass(slots=True)
class SocialSimulator:
    profiles: dict[str, ChatBehaviorProfile] = field(default_factory=dict)
    belief_topics: dict[str, tuple[str, ...]] = field(default_factory=dict)

    def maybe_message(
        self,
        player_id: str,
        event: str,
        *,
        seed: int,
        tick: int,
        channel: str = "global",
        mood: object | None = None,
    ) -> str | None:
        profile = self.profiles.get(player_id)
        if profile is None:
            return None
        rng = random.Random(f"{seed}:{player_id}:{event}:{tick}:{channel}")
        chance = 0.12 + profile.talkativeness * 0.45
        mood_name = getattr(mood, "primary", "calm")
        if mood_name in {"angry", "vengeful", "excited"}:
            chance += 0.12
        elif mood_name in {"grieving", "stressed"}:
            chance -= 0.05
        if event in {"kill", "death", "raid", "trade", "ritual"}:
            chance += 0.18
        if rng.random() > chance:
            return None
        templates: dict[str, tuple[str, ...]] = {
            "kill": ("gg", "wp", "that was close", "nice shot"),
            "death": ("back in a sec", "lost my kit again", "they were stacked"),
            "raid": ("need two more for a push", "they are holed up north", "anyone got spare boom"),
            "trade": ("selling scrap at the outpost", "anyone need low grade", "good trade"),
            "ritual": ("the chant carried across the valley", "that was strange", "the sky changed"),
            "greet": ("o/", "hey", "anyone building nearby?"),
            "help": ("need a hand at the coast", "drop a marker and I'll come", "I can spare some meds"),
            "conflict": ("you shot first", "remember that", "we are not done"),
            "grudge": ("I remember what you did", "this debt is not forgotten", "we will settle this"),
        }
        choices = templates.get(event, templates["greet"])
        if profile.belief_id and self.belief_topics.get(profile.belief_id):
            choices = choices + self.belief_topics[profile.belief_id]
        if profile.helpfulness_level > 0.7 and event in {"raid", "help"}:
            choices = choices + templates["help"]
        message = choices[rng.randrange(len(choices))]
        if profile.language_style == "formal":
            message = message.capitalize() + "."
        elif profile.language_style == "meme-y":
            message = message + " lmao"
        elif profile.language_style == "broken":
            message = message.replace("the ", "teh ")
        if profile.toxicity_level > 0.8 and event == "conflict":
            message = message + " (heated)"
        if mood_name == "vengeful":
            message = message + " (coldly)"
        elif mood_name == "angry":
            message = message + " (snapped)"
        elif mood_name == "grieving":
            message = message + " ..."
        return message


def choose_activity(
    profile: ActivityProfile,
    genesis: GenesisAgent,
    *,
    seed: int,
    tick: int,
    world_has_raid: bool = False,
    mood: object | None = None,
) -> Activity:
    """Weighted choice that lets personality and world pressure change habits."""
    rng = random.Random(f"{seed}:{profile.ai_player_id}:{tick}:activity")
    weights: dict[Activity, float] = {activity: 0.25 for activity in Activity}
    for activity in profile.preferred_activities:
        weights[activity] = weights.get(activity, 0.25) + 1.0
    weights[Activity.BUILDING] += profile.building_interest * 1.3
    weights[Activity.RAIDING] += profile.raiding_interest * 1.5
    weights[Activity.SOCIALIZING] += profile.social_interest * 1.2
    weights[Activity.TRADING] += profile.trade_interest * 1.0
    weights[Activity.RAIDING] *= 1.0 + profile.aggression_level * 0.6
    weights[Activity.FARMING] += genesis.personality.discipline * 0.4
    weights[Activity.ROAMING] += genesis.personality.curiosity * 0.5
    if world_has_raid or genesis.emotions.anger > 0.55:
        weights[Activity.RAIDING] += 1.2
    mood_name = getattr(mood, "primary", "calm")
    if mood_name in {"angry", "vengeful"}:
        weights[Activity.RAIDING] += 1.5 if mood_name == "vengeful" else 0.8
    elif mood_name == "grieving":
        weights[Activity.IDLE] += 0.8
        weights[Activity.RAIDING] += 0.4
    elif mood_name == "stressed":
        weights[Activity.BUILDING] += 0.5
        weights[Activity.IDLE] += 0.5
    elif mood_name == "generous":
        weights[Activity.TRADING] += 0.7
        weights[Activity.SOCIALIZING] += 0.7
    if genesis.emotions.fear > 0.6:
        weights[Activity.RAIDING] *= 0.45
        weights[Activity.BUILDING] *= 0.7
        weights[Activity.IDLE] += 0.5
    choices = sorted(weights, key=lambda activity: activity.value)
    total = sum(max(0.0, weights[activity]) for activity in choices)
    target = rng.random() * total
    cursor = 0.0
    for activity in choices:
        cursor += max(0.0, weights[activity])
        if cursor >= target:
            return activity
    return Activity.ROAMING
