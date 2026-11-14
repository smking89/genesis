from __future__ import annotations

import json
import threading
import urllib.error
import urllib.request
from pathlib import Path

import pytest

from koba_genesis.actions import ActionLedger, ActionState
from koba_genesis.adapter import LocalServerAdapter, translate_event
from koba_genesis.authorization import BaseAccessPolicy
from koba_genesis.conformance import MockBridge, check_adapter_payload, validate_event
from koba_genesis.construction import ConstructionPlanner
from koba_genesis.engine import GenesisEngine
from koba_genesis.evaluation import CanaryPolicy, ScenarioCase, compare_results, run_scenario
from koba_genesis.migrations import CURRENT_STATE_SCHEMA_VERSION, migrate_state
from koba_genesis.models import GenesisEvent
from koba_genesis.scale import IdentityLeaseRegistry, RetentionPolicy, prometheus_lines
from koba_genesis.service import GenesisService, make_server
from koba_genesis.signing import ReplayGuard, sign_command, verify_command


def _event(
    *,
    command_id: str = "na-main:2:ai:001:base_upgrade:base.core.wood:1",
    tick: int = 2,
    kind: str = "base_upgrade_chosen",
    target: str = "base.core.wood",
) -> GenesisEvent:
    return GenesisEvent(
        tick=tick,
        kind=kind,
        actor="ai:001",
        target=target,
        server_id="na-main",
        command_id=command_id,
        payload={
            "ai_id": "ai:001",
            "target": target,
            "target_piece": target,
            "costs": {"wood": 100.0},
            "base_before": "twig",
            "upgrade_path": ["wood"],
            "quantity": 1,
            "reason": "test",
        },
        visibility="public",
    )


def test_authorization_is_fail_closed_and_checks_team_and_target() -> None:
    policy = BaseAccessPolicy()
    assert not policy.authorize_structure(owner_id=0, target="base.core.wood").allowed
    assert not policy.authorize_structure(owner_id=7, target="base.core.wood").allowed
    assert policy.authorize_structure(owner_id=7, target="base.core.wood", team_id=0).reason == "owner_not_authorized"

    owner = BaseAccessPolicy(owner_id=7)
    assert owner.authorize_structure(owner_id=7, target="base.core.wood").allowed
    assert not owner.authorize_structure(owner_id=8, target="base.core.wood").allowed
    assert not owner.authorize_structure(owner_id=7, target="chat.message").allowed

    team = BaseAccessPolicy(team_id=42)
    assert team.authorize_structure(owner_id=8, team_id=42, target="base.door.metal").allowed
    assert not team.authorize_structure(owner_id=8, team_id=43, target="base.door.metal").allowed


def test_action_ledger_lifecycle_and_restart(tmp_path: Path) -> None:
    path = tmp_path / "actions.json"
    ledger = ActionLedger(path, ttl_ticks=2)
    record = ledger.propose(_event())
    assert record.state is ActionState.PROPOSED
    assert ledger.propose(_event()).command_id == record.command_id

    ledger.dispatch(record.command_id, tick=2)
    assert ledger.records[record.command_id].state is ActionState.DISPATCHED
    ledger.applied(record.command_id, tick=3, base_tier="wood", placement="base")
    assert ledger.records[record.command_id].state is ActionState.APPLIED

    restarted = ActionLedger(path)
    assert restarted.records[record.command_id].state is ActionState.APPLIED
    assert restarted.retryable() == []


def test_action_ledger_expires_and_dead_letters(tmp_path: Path) -> None:
    ledger = ActionLedger(tmp_path / "actions.json", ttl_ticks=2, max_attempts=1)
    record = ledger.propose(_event())
    ledger.dispatch(record.command_id, tick=2)
    expired = ledger.expire(4)
    assert expired[0].state is ActionState.DEAD_LETTER
    assert ledger.dead_letters()[0].command_id == record.command_id


def test_signed_commands_cover_fields_and_reject_replay() -> None:
    event = translate_event(_event())
    signed = sign_command(event, "secret", now=1000, ttl_seconds=30)
    guard = ReplayGuard()
    ok, reason = verify_command(signed, "secret", now=1000, replay_guard=guard)
    assert ok, reason
    ok, reason = verify_command(signed, "secret", now=1000, replay_guard=guard)
    assert not ok and reason == "replayed_nonce"

    tampered = dict(signed)
    tampered["target"] = "base.core.armored"
    ok, reason = verify_command(tampered, "secret", now=1000)
    assert not ok and reason == "bad_signature"
    ok, reason = verify_command(signed, "secret", now=1100)
    assert not ok and reason == "expired"


def test_construction_planner_maps_core_doors_and_honeycomb() -> None:
    planner = ConstructionPlanner(max_honeycomb=2)
    core = planner.plan("base.core.metal", base_tier="wood")
    assert core.valid and core.grade == "metal" and core.prefab.endswith("foundation.prefab")
    door = planner.plan("base.door.garage", base_tier="wood")
    assert door.valid and door.piece == "door" and door.prefab.endswith("garage.prefab")
    expansion = planner.plan("base.expansion.honeycomb", base_tier="stone", honeycomb_count=0)
    assert expansion.valid and expansion.socket == "foundation_edge"
    assert not planner.plan("base.expansion.honeycomb", honeycomb_count=2).valid


def test_conformance_and_mock_bridge_validate_action_events() -> None:
    event = translate_event(_event())
    assert validate_event(event) == []
    bridge = MockBridge()
    result = bridge.publish(
        {
            "schema_version": 1,
            "generated_tick": 2,
            "servers": [],
            "players": [],
        },
        [event],
    )
    assert result["ok"]
    assert bridge.report is not None and bridge.report.checked == 2
    assert not check_adapter_payload({"schema_version": 1}, []).ok


def test_state_migration_and_retention_and_leases() -> None:
    migrated = migrate_state({"schema_version": 0, "tick_number": 3})
    assert migrated["schema_version"] == CURRENT_STATE_SCHEMA_VERSION
    assert migrated["tick_number"] == 3
    with pytest.raises(ValueError):
        migrate_state({"schema_version": CURRENT_STATE_SCHEMA_VERSION + 1})

    assert RetentionPolicy(max_events=2).trim([1, 2, 3]) == [2, 3]
    leases = IdentityLeaseRegistry()
    assert leases.acquire("ai:001", "na-main", tick=1, ttl_ticks=2)
    assert not leases.acquire("ai:001", "eu-main", tick=1)
    assert leases.owner_of("ai:001") == "na-main"
    assert leases.expire(4)
    assert prometheus_lines(counters={"ticks": 2}, action_states={"applied": 1}) == [
        "koba_genesis_ticks 2",
        'koba_genesis_action_state{state="applied"} 1',
    ]


def test_service_ack_refunds_rejected_base_action(tmp_path: Path) -> None:
    engine = GenesisEngine.demo(players=1, servers=1)
    state = next(iter(engine.brain.states.values()))
    state.has_base = True
    state.base_tier = "wood"
    state.base_upgrade_order = ("wood",)
    state.last_upgrade_tick = 2
    state.resources = {}
    service = GenesisService(engine, LocalServerAdapter(), action_path=tmp_path / "actions.json")
    event = _event()
    service.actions.propose(event)
    service.actions.dispatch(event.command_id, tick=2)
    result = service.acknowledge_action({"command_id": event.command_id, "result": "rejected", "tick": 2})
    assert result["changed"] is True
    assert result["action"]["state"] == "rejected"
    assert state.base_tier == "twig"
    assert state.base_upgrade_order == ()
    assert state.resources["wood"] == 100.0


def test_service_ack_http_endpoint_requires_operator_token(tmp_path: Path) -> None:
    engine = GenesisEngine.demo(players=1, servers=1)
    service = GenesisService(
        engine,
        LocalServerAdapter(),
        token="operator-token",
        action_path=tmp_path / "actions.json",
    )
    event = _event()
    service.actions.propose(event)
    service.actions.dispatch(event.command_id, tick=2)
    server = make_server(service, port=0)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    url = f"http://127.0.0.1:{server.server_address[1]}/v1/action/ack"
    body = json.dumps({"command_id": event.command_id, "result": "applied", "tick": 2}).encode("utf-8")
    try:
        with pytest.raises(urllib.error.HTTPError) as unauthorized:
            urllib.request.urlopen(
                urllib.request.Request(url, data=body, method="POST", headers={"Content-Type": "application/json"}),
                timeout=3,
            )
        assert unauthorized.value.code == 401
        with urllib.request.urlopen(
            urllib.request.Request(
                url,
                data=body,
                method="POST",
                headers={"Content-Type": "application/json", "Authorization": "Bearer operator-token"},
            ),
            timeout=3,
        ) as response:
            result = json.loads(response.read())
        assert result["changed"] is True
        assert result["action"]["state"] == "applied"
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=3)


def test_evaluation_is_deterministic_for_a_fixed_seed() -> None:
    case = ScenarioCase(name="smoke", seed=5, players=4, servers=1, ticks=2)
    first = run_scenario(case)
    second = run_scenario(case)
    assert first.as_dict() == second.as_dict()
    compared = compare_results(first, second)
    assert compared["delta"]["action_events"] == 0
    assert not CanaryPolicy(percentage=0).enabled("ai:001")
    assert CanaryPolicy(percentage=100).enabled("ai:001")
    canary = CanaryPolicy(name="candidate", percentage=50)
    assert not canary.enabled("ai:001")
    assert canary.enabled("ai:002")
    assert canary.as_dict() == {"name": "candidate", "percentage": 50}
