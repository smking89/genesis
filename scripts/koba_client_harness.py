#!/usr/bin/env python3
"""Launch and observe a real Rust client for Genesis client-side tests.

This harness deliberately does not pretend to replace the Rust client. It
launches Steam app 252490 with a direct server connection, watches the dedicated
server log for the connection, captures a screenshot when a desktop capture tool
is available, and writes a JSON artifact describing exactly what happened.

Rust credentials remain in Steam. The harness never asks for a Steam password,
never creates a fake platform identity, and exits with ``2`` when the client or
Steam installation is missing.
"""

from __future__ import annotations

import argparse
import json
import os
import platform
import re
import shutil
import subprocess
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

RUST_APP_ID = "252490"
DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 28020
DEFAULT_ARTIFACTS = Path("output/client-harness")


def _is_executable(path: Path) -> bool:
    return path.is_file() and (os.name == "nt" or os.access(path, os.X_OK))


def _steam_roots() -> list[Path]:
    home = Path.home()
    roots = [
        home / ".steam" / "steam",
        home / ".local" / "share" / "Steam",
        home / ".steam" / "root",
        home / "Library" / "Application Support" / "Steam",
    ]
    if os.name == "nt":
        for variable in ("PROGRAMFILES(X86)", "PROGRAMFILES"):
            value = os.environ.get(variable)
            if value:
                roots.append(Path(value) / "Steam")
        roots.append(Path("C:/Program Files (x86)/Steam"))
    return roots


def discover_steam(explicit: str | None = None) -> Path | None:
    if explicit:
        candidate = Path(explicit).expanduser()
        return candidate if candidate.is_file() else None
    env = os.environ.get("KOBA_STEAM")
    if env:
        candidate = Path(env).expanduser()
        if candidate.is_file():
            return candidate
    names = ("steam.exe", "steam") if os.name == "nt" else ("steam",)
    for name in names:
        found = shutil.which(name)
        if found:
            return Path(found)
    for root in _steam_roots():
        for name in names:
            candidate = root / name
            if candidate.is_file():
                return candidate
    return None


def _library_paths(steam: Path | None) -> list[Path]:
    """Read Steam library folders without depending on a VDF package."""
    candidates: list[Path] = []
    if steam is not None:
        candidates.extend([steam.parent / "steamapps" / "libraryfolders.vdf"])
    candidates.extend(root / "steamapps" / "libraryfolders.vdf" for root in _steam_roots())
    libraries: list[Path] = []
    pattern = re.compile(r'"path"\\s+"([^"]+)"', re.IGNORECASE)
    for vdf in candidates:
        if not vdf.is_file():
            continue
        try:
            text = vdf.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        for match in pattern.finditer(text):
            path = Path(match.group(1).replace("\\\\", "\\"))
            if path not in libraries:
                libraries.append(path)
    return libraries


def discover_client(explicit: str | None = None, steam: Path | None = None) -> Path | None:
    if explicit:
        candidate = Path(explicit).expanduser()
        return candidate if _is_executable(candidate) else None
    env = os.environ.get("KOBA_RUST_CLIENT")
    if env:
        candidate = Path(env).expanduser()
        if _is_executable(candidate):
            return candidate

    executable_names = ("Rust.exe",) if os.name == "nt" else ("Rust", "rust", "RustClient")
    roots = _steam_roots() + _library_paths(steam)
    seen: set[Path] = set()
    for root in roots:
        if root in seen:
            continue
        seen.add(root)
        for name in executable_names:
            candidate = root / "steamapps" / "common" / "Rust" / name
            if _is_executable(candidate):
                return candidate
    return None


def build_launch_command(
    *,
    steam: Path | None,
    client: Path,
    host: str,
    port: int,
    extra_args: list[str] | None = None,
) -> list[str]:
    connect = f"{host}:{port}"
    if steam is not None:
        command = [str(steam), "-applaunch", RUST_APP_ID, "+connect", connect]
    else:
        command = [str(client), "+connect", connect]
    command.extend(extra_args or [])
    return command


def default_server_log() -> Path | None:
    root = Path("output/rust_server/server")
    if not root.is_dir():
        return None
    logs = sorted(root.glob("*/Logs/*.txt"), key=lambda path: path.stat().st_mtime, reverse=True)
    return logs[0] if logs else None


def wait_for_connection(
    path: Path,
    *,
    timeout_seconds: float,
    start_at: int | None = None,
) -> str:
    """Return the first connection-like line written after ``start_at``."""
    pattern = re.compile(r"(?i)(connected|joining|joined|player connected|client connected)")
    offset = path.stat().st_size if start_at is None else start_at
    deadline = time.monotonic() + max(0.0, timeout_seconds)
    while time.monotonic() <= deadline:
        try:
            with path.open("r", encoding="utf-8", errors="replace") as handle:
                handle.seek(offset)
                text = handle.read()
                offset = handle.tell()
        except OSError:
            text = ""
        for line in text.splitlines():
            if pattern.search(line):
                return line.strip()
        time.sleep(0.5)
    return ""


def capture_screenshot(destination: Path) -> str:
    """Capture the current desktop when a supported tool is installed."""
    destination.parent.mkdir(parents=True, exist_ok=True)
    tools: list[tuple[str, list[str]]] = [
        ("grim", ["grim", str(destination)]),
        ("gnome-screenshot", ["gnome-screenshot", "-f", str(destination)]),
        ("scrot", ["scrot", str(destination)]),
        ("spectacle", ["spectacle", "-b", "-n", "-o", str(destination)]),
        ("screencapture", ["screencapture", "-x", str(destination)]),
    ]
    for name, command in tools:
        if shutil.which(name) is None:
            continue
        try:
            completed = subprocess.run(command, capture_output=True, timeout=20, check=False)
        except (OSError, subprocess.TimeoutExpired):
            continue
        if completed.returncode == 0 and destination.is_file():
            return str(destination)
    return ""


def _write_report(directory: Path, report: dict[str, Any]) -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    path = directory / f"client-harness-{stamp}.json"
    path.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return path


def _report_base(args: argparse.Namespace, client: Path | None, steam: Path | None) -> dict[str, Any]:
    return {
        "schema_version": 1,
        "generated_at": datetime.now(UTC).isoformat(),
        "platform": platform.platform(),
        "server": {"host": args.host, "port": args.port},
        "client_path": str(client) if client else "",
        "steam_path": str(steam) if steam else "",
        "launched": False,
        "connected": False,
        "connection_line": "",
        "screenshot": "",
        "error": "",
        "notes": [],
    }


def run(args: argparse.Namespace) -> int:
    artifacts = Path(args.artifacts)
    steam = discover_steam(args.steam_path)
    client = discover_client(args.client_path, steam)
    report = _report_base(args, client, steam)
    missing: list[str] = []
    if client is None:
        missing.append("Rust client (Steam app 252490)")
    if steam is None and args.require_steam:
        missing.append("Steam client")
    if missing:
        report["status"] = "blocked"
        report["missing"] = missing
        report["error"] = "Install the real Rust client and Steam, then rerun the harness."
        path = _write_report(artifacts, report)
        print("KOBA CLIENT HARNESS — BLOCKED")
        print("  missing: " + ", ".join(missing))
        print("  set KOBA_RUST_CLIENT=/path/to/Rust (or install Steam app 252490)")
        print("  report: " + str(path))
        return 2

    command = build_launch_command(
        steam=steam,
        client=client,
        host=args.host,
        port=args.port,
        extra_args=args.extra_arg,
    )
    report["command"] = command
    if args.dry_run:
        report["status"] = "ready"
        report["notes"].append("dry run: client was not launched")
        path = _write_report(artifacts, report)
        print("KOBA CLIENT HARNESS — READY")
        print("  command: " + " ".join(command))
        print("  report: " + str(path))
        return 0

    log_path = Path(args.server_log) if args.server_log else default_server_log()
    start_at = log_path.stat().st_size if log_path and log_path.is_file() else 0
    launch_log = artifacts / "launch.log"
    artifacts.mkdir(parents=True, exist_ok=True)
    report["server_log"] = str(log_path) if log_path else ""
    try:
        with launch_log.open("wb") as output:
            process = subprocess.Popen(command, stdout=output, stderr=subprocess.STDOUT, start_new_session=True)
    except OSError as exc:
        report["status"] = "failed"
        report["error"] = str(exc)
        path = _write_report(artifacts, report)
        print("KOBA CLIENT HARNESS — FAILED")
        print("  error: " + str(exc))
        print("  report: " + str(path))
        return 1

    report["launched"] = True
    report["launch_pid"] = process.pid
    report["launch_log"] = str(launch_log)
    report["notes"].append("Steam launches the game asynchronously; the launch process may exit before Rust starts.")
    if args.wait_seconds > 0:
        time.sleep(min(args.wait_seconds, 10))
    if log_path and log_path.is_file():
        line = wait_for_connection(log_path, timeout_seconds=args.connect_timeout, start_at=start_at)
        if line:
            report["connected"] = True
            report["connection_line"] = line
    if args.screenshot:
        screenshot = capture_screenshot(artifacts / "client-screen.png")
        if screenshot:
            report["screenshot"] = screenshot
        else:
            report["notes"].append("no supported desktop screenshot tool was available")
    report["status"] = "connected" if report["connected"] else "launched"
    path = _write_report(artifacts, report)
    print("KOBA CLIENT HARNESS — " + report["status"].upper())
    print("  command: " + " ".join(command))
    if report["connection_line"]:
        print("  server: " + report["connection_line"])
    else:
        print("  server: connection not observed in the log; verify the client joined")
    print("  report: " + str(path))
    if report["screenshot"]:
        print("  screenshot: " + report["screenshot"])
    return 0 if report["connected"] or not log_path else 1


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", default=DEFAULT_HOST)
    parser.add_argument("--port", type=int, default=DEFAULT_PORT)
    parser.add_argument("--client-path", help="explicit path to the Rust client executable")
    parser.add_argument("--steam-path", help="explicit path to the Steam executable")
    parser.add_argument("--server-log", help="dedicated server log to watch for the connection")
    parser.add_argument("--artifacts", default=str(DEFAULT_ARTIFACTS), help="artifact directory")
    parser.add_argument("--connect-timeout", type=float, default=90.0)
    parser.add_argument("--wait-seconds", type=float, default=2.0)
    parser.add_argument("--screenshot", action="store_true", help="capture the desktop after launch")
    parser.add_argument("--require-steam", action="store_true", help="fail if Steam is missing")
    parser.add_argument("--dry-run", action="store_true", help="discover prerequisites and print the command")
    parser.add_argument("--extra-arg", action="append", default=[], help="extra Rust launch argument")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    return run(parse_args(argv))


if __name__ == "__main__":
    raise SystemExit(main())
