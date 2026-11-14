"""Server adapter contract and transports for KOBA GENESIS.

A game server consumes a *declared-AI snapshot* plus public world events.  The
adapter deliberately does not invent platform identities or connect clients on
the player's behalf; an authorised game-side bridge owns that step.
"""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Protocol

from .engine import GenesisEngine
from .models import GenesisEvent, PlayerStatus


class AdapterError(RuntimeError):
    """Raised when a server adapter cannot publish a snapshot."""


@dataclass(slots=True)
class AdapterReceipt:
    ok: bool
    published_at: str
    servers: int
    players: int
    events: int
    detail: str = ""

    def as_dict(self) -> dict[str, Any]:
        return {
            "ok": self.ok,
            "published_at": self.published_at,
            "servers": self.servers,
            "players": self.players,
            "events": self.events,
            "detail": self.detail,
        }


class ServerAdapter(Protocol):
    def publish(self, snapshot: dict[str, Any], events: list[dict[str, Any]]) -> AdapterReceipt:
        ...

    def close(self) -> None:
        ...


def build_snapshot(engine: GenesisEngine) -> dict[str, Any]:
    """Build the game-server contract without internal control identifiers."""
    clan_by_player: dict[str, str] = {}
    for clan in engine.brain.graph.clans:
        for member in clan.members:
            clan_by_player[member] = clan.name

    def player_payload(identity: Any, state: Any) -> dict[str, Any]:
        faction = engine.brain.factions.get(identity.faction_id)
        belief = engine.brain.belief_systems.get(identity.belief_id)
        return {
            "ai_player_id": identity.ai_player_id,
            "display_name": identity.koba_username,
            "koba_id": identity.koba_id,
            "koba_username": identity.koba_username,
            "server_id": state.current_server_id,
            "queued_server_id": state.queued_server_id,
            "status": state.current_status.value,
            "activity": state.current_activity.value,
            "declared_ai": identity.declared_ai,
            "platform_account_id": identity.platform_account_id,
            "clan": clan_by_player.get(identity.ai_player_id, ""),
            "family_id": identity.family_id,
            "family_name": identity.family_name,
            "faction": faction.name if faction else "",
            "faction_id": identity.faction_id,
            "belief": belief.name if belief else "",
            "belief_id": identity.belief_id,
            "mood": state.mood.primary,
            "mood_intensity": state.mood.intensity,
            "has_base": state.has_base,
            "base_zone_id": state.base_zone_id,
            "base_position": list(state.base_position) if state.base_position else None,
            "base_owner_id": state.base_owner_id,
            "base_team_id": state.base_team_id,
            "base_authorized_user_ids": list(state.base_authorized_user_ids),
            "base_tier": state.base_tier,
            "base_upgrade_order": list(state.base_upgrade_order),
            "honeycomb_count": state.honeycomb_count,
            "door_tier": state.door_tier,
            "resources": dict(state.resources),
            "inventory": dict(state.inventory),
            "grudges": [grudge.as_dict() for grudge in engine.brain.active_grudges(identity.ai_player_id)],
        }

    players: list[dict[str, Any]] = []
    for player_id, identity in sorted(engine.brain.identities.items()):
        state = engine.brain.states.get(player_id)
        if state is None:
            continue
        players.append(player_payload(identity, state))

    by_id = {player["ai_player_id"]: player for player in players}
    active_by_server: dict[str, list[dict[str, Any]]] = {server_id: [] for server_id in engine.brain.servers}
    queued_by_server: dict[str, list[dict[str, Any]]] = {server_id: [] for server_id in engine.brain.servers}
    for player in players:
        if player["status"] == PlayerStatus.ONLINE.value and player["server_id"] in active_by_server:
            active_by_server[player["server_id"]].append(player)
        elif player["queued_server_id"] in queued_by_server:
            queued_by_server[player["queued_server_id"]].append(player)

    servers: list[dict[str, Any]] = []
    for server_id, server in sorted(engine.brain.servers.items()):
        active_roster = sorted(
            active_by_server[server_id], key=lambda player: player["ai_player_id"]
        )
        queued_roster = [
            by_id[player_id]
            for player_id in server.queue
            if player_id in by_id
            and by_id[player_id]["status"] != PlayerStatus.ONLINE.value
        ]
        known = {player["ai_player_id"] for player in queued_roster}
        queued_roster.extend(
            player
            for player in sorted(queued_by_server[server_id], key=lambda item: item["ai_player_id"])
            if player["ai_player_id"] not in known
        )
        servers.append(
            {
                "id": server.id,
                "name": server.name,
                "region": server.region,
                "boost_level": server.boost_level,
                "min_ai_players": server.min_ai_players,
                "max_ai_players": server.max_ai_players,
                "target_ai_players": server.population_target,
                "real_player_count": server.real_player_count,
                "human_online_count": server.human_online_count,
                "server_max_slots": server.server_max_slots,
                "online_ai": len(active_roster),
                "queued_ai": len(queued_roster),
                "queue_depth": len(queued_roster),
                "fps": server.fps,
                "entity_count": server.entity_count,
                "active_roster": active_roster,
                "queued_roster": queued_roster,
            }
        )
    return {
        "schema_version": 1,
        "generated_tick": engine.tick_number,
        "servers": servers,
        "players": players,
        "active_roster": {server["id"]: server["active_roster"] for server in servers},
        "queued_roster": {server["id"]: server["queued_roster"] for server in servers},
        "learning": engine.learning_summary(),
        "soft_throttle": engine.soft_throttle_enabled,
        "show_ai_tag": engine.config.show_ai_tag,
        "society": engine.society.summary(),
    }


def translate_event(event: GenesisEvent) -> dict[str, Any]:
    """Map a simulation event to the stable server-bridge vocabulary."""
    kind = event.kind
    game_kind = {
        "story_arc": "cinematic",
        "war": "world_state",
        "truce": "world_state",
        "ritual": "ambient",
        "quest": "quest",
        "crime": "world_event",
        "crime_punished": "world_event",
        "caravan_ambushed": "world_event",
        "caravan_arrived": "economy",
        "birth": "population",
        "death": "population",
        "regime_change": "government",
        "chat": "chat",
        "player_returning_to_base": "player_returning_to_base",
        "player_left": "player_left",
        "queue_promoted": "player_joined",
        "alliance_formed": "social",
        "rivalry_declared": "social",
        "vendetta_started": "social",
        "gear_crafted": "craft_decided",
    }.get(kind, kind)
    payload = dict(event.payload)
    command_id = str(payload.get("command_id", event.command_id) or "")
    if game_kind in {
        "chat",
        "social",
        "player_returning_to_base",
        "player_left",
        "player_joined",
        "base_upgrade_chosen",
        "base_expansion_chosen",
        "craft_decided",
    }:
        payload.setdefault("declared_ai", True)
    return {
        "kind": game_kind,
        "source_kind": kind,
        "tick": event.tick,
        "actor": event.actor,
        "target": event.target,
        "server_id": event.server_id,
        "zone_id": event.zone_id,
        "payload": payload,
        "visibility": event.visibility,
        "command_id": command_id,
    }


@dataclass(slots=True)
class LocalServerAdapter:
    """Writes the adapter contract to a JSON file and keeps the last payload."""

    path: Path | None = None
    last_snapshot: dict[str, Any] = field(default_factory=dict)
    last_events: list[dict[str, Any]] = field(default_factory=list)
    receipts: int = 0

    def publish(self, snapshot: dict[str, Any], events: list[dict[str, Any]]) -> AdapterReceipt:
        payload = {
            "schema_version": 1,
            "published_at": datetime.now(UTC).isoformat(),
            "snapshot": snapshot,
            "events": events,
        }
        if self.path is not None:
            try:
                self.path.parent.mkdir(parents=True, exist_ok=True)
                temporary = self.path.with_suffix(self.path.suffix + ".tmp")
                temporary.write_text(json.dumps(payload, indent=2, sort_keys=True), encoding="utf-8")
                os.replace(temporary, self.path)
            except OSError as exc:
                raise AdapterError(f"cannot write adapter snapshot: {exc}") from exc
        self.last_snapshot = snapshot
        self.last_events = events
        self.receipts += 1
        return AdapterReceipt(
            ok=True,
            published_at=payload["published_at"],
            servers=len(snapshot.get("servers", [])),
            players=len(snapshot.get("players", [])),
            events=len(events),
            detail=f"local:{self.path}" if self.path else "local:memory",
        )

    def close(self) -> None:
        return None


@dataclass(slots=True)
class HttpServerAdapter:
    """POSTs the same contract to a game-side bridge over HTTP(S)."""

    endpoint: str
    token: str = ""
    timeout_seconds: float = 4.0

    def publish(self, snapshot: dict[str, Any], events: list[dict[str, Any]]) -> AdapterReceipt:
        body = json.dumps(
            {
                "schema_version": 1,
                "published_at": datetime.now(UTC).isoformat(),
                "snapshot": snapshot,
                "events": events,
            },
            separators=(",", ":"),
        ).encode("utf-8")
        request = urllib.request.Request(
            self.endpoint.rstrip("/") + "/v1/adapter/publish",
            data=body,
            method="POST",
            headers={"Content-Type": "application/json"},
        )
        if self.token:
            request.add_header("Authorization", f"Bearer {self.token}")
        try:
            with urllib.request.urlopen(request, timeout=self.timeout_seconds) as response:
                if response.status >= 300:
                    raise AdapterError(f"adapter returned HTTP {response.status}")
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            raise AdapterError(f"adapter publish failed: {exc}") from exc
        return AdapterReceipt(
            ok=True,
            published_at=datetime.now(UTC).isoformat(),
            servers=len(snapshot.get("servers", [])),
            players=len(snapshot.get("players", [])),
            events=len(events),
            detail=f"http:{self.endpoint}",
        )

    def close(self) -> None:
        return None


def create_adapter(
    kind: str,
    *,
    path: str | Path | None = None,
    endpoint: str | None = None,
    token: str = "",
) -> ServerAdapter:
    if kind == "http":
        if not endpoint:
            raise ValueError("http adapter needs an endpoint")
        return HttpServerAdapter(endpoint=endpoint, token=token)
    return LocalServerAdapter(path=Path(path) if path else None)
