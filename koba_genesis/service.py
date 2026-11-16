"""Loopback-only HTTP service and internal dashboard for GENESIS."""

from __future__ import annotations

import hmac
import ipaddress
import json
import os
import secrets
import socket
import threading
from dataclasses import asdict
from datetime import timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, unquote, urlparse

from .actions import ACTION_EVENT_KINDS, ActionLedger
from .adapter import AdapterError, AdapterReceipt, ServerAdapter, build_snapshot, translate_event
from .chat import ChatPipeline
from .engine import GenesisEngine
from .hardware import HostMonitor
from .models import GenesisEvent, ServerRecord
from .panel import render_panel
from .research import ResearchError, game_detail, registry_document
from .scale import IdentityLeaseRegistry, ScaleCounters, prometheus_lines
from .signing import sign_events
from .telemetry import KobaCoreReceipt, KobaCoreTelemetrySink


class ServiceError(ValueError):
    pass


def _csp(nonce: str | None = None) -> str:
    script = f"'nonce-{nonce}'" if nonce else "'none'"
    style = f"'nonce-{nonce}'" if nonce else "'none'"
    # Script and style elements use a per-response nonce. The dashboard has no
    # inline style attributes: data-driven widths use generated classes.
    return (
        "default-src 'none'; "
        f"script-src {script}; "
        f"style-src {style}; "
        "connect-src 'self'; "
        "img-src 'self' data:; "
        "font-src 'self'; "
        "base-uri 'none'; "
        "form-action 'self'; "
        "frame-ancestors 'none'; "
        "object-src 'none'; "
        "media-src 'none'; "
        "frame-src 'none'; "
        "worker-src 'none'; "
        "manifest-src 'none'"
    )


_SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Permissions-Policy": (
        "camera=(), microphone=(), geolocation=(), payment=(), usb=(), "
        "serial=(), accelerometer=(), gyroscope=(), magnetometer=()"
    ),
    "Cross-Origin-Opener-Policy": "same-origin",
    "Cross-Origin-Resource-Policy": "same-origin",
    "Origin-Agent-Cluster": "?1",
}


def is_loopback_host(host: str) -> bool:
    if host == "localhost":
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


class GenesisService:
    def __init__(
        self,
        engine: GenesisEngine,
        adapter: ServerAdapter,
        *,
        token: str = "",
        state_path: str | Path | None = None,
        kobacore: KobaCoreTelemetrySink | None = None,
        monitor: HostMonitor | None = None,
        action_path: str | Path | None = None,
        command_secret: str = "",
        action_ttl_ticks: int = 12,
        chat_pipeline: ChatPipeline | None = None,
    ) -> None:
        self.engine = engine
        self.adapter = adapter
        self.token = token
        self.state_path = Path(state_path) if state_path else None
        self.kobacore = kobacore
        self.monitor = monitor or HostMonitor()
        self.actions = ActionLedger(action_path, ttl_ticks=action_ttl_ticks)
        self.chat = chat_pipeline or ChatPipeline()
        self.command_secret = command_secret
        self.counters = ScaleCounters()
        self.leases = IdentityLeaseRegistry()
        self.lock = threading.RLock()
        self.pending_events: list[GenesisEvent] = []
        self.last_receipt: AdapterReceipt | None = None
        self.last_telemetry: KobaCoreReceipt | None = None
        self.last_telemetry_error = ""
        self.last_report: dict[str, Any] | None = None

    @property
    def soft_throttle(self) -> bool:
        return self.engine.soft_throttle_enabled

    @soft_throttle.setter
    def soft_throttle(self, value: bool) -> None:
        self.engine.soft_throttle_enabled = bool(value)

    def authorize(self, header: str | None) -> bool:
        if not self.token or not header:
            return False
        expected = f"Bearer {self.token}"
        return hmac.compare_digest(header.strip(), expected)

    def tick(self) -> dict[str, Any]:
        with self.lock:
            pending = list(self.pending_events)
            self.pending_events.clear()
            report = self.engine.tick(external_events=pending)
            interrupted = self._chat_interruptions(report.events)
            if interrupted:
                self.chat.interrupt(interrupted)
            for event in report.events:
                if event.kind == "chat" and event.actor not in interrupted:
                    self.chat.submit(event, current_tick=report.tick)
            ready_chat = self.chat.release(report.tick)
            for event in report.events:
                if event.kind in ACTION_EVENT_KINDS and event.command_id:
                    self.actions.propose(event)
            snapshot = build_snapshot(self.engine)
            events = [
                translate_event(event)
                for event in report.events
                if event.visibility == "public" and event.kind != "chat"
            ]
            events.extend(translate_event(event) for event in ready_chat)
            events = sign_events(events, self.command_secret)
            # Persist the simulation before the network hop: a game bridge outage
            # must not roll back a completed world tick.
            if self.state_path is not None:
                self.engine.save(self.state_path)
            if self.kobacore is not None:
                try:
                    self.last_telemetry = self.kobacore.publish(snapshot, events)
                    self.last_telemetry_error = ""
                except Exception as exc:  # noqa: BLE001 - telemetry is a side channel
                    # Telemetry is a side channel; it must not turn a completed
                    # tick into a 502 or block the game bridge.
                    self.last_telemetry_error = str(exc)
                    self.last_telemetry = None
            receipt = self.adapter.publish(snapshot, events)
            for event in report.events:
                if event.kind in ACTION_EVENT_KINDS and event.command_id:
                    self.actions.dispatch(event.command_id, tick=report.tick)
            self.actions.expire(report.tick)
            for state in self.engine.brain.states.values():
                if state.current_status.value == "online" and state.current_server_id:
                    self.leases.acquire(
                        state.ai_player_id,
                        state.current_server_id,
                        tick=report.tick,
                        ttl_ticks=3,
                    )
            self.counters.ticks += 1
            self.counters.events += len(events)
            self.counters.actions_proposed += sum(
                1 for event in report.events if event.kind in ACTION_EVENT_KINDS and event.command_id
            )
            self.last_receipt = receipt
            self.last_report = report.as_dict()
            return {
                "ok": True,
                "report": self.last_report,
                "adapter": receipt.as_dict(),
                "kobacore": self.last_telemetry.as_dict() if self.last_telemetry else None,
                "kobacore_error": self.last_telemetry_error,
                "servers": self.server_rows(),
                "hardware": self.hardware(),
                "learning": self.engine.learning_summary(),
                "soft_throttle": self.engine.soft_throttle_enabled,
                "show_ai_tag": self.engine.config.show_ai_tag,
                "actions": self.actions.summary(),
                "leases": self.leases.as_dict(),
                "chat": self.chat.summary(),
                "warning": (
                    "soft throttle enabled: automatic pool expansion is paused"
                    if self.engine.soft_throttle_enabled
                    else ""
                ),
            }

    def publish(self) -> dict[str, Any]:
        """Push the current snapshot to the bridge without advancing the world."""
        with self.lock:
            snapshot = build_snapshot(self.engine)
            receipt = self.adapter.publish(snapshot, [])
            self.last_receipt = receipt
            return {
                "ok": True,
                "adapter": receipt.as_dict(),
                "servers": len(snapshot["servers"]),
                "players": len(snapshot["players"]),
            }

    def server_rows(self) -> list[dict[str, Any]]:
        with self.lock:
            snapshot = build_snapshot(self.engine)
            return list(snapshot["servers"])

    def state(self) -> dict[str, Any]:
        with self.lock:
            snapshot = build_snapshot(self.engine)
            return {
                "summary": self.engine.summary().as_dict(),
                "servers": snapshot["servers"],
                "active_roster": snapshot.get("active_roster", {}),
                "queued_roster": snapshot.get("queued_roster", {}),
                "society": snapshot["society"],
                "tick": self.engine.tick_number,
                "recent_events": [event.as_dict() for event in self.engine.telemetry[-50:]],
                "adapter": self.last_receipt.as_dict() if self.last_receipt else None,
                "kobacore": self.last_telemetry.as_dict() if self.last_telemetry else None,
                "kobacore_error": self.last_telemetry_error,
                "hardware": self.hardware(),
                "learning": self.engine.learning_summary(),
                "soft_throttle": self.engine.soft_throttle_enabled,
                "show_ai_tag": self.engine.config.show_ai_tag,
                "actions": self.actions.summary(),
                "leases": self.leases.as_dict(),
                "chat": self.chat.summary(),
            }

    def hardware(self) -> dict[str, Any]:
        with self.lock:
            return self.monitor.sample(self.server_rows())

    def events(self, limit: int = 50) -> list[dict[str, Any]]:
        with self.lock:
            return [event.as_dict() for event in self.engine.telemetry[-max(1, min(1000, limit)) :]]

    def apply_boost(self, server_id: str, boost_level: int) -> dict[str, Any]:
        level = int(boost_level)
        if not 0 <= level <= 5:
            raise ServiceError("boost_level must be an integer from 0 to 5")
        with self.lock:
            current = self.engine.brain.servers.get(server_id)
            if current is None:
                raise ServiceError(f"unknown server: {server_id}")
            updated = ServerRecord.from_boost(
                id=current.id,
                name=current.name,
                region=current.region,
                boost_level=level,
                tags=current.tags,
                real_player_count=current.real_player_count,
                server_max_slots=current.server_max_slots,
                max_ai_players=current.max_ai_players,
                subscription_tier=current.subscription_tier,
                ping_ms=current.ping_ms,
                queue=current.queue,
                fps=current.fps,
                entity_count=current.entity_count,
                ranges=self.engine.config.boost_levels,
            )
            online = sum(
                1
                for state in self.engine.brain.states.values()
                if state.current_server_id == server_id and state.current_status.value == "online"
            )
            self.engine.brain.servers[server_id] = updated
            snapshot = build_snapshot(self.engine)
            if self.state_path is not None:
                self.engine.save(self.state_path)
            receipt = self.adapter.publish(snapshot, [])
            self.last_receipt = receipt
            server_payload = asdict(updated)
            server_payload["target_ai_players"] = updated.population_target
            server_payload["human_online_count"] = updated.human_online_count
            return {
                "ok": True,
                "server": server_payload,
                "online_ai": online,
                "warning": (
                    "Current online population exceeds the new cap; it will drain on the next tick."
                    if updated.max_ai_players is not None and online > updated.max_ai_players
                    else ""
                ),
            }

    def ingest(self, event: GenesisEvent) -> dict[str, Any]:
        with self.lock:
            interrupted = self._chat_interruptions([event])
            if interrupted:
                self.chat.interrupt(interrupted)
            self.pending_events.append(event)
            capacity_kinds = {
                "human_joined",
                "ai_died",
                "ai_killed_human",
                "monument_contested",
                "raid_outcome",
                "base_observed",
                "raid_completed",
                "resource_gathered",
                "gathered",
                "gather",
                "looted",
                "loot",
                "resource_lost",
                "lost_resources",
                "death",
                "tc_destroyed",
                "base_destroyed",
                "killed",
                "raided",
                "betrayed",
                "loot_stolen",
                "attack",
                "returned_to_base",
                "arrived_at_base",
                "player_arrived_at_base",
            }
            generated: list[GenesisEvent] = []
            if event.kind in capacity_kinds:
                generated = self.engine.process_external_event(event)
                if event in self.pending_events:
                    self.pending_events.remove(event)
                snapshot = build_snapshot(self.engine)
                if self.state_path is not None:
                    self.engine.save(self.state_path)
                translated = [translate_event(item) for item in generated]
                receipt = self.adapter.publish(snapshot, translated)
                self.last_receipt = receipt
                return {
                    "ok": True,
                    "queued": len(self.pending_events),
                    "event": event.as_dict(),
                    "events": translated,
                }
            return {"ok": True, "queued": len(self.pending_events), "event": event.as_dict()}

    def set_soft_throttle(self, enabled: bool) -> dict[str, Any]:
        with self.lock:
            self.engine.soft_throttle_enabled = bool(enabled)
            if self.state_path is not None:
                self.engine.save(self.state_path)
            return {
                "ok": True,
                "soft_throttle": self.engine.soft_throttle_enabled,
                "warning": (
                    "soft throttle enabled: automatic pool expansion is paused"
                    if self.engine.soft_throttle_enabled
                    else ""
                ),
            }

    def acknowledge_action(self, body: dict[str, Any]) -> dict[str, Any]:
        """Apply a bridge acknowledgement and reconcile the local ledger."""
        command_id = str(body.get("command_id", "")).strip()
        if not command_id:
            raise ServiceError("command_id is required")
        result = str(body.get("result", "")).strip().lower()
        if result not in {"applied", "rejected"}:
            raise ServiceError("result must be applied or rejected")
        with self.lock:
            try:
                record = self.actions.records[command_id]
            except KeyError as exc:
                raise ServiceError(f"unknown command_id: {command_id}") from exc
            if record.state.value in {"applied", "rejected", "expired", "dead_letter"}:
                return {
                    "ok": True,
                    "changed": False,
                    "action": record.as_dict(),
                    "ledger": self.actions.summary(),
                }
            try:
                tick = int(body.get("tick", self.engine.tick_number) or self.engine.tick_number)
            except (TypeError, ValueError) as exc:
                raise ServiceError("tick must be an integer") from exc
            detail = str(body.get("detail", ""))
            if result == "applied":
                record = self.actions.applied(
                    command_id,
                    tick=tick,
                    base_tier=str(body.get("base_tier", "") or ""),
                    crafted_items={
                        str(key): int(value)
                        for key, value in dict(body.get("crafted_items", {}) or {}).items()
                    },
                    placement=str(body.get("placement", "") or ""),
                    detail=detail,
                )
                self._reconcile_applied(record)
                self.actions.persist()
                self.counters.actions_applied += 1
            else:
                record = self.actions.rejected(
                    command_id,
                    tick=tick,
                    reason=str(body.get("reason", "bridge_rejected") or "bridge_rejected"),
                    detail=detail,
                )
                self._refund_rejected(record, tick=tick)
                self.actions.persist()
                self.counters.actions_rejected += 1
            if self.state_path is not None:
                self.engine.save(self.state_path)
            return {
                "ok": True,
                "changed": True,
                "action": record.as_dict(),
                "ledger": self.actions.summary(),
            }

    def _reconcile_applied(self, record: Any) -> None:
        state = self.engine.brain.states.get(record.ai_id)
        if state is None:
            return
        if record.base_after and record.kind == "base_upgrade_chosen":
            expected = record.target.rsplit(".", 1)[-1]
            if record.base_after != expected:
                state.base_tier = record.base_after
                record.detail = (record.detail + "; server_base_tier_reconciled").strip(";")
        for item, quantity in record.crafted_items.items():
            if quantity > 0:
                state.inventory[item] = max(int(state.inventory.get(item, 0)), quantity)

    def _refund_rejected(self, record: Any, *, tick: int) -> None:
        state = self.engine.brain.states.get(record.ai_id)
        if state is None:
            return
        multiplier = record.quantity if record.kind in {"gear_crafted", "craft_decided"} else 1
        for resource, amount in record.costs.items():
            state.resources[resource] = (
                float(state.resources.get(resource, 0.0)) + float(amount) * multiplier
            )
        if record.kind == "base_upgrade_chosen":
            target = record.target.rsplit(".", 1)[-1]
            if state.base_tier == target and state.last_upgrade_tick == record.tick:
                state.base_tier = record.base_before or "twig"
                path = tuple(record.upgrade_path)
                if path and state.base_upgrade_order[-len(path):] == path:
                    state.base_upgrade_order = state.base_upgrade_order[: -len(path)]
                record.detail = (record.detail + "; base_rollback").strip(";")
        elif record.kind in {"gear_crafted", "craft_decided"}:
            item = record.target
            if state.last_craft_tick == record.tick and state.inventory.get(item, 0) >= record.quantity:
                state.inventory[item] -= record.quantity
                if state.inventory[item] <= 0:
                    state.inventory.pop(item, None)
                record.detail = (record.detail + "; craft_rollback").strip(";")

    def metrics(self) -> str:
        with self.lock:
            lines = prometheus_lines(
                counters=self.counters.as_dict(),
                action_states=self.actions.summary()["states"],
                hardware=self.hardware(),
            )
            return "\n".join(lines) + "\n"

    def heartbeat(
        self,
        server_id: str,
        real_player_count: int = 0,
        *,
        human_online_count: int | None = None,
        server_max_slots: int | None = None,
        fps: float | None = None,
        entity_count: int | None = None,
    ) -> dict[str, Any]:
        with self.lock:
            server = self.engine.brain.servers.get(server_id)
            if server is None:
                raise ServiceError(f"unknown server: {server_id}")
            server.human_online_count = max(
                0, int(human_online_count if human_online_count is not None else real_player_count)
            )
            if server_max_slots is not None:
                server.server_max_slots = max(0, int(server_max_slots))
            if fps is not None:
                server.fps = max(0.0, float(fps))
            if entity_count is not None:
                server.entity_count = max(0, int(entity_count))
            tick = self.engine.tick_number + 1
            now = self.engine.start_time + timedelta(minutes=tick)
            _, yielded = self.engine.brain.yield_for_capacity(
                server_id,
                tick=tick,
                now=now,
                timeout_ticks=self.engine.config.return_to_base_timeout_ticks,
            )
            promoted = self.engine.brain.promote_queue(tick, now)
            capacity_events = yielded + promoted
            snapshot = build_snapshot(self.engine)
            if self.state_path is not None:
                self.engine.save(self.state_path)
            receipt = self.adapter.publish(
                snapshot,
                [translate_event(event) for event in capacity_events],
            )
            self.last_receipt = receipt
            return {
                "ok": True,
                "server": {
                    "id": server.id,
                    "real_player_count": server.real_player_count,
                    "human_online_count": server.human_online_count,
                    "server_max_slots": server.server_max_slots,
                    "fps": server.fps,
                    "entity_count": server.entity_count,
                    "yielded_ai": len(yielded),
                    "queue_depth": len(server.queue),
                    "events": [translate_event(event) for event in capacity_events],
                },
            }

    def health(self) -> dict[str, Any]:
        return {
            "ok": True,
            "service": "genesis",
            "tick": self.engine.tick_number,
            "players": len(self.engine.brain.identities),
            "servers": len(self.engine.brain.servers),
            "soft_throttle": self.engine.soft_throttle_enabled,
            "adapter": self.last_receipt.as_dict() if self.last_receipt else None,
            "kobacore": self.last_telemetry.as_dict() if self.last_telemetry else None,
            "kobacore_error": self.last_telemetry_error,
            "actions": self.actions.summary(),
            "counters": self.counters.as_dict(),
            "leases": self.leases.as_dict(),
            "chat": self.chat.summary(),
        }

    @staticmethod
    def _chat_interruptions(events: list[GenesisEvent]) -> set[str]:
        kinds = {
            "ai_damage_received",
            "ai_died",
            "base_attacked",
            "base_destroyed",
            "death",
            "killed",
            "raid_completed",
        }
        interrupted: set[str] = set()
        for event in events:
            if event.kind not in kinds:
                continue
            for key in ("ai_id", "victim_id"):
                value = event.payload.get(key)
                if value:
                    interrupted.add(str(value))
            if event.actor and event.actor != "world":
                interrupted.add(event.actor)
            if event.target:
                interrupted.add(event.target)
        return interrupted


class _LoopbackHTTPServer(ThreadingHTTPServer):
    """Threading HTTP server that can bind either IPv4 or IPv6 loopback."""

    def __init__(self, server_address: tuple[str, int], handler: type[BaseHTTPRequestHandler]) -> None:
        if ":" in server_address[0]:
            self.address_family = socket.AF_INET6
        super().__init__(server_address, handler)


def _handler(service: GenesisService) -> type[BaseHTTPRequestHandler]:
    class Handler(BaseHTTPRequestHandler):
        server_version = "Genesis/0.1"
        protocol_version = "HTTP/1.1"

        def _send(
            self,
            status: int,
            body: bytes,
            content_type: str,
            *,
            nonce: str | None = None,
        ) -> None:
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Security-Policy", _csp(nonce))
            for name, value in _SECURITY_HEADERS.items():
                self.send_header(name, value)
            self.end_headers()
            if not getattr(self, "_head_only", False):
                self.wfile.write(body)

        def _json(self, status: int, data: Any) -> None:
            self._send(
                status,
                json.dumps(data, indent=2, sort_keys=True).encode("utf-8"),
                "application/json; charset=utf-8",
            )

        def _authorized(self) -> bool:
            if service.authorize(self.headers.get("Authorization")):
                return True
            self._json(401, {"ok": False, "error": "operator token required"})
            return False

        def _body(self) -> dict[str, Any]:
            try:
                length = int(self.headers.get("Content-Length", "0"))
            except ValueError as exc:
                raise ServiceError("invalid Content-Length") from exc
            if length <= 0 or length > 1_000_000:
                raise ServiceError("request body must be 1..1000000 bytes")
            try:
                value = json.loads(self.rfile.read(length).decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError) as exc:
                raise ServiceError("request body must be valid JSON") from exc
            if not isinstance(value, dict):
                raise ServiceError("request body must be a JSON object")
            return value

        def do_GET(self) -> None:  # noqa: N802
            parsed = urlparse(self.path)
            if parsed.path == "/panel":
                nonce = secrets.token_urlsafe(16)
                self._send(
                    200,
                    render_panel(nonce).encode("utf-8"),
                    "text/html; charset=utf-8",
                    nonce=nonce,
                )
                return
            if parsed.path == "/health":
                self._json(200, service.health())
                return
            if parsed.path == "/favicon.ico":
                self._send(204, b"", "image/x-icon")
                return
            if not self._authorized():
                return
            if parsed.path == "/metrics":
                self._send(200, service.metrics().encode("utf-8"), "text/plain; version=0.0.4; charset=utf-8")
                return
            if parsed.path == "/v1/actions":
                self._json(200, {"actions": service.actions.summary(), "records": [record.as_dict() for record in service.actions.records.values()]})
                return
            if parsed.path == "/v1/leases":
                self._json(200, service.leases.as_dict())
                return
            if parsed.path == "/v1/research/games":
                self._json(200, registry_document())
                return
            if parsed.path.startswith("/v1/research/games/"):
                game_id = unquote(parsed.path.removeprefix("/v1/research/games/"))
                try:
                    self._json(200, {"game": game_detail(game_id)})
                except ResearchError:
                    self._json(404, {"ok": False, "error": "research game not found"})
                return
            if parsed.path == "/v1/servers":
                rows = service.server_rows()
                self._json(
                    200,
                    {
                        "tick": service.engine.tick_number,
                        "servers": rows,
                        "active_roster": {server["id"]: server["active_roster"] for server in rows},
                        "queued_roster": {server["id"]: server["queued_roster"] for server in rows},
                        "hardware": service.hardware(),
                        "learning": service.engine.learning_summary(),
                        "soft_throttle": service.engine.soft_throttle_enabled,
                        "show_ai_tag": service.engine.config.show_ai_tag,
                    },
                )
                return
            if parsed.path == "/v1/state":
                self._json(200, service.state())
                return
            if parsed.path == "/v1/events":
                query = parse_qs(parsed.query)
                try:
                    limit = int(query.get("limit", ["50"])[0])
                except ValueError:
                    self._json(400, {"ok": False, "error": "limit must be an integer"})
                    return
                self._json(200, {"events": service.events(limit)})
                return
            self._json(404, {"ok": False, "error": "not found"})

        def do_HEAD(self) -> None:  # noqa: N802
            self._head_only = True
            try:
                self.do_GET()
            finally:
                self._head_only = False

        def do_POST(self) -> None:  # noqa: N802
            if not self._authorized():
                return
            parsed = urlparse(self.path)
            try:
                if parsed.path == "/v1/tick":
                    self._json(200, service.tick())
                    return
                if parsed.path == "/v1/publish":
                    self._json(200, service.publish())
                    return
                if parsed.path == "/v1/boost":
                    body = self._body()
                    self._json(
                        200,
                        service.apply_boost(
                            str(body.get("server_id", "")),
                            int(body.get("boost_level", 0)),
                        ),
                    )
                    return
                if parsed.path == "/v1/throttle":
                    body = self._body()
                    self._json(
                        200,
                        service.set_soft_throttle(bool(body.get("enabled", False))),
                    )
                    return
                if parsed.path == "/v1/event":
                    body = self._body()
                    payload = dict(body.get("payload") or {})
                    for key, value in body.items():
                        if key not in {
                            "tick",
                            "kind",
                            "actor",
                            "target",
                            "server_id",
                            "zone_id",
                            "payload",
                            "visibility",
                            "command_id",
                        }:
                            payload.setdefault(key, value)
                    event = GenesisEvent(
                        tick=int(body.get("tick", service.engine.tick_number + 1)),
                        kind=str(body.get("kind", "external")),
                        actor=str(body.get("actor", "world")),
                        target=str(body.get("target", "")),
                        server_id=str(body.get("server_id", "")),
                        zone_id=str(body.get("zone_id", "")),
                        payload=payload,
                        visibility=str(body.get("visibility", "public")),
                        command_id=str(body.get("command_id", payload.get("command_id", ""))),
                    )
                    self._json(200, service.ingest(event))
                    return
                if parsed.path == "/v1/action/ack":
                    self._json(200, service.acknowledge_action(self._body()))
                    return
                if parsed.path == "/v1/heartbeat":
                    body = self._body()
                    self._json(
                        200,
                        service.heartbeat(
                            str(body.get("server_id", "")),
                            int(body.get("real_player_count", 0)),
                            human_online_count=(
                                int(body["human_online_count"])
                                if body.get("human_online_count") is not None
                                else None
                            ),
                            server_max_slots=(
                                int(body["server_max_slots"])
                                if body.get("server_max_slots") is not None
                                else None
                            ),
                            fps=(
                                float(body["fps"])
                                if body.get("fps") is not None
                                else None
                            ),
                            entity_count=(
                                int(body["entity_count"])
                                if body.get("entity_count") is not None
                                else None
                            ),
                        ),
                    )
                    return
                self._json(404, {"ok": False, "error": "not found"})
            except (ServiceError, ValueError, TypeError) as exc:
                self._json(400, {"ok": False, "error": str(exc)})
            except AdapterError as exc:
                self._json(502, {"ok": False, "error": str(exc)})

        def log_message(self, format: str, *args: Any) -> None:
            # Keep the service log useful without dumping request bodies.
            print(f"[genesis] {self.address_string()} {format % args}")

    return Handler


def make_server(
    service: GenesisService,
    *,
    host: str = "127.0.0.1",
    port: int = 8787,
) -> ThreadingHTTPServer:
    """Create a loopback-only threading HTTP server without starting it."""
    if not is_loopback_host(host):
        raise ServiceError(
            "GENESIS is internal-only; bind 127.0.0.1, ::1, or localhost"
        )
    if not service.token:
        raise ServiceError("GENESIS requires an operator token")
    server = _LoopbackHTTPServer((host, port), _handler(service))
    server.daemon_threads = True
    server.allow_reuse_address = True
    return server


def run_service(
    service: GenesisService,
    *,
    host: str = "127.0.0.1",
    port: int = 8787,
    interval_seconds: int = 60,
    token_file: Path | None = None,
    once: bool = False,
) -> None:
    if once:
        print(json.dumps(service.tick(), indent=2, sort_keys=True))
        return
    stop = threading.Event()

    def loop() -> None:
        while not stop.wait(max(1, interval_seconds)):
            try:
                report = service.tick()
                print(
                    f"[genesis] tick {report['report']['tick']} "
                    f"online={report['report']['online']} adapters={len(report['servers'])}"
                )
            except Exception as exc:  # noqa: BLE001 - keep the control service alive
                print(f"[genesis] tick failed: {exc}")

    server = make_server(service, host=host, port=port)
    thread = threading.Thread(target=loop, name="genesis-tick", daemon=True)
    thread.start()
    print(f"[genesis] internal panel: http://{host}:{port}/panel")
    print(f"[genesis] health: http://{host}:{port}/health")
    print("[genesis] loopback-only; do not expose publicly")
    if token_file is not None:
        print(f"[genesis] operator token file: {token_file} (mode 600)")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n[genesis] stopping")
    finally:
        stop.set()
        server.server_close()


def make_token() -> str:
    return secrets.token_urlsafe(24)


def write_operator_token(path: str | Path, token: str) -> Path:
    """Write a generated operator token to a private file, never stdout."""
    if not token:
        raise ServiceError("cannot write an empty operator token")
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    flags = os.O_WRONLY | os.O_CREAT | os.O_TRUNC
    nofollow = getattr(os, "O_NOFOLLOW", 0)
    fd = os.open(target, flags | nofollow, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as handle:
        handle.write(token + "\n")
    os.chmod(target, 0o600)
    return target


def default_state_path() -> Path:
    return Path("output/genesis_service/state.json")
