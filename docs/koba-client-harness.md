# KOBA Genesis client harness

`scripts/koba_client_harness.py` launches the real Rust client against a local
Genesis server, watches the dedicated server log for the connection, optionally
captures the desktop, and writes an artifact describing the run.

It is intentionally a **real-client** harness. It does not create fake Steam
identities, bypass Steam authentication, or substitute a server-side player for
the client.

## Prerequisites

1. Steam installed and signed in.
2. Rust installed under Steam app `252490`.
3. A running Rust dedicated server, normally on `127.0.0.1:28020`.
4. Oxide plus the Genesis plugin/config loaded on that server.
5. Optional: `grim`, `gnome-screenshot`, `scrot`, `spectacle`, or
   `screencapture` for a screenshot.

The harness discovers the usual Steam library locations automatically. Override
them when needed:

```bash
export KOBA_RUST_CLIENT="$HOME/.steam/steam/steamapps/common/Rust/Rust"
export KOBA_STEAM="$(command -v steam)"
```

## Usage

Check the launch command without starting the game:

```bash
.venv/bin/python scripts/koba_client_harness.py --dry-run
```

Launch and wait for a server-log connection:

```bash
.venv/bin/python scripts/koba_client_harness.py \
  --host 127.0.0.1 \
  --port 28020 \
  --server-log output/rust_server/server/genesis-client/Logs/server.txt \
  --screenshot
```

If `--server-log` is omitted, the newest
`output/rust_server/server/*/Logs/*.txt` is used. The report is written to
`output/client-harness/client-harness-<timestamp>.json`; the latest launch
output is `output/client-harness/launch.log`.

Exit codes:

| Code | Meaning |
| --- | --- |
| `0` | Client launched and a connection line was observed, or no server log was supplied |
| `1` | Client launched but the connection was not observed |
| `2` | Blocked because the Rust client or required Steam client is missing |

## What the harness checks

- The client executable exists and is executable.
- A Steam launch command can be built for app `252490`.
- The client process starts, or the missing prerequisite is reported clearly.
- The server log contains a connection-like line after launch.
- A desktop screenshot is captured when a supported tool is installed.

The artifact records the launch command, server log path, connection line,
screenshot path, and any missing prerequisites. Steam credentials never enter
the artifact.

## Manual follow-through

The harness gets a real client into the world; it does not puppet movement or
combat because Rust's console and input handling differ by platform. After the
client connects, run the Genesis client checks:

1. Confirm the declared-AI avatar and its starter weapon/ammo.
2. Drain the magazine and verify the AI reloads from reserve.
3. Set reserve below magazine capacity and verify a partial reload.
4. Empty the reserve and verify a dry-fire: no reload and no damage.
5. Verify safe-zone/monument edge behavior.
6. Stop the client and confirm the AI yields or returns to base.

This harness is also the correct place to add platform-specific input automation
later; it should remain explicit about which real client and display session it
is controlling. See [`koba-real-client-ci.md`](koba-real-client-ci.md) for the
planned self-hosted CI path.
