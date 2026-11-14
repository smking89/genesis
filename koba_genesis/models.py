"""Shared data models for KOBA GENESIS.

The package is deliberately game-agnostic.  Rust terminology appears only in the
adapter-facing documentation; every simulation object here can be driven by a
different game server without changing its schema.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import StrEnum
from typing import Any, ClassVar


class PlayerStatus(StrEnum):
    OFFLINE = "offline"
    QUEUEING = "queueing"
    ONLINE = "online"
    MIGRATING = "migrating"
    RETURNING_TO_BASE = "returning_to_base"
    LOGGING_OFF_IN_PLACE = "logging_off_in_place"


class RelationshipType(StrEnum):
    FRIEND = "friend"
    BEST_FRIEND = "best_friend"
    FAMILY = "family"
    ALLY = "ally"
    TRADE_PARTNER = "trade_partner"
    RIVAL = "rival"
    BLOOD_ENEMY = "blood_enemy"


class Activity(StrEnum):
    IDLE = "idle"
    FARMING = "farming"
    BUILDING = "building"
    RAIDING = "raiding"
    ROAMING = "roaming"
    SOCIALIZING = "socializing"
    TRADING = "trading"
    DYING = "dying"
    KILLING = "killing"


class LifeStage(StrEnum):
    CHILD = "child"
    YOUNG_ADULT = "young_adult"
    ADULT = "adult"
    ELDER = "elder"
    DEAD = "dead"


class RelationState(StrEnum):
    WAR = "war"
    PEACE = "peace"
    ALLIANCE = "alliance"
    TRUCE = "truce"


class Punishment(StrEnum):
    FINE = "fine"
    EXILE = "exile"
    EXECUTION = "execution"
    IMPRISONMENT = "imprisonment"


class QuestType(StrEnum):
    FETCH = "fetch"
    ESCORT = "escort"
    DEFEND = "defend"
    ASSASSINATE = "assassinate"
    SABOTAGE = "sabotage"
    INVESTIGATE = "investigate"
    RESCUE = "rescue"
    RAID = "raid"


class QuestStatus(StrEnum):
    OFFERED = "offered"
    ACTIVE = "active"
    COMPLETE = "complete"
    FAILED = "failed"


class Decision(StrEnum):
    FIGHT = "fight"
    FLEE = "flee"
    OBEY = "obey"
    BETRAY = "betray"
    PROTECT = "protect"


@dataclass(slots=True)
class ScheduleProfile:
    id: str
    name: str
    active_days: tuple[int, ...] = (0, 1, 2, 3, 4, 5, 6)
    active_windows: tuple[tuple[int, int], ...] = ((18 * 60, 23 * 60),)
    max_daily_play_minutes: int = 240
    random_offset_minutes: int = 35


@dataclass(slots=True)
class MoodState:
    """A small, explainable mood model used by chat and activity choice."""

    primary: str = "calm"
    intensity: float = 0.2
    scores: dict[str, float] = field(
        default_factory=lambda: {
            "calm": 0.25,
            "excited": 0.1,
            "stressed": 0.1,
            "angry": 0.05,
            "vengeful": 0.0,
            "grieving": 0.0,
            "generous": 0.1,
        }
    )
    updated_tick: int = -1

    def shift(self, mood: str, amount: float, *, tick: int = -1) -> None:
        mood = str(mood)
        self.scores[mood] = min(1.0, max(0.0, self.scores.get(mood, 0.0) + float(amount)))
        for key in list(self.scores):
            if key != mood:
                self.scores[key] = max(0.0, self.scores[key] - abs(float(amount)) * 0.25)
        self.primary = max(self.scores, key=lambda key: (self.scores[key], key))
        self.intensity = round(min(1.0, max(0.0, self.scores[self.primary])), 3)
        self.updated_tick = tick

    def as_dict(self) -> dict[str, object]:
        return {
            "primary": self.primary,
            "intensity": self.intensity,
            "scores": dict(self.scores),
            "updated_tick": self.updated_tick,
        }


@dataclass(slots=True)
class Family:
    family_id: str
    surname: str
    members: list[str] = field(default_factory=list)
    home_zone_id: str = ""
    resources: dict[str, float] = field(default_factory=dict)
    founded_tick: int = 0

    @property
    def name(self) -> str:
        return self.surname


@dataclass(slots=True)
class BeliefSystem:
    id: str
    name: str
    tenets: tuple[str, ...] = ()
    chat_topics: tuple[str, ...] = ()
    trusted_tags: tuple[str, ...] = ()
    distrusted_tags: tuple[str, ...] = ()


@dataclass(slots=True)
class Faction:
    id: str
    name: str
    belief_id: str
    home_zone_id: str = ""
    server_ids: tuple[str, ...] = ()
    creed: str = ""

    @property
    def belief(self) -> str:
        return self.belief_id


@dataclass(slots=True)
class Grudge:
    target_id: str
    target_kind: str
    offense: str
    severity: float = 1.0
    incidents: int = 1
    last_seen_tick: int = 0
    display_name: str = ""
    shared_by: str = "self"

    def as_dict(self) -> dict[str, object]:
        return {
            "target_id": self.target_id,
            "target_kind": self.target_kind,
            "offense": self.offense,
            "severity": round(self.severity, 2),
            "incidents": self.incidents,
            "last_seen_tick": self.last_seen_tick,
            "display_name": self.display_name,
            "shared_by": self.shared_by,
        }


@dataclass(slots=True)
class CraftingRecipe:
    """One operator-configurable Rust item recipe."""

    shortname: str
    category: str = "utility"
    costs: dict[str, float] = field(default_factory=dict)
    max_batch: int = 1

    @property
    def resource_costs(self) -> dict[str, float]:
        return self.costs


@dataclass(slots=True)
class AIPlayerIdentity:
    ai_player_id: str
    koba_id: str
    koba_username: str
    personality_profile_id: str
    skill_profile_id: str
    home_region: str = "NA"
    preferred_games: tuple[str, ...] = ("rust",)
    preferred_server_tags: tuple[str, ...] = ()
    avatar_url: str = ""
    #: An account bound through an authorised provider adapter.  GENESIS never
    #: invents SteamIDs or presents an AI as a human-controlled account.
    platform_account_id: str | None = None
    declared_ai: bool = True
    family_id: str = ""
    family_name: str = ""
    faction_id: str = ""
    belief_id: str = ""


@dataclass(slots=True)
class AIPlayerState:
    ai_player_id: str
    current_server_id: str | None = None
    current_status: PlayerStatus = PlayerStatus.OFFLINE
    last_login_time: datetime | None = None
    last_logout_time: datetime | None = None
    current_friends_online: tuple[str, ...] = ()
    current_activity: Activity = Activity.IDLE
    daily_play_seconds: int = 0
    daily_bucket: str = ""
    last_activity_tick: int = 0
    last_migration_tick: int = -1
    session_started_tick: int = -1
    queued_server_id: str | None = None
    has_base: bool = False
    base_zone_id: str = ""
    base_position: tuple[float, float, float] | None = None
    base_owner_id: int = 0
    base_team_id: int = 0
    base_authorized_user_ids: tuple[int, ...] = ()
    return_started_tick: int = -1
    return_deadline_tick: int = -1
    departure_finalize_tick: int = -1
    mood: MoodState = field(default_factory=MoodState)
    grudges: dict[str, Grudge] = field(default_factory=dict)
    resources: dict[str, float] = field(default_factory=dict)
    carried_resources: dict[str, float] = field(default_factory=dict)
    inventory: dict[str, int] = field(default_factory=dict)
    base_tier: str = "twig"
    base_upgrade_order: tuple[str, ...] = ()
    honeycomb_count: int = 0
    door_tier: str = "wood"
    last_attacked_tick: int = -1
    last_decision_tick: int = -1
    last_upgrade_tick: int = -1
    last_craft_tick: int = -1


@dataclass(slots=True)
class AIPlayerConfig:
    ai_player_id: str
    max_daily_play_minutes: int = 240
    max_concurrent_sessions: int = 1
    migration_frequency: int = 6
    schedule_profile_id: str = "evening"


@dataclass(slots=True)
class ServerRecord:
    id: str
    name: str
    region: str
    tags: tuple[str, ...] = ()
    real_player_count: int = 0
    server_max_slots: int | None = None
    boost_level: int = 0
    #: None means unlimited; an integer is an optional hard online cap.
    max_ai_players: int | None = None
    min_ai_players: int = 0
    #: Boost-tier target used for dynamic pool demand when the cap is unlimited.
    boost_target: int = 0
    fps: float | None = None
    entity_count: int | None = None
    preferred_time_ranges: tuple[tuple[int, int], ...] = ()
    subscription_tier: str = "standard"
    ping_ms: int = 40
    activity_score: float = 1.0
    queue: list[str] = field(default_factory=list)

    @property
    def human_online_count(self) -> int:
        return max(0, int(self.real_player_count))

    @human_online_count.setter
    def human_online_count(self, value: int) -> None:
        self.real_player_count = max(0, int(value))

    @property
    def population_target(self) -> int:
        if self.max_ai_players is not None:
            return max(0, self.max_ai_players)
        if self.boost_target > 0:
            return self.boost_target
        return (0, 15, 35, 75, 150, 300)[max(0, min(5, self.boost_level))]

    @classmethod
    def from_boost(
        cls,
        *,
        id: str,
        name: str,
        region: str,
        boost_level: int,
        tags: tuple[str, ...] = (),
        real_player_count: int = 0,
        human_online_count: int | None = None,
        server_max_slots: int | None = None,
        max_ai_players: int | None = None,
        subscription_tier: str = "standard",
        ping_ms: int = 40,
        queue: list[str] | None = None,
        fps: float | None = None,
        entity_count: int | None = None,
        ranges: dict[int, tuple[int, int]] | None = None,
    ) -> ServerRecord:
        ranges = ranges or {
            0: (0, 0),
            1: (5, 15),
            2: (15, 35),
            3: (35, 75),
            4: (75, 150),
            5: (150, 300),
        }
        minimum, maximum = ranges[max(0, min(5, int(boost_level)))]
        return cls(
            id=id,
            name=name,
            region=region.upper(),
            tags=tags,
            real_player_count=max(
                0,
                int(real_player_count if human_online_count is None else human_online_count),
            ),
            server_max_slots=server_max_slots,
            boost_level=max(0, min(5, int(boost_level))),
            max_ai_players=max_ai_players,
            min_ai_players=minimum,
            boost_target=maximum,
            subscription_tier=subscription_tier,
            ping_ms=max(0, int(ping_ms)),
            queue=list(queue or []),
            fps=fps,
            entity_count=entity_count,
        )


@dataclass(slots=True)
class Friendship:
    ai_player_id: str
    friend_ai_player_id: str
    friendship_strength: float = 0.0
    last_played_together: int = -1
    preferred_server_overlap_score: float = 0.0
    relationship_type: str = "friend"
    trust: float = 0.0
    last_updated_tick: int = -1


@dataclass(slots=True)
class Clan:
    clan_id: str
    name: str
    members: tuple[str, ...] = ()
    preferred_servers: tuple[str, ...] = ()
    primary_activity: Activity = Activity.ROAMING
    resources: dict[str, float] = field(default_factory=dict)


@dataclass(slots=True)
class ActivityProfile:
    ai_player_id: str
    preferred_activities: tuple[Activity, ...] = (
        Activity.FARMING,
        Activity.BUILDING,
        Activity.ROAMING,
        Activity.SOCIALIZING,
    )
    aggression_level: float = 0.35
    risk_tolerance: float = 0.35
    building_interest: float = 0.5
    raiding_interest: float = 0.35
    social_interest: float = 0.5
    trade_interest: float = 0.4


@dataclass(slots=True)
class ErrorProfile:
    ai_player_id: str
    aim_error_rate: float = 0.12
    movement_error_rate: float = 0.08
    building_error_rate: float = 0.06
    timing_error_rate: float = 0.10
    decision_error_rate: float = 0.07
    navigation_error_rate: float = 0.05


@dataclass(slots=True)
class ChatBehaviorProfile:
    ai_player_id: str
    talkativeness: float = 0.45
    toxicity_level: float = 0.05
    humor_level: float = 0.45
    helpfulness_level: float = 0.5
    language_style: str = "short"
    belief_id: str = ""


@dataclass(slots=True)
class Personality:
    bravery: float = 0.5
    empathy: float = 0.5
    superstition: float = 0.3
    aggression: float = 0.4
    logic: float = 0.5
    discipline: float = 0.5
    curiosity: float = 0.5
    trauma_sensitivity: float = 0.4

    def clamped(self) -> Personality:
        return Personality(
            **{
                name: min(1.0, max(0.0, float(getattr(self, name))))
                for name in self.__dataclass_fields__
            }
        )


@dataclass(slots=True)
class EmotionState:
    fear: float = 0.15
    anger: float = 0.1
    loyalty: float = 0.5
    guilt: float = 0.0
    confidence: float = 0.55
    attachment: float = 0.3

    def clamped(self) -> EmotionState:
        return EmotionState(
            **{
                name: min(1.0, max(0.0, float(getattr(self, name))))
                for name in self.__dataclass_fields__
            }
        )


@dataclass(slots=True)
class Memory:
    id: str
    tick: int
    kind: str
    summary: str
    intensity: float
    valence: float
    tags: tuple[str, ...] = ()


@dataclass(slots=True)
class PlayerTacticProfile:
    player_id: str
    observations: int = 0
    aggression: float = 0.5
    stealth: float = 0.5
    reload_habit: float = 0.5
    movement: float = 0.5
    flanking: float = 0.5
    retreat_timing: float = 0.5
    preferred_weapon: str = "rifle"
    aim_style: str = "tracking"


@dataclass(slots=True)
class CompanionProgress:
    xp: int = 0
    level: int = 1

    LEVEL_XP: ClassVar[tuple[int, ...]] = (0, 100, 250, 500, 900, 1500)
    LEVEL_NAMES: ClassVar[tuple[str, ...]] = (
        "Novice",
        "Adept",
        "Veteran",
        "Elite",
        "Master",
        "Legendary",
    )

    @property
    def title(self) -> str:
        return self.LEVEL_NAMES[max(0, min(len(self.LEVEL_NAMES) - 1, self.level - 1))]

    def add_xp(self, amount: int) -> int:
        self.xp = max(0, self.xp + int(amount))
        level = 1
        for index, threshold in enumerate(self.LEVEL_XP):
            if self.xp >= threshold:
                level = index + 1
        self.level = level
        return self.level


@dataclass(slots=True)
class Goal:
    id: str
    npc_id: str
    type: str
    priority: float
    target: str = ""
    progress: float = 0.0
    created_tick: int = 0
    expires_tick: int | None = None


@dataclass(slots=True)
class Civilization:
    id: str
    name: str
    ideology: str
    government_type: str
    capital_zone_id: str
    population_estimate: int
    tech_level: float = 40.0
    stability: float = 65.0
    wealth: float = 55.0


@dataclass(slots=True)
class Law:
    id: str
    civilization_id: str
    description: str
    crime_type: str
    punishment: Punishment


@dataclass(slots=True)
class DiplomaticRelation:
    civ_a_id: str
    civ_b_id: str
    relation_score: float = 0.0
    state: RelationState = RelationState.PEACE
    last_change: int = -1


@dataclass(slots=True)
class Resource:
    id: str
    name: str
    rarity: float
    base_value: float


@dataclass(slots=True)
class Market:
    id: str
    zone_id: str
    civilization_id: str
    resource_stock: dict[str, float] = field(default_factory=dict)
    demand: dict[str, float] = field(default_factory=dict)
    buy_price: dict[str, float] = field(default_factory=dict)
    sell_price: dict[str, float] = field(default_factory=dict)
    margin_factor: float = 1.15


@dataclass(slots=True)
class TradeRoute:
    id: str
    from_market_id: str
    to_market_id: str
    risk_level: float = 0.2
    travel_time: int = 2
    cargo_resource: str = "scrap"
    cargo_quantity: float = 20.0
    progress: int = 0


@dataclass(slots=True)
class Religion:
    id: str
    name: str
    deity_name: str
    doctrine: str
    holy_zones: tuple[str, ...] = ()
    forbidden_zones: tuple[str, ...] = ()
    rituals: tuple[str, ...] = ()
    enemy_religions: tuple[str, ...] = ()


@dataclass(slots=True)
class Ritual:
    id: str
    religion_id: str
    name: str
    trigger: str
    effect: str
    awe_delta: float = 4.0
    joy_delta: float = 2.0


@dataclass(slots=True)
class WorldNPC:
    id: str
    name: str
    civilization_id: str
    zone_id: str
    religion_id: str | None
    age: float
    life_stage: LifeStage = LifeStage.ADULT
    parents: tuple[str, ...] = ()
    children: tuple[str, ...] = ()
    legacy_score: float = 0.0
    cause_of_death: str | None = None
    piety: float = 0.3
    zealotry: float = 0.1
    personality: Personality = field(default_factory=Personality)


@dataclass(slots=True)
class Crime:
    id: str
    type: str
    perpetrator_id: str
    victim_id: str
    zone_id: str
    detected: bool = False
    punishment_applied: bool = False
    tick: int = 0


@dataclass(slots=True)
class Gang:
    id: str
    name: str
    territory_zones: tuple[str, ...] = ()
    members: tuple[str, ...] = ()
    activity: str = "smuggling"


@dataclass(slots=True)
class Quest:
    id: str
    giver_npc_id: str
    type: QuestType
    title: str
    target: str
    objectives: tuple[str, ...]
    rewards: dict[str, float] = field(default_factory=dict)
    difficulty: float = 0.5
    status: QuestStatus = QuestStatus.OFFERED
    created_tick: int = 0


@dataclass(slots=True)
class EmotionZone:
    zone_id: str
    fear: float = 10.0
    anger: float = 10.0
    grief: float = 5.0
    joy: float = 20.0
    awe: float = 5.0
    neighbours: tuple[str, ...] = ()

    def clamped(self) -> EmotionZone:
        return EmotionZone(
            zone_id=self.zone_id,
            fear=min(100.0, max(0.0, self.fear)),
            anger=min(100.0, max(0.0, self.anger)),
            grief=min(100.0, max(0.0, self.grief)),
            joy=min(100.0, max(0.0, self.joy)),
            awe=min(100.0, max(0.0, self.awe)),
            neighbours=self.neighbours,
        )


@dataclass(slots=True)
class Culture:
    id: str
    name: str
    name_style: str
    clothing_style: str
    architecture_style: str
    music_style: str
    ritual_style: str
    cuisine_style: str
    behavioural_bias: dict[str, float] = field(default_factory=dict)


@dataclass(slots=True)
class StoryArc:
    id: str
    kind: str
    title: str
    summary: str
    involved: tuple[str, ...]
    intensity: float
    created_tick: int
    resolved: bool = False


@dataclass(slots=True)
class Squad:
    id: str
    members: tuple[str, ...]
    leader_npc_id: str
    role: str
    target: str


@dataclass(slots=True)
class CrossServerProfile:
    player_id: str
    reputation: float = 0.0
    actions: tuple[str, ...] = ()
    favoured_by: tuple[str, ...] = ()
    hated_by: tuple[str, ...] = ()
    servers: tuple[str, ...] = ()


@dataclass(slots=True)
class CinematicCue:
    id: str
    kind: str
    zone_id: str
    intensity: float
    effect: str


@dataclass(slots=True)
class GenesisEvent:
    tick: int
    kind: str
    actor: str
    target: str = ""
    server_id: str = ""
    zone_id: str = ""
    payload: dict[str, Any] = field(default_factory=dict)
    visibility: str = "internal"
    command_id: str = ""

    def as_dict(self) -> dict[str, Any]:
        return {
            "tick": self.tick,
            "kind": self.kind,
            "actor": self.actor,
            "target": self.target,
            "server_id": self.server_id,
            "zone_id": self.zone_id,
            "payload": self.payload,
            "visibility": self.visibility,
            "command_id": self.command_id,
        }


@dataclass(slots=True)
class TickReport:
    tick: int
    now: datetime
    events: list[GenesisEvent] = field(default_factory=list)
    online: int = 0
    queueing: int = 0
    migrations: int = 0
    chats: int = 0
    errors: int = 0
    quests: int = 0
    story_arcs: int = 0
    pool_expanded: int = 0

    def as_dict(self) -> dict[str, Any]:
        return {
            "tick": self.tick,
            "now": self.now.isoformat(),
            "online": self.online,
            "queueing": self.queueing,
            "migrations": self.migrations,
            "chats": self.chats,
            "errors": self.errors,
            "quests": self.quests,
            "story_arcs": self.story_arcs,
            "pool_expanded": self.pool_expanded,
            "events": [event.as_dict() for event in self.events],
        }


REGION_UTC_OFFSET: dict[str, int] = {
    "NA": -6,
    "EU": 1,
    "ASIA": 8,
    "OCE": 10,
    "SA": -3,
}


def utcnow() -> datetime:
    return datetime.now(UTC)
