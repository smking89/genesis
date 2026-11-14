from __future__ import annotations

import importlib.util
import json
import os
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    "koba_client_harness",
    ROOT / "scripts" / "koba_client_harness.py",
)
assert SPEC is not None and SPEC.loader is not None
harness = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(harness)


def _executable(path: Path) -> Path:
    path.write_text("#!/bin/sh\n", encoding="utf-8")
    path.chmod(0o755)
    return path


def test_client_harness_builds_a_steam_launch_command(tmp_path: Path) -> None:
    steam = _executable(tmp_path / "steam")
    client = _executable(tmp_path / "Rust")
    command = harness.build_launch_command(
        steam=steam,
        client=client,
        host="127.0.0.1",
        port=28020,
    )
    assert command == [
        str(steam),
        "-applaunch",
        "252490",
        "+connect",
        "127.0.0.1:28020",
    ]


def test_client_harness_discovers_an_explicit_client(tmp_path: Path) -> None:
    client = _executable(tmp_path / "Rust")
    assert harness.discover_client(str(client), steam=None) == client


def test_client_harness_dry_run_writes_a_ready_report(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    client = _executable(tmp_path / "Rust")
    monkeypatch.delenv("KOBA_RUST_CLIENT", raising=False)
    artifacts = tmp_path / "artifacts"
    code = harness.main(
        [
            "--client-path",
            str(client),
            "--steam-path",
            str(tmp_path / "missing-steam"),
            "--dry-run",
            "--artifacts",
            str(artifacts),
        ]
    )
    assert code == 0
    reports = list(artifacts.glob("client-harness-*.json"))
    assert len(reports) == 1
    report = json.loads(reports[0].read_text(encoding="utf-8"))
    assert report["status"] == "ready"
    assert report["launched"] is False
    assert report["command"][0] == str(client)


def test_client_harness_reports_a_missing_client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("KOBA_RUST_CLIENT", raising=False)
    monkeypatch.setenv("KOBA_STEAM", "")
    artifacts = tmp_path / "artifacts"
    code = harness.main(
        [
            "--client-path",
            str(tmp_path / "missing-Rust"),
            "--steam-path",
            str(tmp_path / "missing-steam"),
            "--artifacts",
            str(artifacts),
        ]
    )
    assert code == 2
    report = json.loads(next(artifacts.glob("client-harness-*.json")).read_text(encoding="utf-8"))
    assert report["status"] == "blocked"
    assert "Rust client" in report["missing"][0]


def test_client_harness_watches_only_new_log_lines(tmp_path: Path) -> None:
    log = tmp_path / "server.txt"
    log.write_text("old connected line\n", encoding="utf-8")
    start = log.stat().st_size
    log.write_text("old connected line\nRaider joined the server\n", encoding="utf-8")
    line = harness.wait_for_connection(log, timeout_seconds=0.1, start_at=start)
    assert line == "Raider joined the server"


def test_client_harness_requires_an_executable_client(tmp_path: Path) -> None:
    client = tmp_path / "Rust"
    client.write_text("not executable", encoding="utf-8")
    if os.name != "nt":
        client.chmod(0o644)
    assert harness.discover_client(str(client), steam=None) is None
