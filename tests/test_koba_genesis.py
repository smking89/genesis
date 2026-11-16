from __future__ import annotations

import json
import re
import stat
import threading
from datetime import UTC, datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from types import SimpleNamespace
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import pytest

from koba_genesis.__main__ import run_demo, run_serve
from koba_genesis.adapter import (
    HttpServerAdapter,
    LocalServerAdapter,
    build_snapshot,
    translate_event,
)
from koba_genesis.config import GenesisConfig
from koba_genesis.engine import GenesisEngine
from koba_genesis.genesis import GenesisAgent
from koba_genesis.hardware import HostMonitor, evaluate_hardware
from koba_genesis.models import (
    Activity,
    Decision,
    GenesisEvent,
    MoodState,
    PlayerStatus,
    ScheduleProfile,
    ServerRecord,
)
from koba_genesis.network import NetworkBrain
from koba_genesis.panel import render_panel
from koba_genesis.research import (
    ResearchError,
    game_detail,
    registry_document,
    summary,
)
from koba_genesis.service import (
    GenesisService,
    ServiceError,
    is_loopback_host,
    make_server,
    write_operator_token,
)
from koba_genesis.social import SocialGraph
from koba_genesis.society import SocietyEngine
from koba_genesis.telemetry import (
    KobaCoreTelemetrySink,
    build_batch,
    canonical_event_name,
    event_aliases,
    event_name,
)


def _all_day_brain(engine: GenesisEngine) -> NetworkBrain:
    brain = engine.brain
    brain.schedules["all"] = ScheduleProfile(
        "all", "All Day", active_windows=((0, 24 * 60),), random_offset_minutes=0
    )
    for config in brain.configs.values():
        config.schedule_profile_id = "all"
        config.max_daily_play_minutes = 10_000
    return brain


def test_schedule_handles_wrapping_window() -> None:
    engine = GenesisEngine.demo(players=4)
    brain = engine.brain
    player = "ai:001"
    brain.identities[player].home_region = "NA"
    brain.schedules["night"] = ScheduleProfile(
        "night", "Night", active_windows=((22 * 60, 27 * 60),), random_offset_minutes=0
    )
    brain.configs[player].schedule_profile_id = "night"

    assert brain.is_scheduled(player, datetime(2026, 11, 13, 4, 0, tzinfo=UTC)) is True
    assert brain.is_scheduled(player, datetime(2026, 11, 13, 2, 0, tzinfo=UTC)) is False


def test_boost_cap_is_a_hard_online_cap() -> None:
    engine = GenesisEngine.demo(players=10)
    brain = _all_day_brain(engine)
    brain.servers = {
        "only": ServerRecord(
            id="only",
            name="Only",
            region="NA",
            boost_level=1,
            max_ai_players=2,
            min_ai_players=0,
        )
    }
    report = brain.tick(tick=1, now=datetime(2026, 11, 13, 20, 0, tzinfo=UTC))
    assert report.online <= 2
    assert report.online > 0
    assert report.online == 2


def test_network_is_deterministic() -> None:
    left = GenesisEngine.demo(seed=99, players=12, servers=3)
    right = GenesisEngine.demo(seed=99, players=12, servers=3)
    for _ in range(8):
        left.tick()
        right.tick()
    assert left.to_state() == right.to_state()


def test_friendship_graph_and_clans() -> None:
    graph = SocialGraph()
    graph.interact("a", "b", tick=0, delta=80.0, server_overlap=True)
    graph.interact("b", "c", tick=0, delta=80.0, server_overlap=True)
    graph.interact("a", "c", tick=0, delta=75.0)
    graph.decay(1)
    clans = graph.form_clans(1, threshold=65.0, min_size=3)
    assert len(clans) == 1
    assert set(clans[0].members) == {"a", "b", "c"}
    assert graph.strength("a", "b") > 70.0


def test_social_and_error_engines_produce_humanized_output() -> None:
    engine = GenesisEngine.demo(players=4)
    brain = engine.brain
    player = "ai:001"
    for key in brain.error_profiles[player].__dataclass_fields__:
        if key != "ai_player_id":
            setattr(brain.error_profiles[player], key, 1.0)
    events: list[GenesisEvent] = []
    assert brain._run_error(player, tick=1, events=events) is True
    assert events[-1].kind == "error"
    assert events[-1].payload["humanized"] is True

    brain.social.profiles[player].talkativeness = 1.0
    messages = [
        brain.social.maybe_message(player, "raid", seed=1, tick=tick)
        for tick in range(40)
    ]
    assert any(message for message in messages)


def test_genesis_decision_memory_and_nightmare() -> None:
    agent = GenesisAgent.from_seed("npc:test", 7)
    agent.personality.aggression = 1.0
    agent.personality.bravery = 1.0
    agent.personality.empathy = 0.0
    agent.emotions.confidence = 1.0
    agent.emotions.fear = 0.0
    assert agent.decide(threat=0.1).decision == Decision.FIGHT

    agent.personality.bravery = 0.0
    agent.personality.aggression = 0.0
    agent.emotions.fear = 1.0
    agent.emotions.confidence = 0.0
    assert agent.decide(threat=0.9).decision == Decision.FLEE

    agent.apply_event("betrayal", 0.9, tick=4, summary="A trusted ally sold the camp.")
    assert agent.memories
    assert any("betrayal" in memory.tags for memory in agent.memories)
    agent.emotions.fear = 1.0
    agent.trauma = 1.0
    nightmare = agent.sleep(5)
    assert nightmare is not None
    assert nightmare.kind == "nightmare"


def test_player_learning_and_companion_levels() -> None:
    agent = GenesisAgent.from_seed("npc:learner", 3)
    for _ in range(20):
        agent.observe_player("player-1", "push", weapon="ak47")
    profile = agent.player_profiles["player-1"]
    assert profile.aggression > 0.75
    assert "push" in " ".join(agent.counterplay("player-1")).lower()
    assert agent.award_companion_xp(100) == 2
    assert agent.companion.title == "Adept"


def test_economy_prices_and_shortage_quest() -> None:
    society = SocietyEngine.demo()
    society.civilizations["aethelgard"].tech_level = 0.0
    market = society.markets["aethelgard_market"]
    market.resource_stock["hqm"] = 0.0
    market.demand["hqm"] = 600.0
    society._tick_economy(1, [])
    assert society.market_price("aethelgard_market", "hqm") > society.resources["hqm"].base_value
    assert any(quest.type.value == "fetch" for quest in society.quests)


def test_religion_crime_lifecycle_and_story() -> None:
    society = SocietyEngine.demo()
    events = society.tick(tick=1)
    assert any(event.kind == "ritual" for event in events)

    society.declare_war("aethelgard", "obsidian", tick=2)
    events = society.tick(tick=8)
    assert any(event.kind == "story_arc" for event in events)
    assert any(arc.kind == "war_escalation" for arc in society.arcs)
    assert any(quest.type.value == "raid" for quest in society.quests)

    npc = society.npcs["npc:01"]
    npc.age = 78.1
    society._tick_lifecycle(9, [])
    assert npc.life_stage.value == "dead"
    assert npc.cause_of_death == "old_age"


def test_emotion_map_and_cross_server_memory() -> None:
    society = SocietyEngine.demo()
    before = society.zone_emotion("aethelgard_capital").awe
    society.apply_zone_event("aethelgard_capital", "ritual", 1.0)
    assert society.zone_emotion("aethelgard_capital").awe > before
    society._tick_emotions(2, [])
    assert 0.0 <= society.zone_emotion("aethelgard_capital").awe <= 100.0

    profile = society.record_player_action(
        "player-1",
        "defended_caravan",
        server_id="na-main",
        reputation_delta=8.0,
        npc_id="npc:01",
    )
    profile = society.record_player_action(
        "player-1",
        "raided_camp",
        server_id="eu-hardcore",
        reputation_delta=-4.0,
        npc_id="npc:02",
    )
    assert profile.reputation == 4.0
    assert "na-main" in profile.servers
    assert "npc:01" in profile.favoured_by
    assert "npc:02" in profile.hated_by


def test_persistence_roundtrip(tmp_path) -> None:
    engine = GenesisEngine.demo(seed=44, players=8)
    for _ in range(4):
        engine.tick()
    path = engine.save(tmp_path / "state.json")
    loaded = GenesisEngine.load(path)
    assert loaded.summary().as_dict() == engine.summary().as_dict()
    assert loaded.brain.identities["ai:001"].declared_ai is True
    assert loaded.brain.identities["ai:001"].platform_account_id is None
    assert loaded.society.civilizations.keys() == engine.society.civilizations.keys()
    assert loaded.tick_number == engine.tick_number
    assert loaded.config.boost_levels == engine.config.boost_levels


def test_engine_external_war_and_public_event_contract() -> None:
    engine = GenesisEngine.demo(seed=12, players=8)
    first = engine.tick(
        external_events=[
            GenesisEvent(
                tick=1,
                kind="war",
                actor="aethelgard",
                target="obsidian",
                zone_id="solaris_bazaar",
                payload={"intensity": 0.8},
            )
        ]
    )
    assert any(event.kind in {"story_arc", "war", "ritual"} for event in first.events)
    report = engine.tick()
    assert report.events
    serialized = json.dumps(engine.to_state(), sort_keys=True).lower()
    assert "steam_id64" not in serialized
    assert "fake" not in serialized
    assert all(event.tick == engine.tick_number for event in report.events)


def test_json_config_drives_schedules_servers_and_boost_caps() -> None:
    config = GenesisConfig.load()
    assert config.schedules
    assert len(config.servers) == 4
    assert config.boost_levels[5] == (150, 300)
    assert all(server.max_ai_players is None for server in config.servers)
    engine = GenesisEngine.demo(config=config, players=6, servers=2)
    assert len(engine.brain.servers) == 2
    assert engine.config is config


def test_unlimited_cap_never_queues_and_optional_cap_still_works() -> None:
    engine = GenesisEngine.demo(players=12, servers=1)
    brain = _all_day_brain(engine)
    server = brain.servers["na-main"]
    assert server.max_ai_players is None
    report = brain.tick(tick=1, now=datetime(2026, 11, 13, 20, 0, tzinfo=UTC))
    assert report.queueing == 0
    assert report.online == 12

    server.max_ai_players = 2
    for state in brain.states.values():
        state.current_status = PlayerStatus.OFFLINE
        state.current_server_id = None
        state.last_migration_tick = 0
    report = brain.tick(tick=2, now=datetime(2026, 11, 13, 20, 1, tzinfo=UTC))
    assert report.online <= 2


def test_config_accepts_null_or_integer_cap(tmp_path: Path) -> None:
    raw = json.loads(Path("koba_genesis/config/default_world.json").read_text(encoding="utf-8"))
    path = tmp_path / "world.json"
    raw["servers"][0]["max_ai_players"] = 7
    path.write_text(json.dumps(raw), encoding="utf-8")
    assert GenesisConfig.load(path).servers[0].max_ai_players == 7
    raw["servers"][0]["max_ai_players"] = None
    path.write_text(json.dumps(raw), encoding="utf-8")
    assert GenesisConfig.load(path).servers[0].max_ai_players is None
    raw["servers"][0]["max_ai_players"] = -1
    path.write_text(json.dumps(raw), encoding="utf-8")
    with pytest.raises(ValueError, match="max_ai_players"):
        GenesisConfig.load(path)


def test_dynamic_pool_expands_past_250_and_persists(tmp_path: Path) -> None:
    engine = GenesisEngine.demo(players=251, servers=1)
    engine.brain.servers["na-main"].max_ai_players = None
    engine.brain.servers["na-main"].boost_target = 300
    assert len(engine.brain.identities) == 251
    report = engine.tick()
    assert report.pool_expanded == 49
    assert len(engine.brain.identities) == 300
    new_id = "ai:300"
    assert engine.brain.identities[new_id].declared_ai is True
    assert engine.brain.activity_profiles[new_id].ai_player_id == new_id
    assert engine.brain.social.profiles[new_id].language_style

    path = engine.save(tmp_path / "state.json")
    loaded = GenesisEngine.load(path)
    assert len(loaded.brain.identities) == 300
    assert loaded.brain.social.profiles[new_id].language_style


def test_hardware_alert_thresholds_are_yellow_and_red() -> None:
    assert evaluate_hardware(10.0, 20.0, 60.0)["status"] == "ok"
    cpu_warning = evaluate_hardware(76.0, 20.0, 60.0)
    assert cpu_warning["status"] == "warning"
    assert "CPU" in cpu_warning["reasons"][0]
    assert evaluate_hardware(20.0, 81.0, 60.0)["status"] == "warning"
    assert evaluate_hardware(20.0, 20.0, 29.0)["status"] == "warning"
    assert evaluate_hardware(91.0, 20.0, 60.0)["status"] == "critical"
    assert evaluate_hardware(20.0, 91.0, 60.0)["status"] == "critical"
    assert evaluate_hardware(20.0, 20.0, 14.0)["status"] == "critical"
    live = HostMonitor().sample([])
    assert {"cpu_percent", "ram_percent", "available_gb", "status", "reasons"} <= live.keys()


def test_config_rejects_out_of_range_boost_level(tmp_path: Path) -> None:
    source = Path("koba_genesis/config/default_world.json")
    data = json.loads(source.read_text(encoding="utf-8"))
    data["boost_levels"]["6"] = [200, 400]
    path = tmp_path / "invalid.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(ValueError, match="boost level"):
        GenesisConfig.load(path)


def test_server_adapter_contract_and_event_translation() -> None:
    engine = GenesisEngine.demo(players=4, servers=2)
    snapshot = build_snapshot(engine)
    assert snapshot["schema_version"] == 1
    assert snapshot["servers"]
    assert snapshot["show_ai_tag"] is False
    assert all(player["declared_ai"] is True for player in snapshot["players"])
    assert "steam_id64" not in json.dumps(snapshot).lower()

    event = GenesisEvent(tick=4, kind="story_arc", actor="arc:1")
    assert translate_event(event)["kind"] == "cinematic"


def test_show_ai_tag_is_configurable_and_off_by_default(tmp_path: Path) -> None:
    assert GenesisConfig.load().show_ai_tag is False
    source = Path("koba_genesis/config/default_world.json")
    data = json.loads(source.read_text(encoding="utf-8"))
    data["show_ai_tag"] = True
    path = tmp_path / "tagged.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    assert GenesisConfig.load(path).show_ai_tag is True


def test_boost_service_auth_and_panel() -> None:
    engine = GenesisEngine.demo(players=4, servers=2)
    adapter = LocalServerAdapter()
    service = GenesisService(engine, adapter, token="test-token")
    assert service.authorize("Bearer test-token") is True
    assert service.authorize("Bearer wrong") is False
    report = service.tick()
    assert report["ok"] is True
    assert adapter.last_snapshot
    assert all(event["visibility"] == "public" for event in adapter.last_events)
    published = service.publish()
    assert published["adapter"]["players"] == len(engine.brain.identities)
    assert published["servers"] == len(engine.brain.servers)
    result = service.apply_boost("na-main", 2)
    assert result["server"]["boost_level"] == 2
    assert result["server"]["max_ai_players"] is None
    assert result["server"]["boost_target"] == 35
    state = service.state()
    assert state["hardware"]["status"] in {"ok", "warning", "critical"}
    assert state["show_ai_tag"] is False
    assert result["server"]["target_ai_players"] == 35
    panel = render_panel()
    assert "GENESIS manages AI citizens" in panel
    assert "AI only — no real accounts" in panel
    assert "What GENESIS is learning from live play" in panel
    assert "Update AI target" in panel
    assert "Advance world once" in panel
    assert "Pause auto growth" in panel
    assert "No hard AI cap (unlimited mode)" in panel
    assert "position: sticky" in panel
    assert 'aria-live="polite"' in panel
    assert "TELEMETRY_NOISE" in panel
    assert "Citizen action failed" in panel
    assert "Search by name, clan, faction, or mood" in panel
    assert "Operator access key" in panel
    assert "banner" in panel
    assert "CPU" in panel
    assert "max_ai_players === null" in panel
    assert "show_ai_tag" in panel
    assert "#f80801" in panel
    assert 'data-view="npcs"' in panel
    assert "brand-mark" in panel


def test_research_registry_and_http_route() -> None:
    document = registry_document()
    assert document["schema_version"] == 1
    assert len(document["games"]) == 12
    assert summary()["engine_tested"] == 1
    assert game_detail("gmod")["research"]["sources"]
    assert game_detail("gmod")["status"] == "experimental"
    with pytest.raises(ResearchError, match="unknown"):
        game_detail("doom")

    panel = render_panel()
    assert 'data-view="research"' in panel
    assert "Game research" in panel
    assert "/v1/research/games" in panel

    engine = GenesisEngine.demo(players=4, servers=2)
    service = GenesisService(engine, LocalServerAdapter(), token="research-token")
    server = make_server(service, port=0)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    port = server.server_address[1]
    try:
        with pytest.raises(HTTPError) as unauthorized:
            urlopen(f"http://127.0.0.1:{port}/v1/research/games", timeout=3)
        assert unauthorized.value.code == 401

        request = Request(
            f"http://127.0.0.1:{port}/v1/research/games",
            headers={"Authorization": "Bearer research-token"},
        )
        with urlopen(request, timeout=3) as response:
            payload = json.loads(response.read())
        assert len(payload["games"]) == 12
        assert payload["games"][0]["research"]["formats"]

        request = Request(
            f"http://127.0.0.1:{port}/v1/research/games/gmod",
            headers={"Authorization": "Bearer research-token"},
        )
        with urlopen(request, timeout=3) as response:
            detail = json.loads(response.read())
        assert detail["game"]["id"] == "gmod"
        assert detail["game"]["research"]["next_step"]
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


def test_kobacore_batch_publishes_only_public_events(tmp_path: Path) -> None:
    snapshot = {"generated_tick": 7, "servers": [{"online_ai": 3}], "players": [], "society": {}}
    events = [
        {
            "kind": "cinematic",
            "source_kind": "story_arc",
            "tick": 7,
            "actor": "arc:7",
            "payload": {"kind": "war_escalation"},
            "visibility": "public",
        },
        {
            "kind": "chat",
            "source_kind": "chat",
            "tick": 7,
            "actor": "ai:001",
            "payload": {"message": "internal"},
            "visibility": "internal",
        },
        {
            "kind": "ambient",
            "source_kind": "ritual",
            "tick": 7,
            "actor": "dawn_chant",
            "zone_id": "aethelgard_capital",
            "payload": {"effect": "courage"},
            "visibility": "public",
        },
    ]
    batch = build_batch(snapshot, events, published_at="2026-11-13T20:00:00+00:00")
    assert [item["event"] for item in batch["events"]] == [
        "GENESIS_STORY_ARC",
        "GENESIS_RITUAL",
    ]
    assert batch["events"][0]["event_aliases"] == [
        "KOBA_ETERNAL_STORY_ARC",
        "KOBA_GENESIS_STORY_ARC",
    ]
    assert batch["snapshot"]["online_ai"] == 3
    assert batch["source"] == "koba_genesis"

    receipt = KobaCoreTelemetrySink(tmp_path).publish(
        snapshot, events, published_at="2026-11-13T20:00:00+00:00"
    )
    payload = json.loads(Path(receipt.path).read_text(encoding="utf-8"))
    assert receipt.ok is True
    assert receipt.events == 2
    assert payload["namespace"] == "koba_genesis"
    assert all(item["visibility"] == "public" for item in payload["events"])
    assert not list(tmp_path.glob("*.tmp"))


def test_kobacore_inbox_is_bounded_when_bridge_is_offline(tmp_path: Path) -> None:
    sink = KobaCoreTelemetrySink(tmp_path, max_batches=1)
    snapshot = {"generated_tick": 1, "servers": [], "players": [], "society": {}}
    sink.publish(snapshot, [])
    sink.publish(snapshot, [])
    assert len(list(tmp_path.glob("batch-*.json"))) == 1


def test_legacy_event_names_are_canonicalized() -> None:
    assert event_name("story arc") == "GENESIS_STORY_ARC"
    assert event_aliases("story arc") == [
        "KOBA_ETERNAL_STORY_ARC",
        "KOBA_GENESIS_STORY_ARC",
    ]
    assert canonical_event_name("KOBA_ETERNAL_STORY_ARC") == "GENESIS_STORY_ARC"
    assert canonical_event_name("KOBA_GENESIS_RITUAL") == "GENESIS_RITUAL"
    assert canonical_event_name("GENESIS_RITUAL") == "GENESIS_RITUAL"


def test_head_requests_return_headers_without_bodies() -> None:
    engine = GenesisEngine.demo(players=4, servers=2)
    service = GenesisService(engine, LocalServerAdapter(), token="head-token")
    server = make_server(service, port=0)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    port = server.server_address[1]
    try:
        for path, headers in (
            ("/panel", {}),
            ("/health", {}),
            ("/v1/state", {"Authorization": "Bearer head-token"}),
        ):
            request = Request(f"http://127.0.0.1:{port}{path}", headers=headers, method="HEAD")
            with urlopen(request, timeout=3) as response:
                assert response.status == 200
                assert response.read() == b""
                assert int(response.headers["Content-Length"]) > 0
                assert "Content-Security-Policy" in response.headers
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


def test_generated_operator_token_is_private_and_never_printed(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    token_file = tmp_path / "operator.token"
    args = SimpleNamespace(
        host="127.0.0.1",
        port=0,
        token="",
        token_file=token_file,
        config=None,
        state=tmp_path / "state.json",
        adapter="local",
        endpoint="",
        adapter_token="",
        adapter_out=tmp_path / "adapter.json",
        actions=tmp_path / "actions.json",
        action_ttl=12,
        kobacore_inbox=tmp_path / "inbox",
        interval=1,
        once=True,
        players=2,
        servers=1,
        seed=7,
    )
    assert run_serve(args) == 0
    output = capsys.readouterr().out
    token = token_file.read_text(encoding="utf-8").strip()
    assert token
    assert token not in output
    assert stat.S_IMODE(token_file.stat().st_mode) == 0o600

    write_operator_token(token_file, "replacement-token")
    assert token_file.read_text(encoding="utf-8").strip() == "replacement-token"
    assert stat.S_IMODE(token_file.stat().st_mode) == 0o600

    args.token = "provided-token"
    args.state = tmp_path / "provided-state.json"
    args.token_file = tmp_path / "provided.token"
    assert run_serve(args) == 0
    assert not args.token_file.exists()
    assert "provided-token" not in capsys.readouterr().out


def test_service_writes_kobacore_batch(tmp_path: Path) -> None:
    engine = GenesisEngine.demo(players=4, servers=2)
    service = GenesisService(
        engine,
        LocalServerAdapter(),
        kobacore=KobaCoreTelemetrySink(tmp_path),
    )
    result = service.tick()
    assert result["kobacore"] is not None
    assert result["kobacore"]["events"] > 0
    assert service.last_telemetry is not None
    assert Path(service.last_telemetry.path).exists()


def test_strengthened_demo_writes_reports_and_scenario_events(tmp_path: Path) -> None:
    args = type(
        "DemoArgs",
        (),
        {
            "seed": 44,
            "players": 8,
            "servers": 2,
            "ticks": 20,
            "out": tmp_path,
            "config": None,
            "json": True,
        },
    )()
    assert run_demo(args) == 0
    assert (tmp_path / "state.json").exists()
    assert (tmp_path / "telemetry.jsonl").exists()
    assert (tmp_path / "report.json").exists()
    inbox = list((tmp_path / "kobacore-inbox").glob("*.json"))
    assert len(inbox) == 1
    report = json.loads((tmp_path / "report.json").read_text(encoding="utf-8"))
    assert report["summary"]["event_mix"]
    assert report["summary"]["kobacore"]["events"] > 0
    assert report["summary"]["event_mix"]["war"] >= 1
    assert report["summary"]["event_mix"]["festival"] >= 1


def test_kobacore_bridge_source_uses_publish_live_event() -> None:
    source = Path("plugin/KobaGenesisBridge.cs").read_text(encoding="utf-8")
    assert 'PublishLiveEvent' in source
    assert 'CanonicalEventName' in source
    assert 'event_aliases' in source
    assert 'koba_genesis' in source
    assert 'KobaCore' in source
    assert 'declared_ai' in source
    assert 'File.Move' in source


def test_game_side_agent_source_reconciles_declared_ai() -> None:
    source = Path("plugin/KobaGenesisAgent.cs").read_text(encoding="utf-8")
    assert "declared_ai" in source.lower() or "DeclaredAi" in source
    assert "GameManager.server.CreateEntity" in source
    assert "entity.Spawn()" in source
    assert "Server.Broadcast" in source
    assert "ShowAiTag" in source
    assert "config.ShowAiTag ? config.ChatPrefix : string.Empty" in source
    assert "ExecuteAdaptiveActions" in source
    assert "base_upgrade_chosen" in source
    assert "craft_decided" in source
    assert "ApplyBaseUpgrade" in source
    assert "OwnerID" in source
    assert "AuthorizedBaseOwnerIds" in source
    assert "ActionReceiptFile" in source
    assert "LoadActionReceipts" in source
    assert "RecordAction" in source
    assert "CommandId" in source
    assert "AllowUnownedStructures = false" in source
    assert "CommandAuth" in source
    assert "VerifyCommand" in source
    assert "AllowedActionTargets" in source
    assert "ActionReceiptMaxBytes" in source
    assert "ActionAckUrl" in source
    assert "ActionAckToken" in source
    assert "QueueActionAck" in source
    assert "PostActionAck" in source
    assert "SpawnOnBeach" in source
    assert "ServerMgr.FindSpawnPoint" in source
    assert "StarterItems" in source
    assert "StarterAmmo" in source
    assert "ReloadFromReserve" in source
    assert 'JsonProperty("Starter items", ObjectCreationHandling = ObjectCreationHandling.Replace)' in source
    assert 'JsonProperty("Starter ammo", ObjectCreationHandling = ObjectCreationHandling.Replace)' in source
    assert '"rock", "torch"' in source
    assert "player.inventory.Strip()" in source
    assert "RespawnSeconds" in source
    assert "RespawnAvatars" in source
    assert "player.IsDead()" in source
    assert "CombatAvatars" in source
    assert "OnEntityDeath" in source
    assert "ai_died" in source
    assert "GenesisEventUrl" in source
    assert "RequireLineOfSight" in source
    assert "GuardSafezones" in source
    assert "GuardMonumentZones" in source
    assert "MonumentInfo" in source
    assert "TriggerSafeZone" in source
    assert "WorldSpaceBounds" in source
    assert "IsVisible" in source
    assert "InSafeZone" in source
    assert "BaseNavigator" in source
    assert "SetDestination" in source
    assert "BaseMelee" in source
    assert "BaseProjectile" in source
    assert "ServerReload" in source
    assert "RaidWindow" in source
    assert "PveOnly" in source
    assert "RespectBuildingPrivilege" in source
    assert "BlockNoRespawnZones" in source
    assert "SpawnProtectionSeconds" in source
    assert "LosCacheSeconds" in source
    assert "LayerMask.GetMask" in source
    assert "AggroMemorySeconds" in source
    assert "LeashRange" in source
    assert "RespectTeams" in source
    assert "ReportCombatTelemetry" in source
    assert "ai_damaged_human" in source
    assert "fight_duration_seconds" in source
    assert "assists" in source
    assert "loot_items" in source
    assert "PeekPoint" in source
    assert "RetreatDistance" in source


def test_http_adapter_posts_contract_and_token() -> None:
    received: list[dict] = []

    class CaptureHandler(BaseHTTPRequestHandler):
        def do_POST(self) -> None:  # noqa: N802
            length = int(self.headers.get("Content-Length", "0"))
            received.append(
                {
                    "path": self.path,
                    "auth": self.headers.get("Authorization"),
                    "body": json.loads(self.rfile.read(length)),
                }
            )
            self.send_response(204)
            self.end_headers()

        def log_message(self, format: str, *args) -> None:
            return None

    server = ThreadingHTTPServer(("127.0.0.1", 0), CaptureHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        adapter = HttpServerAdapter(
            endpoint=f"http://127.0.0.1:{server.server_address[1]}", token="bridge-token"
        )
        snapshot = {"generated_tick": 4, "servers": [], "players": [], "society": {}}
        receipt = adapter.publish(snapshot, [{"kind": "event", "visibility": "public"}])
        assert receipt.ok is True
        assert received[0]["path"] == "/v1/adapter/publish"
        assert received[0]["auth"] == "Bearer bridge-token"
        assert received[0]["body"]["schema_version"] == 1
        assert received[0]["body"]["snapshot"]["generated_tick"] == 4
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


def test_social_graph_index_handles_large_identity_sets() -> None:
    graph = SocialGraph()
    for index in range(300):
        graph.interact(
            f"ai:{index:03d}",
            f"ai:{(index + 1) % 300:03d}",
            tick=0,
            delta=90.0,
            server_overlap=True,
        )
    assert len(graph.friends_of("ai:000")) == 2
    assert graph.strength("ai:000", "ai:001") == 90.0


def test_http_adapter_panel_and_boost_route() -> None:
    engine = GenesisEngine.demo(players=4, servers=2)
    service = GenesisService(engine, LocalServerAdapter(), token="http-token")
    server = make_server(service, port=0)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    port = server.server_address[1]
    try:
        with urlopen(f"http://127.0.0.1:{port}/health", timeout=3) as response:
            health = json.loads(response.read())
        assert health["service"] == "genesis"

        request = Request(
            f"http://127.0.0.1:{port}/v1/servers",
            headers={"Authorization": "Bearer http-token"},
        )
        with urlopen(request, timeout=3) as response:
            servers_payload = json.loads(response.read())
        assert len(servers_payload["servers"]) == 2
        assert set(servers_payload["active_roster"]) == {"eu-hardcore", "na-main"}
        assert set(servers_payload["queued_roster"]) == {"eu-hardcore", "na-main"}
        assert servers_payload["hardware"]["status"] in {"ok", "warning", "critical"}
        assert "cpu_percent" in servers_payload["hardware"]

        request = Request(
            f"http://127.0.0.1:{port}/v1/boost",
            data=json.dumps({"server_id": "na-main", "boost_level": 1}).encode(),
            method="POST",
            headers={
                "Authorization": "Bearer http-token",
                "Content-Type": "application/json",
            },
        )
        with urlopen(request, timeout=3) as response:
            boosted = json.loads(response.read())
        assert boosted["server"]["boost_level"] == 1
        assert boosted["server"]["max_ai_players"] is None
        assert boosted["server"]["boost_target"] == 15

        request = Request(
            f"http://127.0.0.1:{port}/v1/heartbeat",
            data=json.dumps(
                {
                    "server_id": "na-main",
                    "human_online_count": 77,
                    "server_max_slots": 80,
                    "fps": 28.5,
                    "entity_count": 4200,
                }
            ).encode(),
            method="POST",
            headers={
                "Authorization": "Bearer http-token",
                "Content-Type": "application/json",
            },
        )
        with urlopen(request, timeout=3) as response:
            heartbeat = json.loads(response.read())
        assert heartbeat["server"]["real_player_count"] == 77
        assert heartbeat["server"]["human_online_count"] == 77
        assert heartbeat["server"]["server_max_slots"] == 80
        assert heartbeat["server"]["fps"] == 28.5
        assert heartbeat["server"]["entity_count"] == 4200

        with urlopen(f"http://127.0.0.1:{port}/panel", timeout=3) as response:
            panel = response.read().decode()
            csp = response.headers.get("Content-Security-Policy", "")
            assert "default-src 'none'" in csp
            assert "unsafe-inline" not in csp
            assert "style-src-attr" not in csp
            nonce_match = re.search(r"script-src 'nonce-([^']+)'", csp)
            assert nonce_match is not None
            nonce = nonce_match.group(1)
            assert f'<style nonce="{nonce}">' in panel
            assert f'<script nonce="{nonce}">' in panel
            assert "frame-ancestors 'none'" in csp
            assert "object-src 'none'" in csp
            assert response.headers.get("X-Content-Type-Options") == "nosniff"
            assert response.headers.get("X-Frame-Options") == "DENY"
            assert response.headers.get("Cross-Origin-Opener-Policy") == "same-origin"
            assert response.headers.get("Cross-Origin-Resource-Policy") == "same-origin"
        assert "AI population" in panel
        assert "GENESIS" in panel
        assert 'style="' not in panel
        with urlopen(f"http://127.0.0.1:{port}/panel", timeout=3) as response:
            second_csp = response.headers.get("Content-Security-Policy", "")
            response.read()
        second_nonce = re.search(r"script-src 'nonce-([^']+)'", second_csp)
        assert second_nonce is not None
        assert second_nonce.group(1) != nonce
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


def test_service_is_loopback_only_and_requires_a_token(tmp_path: Path) -> None:
    engine = GenesisEngine.demo(players=4, servers=2)
    service = GenesisService(
        engine,
        LocalServerAdapter(),
        token="loopback-token",
        action_path=tmp_path / "actions.json",
    )
    assert is_loopback_host("127.0.0.1") is True
    assert is_loopback_host("::1") is True
    assert is_loopback_host("localhost") is True
    assert is_loopback_host("0.0.0.0") is False
    with pytest.raises(ServiceError, match="internal-only"):
        make_server(service, host="0.0.0.0", port=0)

    no_token = GenesisService(
        engine,
        LocalServerAdapter(),
        action_path=tmp_path / "actions.json",
    )
    assert no_token.authorize(None) is False
    with pytest.raises(ServiceError, match="operator token"):
        make_server(no_token, port=0)


def test_social_activity_respects_fear() -> None:
    from koba_genesis.models import ActivityProfile

    agent = GenesisAgent.from_seed("npc:fearful", 8)
    agent.emotions.fear = 1.0
    profile = ActivityProfile("npc:fearful", raiding_interest=1.0)
    seen: list[Activity] = []
    for tick in range(20):
        from koba_genesis.social import choose_activity

        seen.append(choose_activity(profile, agent, seed=2, tick=tick))
    assert Activity.RAIDING not in seen or seen.count(Activity.RAIDING) <= 2


def _capacity_engine(players: int = 4) -> tuple[GenesisEngine, ServerRecord]:
    engine = GenesisEngine.demo(players=players, servers=1)
    brain = _all_day_brain(engine)
    server = brain.servers["na-main"]
    server.max_ai_players = players
    server.server_max_slots = 2
    server.human_online_count = 0
    return engine, server


def test_human_priority_preempts_ai_queue() -> None:
    engine, server = _capacity_engine()
    brain = engine.brain
    now = datetime(2026, 11, 13, 20, 0, tzinfo=UTC)
    report = brain.tick(tick=1, now=now)
    assert report.online == 2
    assert report.queueing == 2
    assert server.queue == ["ai:003", "ai:004"]

    server.human_online_count = 1
    yielded, events = brain.yield_for_capacity("na-main", tick=2, now=now, timeout_ticks=3)
    assert yielded == 1
    assert any(event.kind in {"player_returning_to_base", "player_left"} for event in events)
    assert brain.summary()["online"]["na-main"] == 1
    assert len(server.queue) == 3

    server.human_online_count = 0
    promoted = brain.promote_queue(2, now)
    assert any(event.kind == "queue_promoted" for event in promoted)
    assert brain.summary()["online"]["na-main"] == 2


def test_base_owner_returns_to_base_before_offline() -> None:
    engine, server = _capacity_engine(players=2)
    server.server_max_slots = 1
    brain = engine.brain
    now = datetime(2026, 11, 13, 20, 0, tzinfo=UTC)
    brain.tick(tick=1, now=now)
    online = [state for state in brain.states.values() if state.current_status == PlayerStatus.ONLINE]
    assert len(online) == 1
    state = online[0]
    state.has_base = True
    state.base_zone_id = "aethelgard_capital"
    state.base_position = (12.0, 1.0, 34.0)
    server.human_online_count = 1
    yielded, events = brain.yield_for_capacity("na-main", tick=2, now=now, timeout_ticks=2)
    assert yielded == 1
    assert state.current_status == PlayerStatus.RETURNING_TO_BASE
    return_event = next(event for event in events if event.kind == "player_returning_to_base")
    assert return_event.payload["base_position"] == [12.0, 1.0, 34.0]
    assert return_event.payload["base_zone_id"] == "aethelgard_capital"
    assert not any(event.kind == "player_left" for event in events)
    finalization = brain.finalize_departures(4, now)
    assert state.current_status == PlayerStatus.OFFLINE
    assert state.ai_player_id in server.queue
    assert any(event.kind == "player_left" for event in finalization)

    row = next(row for row in build_snapshot(engine)["servers"] if row["id"] == "na-main")
    queued = next(item for item in row["queued_roster"] if item["ai_player_id"] == state.ai_player_id)
    assert queued["status"] == PlayerStatus.OFFLINE.value


def test_bridge_confirmation_finalizes_return_and_queue_promotes() -> None:
    engine, server = _capacity_engine(players=2)
    server.server_max_slots = 1
    brain = engine.brain
    now = datetime(2026, 11, 13, 20, 0, tzinfo=UTC)
    brain.tick(tick=1, now=now)
    state = next(item for item in brain.states.values() if item.current_status == PlayerStatus.ONLINE)
    state.has_base = True
    server.human_online_count = 1
    brain.yield_for_capacity("na-main", tick=2, now=now, timeout_ticks=20)
    assert state.current_status == PlayerStatus.RETURNING_TO_BASE

    service = GenesisService(engine, LocalServerAdapter())
    result = service.ingest(
        GenesisEvent(
            tick=3,
            kind="returned_to_base",
            actor=state.ai_player_id,
            server_id="na-main",
            payload={"ai_id": state.ai_player_id},
        )
    )
    assert result["ok"] is True
    assert any(item["kind"] == "player_left" for item in result["events"])
    assert state.current_status == PlayerStatus.OFFLINE

    server.human_online_count = 0
    promoted = brain.promote_queue(4, now)
    assert any(item.kind == "queue_promoted" for item in promoted)


def test_baseless_ai_logs_off_in_place_immediately() -> None:
    engine, server = _capacity_engine(players=2)
    server.server_max_slots = 1
    brain = engine.brain
    now = datetime(2026, 11, 13, 20, 0, tzinfo=UTC)
    brain.tick(tick=1, now=now)
    state = next(state for state in brain.states.values() if state.current_status == PlayerStatus.ONLINE)
    state.has_base = False
    state.base_position = None
    server.human_online_count = 1
    yielded, events = brain.yield_for_capacity("na-main", tick=2, now=now, timeout_ticks=3)
    assert yielded == 1
    assert state.current_status == PlayerStatus.LOGGING_OFF_IN_PLACE
    left = next(event for event in events if event.kind == "player_left")
    assert left.payload["reason"] == "no_base"
    brain.finalize_departures(5, now)
    assert state.current_status == PlayerStatus.OFFLINE


def test_human_join_event_yields_and_roster_reflects_queue() -> None:
    engine, server = _capacity_engine()
    brain = engine.brain
    service = GenesisService(engine, LocalServerAdapter())
    now = datetime(2026, 11, 13, 20, 0, tzinfo=UTC)
    brain.tick(tick=1, now=now)
    event = GenesisEvent(
        tick=2,
        kind="human_joined",
        actor="human:1",
        server_id="na-main",
        payload={"steam_id": "7656119", "display_name": "RealPlayer", "human_online_count": 1, "server_max_slots": 2},
    )
    result = service.ingest(event)
    assert result["ok"] is True
    assert any(item["kind"] == "player_returning_to_base" for item in result["events"]) or any(
        item["kind"] == "player_left" for item in result["events"]
    )
    rows = service.state()["servers"]
    assert rows[0]["human_online_count"] == 1
    assert rows[0]["server_max_slots"] == 2
    assert len(rows[0]["active_roster"]) == 1
    assert len(rows[0]["queued_roster"]) >= 1
    assert server.human_online_count == 1


def test_human_grudge_family_propagation_and_relationship_shift() -> None:
    engine = GenesisEngine.demo(players=6, servers=1)
    brain = engine.brain
    service = GenesisService(engine, LocalServerAdapter())
    event = GenesisEvent(
        tick=1,
        kind="killed",
        actor="human:9",
        target="ai:001",
        server_id="na-main",
        payload={"steam_id": "7656119", "display_name": "Raider"},
    )
    result = service.ingest(event)
    assert result["events"][0]["kind"] == "social"
    victim = brain.states["ai:001"]
    grudge = victim.grudges["human:7656119"]
    assert grudge.target_kind == "human"
    assert grudge.display_name == "Raider"
    assert grudge.severity >= 1.0
    assert victim.mood.primary in {"angry", "vengeful", "grieving"}
    family = brain.families[brain.identities["ai:001"].family_id]
    for member in family.members:
        assert "human:7656119" in brain.states[member].grudges

    graph = SocialGraph()
    graph.interact("ai:010", "ai:011", tick=1, delta=80.0, relationship_type="ally")
    assert graph.relationship("ai:010", "ai:011") == "ally"
    graph.conflict("ai:010", "ai:011", tick=2, delta=90.0)
    assert graph.relationship("ai:010", "ai:011") == "blood_enemy"


def test_faction_belief_configuration_and_adapter_traits(tmp_path: Path) -> None:
    source = Path("koba_genesis/config/default_world.json")
    raw = json.loads(source.read_text(encoding="utf-8"))
    config = GenesisConfig.load(source)
    assert len(config.belief_systems) == 4
    assert len(config.factions) == 4
    assert config.factions["obsidian"].belief_id == "industrial_deterrence"

    raw["factions"]["obsidian"]["belief_id"] = "missing"
    path = tmp_path / "bad_faction.json"
    path.write_text(json.dumps(raw), encoding="utf-8")
    with pytest.raises(ValueError, match="unknown belief"):
        GenesisConfig.load(path)

    engine = GenesisEngine.demo(players=6, servers=1)
    snapshot = build_snapshot(engine)
    player = snapshot["players"][0]
    assert player["faction"]
    assert player["belief"]
    assert player["family_name"]
    assert player["mood"]


def test_mood_transition_grudge_decay_and_one_for_one_scale() -> None:
    mood = MoodState()
    mood.shift("angry", 0.8)
    mood.shift("vengeful", 0.9)
    assert mood.primary == "vengeful"
    assert mood.intensity > 0

    engine, server = _capacity_engine(players=3)
    brain = engine.brain
    now = datetime(2026, 11, 13, 20, 0, tzinfo=UTC)
    brain.tick(tick=1, now=now)
    brain.record_offense(
        "ai:002",
        "ai:003",
        "loot_stolen",
        target_kind="ai",
        tick=10,
        severity=10,
    )
    grudge = brain.states["ai:002"].grudges["ai:003"]
    assert grudge.incidents == 1
    brain.decay_grudges(100)
    assert grudge.severity < 10

    server.human_online_count = 2
    server.server_max_slots = 2
    yielded, _ = brain.yield_for_capacity("na-main", tick=2, now=now, timeout_ticks=3)
    assert yielded == 2


def test_username_learning_uses_style_without_copying_real_names() -> None:
    from koba_genesis.learning import UsernameLearner

    learner = UsernameLearner()
    real_names = ["[TAG]Shadow99", "[TAG]Blade42", "[TAG]Raven7", "Sniper_42", "Sniper_88"]
    for name in real_names:
        assert learner.observe(name)
    generated = [
        learner.generate(
            seed=99,
            index=index,
            base_names=["Mara", "Voss", "Kael"],
            existing_names=[],
        )
        for index in range(20)
    ]
    assert learner.observed == len(real_names)
    assert learner.summary()["prefixes"][0] == "[TAG]"
    assert learner.summary()["unique_names_seen"] == len(real_names)
    assert all(name.casefold() not in {item.casefold() for item in real_names} for name in generated)
    assert any("[TAG]" in name for name in generated)
    assert any(any(char.isdigit() for char in name) for name in generated)

    engine = GenesisEngine.demo(players=3, servers=1)
    engine.observe_event(
        GenesisEvent(
            tick=1,
            kind="human_joined",
            actor="human:1",
            server_id="na-main",
            payload={"display_name": "[TAG]RealPlayer99"},
        )
    )
    engine.ensure_pool(target=4)
    assert "ai:004" in engine.brain.identities
    assert engine.brain.identities["ai:004"].koba_username.casefold() != "[tag]realplayer99"


def test_playstyle_memory_adapts_to_deaths_and_group_routes() -> None:
    from koba_genesis.learning import PlaystyleMemory

    memory = PlaystyleMemory()
    for tick in range(3):
        memory.observe(
            "ai_died",
            monument_id="military_tunnel",
            island="main",
            gear_tier="tier2",
            outcome="loss",
            group_size=1,
            route="north_field",
            tick=tick,
        )
    advice = memory.recommendation("military_tunnel", "tier2")
    assert advice.escort_required is True
    assert advice.samples == 3

    for tick in range(3, 6):
        memory.observe(
            "raid_outcome",
            monument_id="military_tunnel",
            island="main",
            gear_tier="tier2",
            outcome="win",
            group_size=4,
            weapon="rifle.ak",
            healing=0.75,
            route="south_quarry",
            tick=tick,
        )
    advice = memory.recommendation("military_tunnel", "tier2")
    assert advice.preferred_weapon == "rifle.ak"
    assert advice.preferred_route == "south_quarry"
    assert advice.healing_ratio > 0
    assert advice.escort_required is True


def test_build_learner_prefers_high_durability_sequence() -> None:
    from koba_genesis.learning import BuildLearner

    learner = BuildLearner()
    learner.observe(
        upgrade_order=["wood", "stone", "metal"],
        honeycomb_count=8,
        door_tier="metal",
        survival_duration=600,
        survived=True,
        raid_completed=True,
    )
    learner.observe(
        upgrade_order=["wood", "metal", "hqm"],
        honeycomb_count=2,
        door_tier="wood",
        survival_duration=30,
        survived=False,
        raid_completed=True,
    )
    best = learner.recommend()
    assert best is not None
    assert best.upgrade_order == ("wood", "stone", "metal")
    assert learner.summary()["best_sequence"] == ["wood", "stone", "metal"]


def test_build_learning_shifts_builder_upgrade_choice() -> None:
    engine = _autonomy_engine()
    state = engine.brain.states["ai:001"]
    state.has_base = True
    state.base_tier = "wood"
    state.resources = {"wood": 1000, "stone": 1000, "metal_fragments": 1000, "hqm": 1000}
    engine.brain.activity_profiles["ai:001"].building_interest = 1.0
    engine.build_learner.observe(
        upgrade_order=["wood", "metal", "hqm"],
        honeycomb_count=10,
        door_tier="metal",
        survival_duration=900,
        survived=True,
        raid_completed=True,
    )
    action = engine.planner.choose("ai:001", tick=2)
    assert action is not None
    assert action.kind == "base_upgrade"
    assert action.target == "base.core.metal"


def test_learned_tier_jump_charges_every_skipped_upgrade() -> None:
    engine = _autonomy_engine()
    state = engine.brain.states["ai:001"]
    state.has_base = True
    state.base_tier = "twig"
    state.mood = MoodState()
    engine.build_learner.observe(
        upgrade_order=["twig", "metal"],
        honeycomb_count=8,
        door_tier="garage",
        survival_duration=900,
        survived=True,
        raid_completed=True,
    )
    state.resources = {"wood": 249, "stone": 350}
    assert engine.planner.choose("ai:001", tick=2) is None

    state.resources = {"wood": 250, "stone": 350, "metal_fragments": 100}
    action = engine.planner.choose("ai:001", tick=3)
    assert action is not None
    assert action.kind == "base_upgrade"
    assert action.target == "base.core.metal"
    assert action.costs == {"wood": 250.0, "stone": 350.0, "metal_fragments": 100.0}
    assert action.upgrade_path == ("wood", "stone", "metal")
    assert state.base_tier == "metal"
    assert state.base_upgrade_order == ("wood", "stone", "metal")
    assert all(value == 0 for value in state.resources.values())

    event = engine.planner.event_for("ai:001", action, tick=3)
    assert event.payload["costs"] == action.costs
    assert event.payload["upgrade_path"] == ["wood", "stone", "metal"]
    assert event.command_id
    assert event.payload["command_id"] == event.command_id
    translated = translate_event(event)
    assert translated["command_id"] == event.command_id
    same = engine.planner.event_for("ai:001", action, tick=3)
    assert same.command_id == event.command_id
    later = engine.planner.event_for("ai:001", action, tick=4)
    assert later.command_id != event.command_id


def _autonomy_engine() -> GenesisEngine:
    engine = GenesisEngine.demo(players=3, servers=1)
    brain = _all_day_brain(engine)
    brain.servers["na-main"].max_ai_players = 3
    brain.tick(tick=1, now=datetime(2026, 11, 13, 20, 0, tzinfo=UTC))
    return engine


def test_resources_gate_upgrades_and_are_deducted() -> None:
    engine = _autonomy_engine()
    state = engine.brain.states["ai:001"]
    state.has_base = True
    state.base_tier = "twig"
    state.resources = {}
    assert engine.planner.choose("ai:001", tick=2) is None

    state.resources = {"wood": 99}
    assert engine.planner.choose("ai:001", tick=2) is None

    state.resources = {"wood": 100}
    action = engine.planner.choose("ai:001", tick=2)
    assert action is not None
    assert action.kind == "base_upgrade"
    assert action.target == "base.core.wood"
    assert state.resources["wood"] == 0
    assert state.base_tier == "wood"

    event = engine.planner.event_for("ai:001", action, tick=2, server_id="na-main")
    assert event.kind == "base_upgrade_chosen"
    assert event.payload["target_piece"] == "base.core.wood"
    assert event.payload["costs"] == {"wood": 100.0}


def test_mood_and_grudge_choose_different_upgrade_paths() -> None:
    engine = _autonomy_engine()
    state = engine.brain.states["ai:001"]
    state.has_base = True
    state.base_tier = "wood"
    state.door_tier = "wood"
    state.resources = {"wood": 1000, "stone": 1000, "metal_fragments": 1000, "hqm": 1000}

    state.mood.shift("vengeful", 1.0)
    action = engine.planner.choose("ai:001", tick=2)
    assert action is not None
    assert action.target == "base.core.stone"
    assert action.reason == "defensive_core_upgrade"

    state.mood = MoodState()
    state.mood.shift("stressed", 1.0)
    state.resources = {"wood": 1000, "stone": 1000, "metal_fragments": 1000, "hqm": 1000}
    action = engine.planner.choose("ai:001", tick=3)
    assert action is not None
    assert action.target == "base.door.metal"
    assert action.reason == "defensive_door_upgrade"


def test_crafting_quantities_respect_resources_and_clan_size() -> None:
    engine = _autonomy_engine()
    state = engine.brain.states["ai:001"]
    state.has_base = False
    state.mood = MoodState()
    state.resources = {"metal_fragments": 100, "sulfur": 100, "scrap": 100}
    action = engine.planner.choose("ai:001", tick=2, online_members=4)
    assert action is not None
    assert action.item_shortname == "ammo.rifle"
    assert action.quantity == 4
    assert state.resources["metal_fragments"] == 60
    event = engine.planner.event_for("ai:001", action, tick=2)
    assert event.kind == "gear_crafted"
    assert event.payload["quantity"] == 4
    assert event.payload["item_shortname"] == "ammo.rifle"
    translated = translate_event(event)
    assert translated["kind"] == "craft_decided"
    assert translated["payload"]["declared_ai"] is True
    assert translated["command_id"] == event.command_id

    state.resources = {"metal_fragments": 15, "sulfur": 5, "scrap": 2}
    state.mood.shift("vengeful", 1.0)
    action = engine.planner.choose("ai:001", tick=3, online_members=1)
    assert action is None or action.quantity == 1
    assert state.resources.get("metal_fragments", 0) >= 5


def test_aggressive_ai_crafts_gear_before_wall_upgrade() -> None:
    engine = _autonomy_engine()
    state = engine.brain.states["ai:001"]
    state.has_base = True
    state.base_tier = "wood"
    state.mood = MoodState()
    state.resources = {"metal_fragments": 500, "hqm": 100, "scrap": 100}
    engine.brain.activity_profiles["ai:001"].aggression_level = 1.0
    action = engine.planner.choose("ai:001", tick=2, online_members=1)
    assert action is not None
    assert action.kind == "gear_craft"
    assert action.item_shortname in {"rifle.ak", "smg.thompson"}


def test_soft_throttle_toggle_pauses_expansion_and_reports_warning() -> None:
    engine = GenesisEngine.demo(players=3, servers=1)
    service = GenesisService(engine, LocalServerAdapter())
    service.set_soft_throttle(True)
    result = service.tick()
    assert result["soft_throttle"] is True
    assert "soft throttle" in result["warning"].casefold()
    assert result["report"]["pool_expanded"] == 0
    service.set_soft_throttle(False)
    assert service.soft_throttle is False


def test_bridge_resource_events_feed_and_drain_ai_stockpiles() -> None:
    engine = _autonomy_engine()
    state = engine.brain.states["ai:001"]
    state.resources = {}
    state.carried_resources = {}
    engine.observe_event(
        GenesisEvent(
            tick=2,
            kind="resource_gathered",
            actor="ai:001",
            server_id="na-main",
            payload={"resources": {"wood": 250, "stone": 50}},
        )
    )
    assert state.resources["wood"] == 250
    assert state.carried_resources["wood"] == 250
    engine.observe_event(
        GenesisEvent(
            tick=3,
            kind="ai_died",
            actor="ai:001",
            server_id="na-main",
            payload={},
        )
    )
    assert state.resources["wood"] == 0
    assert state.carried_resources["wood"] == 0
    assert state.resources["stone"] == 0


def test_bridge_base_telemetry_updates_build_learning_summary() -> None:
    engine = _autonomy_engine()
    engine.observe_event(
        GenesisEvent(
            tick=2,
            kind="raid_completed",
            actor="human:1",
            target="ai:001",
            server_id="na-main",
            payload={
                "upgrade_order": ["wood", "stone", "metal"],
                "honeycomb_count": 9,
                "door_tier": "garage",
                "survival_duration": 720,
                "survived": True,
            },
        )
    )
    summary = engine.learning_summary()
    assert summary["build"]["observations"] == 1
    assert summary["build"]["best_sequence"] == ["wood", "stone", "metal"]


def test_learning_and_resource_state_survive_save_load(tmp_path: Path) -> None:
    engine = _autonomy_engine()
    engine.observe_event(
        GenesisEvent(
            tick=2,
            kind="human_joined",
            actor="human:1",
            server_id="na-main",
            payload={"display_name": "[TAG]Saved99"},
        )
    )
    engine.observe_event(
        GenesisEvent(
            tick=2,
            kind="raid_completed",
            actor="human:1",
            target="ai:001",
            server_id="na-main",
            payload={
                "upgrade_order": ["wood", "stone", "metal"],
                "honeycomb_count": 6,
                "door_tier": "metal",
                "survival_duration": 480,
                "survived": True,
            },
        )
    )
    engine.brain.states["ai:001"].resources = {"wood": 42.0}
    path = tmp_path / "state.json"
    engine.save(path)
    loaded = GenesisEngine.load(path)
    assert loaded.brain.username_learner.observed == 1
    assert loaded.brain.build_learner.summary()["best_sequence"] == ["wood", "stone", "metal"]
    assert loaded.brain.states["ai:001"].resources["wood"] == 42.0
    assert loaded.soft_throttle_enabled is False
