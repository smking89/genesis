#!/usr/bin/env python3
"""Start the Genesis service and verify its HTTP contract.

This is a process-level smoke test: it exercises the same `serve` entry point
operators run, rather than importing the HTTP handler in-process. It verifies
health, the public dashboard, token enforcement, authenticated state, and a
real tick, then shuts the child process down.
"""

from __future__ import annotations

import json
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

HOST = "127.0.0.1"
TOKEN = "genesis-smoke-token"
STARTUP_TIMEOUT = 30.0


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind((HOST, 0))
        return int(sock.getsockname()[1])


def _request(
    url: str,
    *,
    headers: dict[str, str] | None = None,
    data: bytes | None = None,
    method: str = "GET",
) -> tuple[int, bytes]:
    request = Request(url, data=data, headers=headers or {}, method=method)
    with urlopen(request, timeout=5) as response:
        return int(response.status), response.read()


def _wait_for_health(base_url: str, process: subprocess.Popen[bytes], log_path: Path) -> dict[str, object]:
    deadline = time.monotonic() + STARTUP_TIMEOUT
    while time.monotonic() < deadline:
        if process.poll() is not None:
            raise RuntimeError(f"service exited with {process.returncode}")
        try:
            status, body = _request(f"{base_url}/health")
            payload = json.loads(body)
        except (URLError, TimeoutError, OSError, json.JSONDecodeError):
            time.sleep(0.2)
            continue
        if status == 200 and payload.get("service") == "koba-genesis":
            return payload
        time.sleep(0.2)
    raise RuntimeError(
        "service did not become healthy within "
        f"{STARTUP_TIMEOUT:.0f}s\n{log_path.read_text(encoding='utf-8')}"
    )


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="genesis-smoke-") as temp:
        root = Path(temp)
        log_path = root / "service.log"
        port = _free_port()
        base_url = f"http://{HOST}:{port}"
        command = [
            sys.executable,
            "-m",
            "koba_genesis",
            "serve",
            "--host",
            HOST,
            "--port",
            str(port),
            "--token",
            TOKEN,
            "--state",
            str(root / "state.json"),
            "--adapter-out",
            str(root / "adapter.json"),
            "--actions",
            str(root / "actions.json"),
            "--kobacore-inbox",
            str(root / "kobacore-inbox"),
            "--interval",
            "3600",
        ]
        with log_path.open("w", encoding="utf-8") as log:
            process = subprocess.Popen(command, stdout=log, stderr=subprocess.STDOUT)
            try:
                health = _wait_for_health(base_url, process, log_path)

                panel_status, panel = _request(f"{base_url}/panel")
                assert panel_status == 200, panel_status
                assert b"KOBA" in panel, "panel did not render the Koba shell"

                try:
                    _request(f"{base_url}/v1/state")
                except HTTPError as exc:
                    assert exc.code == 401, f"expected 401 without a token, got {exc.code}"
                else:
                    raise AssertionError("protected state route accepted a missing token")

                auth = {"Authorization": f"Bearer {TOKEN}"}
                status, state_body = _request(f"{base_url}/v1/state", headers=auth)
                assert status == 200, status
                state = json.loads(state_body)
                assert state["summary"]["servers"] == health["servers"], state["summary"]

                status, tick_body = _request(f"{base_url}/v1/tick", headers=auth, data=b"", method="POST")
                assert status == 200, status
                tick = json.loads(tick_body)
                assert tick["ok"] is True, tick
                assert tick["report"]["tick"] >= 1, tick["report"]

                print(
                    "service smoke passed: "
                    f"health tick={health['tick']} servers={health['servers']} "
                    f"panel={panel_status} auth=401/200 tick={tick['report']['tick']}"
                )
            except Exception:
                print(log_path.read_text(encoding="utf-8"), file=sys.stderr)
                raise
            finally:
                if process.poll() is None:
                    process.terminate()
                try:
                    process.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait(timeout=5)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
