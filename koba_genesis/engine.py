"""KOBA GENESIS engine: network brain + Genesis + advanced world simulation."""

from __future__ import annotations

import random
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from .autonomy import AutonomyPlanner, ResourceAction
from .config import GenesisConfig
from .construction import ConstructionPlanner
from .genesis import GenesisAgent
from .models import (
    Activity,
    ActivityProfile,
    AIPlayerConfig,
    AIPlayerIdentity,
    AIPlayerState,
    ChatBehaviorProfile,
    ErrorProfile,
    Family,
    GenesisEvent,
    PlayerStatus,
    TickReport,
)
from .network import NetworkBrain
from .social import SocialGraph, SocialSimulator
from .society import SocietyEngine
from .store import from_dict, load_state, save_state, to_jsonable


@dataclass(slots=True)
class EngineSummary:
    tick: int
    players: int
    online: int
    queueing: int
    servers: int
    friendships: int
    clans: int
    quests: int
    story_arcs: int
    events: int

    def as_dict(self) -> dict[str, int]:
        return {
            "tick": self.tick,
            "players": self.players,
            "online": self.online,
            "queueing": self.queueing,
            "servers": self.servers,
            "friendships": self.friendships,
            "clans": self.clans,
            "quests": self.quests,
            "story_arcs": self.story_arcs,
            "events": self.events,
        }


class GenesisEngine:
    def __init__(
        self,
        brain: NetworkBrain,
        society: SocietyEngine,
        *,
        seed: int = 7331,
        tick: int = 0,
        telemetry: list[GenesisEvent] | None = None,
        start_time: datetime | None = None,
        config: GenesisConfig | None = None,
        soft_throttle_enabled: bool = False,
    ) -> None:
        self.brain = brain
        self.society = society
        self.seed = int(seed)
        self.tick_number = int(tick)
        self.telemetry: list[GenesisEvent] = telemetry or []
        self.start_time = start_time or datetime(2026, 11, 13, 20, 0, tzinfo=UTC)
        self.config = config or GenesisConfig.load()
        self.soft_throttle_enabled = bool(soft_throttle_enabled)
        self.planner = AutonomyPlanner(self.config, self.brain)
        self.construction = ConstructionPlanner()
        self.brain.departure_timeout_ticks = self.config.return_to_base_timeout_ticks

    @property
    def username_learner(self):
        return self.brain.username_learner

    @property
    def playstyle_memory(self):
        return self.brain.playstyle_memory

    @property
    def build_learner(self):
        return self.brain.build_learner

    @property
    def soft_throttle(self) -> bool:
        return self.soft_throttle_enabled

    @soft_throttle.setter
    def soft_throttle(self, value: bool) -> None:
        self.soft_throttle_enabled = bool(value)

    def set_soft_throttle(self, enabled: bool) -> bool:
        self.soft_throttle_enabled = bool(enabled)
        return self.soft_throttle_enabled

    # ------------------------------------------------------------------
    # Demo world
    # ------------------------------------------------------------------
    @classmethod
    def demo(
        cls,
        *,
        seed: int = 7331,
        players: int = 18,
        servers: int = 4,
        config: GenesisConfig | None = None,
        config_path: str | Path | None = None,
    ) -> GenesisEngine:
        world_config = config or GenesisConfig.load(config_path)
        players = max(3, int(players))
        records = {
            server.id: server
            for server in world_config.servers[
                : max(1, min(len(world_config.servers), int(servers)))
            ]
        }
        schedules = world_config.schedules
        identities: dict[str, AIPlayerIdentity] = {}
        states: dict[str, AIPlayerState] = {}
        configs: dict[str, AIPlayerConfig] = {}
        activity_profiles: dict[str, ActivityProfile] = {}
        error_profiles: dict[str, ErrorProfile] = {}
        chat_profiles: dict[str, ChatBehaviorProfile] = {}
        genesis: dict[str, GenesisAgent] = {}
        rng = random.Random(seed)
        for index in range(players):
            identity, state, config, activity, error, chat, agent = cls._new_player(
                world_config, seed, index, rng
            )
            player_id = identity.ai_player_id
            identities[player_id] = identity
            states[player_id] = state
            configs[player_id] = config
            activity_profiles[player_id] = activity
            error_profiles[player_id] = error
            chat_profiles[player_id] = chat
            genesis[player_id] = agent

        families: dict[str, Family] = {}
        for identity in identities.values():
            if not identity.family_id:
                continue
            family = families.setdefault(
                identity.family_id,
                Family(identity.family_id, identity.family_name),
            )
            if identity.ai_player_id not in family.members:
                family.members.append(identity.ai_player_id)
            faction = world_config.factions.get(identity.faction_id)
            if faction and not family.home_zone_id:
                family.home_zone_id = faction.home_zone_id

        graph = SocialGraph()
        for index in range(players):
            left = f"ai:{index + 1:03d}"
            for offset in (1, 2):
                right = f"ai:{((index + offset) % players) + 1:03d}"
                if left == right:
                    continue
                graph.interact(
                    left,
                    right,
                    tick=0,
                    delta=32.0 + (index * 7 + offset * 11) % 38,
                    server_overlap=offset == 1,
                )
            if index % 7 == 0 and players > 4:
                graph.conflict(left, f"ai:{((index + 3) % players) + 1:03d}", tick=0, delta=28.0)

        # Give the demo one established three-person friend group so the clan
        # layer is visible immediately instead of depending on a lucky draw.
        if players >= 3:
            for left, right in (("ai:001", "ai:002"), ("ai:002", "ai:003"), ("ai:001", "ai:003")):
                graph.interact(left, right, tick=0, delta=90.0, server_overlap=True)

        for family in families.values():
            for index, left in enumerate(family.members):
                for right in family.members[index + 1 :]:
                    graph.interact(
                        left,
                        right,
                        tick=0,
                        delta=70.0,
                        server_overlap=True,
                        relationship_type="family",
                    )

        brain = NetworkBrain(
            identities=identities,
            states=states,
            configs=configs,
            schedules=schedules,
            servers=records,
            genesis=genesis,
            activity_profiles=activity_profiles,
            error_profiles=error_profiles,
            graph=graph,
            social=SocialSimulator(
                profiles=chat_profiles,
                belief_topics={
                    belief.id: belief.chat_topics
                    for belief in world_config.belief_systems.values()
                },
            ),
            families=families,
            belief_systems=world_config.belief_systems,
            factions=world_config.factions,
            departure_timeout_ticks=world_config.return_to_base_timeout_ticks,
            seed=seed,
        )
        return cls(
            brain=brain,
            society=SocietyEngine.demo(seed=seed),
            seed=seed,
            start_time=datetime(2026, 11, 13, 20, 0, tzinfo=UTC),
            config=world_config,
        )

    @staticmethod
    def _new_player(
        world_config: GenesisConfig,
        seed: int,
        index: int,
        rng: random.Random,
    ) -> tuple[
        AIPlayerIdentity,
        AIPlayerState,
        AIPlayerConfig,
        ActivityProfile,
        ErrorProfile,
        ChatBehaviorProfile,
        GenesisAgent,
    ]:
        """Build one deterministic identity and all of its behaviour profiles."""
        names = world_config.player_names
        regions = world_config.regions
        player_id = f"ai:{index + 1:03d}"
        faction_ids = sorted(world_config.factions)
        faction = world_config.factions[faction_ids[index % len(faction_ids)]] if faction_ids else None
        family_slot = index // 3
        family_id = f"family:{seed}:{family_slot:03d}"
        family_name = world_config.family_surnames[family_slot % len(world_config.family_surnames)]
        identity = AIPlayerIdentity(
            ai_player_id=player_id,
            koba_id=f"koba:ai:{index + 1:03d}",
            koba_username=f"{names[index % len(names)]}{index // len(names) + 1:02d}",
            personality_profile_id=f"genesis:{seed}:{index:03d}",
            skill_profile_id=f"skill:{index % 5}",
            home_region=regions[index % len(regions)],
            preferred_server_tags=("roleplay",) if index % 3 == 0 else ("vanilla",),
            avatar_url=f"https://koba.games/profile/koba:ai:{index + 1:03d}",
            declared_ai=True,
            family_id=family_id,
            family_name=family_name,
            faction_id=faction.id if faction else "",
            belief_id=faction.belief_id if faction else "",
        )
        state = AIPlayerState(ai_player_id=player_id)
        state.has_base = index % 3 != 0
        state.base_zone_id = faction.home_zone_id if faction else ""
        state.base_position = (
            float(80 + (index % 7) * 16),
            1.0,
            float(80 + (index // 7) * 16),
        )
        config = AIPlayerConfig(
            ai_player_id=player_id,
            max_daily_play_minutes=int(
                world_config.daily_play_minutes[0]
                + (world_config.daily_play_minutes[1] - world_config.daily_play_minutes[0])
                * ((index * 37) % 100)
                / 100.0
            ),
            migration_frequency=int(
                world_config.migration_frequency[0]
                + (world_config.migration_frequency[1] - world_config.migration_frequency[0])
                * ((index * 53) % 100)
                / 100.0
            ),
            schedule_profile_id=world_config.schedule_for(index).id,
        )
        activity = ActivityProfile(
            ai_player_id=player_id,
            preferred_activities=(Activity.FARMING, Activity.BUILDING, Activity.ROAMING),
            aggression_level=world_config.sample(
                world_config.activity_ranges, "aggression_level", rng
            ),
            risk_tolerance=world_config.sample(
                world_config.activity_ranges, "risk_tolerance", rng
            ),
            building_interest=world_config.sample(
                world_config.activity_ranges, "building_interest", rng
            ),
            raiding_interest=world_config.sample(
                world_config.activity_ranges, "raiding_interest", rng
            ),
            social_interest=world_config.sample(
                world_config.activity_ranges, "social_interest", rng
            ),
            trade_interest=world_config.sample(
                world_config.activity_ranges, "trade_interest", rng
            ),
        )
        error = ErrorProfile(
            ai_player_id=player_id,
            aim_error_rate=world_config.sample(world_config.error_ranges, "aim_error_rate", rng),
            movement_error_rate=world_config.sample(
                world_config.error_ranges, "movement_error_rate", rng
            ),
            building_error_rate=world_config.sample(
                world_config.error_ranges, "building_error_rate", rng
            ),
            timing_error_rate=world_config.sample(
                world_config.error_ranges, "timing_error_rate", rng
            ),
            decision_error_rate=world_config.sample(
                world_config.error_ranges, "decision_error_rate", rng
            ),
            navigation_error_rate=world_config.sample(
                world_config.error_ranges, "navigation_error_rate", rng
            ),
        )
        chat = ChatBehaviorProfile(
            ai_player_id=player_id,
            talkativeness=world_config.sample(world_config.chat_ranges, "talkativeness", rng),
            toxicity_level=world_config.sample(world_config.chat_ranges, "toxicity_level", rng),
            humor_level=world_config.sample(world_config.chat_ranges, "humor_level", rng),
            helpfulness_level=world_config.sample(
                world_config.chat_ranges, "helpfulness_level", rng
            ),
            language_style=world_config.chat_styles[index % len(world_config.chat_styles)],
            belief_id=faction.belief_id if faction else "",
        )
        agent = GenesisAgent.from_seed(player_id, seed + index * 97)
        return identity, state, config, activity, error, chat, agent

    def pool_demand(self) -> int:
        """Total boost demand across servers, including unlimited targets."""
        return sum(max(0, server.population_target) for server in self.brain.servers.values())

    def _register_family(self, identity: AIPlayerIdentity) -> None:
        if not identity.family_id:
            return
        family = self.brain.families.get(identity.family_id)
        if family is None:
            family = Family(identity.family_id, identity.family_name)
            self.brain.families[identity.family_id] = family
        if identity.ai_player_id not in family.members:
            family.members.append(identity.ai_player_id)
        faction = self.brain.factions.get(identity.faction_id)
        if faction and not family.home_zone_id:
            family.home_zone_id = faction.home_zone_id

    def ensure_pool(self, target: int | None = None) -> int:
        """Generate and persist identities until the requested pool size exists."""
        if self.soft_throttle_enabled:
            return 0
        want = self.pool_demand() if target is None else max(0, int(target))
        existing = self.brain.identities
        if want <= len(existing):
            return 0
        indices = [
            int(player_id.split(":", 1)[1])
            for player_id in existing
            if player_id.startswith("ai:") and player_id.split(":", 1)[1].isdigit()
        ]
        next_index = max(indices, default=0)
        added = 0
        while len(existing) < want:
            identity, state, config, activity, error, chat, agent = self._new_player(
                self.config,
                self.seed,
                next_index,
                random.Random(f"{self.seed}:pool:{next_index}"),
            )
            next_index += 1
            if identity.ai_player_id in existing:
                continue
            identity.koba_username = self.brain.username_learner.generate(
                seed=self.seed,
                index=next_index,
                base_names=self.config.player_names,
                existing_names={item.koba_username for item in existing.values()},
            )
            existing[identity.ai_player_id] = identity
            self._register_family(identity)
            self.brain.states[identity.ai_player_id] = state
            self.brain.configs[identity.ai_player_id] = config
            self.brain.activity_profiles[identity.ai_player_id] = activity
            self.brain.error_profiles[identity.ai_player_id] = error
            self.brain.social.profiles[identity.ai_player_id] = chat
            self.brain.genesis[identity.ai_player_id] = agent
            added += 1
        return added

    # ------------------------------------------------------------------
    # Tick
    # ------------------------------------------------------------------
    def tick(
        self,
        *,
        now: datetime | None = None,
        external_events: list[GenesisEvent] | None = None,
    ) -> TickReport:
        self.tick_number += 1
        tick = self.tick_number
        current = now or (self.start_time + timedelta(minutes=tick))
        incoming = list(external_events or [])
        capacity_events = self._process_external_events(incoming, tick, current)
        expanded = self.ensure_pool()
        report = self.brain.tick(
            tick=tick,
            now=current,
            world_has_raid=any(event.kind in {"raid", "war"} for event in incoming),
        )
        report.events.extend(self._run_autonomy(tick))
        report.pool_expanded = expanded
        report.events[:0] = capacity_events
        society_before = len(self.society.arcs)
        quests_before = len([quest for quest in self.society.quests if quest.status.value == "offered"])
        society_events = self.society.tick(tick=tick, external_events=incoming)
        report.quests = max(
            0,
            len([quest for quest in self.society.quests if quest.status.value == "offered"]) - quests_before,
        )
        report.story_arcs = max(0, len(self.society.arcs) - society_before)
        report.events.extend(society_events)

        for event in report.events:
            self._feed_genesis(event)
        self.brain.graph.decay(tick)
        self.brain.graph.form_clans(tick)
        for player_id, agent in self.brain.genesis.items():
            if self.brain.states.get(player_id, AIPlayerState(player_id)).current_status == PlayerStatus.ONLINE:
                agent.decay()
            if tick % 8 == 0:
                agent.sleep(tick)

        self.telemetry.extend(report.events)
        del self.telemetry[:-1000]
        return report

    def _online_support_count(self, player_id: str, online_by_server: dict[str, set[str]]) -> int:
        state = self.brain.states.get(player_id)
        if state is None or state.current_server_id is None:
            return 1
        online = online_by_server.get(state.current_server_id, set())
        clan = self.brain.clan_for(player_id)
        family = self.brain._family_members(player_id)
        related = set(family)
        if clan is not None:
            related.update(clan.members)
        related.discard(player_id)
        return 1 + sum(1 for member in related if member in online)

    def _run_autonomy(self, tick: int) -> list[GenesisEvent]:
        """Run resource-gated, non-timed build/craft decisions for online AIs."""
        online_by_server = self.brain._online_by_server()
        events: list[GenesisEvent] = []
        for player_id in sorted(self.brain.states):
            state = self.brain.states[player_id]
            if state.current_status != PlayerStatus.ONLINE:
                continue
            support = self._online_support_count(player_id, online_by_server)
            action: ResourceAction | None = self.planner.choose(
                player_id,
                tick=tick,
                online_members=support,
            )
            if action is not None:
                event = self.planner.event_for(
                    player_id,
                    action,
                    tick,
                    server_id=state.current_server_id or "",
                )
                if action.kind in {"base_upgrade", "base_expansion"} and state.has_base:
                    event.payload["construction_plan"] = self.construction.plan(
                        action.target,
                        anchor=state.base_position,
                        base_tier=action.base_before or state.base_tier,
                        honeycomb_count=max(0, state.honeycomb_count - 1),
                        base_position=state.base_position or (0.0, 0.0, 0.0),
                    ).as_dict()
                events.append(event)
        return events

    def _feed_genesis(self, event: GenesisEvent) -> None:
        self._react_to_event(event)
        agent = self.brain.genesis.get(event.actor)
        if agent is None:
            return
        if event.kind == "error":
            agent.apply_event(
                "error",
                0.12,
                tick=event.tick,
                summary=f"An imperfect {event.payload.get('error', 'action')} cost a small advantage.",
                tags=("error",),
            )
        elif event.kind == "chat":
            agent.apply_event(
                "social",
                0.08,
                tick=event.tick,
                summary="A brief exchange with another player.",
                tags=("social",),
            )
        elif event.kind == "activity" and event.payload.get("activity") == Activity.RAIDING.value:
            agent.award_companion_xp(2)
        elif event.kind in {"raid", "death"}:
            agent.apply_event(
                event.kind,
                float(event.payload.get("intensity", 0.4)),
                tick=event.tick,
                summary=f"World event: {event.kind}.",
                tags=(event.kind, "world"),
            )

    def _react_to_event(self, event: GenesisEvent) -> None:
        actor = self.brain.states.get(event.actor)
        if actor is not None:
            if event.kind in {"raid", "war", "killed", "death", "crime"}:
                if event.kind in {"raid", "crime"}:
                    actor.mood.shift("angry", 0.25, tick=event.tick)
                else:
                    actor.mood.shift("stressed" if event.kind != "death" else "grieving", 0.2, tick=event.tick)
            elif event.kind in {"festival", "birth", "caravan_arrived"}:
                actor.mood.shift("excited", 0.18, tick=event.tick)
            elif event.kind in {"trade", "ritual"}:
                actor.mood.shift("generous", 0.12, tick=event.tick)
                if event.kind == "trade" and event.target in self.brain.states:
                    self.brain.graph.set_relationship(
                        event.actor,
                        event.target,
                        "trade_partner",
                        tick=event.tick,
                    )
        if event.kind in {"death", "killed", "raid"}:
            victim = event.target if event.target in self.brain.states else event.actor
            if victim in self.brain.states:
                self.brain.states[victim].mood.shift(
                    "angry" if event.kind == "raid" else "grieving",
                    0.25,
                    tick=event.tick,
                )
                for member in self.brain._family_members(victim):
                    member_state = self.brain.states.get(member)
                    if member_state is not None:
                        member_state.mood.shift("vengeful", 0.3, tick=event.tick)

    def _process_external_events(
        self,
        events: list[GenesisEvent],
        tick: int,
        now: datetime,
    ) -> list[GenesisEvent]:
        emitted: list[GenesisEvent] = []
        offenses = {"killed", "raided", "betrayed", "loot_stolen", "attack"}
        for event in events:
            if event.payload.get("_capacity_processed"):
                continue
            self.brain.observe_external_event(event)
            if event.kind == "human_joined":
                server_id = event.server_id or str(event.payload.get("server_id", ""))
                server = self.brain.servers.get(server_id)
                if server is None:
                    continue
                human_count = event.payload.get("human_online_count", event.payload.get("real_player_count"))
                if human_count is not None:
                    server.human_online_count = int(human_count)
                else:
                    server.human_online_count += 1
                slots = event.payload.get("server_max_slots")
                if slots is not None:
                    server.server_max_slots = max(0, int(slots))
                _, yielded = self.brain.yield_for_capacity(
                    server_id,
                    tick=tick,
                    now=now,
                    timeout_ticks=self.config.return_to_base_timeout_ticks,
                )
                emitted.extend(yielded)
            elif event.kind in offenses:
                payload = event.payload or {}
                victim = event.target or str(payload.get("target_id", ""))
                if victim not in self.brain.states:
                    continue
                offender_id = str(payload.get("ai_id") or payload.get("steam_id") or event.actor)
                target_kind = "human" if payload.get("steam_id") else "ai"
                display_name = str(payload.get("display_name", ""))
                severity = float(payload.get("severity", 1.0)) * ({"killed": 3.0, "raided": 2.0, "betrayed": 2.5, "loot_stolen": 1.5}.get(event.kind, 1.0))
                self.brain.record_offense(
                    victim,
                    offender_id,
                    event.kind,
                    target_kind=target_kind,
                    display_name=display_name,
                    tick=tick,
                    severity=severity,
                )
                self.brain.states[victim].mood.shift(
                    "vengeful" if event.kind in {"killed", "betrayed"} else "angry",
                    0.35,
                    tick=tick,
                )
                for member in self.brain._family_members(victim):
                    member_state = self.brain.states.get(member)
                    if member_state is not None:
                        member_state.mood.shift("vengeful", 0.3, tick=tick)
                emitted.append(
                    GenesisEvent(
                        tick=tick,
                        kind="vendetta_started" if event.kind in {"killed", "betrayed"} else "rivalry_declared",
                        actor=victim,
                        target=offender_id,
                        server_id=event.server_id,
                        payload={"offense": event.kind, "display_name": display_name, "declared_ai": True},
                        visibility="public",
                    )
                )
            elif event.kind in {"returned_to_base", "arrived_at_base", "player_arrived_at_base"}:
                if self.brain.confirm_return(event.actor, tick):
                    emitted.append(
                        GenesisEvent(
                            tick=tick,
                            kind="player_left",
                            actor=event.actor,
                            server_id=event.server_id,
                            payload={"reason": "returned_to_base"},
                            visibility="public",
                        )
                    )
        return emitted

    def process_external_event(
        self,
        event: GenesisEvent,
        *,
        tick: int | None = None,
        now: datetime | None = None,
    ) -> list[GenesisEvent]:
        current_tick = self.tick_number + 1 if tick is None else tick
        current = now or (self.start_time + timedelta(minutes=current_tick))
        return self._process_external_events([event], current_tick, current)

    def rebalance_capacity(
        self,
        server_id: str,
        *,
        tick: int | None = None,
        now: datetime | None = None,
    ) -> tuple[int, list[GenesisEvent]]:
        """Yield AI slots for the server's current human count."""
        current_tick = self.tick_number + 1 if tick is None else tick
        current = now or (self.start_time + timedelta(minutes=current_tick))
        return self.brain.yield_for_capacity(
            server_id,
            tick=current_tick,
            now=current,
            timeout_ticks=self.config.return_to_base_timeout_ticks,
        )

    def confirm_return(self, player_id: str, tick: int | None = None) -> bool:
        """Confirm a bridge-observed base arrival and finalize the AI logout."""
        return self.brain.confirm_return(player_id, self.tick_number + 1 if tick is None else tick)

    def observe_event(self, event: GenesisEvent) -> None:
        """Feed a bridge event into username, combat and build learners."""
        self.brain.observe_external_event(event)

    def record_playstyle(self, kind: str, **kwargs):
        return self.brain.playstyle_memory.observe(kind, **kwargs)

    def record_build(self, **kwargs):
        return self.brain.build_learner.observe(**kwargs)

    def combat_advice(
        self,
        player_id: str,
        monument_id: str = "",
        gear_tier: str = "",
        island: str = "",
    ):
        return self.brain.combat_advice(player_id, monument_id, gear_tier, island)

    def generate_username(self, seed: int = 0, index: int = 0) -> str:
        """Generate a fresh handle using the current learned style weights."""
        return self.brain.username_learner.generate(
            seed=self.seed + seed,
            index=index,
            base_names=self.config.player_names,
            existing_names={item.koba_username for item in self.brain.identities.values()},
        )

    # ------------------------------------------------------------------
    # Reporting / persistence
    # ------------------------------------------------------------------
    def summary(self) -> EngineSummary:
        online = sum(
            1 for state in self.brain.states.values() if state.current_status == PlayerStatus.ONLINE
        )
        queueing = sum(
            1 for state in self.brain.states.values() if state.current_status == PlayerStatus.QUEUEING
        )
        return EngineSummary(
            tick=self.tick_number,
            players=len(self.brain.identities),
            online=online,
            queueing=queueing,
            servers=len(self.brain.servers),
            friendships=len(self.brain.graph.friendships),
            clans=len(self.brain.graph.clans),
            quests=len(
                [quest for quest in self.society.quests if quest.status.value == "offered"]
            ),
            story_arcs=len(self.society.arcs),
            events=len(self.telemetry),
        )

    def learning_summary(self) -> dict[str, object]:
        return self.brain.learning_summary()

    def server_summary(self) -> dict[str, dict[str, object]]:
        result: dict[str, dict[str, object]] = {}
        for server_id, server in sorted(self.brain.servers.items()):
            online = sum(
                1
                for state in self.brain.states.values()
                if state.current_status == PlayerStatus.ONLINE and state.current_server_id == server_id
            )
            queued = sum(
                1
                for state in self.brain.states.values()
                if state.current_status == PlayerStatus.QUEUEING and state.queued_server_id == server_id
            )
            result[server_id] = {
                "online": online,
                "queueing": queued,
                "cap": server.max_ai_players,
                "target": server.population_target,
                "boost_level": server.boost_level,
                "fps": server.fps,
                "entity_count": server.entity_count,
            }
        return result

    def to_state(self) -> dict[str, Any]:
        return {
            "seed": self.seed,
            "tick": self.tick_number,
            "start_time": self.start_time.isoformat(),
            "config": to_jsonable(self.config),
            "brain": to_jsonable(self.brain),
            "society": to_jsonable(self.society),
            "soft_throttle_enabled": self.soft_throttle_enabled,
            "telemetry": [event.as_dict() for event in self.telemetry],
        }

    def save(self, path: str | Path) -> Path:
        return save_state(self.to_state(), path)

    @classmethod
    def load(cls, path: str | Path, *, config_path: str | Path | None = None) -> GenesisEngine:
        raw = load_state(path)
        brain = from_dict(NetworkBrain, raw["brain"])
        society = from_dict(SocietyEngine, raw["society"])
        config = (
            GenesisConfig.load(config_path)
            if config_path is not None
            else from_dict(GenesisConfig, raw["config"])
            if raw.get("config")
            else GenesisConfig.load()
        )
        telemetry = [
            GenesisEvent(
                tick=int(item["tick"]),
                kind=str(item["kind"]),
                actor=str(item["actor"]),
                target=str(item.get("target", "")),
                server_id=str(item.get("server_id", "")),
                zone_id=str(item.get("zone_id", "")),
                payload=dict(item.get("payload", {})),
                visibility=str(item.get("visibility", "internal")),
            )
            for item in raw.get("telemetry", [])
        ]
        return cls(
            brain=brain,
            society=society,
            seed=int(raw.get("seed", 7331)),
            tick=int(raw.get("tick", 0)),
            telemetry=telemetry,
            start_time=datetime.fromisoformat(raw["start_time"]),
            config=config,
            soft_throttle_enabled=bool(raw.get("soft_throttle_enabled", False)),
        )
