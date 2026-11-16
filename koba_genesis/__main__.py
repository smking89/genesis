"""Command line entry point: ``python -m koba_genesis demo``."""

from __future__ import annotations

import argparse
import json
import os
from collections import Counter
from pathlib import Path

from .adapter import build_snapshot, create_adapter, translate_event
from .engine import GenesisEngine
from .evaluation import ScenarioCase, run_scenario
from .models import GenesisEvent
from .research import registry_document
from .service import (
    GenesisService,
    default_state_path,
    is_loopback_host,
    make_token,
    run_service,
    write_operator_token,
)
from .telemetry import KobaCoreTelemetrySink


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m koba_genesis")
    sub = parser.add_subparsers(dest="command", required=True)
    demo = sub.add_parser("demo", help="seed and run a deterministic simulation")
    demo.add_argument("--ticks", type=int, default=24)
    demo.add_argument("--players", type=int, default=18)
    demo.add_argument("--servers", type=int, default=4)
    demo.add_argument("--seed", type=int, default=7331)
    demo.add_argument("--out", type=Path, default=Path("output/genesis_demo"))
    demo.add_argument("--config", type=Path, help="world JSON configuration")
    demo.add_argument("--json", action="store_true", help="print the final report as JSON")
    inspect = sub.add_parser("inspect", help="read a saved simulation state")
    inspect.add_argument("state", type=Path)
    inspect.add_argument("--config", type=Path, help="world JSON configuration")
    inspect.add_argument("--json", action="store_true")
    serve = sub.add_parser("serve", help="run the adapter service and operations dashboard")
    serve.add_argument(
        "--host",
        default="127.0.0.1",
        help="loopback address only; GENESIS is never exposed publicly",
    )
    serve.add_argument("--port", type=int, default=8787)
    serve.add_argument("--token", default="", help="operator token; generated when empty")
    serve.add_argument(
        "--token-file",
        type=Path,
        default=None,
        help="where to write a generated operator token; defaults to <state>.token",
    )
    serve.add_argument("--config", type=Path, help="world JSON configuration")
    serve.add_argument("--state", type=Path, default=default_state_path())
    serve.add_argument("--adapter", choices=("local", "http"), default="local")
    serve.add_argument("--endpoint", default="", help="game-bridge base URL for the http adapter")
    serve.add_argument("--adapter-token", default="", help="token sent to the game bridge")
    serve.add_argument("--adapter-out", type=Path, default=Path("output/genesis_service/adapter.json"))
    serve.add_argument(
        "--actions",
        type=Path,
        default=Path("output/genesis_service/actions.json"),
        help="durable action lifecycle ledger",
    )
    serve.add_argument("--action-ttl", type=int, default=12, help="acknowledgement timeout in ticks")
    serve.add_argument(
        "--kobacore-inbox",
        type=Path,
        default=Path("output/genesis_service/kobacore-inbox"),
        help="directory consumed by the KobaCore telemetry bridge",
    )
    serve.add_argument("--interval", type=int, default=60)
    serve.add_argument("--once", action="store_true", help="run one tick and exit")
    serve.add_argument("--players", type=int, default=18)
    serve.add_argument("--servers", type=int, default=4)
    serve.add_argument("--seed", type=int, default=7331)
    receipts = sub.add_parser("receipts", help="summarize an Oxide action receipt JSONL file")
    receipts.add_argument("path", type=Path)
    receipts.add_argument("--json", action="store_true")
    evaluate = sub.add_parser("eval", help="run fixed-seed offline policy scenarios")
    evaluate.add_argument("--seed", type=int, default=7331)
    evaluate.add_argument("--players", type=int, default=18)
    evaluate.add_argument("--servers", type=int, default=4)
    evaluate.add_argument("--ticks", type=int, default=24)
    evaluate.add_argument("--config", type=Path)
    evaluate.add_argument("--json", action="store_true")
    research = sub.add_parser("research", help="show the cross-game adapter research registry")
    research.add_argument("--json", action="store_true", help="print the full registry document")
    return parser


def scenario_events(tick: int) -> list[GenesisEvent]:
    """Deterministic operator incidents used by the narrative demo."""
    specs: dict[int, dict[str, object]] = {
        3: {
            "kind": "raid",
            "actor": "world",
            "zone_id": "solaris_bazaar",
            "payload": {"intensity": 0.8, "source": "demo_incident"},
        },
        5: {
            "kind": "war",
            "actor": "aethelgard",
            "target": "obsidian",
            "zone_id": "solaris_bazaar",
            "payload": {"intensity": 0.7, "source": "demo_escalation"},
        },
        8: {
            "kind": "festival",
            "actor": "world",
            "zone_id": "aethelgard_capital",
            "payload": {"intensity": 0.45, "source": "demo_festival"},
        },
        12: {
            "kind": "truce",
            "actor": "aethelgard",
            "target": "obsidian",
            "zone_id": "",
            "payload": {"source": "demo_truce"},
        },
        16: {
            "kind": "raid",
            "actor": "world",
            "zone_id": "obsidian_capital",
            "payload": {"intensity": 0.65, "source": "demo_counterattack"},
        },
        20: {
            "kind": "pilgrimage",
            "actor": "world",
            "zone_id": "cryos_frontier",
            "payload": {"intensity": 0.3, "source": "demo_pilgrimage"},
        },
    }
    spec = specs.get(tick)
    if spec is None:
        return []
    return [
        GenesisEvent(
            tick=tick,
            kind=str(spec.get("kind", "external")),
            actor=str(spec.get("actor", "world")),
            target=str(spec.get("target", "")),
            zone_id=str(spec.get("zone_id", "")),
            payload=dict(spec.get("payload") or {}),
            visibility="public",
        )
    ]


def run_demo(args: argparse.Namespace) -> int:
    engine = GenesisEngine.demo(
        seed=args.seed,
        players=args.players,
        servers=args.servers,
        config_path=args.config,
    )
    event_mix: Counter[str] = Counter()
    for _ in range(max(1, args.ticks)):
        next_tick = engine.tick_number + 1
        report = engine.tick(external_events=scenario_events(next_tick))
        event_mix.update(event.kind for event in report.events)
        if args.json:
            continue
        print(
            f"tick {report.tick:02d} | online {report.online:02d} | queued {report.queueing:02d} "
            f"| migrations {report.migrations:02d} | chats {report.chats:02d} "
            f"| quests {report.quests:02d}"
        )
    args.out.mkdir(parents=True, exist_ok=True)
    state_path = engine.save(args.out / "state.json")
    telemetry_path = args.out / "telemetry.jsonl"
    telemetry_path.write_text(
        "\n".join(json.dumps(event.as_dict(), sort_keys=True) for event in engine.telemetry) + "\n",
        encoding="utf-8",
    )
    snapshot = build_snapshot(engine)
    public_events = [
        translate_event(event) for event in engine.telemetry if event.visibility == "public"
    ]
    kobacore = KobaCoreTelemetrySink(
        args.out / "kobacore-inbox", max_batches=1
    ).publish(snapshot, public_events)
    summary = engine.summary().as_dict()
    summary["servers_detail"] = engine.server_summary()
    summary["society"] = engine.society.summary()
    summary["event_mix"] = dict(sorted(event_mix.items()))
    summary["kobacore"] = kobacore.as_dict()
    report_path = args.out / "report.json"
    report_path.write_text(
        json.dumps(
            {
                "summary": summary,
                "servers": snapshot["servers"],
                "society": snapshot["society"],
                "clans": [
                    {
                        "id": clan.clan_id,
                        "name": clan.name,
                        "members": list(clan.members),
                        "activity": clan.primary_activity.value,
                    }
                    for clan in engine.brain.graph.clans
                ],
                "story_arcs": [
                    {
                        "id": arc.id,
                        "kind": arc.kind,
                        "title": arc.title,
                        "summary": arc.summary,
                    }
                    for arc in engine.society.arcs[-10:]
                ],
                "quests": [
                    {
                        "id": quest.id,
                        "type": quest.type.value,
                        "title": quest.title,
                        "target": quest.target,
                        "difficulty": quest.difficulty,
                    }
                    for quest in engine.society.quests
                    if quest.status.value == "offered"
                ],
            },
            indent=2,
            sort_keys=True,
        ),
        encoding="utf-8",
    )
    if args.json:
        print(json.dumps(summary, indent=2, sort_keys=True))
    else:
        print()
        print("GENESIS")
        print(f"  state     : {state_path}")
        print(f"  telemetry : {telemetry_path}")
        print(f"  kobacore  : {kobacore.path} ({kobacore.events} public-visibility events)")
        print(f"  report    : {report_path}")
        print(f"  tick      : {summary['tick']}")
        print(f"  players   : {summary['players']} ({summary['online']} online, {summary['queueing']} queued)")
        print(f"  servers   : {summary['servers']}")
        print(f"  clans     : {summary['clans']}")
        print(f"  quests    : {summary['quests']}")
        print(f"  arcs      : {summary['story_arcs']}")
        print(f"  events    : {summary['events']}")
        print("  server load:")
        for server_id, row in summary["servers_detail"].items():
            cap = row["cap"] if row["cap"] is not None else "unlimited"
            print(
                f"    {server_id:<14} boost {row['boost_level']} | "
                f"online {row['online']:>3}/{cap:<9} | target {row['target']:<3} | queue {row['queueing']}"
            )
        print(
            "  event mix : "
            + ", ".join(f"{kind}={count}" for kind, count in event_mix.most_common(8))
        )
        for arc in engine.society.arcs[-3:]:
            print(f"  arc       : [{arc.kind}] {arc.title} — {arc.summary}")
        for quest in [q for q in engine.society.quests if q.status.value == "offered"][:5]:
            print(f"  quest     : [{quest.type.value}] {quest.title} -> {quest.target}")
    return 0


def run_inspect(args: argparse.Namespace) -> int:
    engine = GenesisEngine.load(args.state, config_path=args.config)
    result = engine.summary().as_dict()
    result["servers_detail"] = engine.server_summary()
    result["society"] = engine.society.summary()
    if args.json:
        print(json.dumps(result, indent=2, sort_keys=True))
    else:
        print("GENESIS state")
        for key, value in result.items():
            print(f"  {key}: {value}")
    return 0


def run_serve(args: argparse.Namespace) -> int:
    if not is_loopback_host(args.host):
        print(
            "GENESIS is internal-only and refuses non-loopback hosts. "
            "Use 127.0.0.1, ::1, or localhost."
        )
        return 2
    state = Path(args.state)
    if state.exists():
        engine = GenesisEngine.load(state, config_path=args.config)
    else:
        engine = GenesisEngine.demo(
            seed=args.seed,
            players=args.players,
            servers=args.servers,
            config_path=args.config,
        )
    adapter = create_adapter(
        args.adapter,
        path=args.adapter_out,
        endpoint=args.endpoint,
        token=args.adapter_token,
    )
    token = args.token or make_token()
    token_file = None
    if not args.token:
        token_file = Path(args.token_file) if args.token_file else state.with_suffix(".token")
        write_operator_token(token_file, token)
    service = GenesisService(
        engine,
        adapter,
        token=token,
        state_path=state,
        kobacore=KobaCoreTelemetrySink(args.kobacore_inbox),
        action_path=args.actions,
        command_secret=os.environ.get("KOBA_COMMAND_SECRET", ""),
        action_ttl_ticks=args.action_ttl,
    )
    run_service(
        service,
        host=args.host,
        port=args.port,
        interval_seconds=args.interval,
        token_file=token_file,
        once=args.once,
    )
    return 0


def run_receipts(args: argparse.Namespace) -> int:
    counts: dict[str, int] = {}
    reasons: dict[str, int] = {}
    rows = 0
    try:
        lines = args.path.read_text(encoding="utf-8").splitlines()
    except OSError as exc:
        print(f"cannot read receipts: {exc}")
        return 2
    for line in lines:
        if not line.strip():
            continue
        try:
            row = json.loads(line)
        except json.JSONDecodeError:
            counts["invalid"] = counts.get("invalid", 0) + 1
            continue
        rows += 1
        state = "applied" if row.get("applied") else "rejected"
        counts[state] = counts.get(state, 0) + 1
        reason = str(row.get("reason", "") or "")
        if reason:
            reasons[reason] = reasons.get(reason, 0) + 1
    result = {
        "path": str(args.path),
        "rows": rows,
        "states": dict(sorted(counts.items())),
        "reasons": dict(sorted(reasons.items())),
    }
    print(json.dumps(result, indent=2, sort_keys=True) if args.json else f"{result['path']}: {result['states']}")
    return 0


def run_eval(args: argparse.Namespace) -> int:
    case = ScenarioCase(
        name="offline",
        seed=args.seed,
        players=args.players,
        servers=args.servers,
        ticks=args.ticks,
    )
    result = run_scenario(case, config_path=args.config)
    print(json.dumps(result.as_dict(), indent=2, sort_keys=True) if args.json else result.as_dict())
    return 0


def run_research(args: argparse.Namespace) -> int:
    document = registry_document()
    if args.json:
        print(json.dumps(document, indent=2, sort_keys=True))
        return 0
    for game in document["games"]:
        capabilities = ", ".join(name for name, on in game["capabilities"].items() if on) or "none"
        print(f"{game['status']:12} {game['name']:24} {game['id']:18} {capabilities}")
    return 0


def main() -> int:
    args = build_parser().parse_args()
    if args.command == "demo":
        return run_demo(args)
    if args.command == "inspect":
        return run_inspect(args)
    if args.command == "serve":
        return run_serve(args)
    if args.command == "receipts":
        return run_receipts(args)
    if args.command == "eval":
        return run_eval(args)
    if args.command == "research":
        return run_research(args)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
