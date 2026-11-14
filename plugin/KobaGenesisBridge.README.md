# KobaGenesisBridge

Forwards public-visibility GENESIS telemetry batches to
`KobaCore.PublishLiveEvent`. It is deliberately a file-drop bridge: GENESIS runs
as an operator service and may not share a process with the Rust server, while
both processes can share a data directory.

## Install

1. Copy `plugin/KobaGenesisBridge.cs` to `oxide/plugins/`.
2. Point the GENESIS service at the bridge inbox:

   ```bash
   .venv/bin/python -m koba_genesis serve \
       --kobacore-inbox oxide/data/KobaGenesis/inbox
   ```

   If the service runs on another host, mount the same directory or copy batches
   there. The service itself only needs write access.
3. Start the server once. The plugin creates `KobaGenesis/inbox`,
   `KobaGenesis/archive` and `KobaGenesis/failed` under the Oxide data directory.
4. Grant `koba.genesis.admin` to staff who should inspect the bridge counters.

The service can also run on the same machine with its default
`output/genesis_service/kobacore-inbox`; point the plugin's `Inbox directory` at
that path instead.

If the game bridge reports `fps` and `entity_count` in `/v1/heartbeat`, the
GENESIS panel and `/v1/servers` include them alongside host CPU/RAM warnings.

## Configuration

| Key | Default | Meaning |
| --- | --- | --- |
| `Inbox directory` | `KobaGenesis/inbox` | Relative to the Oxide data directory, or an absolute path |
| `Archive directory` | `KobaGenesis/archive` | Successfully published batches |
| `Failed directory` | `KobaGenesis/failed` | Invalid or failed batches for inspection |
| `KobaCore plugin name` | `KobaCore` | Plugin called through `PublishLiveEvent` |
| `Telemetry namespace` | `koba_genesis` | Namespace passed to KobaCore |
| `Maximum batches per scan` | `20` | Bounded work per two-second scan |
| `Verbose logging` | `false` | Print batch and event counts |

Console commands:

- `koba.genesis.status` — processed/published counters and inbox path.
- `koba.genesis.scan` — run a scan immediately.

## Batch contract

GENESIS writes one atomic `batch-<tick>-<time>.json` per publish. The bridge
accepts only:

- `schema_version == 1`;
- `source == "koba_genesis"`;
- event `visibility == "public"`.

Every KobaCore payload receives `event`, `event_aliases`, `event_type`, `tick`,
`actor`, `target`, `server_id`, `zone_id`, `batch_id`, `source` and
`declared_ai: true`. Legacy `KOBA_ETERNAL_*` and `KOBA_GENESIS_*` names are
canonicalized to `GENESIS_*` before publication. The bridge never invents
platform identities or publishes internal chat/control events.

## Failure behavior

- `.json.tmp` files are ignored until GENESIS atomically renames them.
- A malformed or failed batch is moved to `failed/`, never retried in a loop.
- A missing KobaCore falls back to the server-wide `PublishLiveEvent` hook, the
  same fallback used by `KobaSpaceShuttles` and `KobaPlanetaryWar`.
- The plugin is stub-compiled only. It needs the real Rust/Oxide assemblies and a
  live KobaCore build before production use.
