"""Deterministic AI-player network brain, scheduling and migration."""

from __future__ import annotations

import random
from dataclasses import dataclass, field
from datetime import datetime, timedelta

from .chat import rust_grid
from .genesis import GenesisAgent
from .learning import BuildLearner, PlaystyleAdvice, PlaystyleMemory, UsernameLearner
from .models import (
    REGION_UTC_OFFSET,
    Activity,
    ActivityProfile,
    AIPlayerConfig,
    AIPlayerIdentity,
    AIPlayerState,
    BeliefSystem,
    Clan,
    ErrorProfile,
    Faction,
    Family,
    GenesisEvent,
    Grudge,
    PlayerStatus,
    ScheduleProfile,
    ServerRecord,
    TickReport,
)
from .social import SocialGraph, SocialSimulator, choose_activity


@dataclass(slots=True)
class NetworkBrain:
    identities: dict[str, AIPlayerIdentity]
    states: dict[str, AIPlayerState]
    configs: dict[str, AIPlayerConfig]
    schedules: dict[str, ScheduleProfile]
    servers: dict[str, ServerRecord]
    genesis: dict[str, GenesisAgent]
    activity_profiles: dict[str, ActivityProfile]
    error_profiles: dict[str, ErrorProfile]
    graph: SocialGraph
    social: SocialSimulator
    families: dict[str, Family] = field(default_factory=dict)
    belief_systems: dict[str, BeliefSystem] = field(default_factory=dict)
    factions: dict[str, Faction] = field(default_factory=dict)
    username_learner: UsernameLearner = field(default_factory=UsernameLearner)
    playstyle_memory: PlaystyleMemory = field(default_factory=PlaystyleMemory)
    build_learner: BuildLearner = field(default_factory=BuildLearner)
    departure_timeout_ticks: int = 3
    seed: int = 7331
    seconds_per_tick: int = 60

    def _state(self, player_id: str) -> AIPlayerState:
        state = self.states.get(player_id)
        if state is None:
            state = AIPlayerState(ai_player_id=player_id)
            self.states[player_id] = state
        return state

    def _config(self, player_id: str) -> AIPlayerConfig:
        config = self.configs.get(player_id)
        if config is None:
            config = AIPlayerConfig(ai_player_id=player_id)
            self.configs[player_id] = config
        return config

    def _schedule(self, config: AIPlayerConfig) -> ScheduleProfile:
        schedule = self.schedules.get(config.schedule_profile_id)
        if schedule is None:
            schedule = ScheduleProfile(id=config.schedule_profile_id, name=config.schedule_profile_id)
            self.schedules[config.schedule_profile_id] = schedule
        return schedule

    def _local_time(self, identity: AIPlayerIdentity, now: datetime) -> datetime:
        return now + timedelta(hours=REGION_UTC_OFFSET.get(identity.home_region.upper(), 0))

    def local_minutes(self, identity: AIPlayerIdentity, now: datetime) -> int:
        local = self._local_time(identity, now)
        return local.hour * 60 + local.minute

    def schedule_offset(self, player_id: str, now: datetime, schedule: ScheduleProfile) -> int:
        identity = self.identities[player_id]
        local_now = self._local_time(identity, now)
        weekday = local_now.weekday()
        rng = random.Random(
            f"{self.seed}:{player_id}:{local_now.date().isoformat()}:{weekday}"
        )
        radius = max(0, int(schedule.random_offset_minutes))
        return rng.randint(-radius, radius)

    def is_scheduled(self, player_id: str, now: datetime) -> bool:
        identity = self.identities[player_id]
        config = self._config(player_id)
        schedule = self._schedule(config)
        local = self._local_time(identity, now)
        if local.weekday() not in schedule.active_days:
            return False
        minute = local.hour * 60 + local.minute
        offset = self.schedule_offset(player_id, now, schedule)
        shifted = (minute + offset) % (24 * 60)
        for start, end in schedule.active_windows:
            start = (start + offset) % (24 * 60)
            unnormalised_end = end + offset
            if unnormalised_end > 24 * 60:
                end = unnormalised_end % (24 * 60)
                if shifted >= start or shifted < end:
                    return True
                continue
            end = max(0, min(24 * 60, unnormalised_end))
            if start <= shifted < end:
                return True
        return False

    def _online_by_server(self) -> dict[str, set[str]]:
        result: dict[str, set[str]] = {server_id: set() for server_id in self.servers}
        for player_id, state in self.states.items():
            if state.current_status == PlayerStatus.ONLINE and state.current_server_id in result:
                result[state.current_server_id].add(player_id)
        return result

    def _occupied_slots(self) -> dict[str, int]:
        result = {server_id: 0 for server_id in self.servers}
        for state in self.states.values():
            if state.current_status == PlayerStatus.ONLINE and state.current_server_id in result:
                result[state.current_server_id] += 1
        return result

    def _capacity_available(self, server: ServerRecord, active_ai: int) -> bool:
        if server.max_ai_players is not None and active_ai >= server.max_ai_players:
            return False
        if server.server_max_slots is not None:
            return server.human_online_count + active_ai < server.server_max_slots
        return True

    def queue_player(self, player_id: str, server: ServerRecord) -> None:
        """Put an AI into a server's ordered waiting queue exactly once."""
        if player_id not in server.queue:
            server.queue.append(player_id)
        state = self._state(player_id)
        state.current_status = PlayerStatus.QUEUEING
        state.queued_server_id = server.id

    def promote_queue(self, tick: int, now: datetime) -> list[GenesisEvent]:
        """Promote queued AIs only while humans leave a combined active slot."""
        events: list[GenesisEvent] = []
        for server_id in sorted(self.servers):
            server = self.servers[server_id]
            for player_id in list(server.queue):
                state = self.states.get(player_id)
                if state is not None and state.current_status in {
                    PlayerStatus.RETURNING_TO_BASE,
                    PlayerStatus.LOGGING_OFF_IN_PLACE,
                }:
                    continue
                if state is None or state.current_status not in {
                    PlayerStatus.QUEUEING,
                    PlayerStatus.OFFLINE,
                }:
                    if player_id in server.queue:
                        server.queue.remove(player_id)
                    continue
                if not self.is_scheduled(player_id, now):
                    server.queue.remove(player_id)
                    state.current_status = PlayerStatus.OFFLINE
                    state.queued_server_id = None
                    continue
                active = self._occupied_slots().get(server_id, 0)
                if not self._capacity_available(server, active):
                    break
                server.queue.remove(player_id)
                state.queued_server_id = None
                self._begin_session(player_id, server, tick=tick, now=now, events=events)
                self._emit(
                    events,
                    tick,
                    "queue_promoted",
                    player_id,
                    target=server_id,
                    server_id=server_id,
                    payload={"queue_depth": len(server.queue)},
                    visibility="public",
                )
                self._run_activity(player_id, state, tick=tick, world_has_raid=False, events=events)
        return events

    def finalize_departures(self, tick: int, now: datetime) -> list[GenesisEvent]:
        """Complete graceful departures after bridge confirmation or timeout."""
        events: list[GenesisEvent] = []
        for player_id, state in self.states.items():
            if state.current_status == PlayerStatus.RETURNING_TO_BASE:
                if state.return_deadline_tick >= 0 and tick >= state.return_deadline_tick:
                    state.current_server_id = None
                    state.last_logout_time = now
                    state.current_status = PlayerStatus.OFFLINE
                    self._emit(
                        events,
                        tick,
                        "player_left",
                        player_id,
                        server_id=state.queued_server_id or "",
                        payload={"reason": "return_to_base_timeout"},
                        visibility="public",
                    )
            elif (
                state.current_status == PlayerStatus.LOGGING_OFF_IN_PLACE
                and state.departure_finalize_tick >= 0
                and tick >= state.departure_finalize_tick
            ):
                state.current_server_id = None
                state.last_logout_time = now
                state.current_status = PlayerStatus.OFFLINE
        return events

    def confirm_return(self, player_id: str, tick: int) -> bool:
        """The game bridge confirmed an AI reached its base."""
        state = self.states.get(player_id)
        if state is None or state.current_status != PlayerStatus.RETURNING_TO_BASE:
            return False
        state.current_server_id = None
        state.departure_finalize_tick = tick
        state.current_status = PlayerStatus.OFFLINE
        return True

    def yield_for_capacity(
        self,
        server_id: str,
        *,
        tick: int,
        now: datetime,
        timeout_ticks: int = 3,
    ) -> tuple[int, list[GenesisEvent]]:
        """Yield exactly the number of AIs needed by new humans, idle first."""
        server = self.servers.get(server_id)
        if server is None:
            return 0, []
        active = [
            (player_id, state)
            for player_id, state in self.states.items()
            if state.current_status == PlayerStatus.ONLINE and state.current_server_id == server_id
        ]
        allowed = len(active)
        if server.server_max_slots is not None:
            allowed = min(allowed, max(0, server.server_max_slots - server.human_online_count))
        if server.max_ai_players is not None:
            allowed = min(allowed, server.max_ai_players)
        excess = max(0, len(active) - allowed)
        if excess == 0:
            return 0, []

        activity_rank = {
            Activity.IDLE: 0,
            Activity.FARMING: 1,
            Activity.BUILDING: 1,
            Activity.SOCIALIZING: 1,
            Activity.TRADING: 1,
            Activity.ROAMING: 2,
            Activity.RAIDING: 8,
            Activity.KILLING: 9,
            Activity.DYING: 10,
        }
        active.sort(
            key=lambda item: (
                activity_rank.get(item[1].current_activity, 5),
                item[1].session_started_tick,
                item[0],
            )
        )
        events: list[GenesisEvent] = []
        for player_id, state in active[:excess]:
            self._begin_graceful_departure(
                player_id,
                state,
                server,
                tick=tick,
                now=now,
                timeout_ticks=timeout_ticks,
                events=events,
            )
        return excess, events

    def _begin_graceful_departure(
        self,
        player_id: str,
        state: AIPlayerState,
        server: ServerRecord,
        *,
        tick: int,
        now: datetime,
        timeout_ticks: int,
        events: list[GenesisEvent],
    ) -> None:
        state.current_activity = Activity.IDLE
        state.last_activity_tick = tick
        scheduled = self.is_scheduled(player_id, now)
        if scheduled:
            self.queue_player(player_id, server)
            state.current_status = PlayerStatus.QUEUEING
        if state.has_base:
            state.current_status = PlayerStatus.RETURNING_TO_BASE
            state.return_started_tick = tick
            state.return_deadline_tick = tick + max(0, int(timeout_ticks))
            self._emit(
                events,
                tick,
                "player_returning_to_base",
                player_id,
                server_id=server.id,
                zone_id=state.base_zone_id,
                payload={
                    "ai_player_id": player_id,
                    "base_position": list(state.base_position or (0.0, 0.0, 0.0)),
                    "base_x": (state.base_position or (0.0, 0.0, 0.0))[0],
                    "base_y": (state.base_position or (0.0, 0.0, 0.0))[1],
                    "base_z": (state.base_position or (0.0, 0.0, 0.0))[2],
                    "base_zone_id": state.base_zone_id,
                    "return_deadline_tick": state.return_deadline_tick,
                },
                visibility="public",
            )
        else:
            state.current_status = PlayerStatus.LOGGING_OFF_IN_PLACE
            state.departure_finalize_tick = tick + 1
            self._emit(
                events,
                tick,
                "player_left",
                player_id,
                server_id=server.id,
                payload={"reason": "no_base", "ai_player_id": player_id},
                visibility="public",
            )

    def _family_members(self, player_id: str) -> list[str]:
        identity = self.identities.get(player_id)
        if identity is None or not identity.family_id:
            return []
        family = self.families.get(identity.family_id)
        return [member for member in family.members if member != player_id] if family else []

    def _clan_members(self, player_id: str) -> list[str]:
        return [
            member
            for clan in self.graph.clans
            if player_id in clan.members
            for member in clan.members
            if member != player_id
        ]

    def record_offense(
        self,
        victim_id: str,
        offender_id: str,
        offense: str,
        *,
        target_kind: str = "ai",
        display_name: str = "",
        tick: int = 0,
        severity: float = 1.0,
    ) -> list[Grudge]:
        """Record an offense and share it with close family and clan members."""
        victim = self.states.get(victim_id)
        if victim is None:
            return []
        offender_key = offender_id if offender_id.startswith(("ai:", "human:")) else f"{target_kind}:{offender_id}"
        existing = victim.grudges.get(offender_key)
        if existing is None:
            existing = Grudge(offender_id, target_kind, offense, severity, 1, tick, display_name)
            victim.grudges[offender_key] = existing
        else:
            existing.severity = min(100.0, existing.severity + float(severity))
            existing.incidents += 1
            existing.last_seen_tick = tick
            existing.offense = offense
            existing.display_name = display_name or existing.display_name
        if target_kind == "ai" and offender_id in self.identities:
            self.graph.conflict(victim_id, offender_id, tick=tick, delta=8.0 + severity * 4.0)
        shared: list[Grudge] = []
        for member in self._family_members(victim_id):
            member_state = self.states.get(member)
            if member_state is None:
                continue
            grudge = member_state.grudges.get(offender_key)
            if grudge is None:
                grudge = Grudge(offender_id, target_kind, offense, severity * 0.6, 1, tick, display_name, "family")
                member_state.grudges[offender_key] = grudge
            else:
                grudge.severity = min(100.0, grudge.severity + severity * 0.6)
                grudge.incidents += 1
                grudge.last_seen_tick = tick
            shared.append(grudge)
        for member in self._clan_members(victim_id):
            member_state = self.states.get(member)
            if member_state is None or member in self._family_members(victim_id):
                continue
            grudge = member_state.grudges.get(offender_key)
            if grudge is None:
                grudge = Grudge(offender_id, target_kind, offense, severity * 0.3, 1, tick, display_name, "clan")
                member_state.grudges[offender_key] = grudge
            else:
                grudge.severity = min(100.0, grudge.severity + severity * 0.3)
                grudge.last_seen_tick = tick
            shared.append(grudge)
        return [existing, *shared]

    def decay_grudges(self, tick: int, rate: float = 0.01) -> None:
        for state in self.states.values():
            for key in list(state.grudges):
                grudge = state.grudges[key]
                idle = max(0, tick - grudge.last_seen_tick)
                grudge.severity = max(0.0, grudge.severity - rate * min(100, idle))
                if grudge.severity <= 0.05:
                    del state.grudges[key]

    def active_grudges(self, player_id: str, minimum: float = 0.1) -> list[Grudge]:
        state = self.states.get(player_id)
        if state is None:
            return []
        return sorted(
            (grudge for grudge in state.grudges.values() if grudge.severity >= minimum),
            key=lambda grudge: (-grudge.severity, grudge.target_id),
        )

    def clan_for(self, player_id: str) -> Clan | None:
        for clan in self.graph.clans:
            if player_id in clan.members:
                return clan
        return None

    def available_resources(self, player_id: str) -> dict[str, float]:
        """Return the AI stockpile plus its clan storage."""
        totals: dict[str, float] = {}
        state = self.states.get(player_id)
        if state is not None:
            for resource, amount in state.resources.items():
                totals[str(resource)] = totals.get(str(resource), 0.0) + max(0.0, float(amount))
        clan = self.clan_for(player_id)
        if clan is not None:
            for resource, amount in clan.resources.items():
                totals[str(resource)] = totals.get(str(resource), 0.0) + max(0.0, float(amount))
        return totals

    def spend_resources(
        self,
        player_id: str,
        costs: dict[str, float],
        *,
        multiplier: int | float = 1,
    ) -> bool:
        """Atomically spend from the AI pool first, then its clan storage."""
        state = self.states.get(player_id)
        if state is None:
            return False
        amount = max(0.0, float(multiplier))
        clan = self.clan_for(player_id)
        required = {resource: max(0.0, float(cost)) * amount for resource, cost in costs.items()}
        available = self.available_resources(player_id)
        if any(available.get(resource, 0.0) < cost for resource, cost in required.items()):
            return False
        remaining = dict(required)
        for pool in (state.resources, clan.resources if clan is not None else {}):
            for resource, cost in list(remaining.items()):
                if cost <= 0:
                    continue
                held = max(0.0, float(pool.get(resource, 0.0)))
                spent = min(held, cost)
                if spent:
                    pool[resource] = max(0.0, held - spent)
                    remaining[resource] = cost - spent
        return all(value <= 1e-9 for value in remaining.values())

    def add_resources(
        self,
        player_id: str,
        resources: dict[str, float],
        *,
        clan_id: str = "",
    ) -> None:
        pool: dict[str, float] | None = None
        if clan_id:
            for clan in self.graph.clans:
                if clan.clan_id == clan_id:
                    pool = clan.resources
                    break
        state = self.states.get(player_id)
        if pool is None and state is not None:
            pool = state.resources
        if pool is None:
            return
        for resource, amount in resources.items():
            name = str(resource)
            if name in {"metal", "metal_ore"}:
                name = "metal_fragments"
            elif name in {"high_quality_metal", "hqm_ore"}:
                name = "hqm"
            pool[name] = max(0.0, float(pool.get(name, 0.0)) + float(amount))

    def _resource_change_for_event(self, event: GenesisEvent) -> None:
        payload = event.payload or {}
        owner = event.actor if event.actor in self.states else event.target
        if event.kind in {
            "death",
            "ai_died",
            "tc_destroyed",
            "base_destroyed",
            "resource_lost",
            "lost_resources",
        } and event.target in self.states:
            owner = event.target
        state = self.states.get(owner)
        if state is None:
            return
        resources = (
            payload.get("resources")
            or payload.get("resource_amounts")
            or payload.get("loot")
            or payload.get("carried_resources")
            or {}
        )
        if not isinstance(resources, dict):
            resources = {}
        if not resources:
            resources = {
                name: payload[name]
                for name in ("wood", "stone", "metal", "metal_fragments", "hqm", "scrap", "sulfur")
                if name in payload
            }
        if payload.get("resource"):
            resources = {**resources, str(payload["resource"]): float(payload.get("amount", 0.0))}
        if event.kind in {"resource_gathered", "gathered", "gather", "looted", "loot"}:
            gathered = {str(key): float(value) for key, value in resources.items()}
            self.add_resources(owner, gathered)
            for resource, amount in gathered.items():
                name = "metal_fragments" if resource in {"metal", "metal_ore"} else resource
                name = "hqm" if name in {"high_quality_metal", "hqm_ore"} else name
                state.carried_resources[name] = max(
                    0.0, float(state.carried_resources.get(name, 0.0)) + amount
                )
        elif event.kind in {"resource_lost", "lost_resources", "loot_stolen"}:
            costs = {str(key): max(0.0, float(value)) for key, value in resources.items()}
            self.spend_resources(owner, costs)
        elif event.kind in {"death", "ai_died", "tc_destroyed", "base_destroyed"}:
            fraction = float(
                payload.get(
                    "loss_fraction",
                    1.0 if event.kind in {"death", "ai_died"} else 0.75,
                )
            )
            if state.carried_resources:
                carried_loss = {
                    resource: max(0.0, float(amount)) * max(0.0, min(1.0, fraction))
                    for resource, amount in state.carried_resources.items()
                }
                self.spend_resources(owner, carried_loss)
                for resource, amount in carried_loss.items():
                    state.carried_resources[resource] = max(
                        0.0, float(state.carried_resources.get(resource, 0.0)) - amount
                    )
            else:
                lost = {
                    resource: max(0.0, float(amount)) * max(0.0, min(1.0, fraction))
                    for resource, amount in resources.items()
                }
                if not lost:
                    lost = {
                        resource: max(0.0, float(amount)) * max(0.0, min(1.0, fraction))
                        for resource, amount in state.resources.items()
                    }
                if lost:
                    self.spend_resources(owner, lost)

    def observe_external_event(self, event: GenesisEvent) -> None:
        """Feed one real-server event into all adaptive memories."""
        payload = event.payload or {}
        if event.kind == "human_joined":
            self.username_learner.observe(
                str(
                    payload.get("display_name")
                    or payload.get("username")
                    or payload.get("player_name")
                    or payload.get("name")
                    or ""
                )
            )
        self.playstyle_memory.observe_event(event)
        self.build_learner.observe_event(event)
        self._resource_change_for_event(event)
        if event.kind in {"killed", "ai_died", "raided", "attack"}:
            victim = event.target if event.target in self.states else event.actor
            if victim in self.states:
                self.states[victim].last_attacked_tick = event.tick

    def combat_advice(
        self,
        player_id: str,
        monument_id: str = "",
        gear_tier: str = "",
        island: str = "",
    ) -> PlaystyleAdvice:
        state = self.states.get(player_id)
        monument = monument_id or (state.base_zone_id if state else "")
        tier = gear_tier or (state.base_tier if state else "")
        return self.playstyle_memory.recommendation(monument, tier, island)

    def learning_summary(self) -> dict[str, object]:
        return {
            "username": self.username_learner.summary(),
            "playstyle": self.playstyle_memory.summary(),
            "build": self.build_learner.summary(),
        }

    def online_grudge_target(self, player_id: str) -> tuple[str, Grudge] | None:
        state = self.states.get(player_id)
        if state is None or state.current_server_id is None:
            return None
        for grudge in self.active_grudges(player_id, minimum=1.0):
            if grudge.target_kind == "human":
                server = self.servers.get(state.current_server_id)
                if server is not None and server.human_online_count > 0:
                    return grudge.target_id, grudge
                continue
            target_state = self.states.get(grudge.target_id)
            if (
                target_state is not None
                and target_state.current_status == PlayerStatus.ONLINE
                and target_state.current_server_id == state.current_server_id
            ):
                return grudge.target_id, grudge
        return None

    def _friend_pull(
        self, player_id: str, online_by_server: dict[str, set[str]]
    ) -> dict[str, float]:
        return self.graph.offline_server_pull(player_id, online_by_server, minimum=18.0)

    def server_score(
        self,
        player_id: str,
        server: ServerRecord,
        *,
        online_by_server: dict[str, set[str]] | None = None,
        current_server_id: str | None = None,
        occupied_slots: dict[str, int] | None = None,
    ) -> float:
        identity = self.identities[player_id]
        online = online_by_server or self._online_by_server()
        occupied = (occupied_slots or self._occupied_slots()).get(server.id, 0)
        pull = self._friend_pull(player_id, online).get(server.id, 0.0)
        tag_overlap = len(set(identity.preferred_server_tags) & set(server.tags))
        score = 0.0
        score += 26.0 if identity.home_region.upper() == server.region.upper() else 0.0
        score += min(22.0, pull * 11.0)
        score += tag_overlap * 3.2
        score += server.boost_level * 4.0
        score += min(12.0, server.real_player_count * 0.10)
        score += min(8.0, server.activity_score * 4.0)
        score -= min(10.0, server.ping_ms / 45.0)
        faction = self.factions.get(identity.faction_id)
        if faction is not None:
            if server.id in faction.server_ids:
                score += 7.0
            belief = self.belief_systems.get(faction.belief_id)
            if belief is not None:
                server_tags = set(server.tags)
                score += len(server_tags & set(belief.trusted_tags)) * 2.0
                score -= len(server_tags & set(belief.distrusted_tags)) * 2.5
        if self._family_members(player_id):
            family_online = sum(
                1
                for member in self._family_members(player_id)
                if member in online.get(server.id, set())
            )
            score += min(8.0, family_online * 3.0)
        capacity = server.max_ai_players if server.max_ai_players is not None else server.population_target
        if server.server_max_slots is not None:
            capacity = min(capacity, max(0, server.server_max_slots - server.human_online_count))
        if capacity > 0:
            score -= (occupied / capacity) * 6.0
        if occupied < server.min_ai_players:
            score += 9.0
        if current_server_id == server.id:
            score -= 3.0
        return score

    def _candidate_servers(
        self,
        player_id: str,
        *,
        online_by_server: dict[str, set[str]],
        current_server_id: str | None,
    ) -> list[tuple[float, ServerRecord]]:
        occupied = self._occupied_slots()
        candidates: list[tuple[float, ServerRecord]] = []
        for server in self.servers.values():
            used = occupied.get(server.id, 0)
            if not self._capacity_available(server, used):
                continue
            candidates.append(
                (
                    self.server_score(
                        player_id,
                        server,
                        online_by_server=online_by_server,
                        current_server_id=current_server_id,
                        occupied_slots=occupied,
                    ),
                    server,
                )
            )
        candidates.sort(key=lambda item: (-item[0], item[1].id))
        return candidates

    def _emit(
        self,
        events: list[GenesisEvent],
        tick: int,
        kind: str,
        actor: str,
        *,
        target: str = "",
        server_id: str = "",
        zone_id: str = "",
        payload: dict | None = None,
        visibility: str = "internal",
    ) -> None:
        events.append(
            GenesisEvent(
                tick=tick,
                kind=kind,
                actor=actor,
                target=target,
                server_id=server_id,
                zone_id=zone_id,
                payload=payload or {},
                visibility=visibility,
            )
        )

    def _begin_session(
        self,
        player_id: str,
        server: ServerRecord,
        *,
        tick: int,
        now: datetime,
        events: list[GenesisEvent],
    ) -> None:
        state = self._state(player_id)
        state.current_server_id = server.id
        state.current_status = PlayerStatus.ONLINE
        state.last_login_time = now
        state.session_started_tick = tick
        state.queued_server_id = None
        state.current_activity = Activity.IDLE
        self._emit(events, tick, "connect", player_id, server_id=server.id)

    def _end_session(self, player_id: str, *, tick: int, now: datetime, events: list[GenesisEvent]) -> None:
        state = self._state(player_id)
        previous = state.current_server_id
        state.current_server_id = None
        state.current_status = PlayerStatus.OFFLINE
        state.last_logout_time = now
        state.current_activity = Activity.IDLE
        state.queued_server_id = None
        self._emit(events, tick, "disconnect", player_id, server_id=previous or "")

    def _maybe_migrate(
        self,
        player_id: str,
        state: AIPlayerState,
        config: AIPlayerConfig,
        *,
        tick: int,
        now: datetime,
        online_by_server: dict[str, set[str]],
        events: list[GenesisEvent],
    ) -> bool:
        if tick - state.last_migration_tick < max(1, config.migration_frequency):
            return False
        candidates = self._candidate_servers(
            player_id,
            online_by_server=online_by_server,
            current_server_id=state.current_server_id,
        )
        if not candidates:
            return False
        best_score, best = candidates[0]
        if best.id == state.current_server_id:
            return False
        current = self.servers.get(state.current_server_id or "")
        current_score = (
            self.server_score(
                player_id,
                current,
                online_by_server=online_by_server,
                current_server_id=current.id,
            )
            if current
            else -999.0
        )
        if best_score < current_score + 3.0:
            return False
        previous = state.current_server_id
        state.current_status = PlayerStatus.MIGRATING
        self._emit(
            events,
            tick,
            "migrate",
            player_id,
            target=best.id,
            server_id=previous or "",
            payload={"from": previous, "to": best.id, "score": round(best_score, 3)},
        )
        state.current_server_id = best.id
        state.current_status = PlayerStatus.ONLINE
        state.last_login_time = now
        state.last_migration_tick = tick
        state.queued_server_id = None
        return True

    def _run_activity(
        self,
        player_id: str,
        state: AIPlayerState,
        *,
        tick: int,
        world_has_raid: bool,
        events: list[GenesisEvent],
    ) -> bool:
        profile = self.activity_profiles.get(player_id)
        agent = self.genesis.get(player_id)
        if profile is None or agent is None:
            return False
        activity = choose_activity(
            profile,
            agent,
            seed=self.seed,
            tick=tick,
            world_has_raid=world_has_raid,
            mood=state.mood,
        )
        advice = self.combat_advice(player_id, state.base_zone_id, state.base_tier)
        related = set(self._family_members(player_id))
        clan = self.clan_for(player_id)
        if clan is not None:
            related.update(clan.members)
        related.discard(player_id)
        support_online = any(
            self.states.get(member) is not None
            and self.states[member].current_status == PlayerStatus.ONLINE
            and self.states[member].current_server_id == state.current_server_id
            for member in related
        )
        if activity == Activity.RAIDING and not support_online:
            if advice.escort_required:
                activity = Activity.FARMING
            elif advice.samples >= 3 and advice.success_rate < 0.25:
                activity = Activity.FARMING
        if self.online_grudge_target(player_id) and state.grudges:
            worst = self.active_grudges(player_id, minimum=20.0)
            if worst and worst[0].severity >= 35.0:
                activity = Activity.RAIDING
        state.current_activity = activity
        state.last_activity_tick = tick
        self._emit(
            events,
            tick,
            "activity",
            player_id,
            server_id=state.current_server_id or "",
            payload={"activity": activity.value},
        )
        return True

    def _run_error(
        self,
        player_id: str,
        *,
        tick: int,
        events: list[GenesisEvent],
    ) -> bool:
        profile = self.error_profiles.get(player_id)
        if profile is None:
            return False
        rng = random.Random(f"{self.seed}:{player_id}:{tick}:error")
        rates = {
            "aim": profile.aim_error_rate,
            "movement": profile.movement_error_rate,
            "building": profile.building_error_rate,
            "timing": profile.timing_error_rate,
            "decision": profile.decision_error_rate,
            "navigation": profile.navigation_error_rate,
        }
        roll = rng.random()
        cursor = 0.0
        for kind, rate in rates.items():
            cursor += max(0.0, rate)
            if roll <= cursor:
                self._emit(
                    events,
                    tick,
                    "error",
                    player_id,
                    payload={"error": kind, "humanized": True},
                )
                return True
        return False

    def _run_social(
        self,
        player_id: str,
        state: AIPlayerState,
        *,
        tick: int,
        online_by_server: dict[str, set[str]],
        events: list[GenesisEvent],
    ) -> bool:
        if state.current_server_id is None:
            return False
        grudge_target = self.online_grudge_target(player_id)
        if grudge_target:
            target, grudge = grudge_target
            context = self._chat_context(player_id, target, state, offense=grudge.offense)
            message = self.social.maybe_message(
                player_id,
                "grudge",
                seed=self.seed,
                tick=tick,
                channel="global",
                mood=state.mood,
                context=context,
            )
            if message is None:
                message = "I remember what you did."
            identity = self.identities.get(player_id)
            family_name = identity.family_name if identity else ""
            belief_id = identity.belief_id if identity else ""
            faction = self.factions.get(identity.faction_id) if identity else None
            belief = self.belief_systems.get(belief_id)
            self._emit(
                events,
                tick,
                "chat",
                player_id,
                target=target,
                server_id=state.current_server_id,
                payload={
                    "message": message,
                    "channel": "global",
                    "mood": state.mood.primary,
                    "faction_id": identity.faction_id if identity else "",
                    "faction": faction.name if faction else "",
                    "belief": belief.name if belief else "",
                    "family_name": family_name,
                    "belief_id": belief_id,
                    "grudge_offense": grudge.offense,
                    "event_id": f"{tick}:grudge:{target}",
                    "priority": self._chat_priority(state, event="grudge", tick=tick),
                },
                visibility="public",
            )
            return True
        friends = [
            friend
            for friend in self.graph.friends_of(player_id, minimum=12.0)
            if friend in online_by_server.get(state.current_server_id, set())
        ]
        target = friends[0] if friends else ""
        event = "greet" if not friends else "help"
        if state.current_activity.value == "raiding":
            event = "raid"
        context = self._chat_context(player_id, target, state)
        message = self.social.maybe_message(
            player_id,
            event,
            seed=self.seed,
            tick=tick,
            channel="team" if friends else "global",
            mood=state.mood,
            context=context,
        )
        if message is None:
            return False
        previous_relationship = self.graph.relationship(player_id, target) if target else "none"
        if target:
            self.graph.interact(player_id, target, tick=tick, delta=1.2, server_overlap=True)
            current_relationship = self.graph.relationship(player_id, target)
            if current_relationship in {"best_friend", "ally"} and previous_relationship not in {
                "best_friend",
                "ally",
            }:
                self._emit(
                    events,
                    tick,
                    "alliance_formed",
                    player_id,
                    target=target,
                    server_id=state.current_server_id,
                    payload={"relationship": current_relationship, "declared_ai": True},
                    visibility="public",
                )
        identity = self.identities.get(player_id)
        family_name = identity.family_name if identity else ""
        belief_id = identity.belief_id if identity else ""
        faction = self.factions.get(identity.faction_id) if identity else None
        belief = self.belief_systems.get(belief_id)
        self._emit(
            events,
            tick,
            "chat",
            player_id,
            target=target,
            server_id=state.current_server_id,
            payload={
                "message": message,
                "channel": "team" if friends else "global",
                "mood": state.mood.primary,
                "faction_id": identity.faction_id if identity else "",
                "faction": faction.name if faction else "",
                "belief": belief.name if belief else "",
                "family_name": family_name,
                "belief_id": belief_id,
                "event_id": f"{tick}:{event}:{target}",
                "priority": self._chat_priority(state, event=event, tick=tick),
            },
            visibility="public",
        )
        return True

    def _chat_context(
        self,
        player_id: str,
        target: str,
        state: AIPlayerState,
        *,
        offense: str = "",
    ) -> dict[str, str]:
        identity = self.identities.get(player_id)
        target_identity = self.identities.get(target) if target else None
        server = self.servers.get(state.current_server_id or "")
        grid = ""
        if state.base_position:
            grid = rust_grid(float(state.base_position[0]), float(state.base_position[2]))
        zone = state.base_zone_id or ""
        return {
            "player_name": identity.koba_username if identity else player_id,
            "target_name": target_identity.koba_username if target_identity else "",
            "grid": grid,
            "monument": zone.replace("_", " ").title(),
            "server_name": server.name if server else "",
            "resource": next(iter(state.resources), "") if state.resources else "",
            "offense": offense,
        }

    @staticmethod
    def _chat_priority(state: AIPlayerState, *, event: str, tick: int) -> int:
        if state.last_attacked_tick >= 0 and tick - state.last_attacked_tick <= 6:
            return 3
        if event in {"raid", "help", "grudge"} or state.current_activity == Activity.RAIDING:
            return 2
        return 1

    def tick(
        self,
        *,
        tick: int,
        now: datetime,
        world_has_raid: bool = False,
    ) -> TickReport:
        events: list[GenesisEvent] = []
        for server_id in sorted(self.servers):
            _, yielded = self.yield_for_capacity(
                server_id,
                tick=tick,
                now=now,
                timeout_ticks=self.departure_timeout_ticks,
            )
            events.extend(yielded)
        events.extend(self.finalize_departures(tick, now))
        events.extend(self.promote_queue(tick, now))
        self.decay_grudges(tick)
        online_by_server = self._online_by_server()
        migrations = chats = errors = 0

        for player_id in sorted(self.identities):
            identity = self.identities[player_id]
            config = self._config(player_id)
            state = self._state(player_id)
            local_day = self._local_time(identity, now).date().isoformat()
            if state.daily_bucket != local_day:
                state.daily_bucket = local_day
                state.daily_play_seconds = 0
            if state.current_status == PlayerStatus.ONLINE:
                state.daily_play_seconds += max(0, self.seconds_per_tick)
                state.current_friends_online = tuple(
                    sorted(
                        friend
                        for friend in self.graph.friends_of(player_id, minimum=12.0)
                        if friend in online_by_server.get(state.current_server_id or "", set())
                    )
                )
                over_budget = state.daily_play_seconds >= config.max_daily_play_minutes * 60
                if over_budget or not self.is_scheduled(player_id, now):
                    self._end_session(player_id, tick=tick, now=now, events=events)
                    continue
                if self._maybe_migrate(
                    player_id,
                    state,
                    config,
                    tick=tick,
                    now=now,
                    online_by_server=online_by_server,
                    events=events,
                ):
                    migrations += 1
                if self._run_activity(
                    player_id,
                    state,
                    tick=tick,
                    world_has_raid=world_has_raid,
                    events=events,
                ):
                    if self._run_error(player_id, tick=tick, events=events):
                        errors += 1
                    if self._run_social(
                        player_id,
                        state,
                        tick=tick,
                        online_by_server=online_by_server,
                        events=events,
                    ):
                        chats += 1
                continue

            if not self.is_scheduled(player_id, now):
                continue
            if state.daily_play_seconds >= config.max_daily_play_minutes * 60:
                continue
            candidates = self._candidate_servers(
                player_id,
                online_by_server=online_by_server,
                current_server_id=state.current_server_id,
            )
            if not candidates:
                # Keep a visible queue slot at the highest-priority server rather
                # than exceeding its hard cap.
                best = max(
                    self.servers.values(),
                    key=lambda server: (server.boost_level, server.id),
                )
                self.queue_player(player_id, best)
                self._emit(events, tick, "queue", player_id, target=best.id, server_id=best.id)
                continue
            score, server = candidates[0]
            if state.current_server_id and state.current_server_id != server.id:
                self._emit(events, tick, "disconnect", player_id, server_id=state.current_server_id)
            self._begin_session(player_id, server, tick=tick, now=now, events=events)
            self._emit(
                events,
                tick,
                "server_selected",
                player_id,
                target=server.id,
                server_id=server.id,
                payload={"score": round(score, 3), "boost_level": server.boost_level},
            )
            if self._run_activity(
                player_id,
                state,
                tick=tick,
                world_has_raid=world_has_raid,
                events=events,
            ):
                if self._run_error(player_id, tick=tick, events=events):
                    errors += 1
                if self._run_social(
                    player_id,
                    state,
                    tick=tick,
                    online_by_server=online_by_server,
                    events=events,
                ):
                    chats += 1

        online = sum(1 for state in self.states.values() if state.current_status == PlayerStatus.ONLINE)
        queueing = sum(1 for state in self.states.values() if state.current_status == PlayerStatus.QUEUEING)
        return TickReport(
            tick=tick,
            now=now,
            events=events,
            online=online,
            queueing=queueing,
            migrations=migrations,
            chats=chats,
            errors=errors,
        )

    def summary(self) -> dict[str, object]:
        online = {
            server_id: sum(
                1
                for state in self.states.values()
                if state.current_status == PlayerStatus.ONLINE and state.current_server_id == server_id
            )
            for server_id in sorted(self.servers)
        }
        queueing = {
            server_id: sum(
                1
                for state in self.states.values()
                if state.current_status == PlayerStatus.QUEUEING and state.queued_server_id == server_id
            )
            for server_id in sorted(self.servers)
        }
        return {
            "players": len(self.identities),
            "online": online,
            "queueing": queueing,
            "servers": {server_id: server.max_ai_players for server_id, server in sorted(self.servers.items())},
            "clans": len(self.graph.clans),
            "friendships": len(self.graph.friendships),
        }
