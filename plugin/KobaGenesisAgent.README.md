# KobaGenesisAgent

Reads the declared-AI GENESIS adapter snapshot and reconciles lightweight
server-side avatars for one Rust server. It is the game-side example bridge; it does
not create Steam accounts, fake SteamID64 values, or present NPCs as humans.

## Install

1. Copy `plugin/KobaGenesisAgent.cs` to `oxide/plugins/`.
2. Point the GENESIS local adapter at the Oxide data directory:

   ```bash
   .venv/bin/python -m koba_genesis serve \
       --adapter local \
       --adapter-out oxide/data/KobaGenesis/adapter.json
   ```

   If the service runs elsewhere, copy the atomic `adapter.json` into the same
   configured path.
3. Start once to create `oxide/config/KobaGenesisAgent.json`, then set:

   ```json
   {
     "Enabled": true,
     "Snapshot file": "KobaGenesis/adapter.json",
     "Server id": "na-main",
     "Spawn x": 0,
     "Spawn y": 1,
     "Spawn z": 0,
     "Spawn radius": 40,
    "Spawn on beach": true,
    "Starter items": ["rock", "torch"],
    "Starter ammo": {"ammo.rifle": 60},
     "Respawn seconds": 5,
     "Combat enabled": true,
     "Combat range": 3,
     "Aggro range": 12,
     "Combat damage": 12,
     "Combat interval seconds": 1.5,
     "Require line of sight": true,
     "Line of sight cache seconds": 0.75,
     "Guard safezones": true,
    "Guard monument zones": true,
     "Use navmesh": true,
     "Navmesh speed fraction": 1,
     "Retreat distance": 2,
     "Peek distance": 2,
     "Aggro memory seconds": 8,
     "Leash range": 35,
     "Respect teams": true,
     "Raid window": "",
     "PvE only": false,
     "Respect building privilege": true,
     "Block no-respawn zones": true,
     "Spawn protection seconds": 10,
     "Report combat telemetry": true,
     "Maximum avatars": 32,
     "Movement meters per second": 1.5,
    "Chat prefix": "[AI] ",
    "show_ai_tag": false,
    "Execute adaptive actions": false,
    "Max action distance": 6,
    "Expansion prefab": "assets/prefabs/building core/foundation/foundation.prefab",
    "Executor owner id": 0,
    "Authorized base owner ids": [],
    "Allow unowned structures": false,
    "Action receipt file": "KobaGenesis/action-receipts.jsonl",
    "Action receipt max bytes": 1048576,
    "Action acknowledgement URL": "",
    "Action acknowledgement token": "",
    "Action acknowledgement timeout seconds": 4,
    "Report AI deaths": true,
    "Genesis event URL": "",
    "Genesis event token": "",
    "Require signed commands": false,
    "Command signing secret": "",
    "Command max age seconds": 60,
    "Allowed action targets": ["base.core.", "base.door.", "base.expansion."],
    "Authorized team ids": []
   }
   ```

4. `oxide.reload KobaGenesisAgent`. The plugin watches the snapshot every two
   seconds and only handles players with `declared_ai: true`, `status: "online"`
   and a matching server id.

## What it does

- Reconciles online declared-AI players into server-side avatars created from a
  configurable player/NPC prefab.
- With `Spawn on beach` enabled (the default), every new avatar is placed at the
  server's own `ServerMgr.FindSpawnPoint`/`SpawnHandler` beach spawn point. The
  configured `Spawn x/y/z` and radius remain available only for legacy/custom
  spawns when beach spawning is disabled.
- Clears any prefab/NPC loadout, then gives each newly spawned AI only the
  starter belt loadout `rock` and `torch`, just like a fresh player. Configure
  `Starter items` to change it; keep the default for vanilla-style starts.
  `Starter ammo` maps ammo shortnames to quantities placed in the main inventory
  (for example `{"ammo.rifle": 60}`), so an equipped firearm can reload without
  an operator restock. Reloads load at most the remaining reserve, so a partial
  reserve produces a partial magazine; an exhausted reserve dry-fires instead of
  creating phantom rounds.
- Detects killed or destroyed AI avatars, waits `Respawn seconds` (default 5),
  then respawns them at the beach with the same starter kit. A one-second
  respawn timer runs independently of snapshot writes.
- Fights nearby connected human players within `Aggro range`, closes to
  `Combat range`, peeks when line of sight is blocked, retreats inside
  `Retreat distance`, and remembers a target briefly. `Leash range` returns the
  avatar home when a chase strays too far, which also limits spawn camping.
- Uses `BaseNavigator` pathfinding when `Use navmesh` is enabled, so avatars route
  around walls and doorways instead of walking straight through geometry. A
  missing navigator falls back to the legacy direct move.
- Attacks with the equipped active item: melee weapons use
  `BaseMelee.DoAttackShared`/`HitInfo`, ranged weapons use `BaseProjectile.ServerUse`,
  and an empty magazine is reloaded from `Starter ammo` before firing. Reloads
  consume the configured reserve and do not refill an exhausted reserve. This
  preserves real weapon damage, durability, hit effects and sounds; `Combat damage`
  remains the legacy fallback only for the reported payload.
- With `Require line of sight` enabled (the default), `BaseEntity.IsVisible` uses
  a world/construction layer mask and the result is cached per AI for
  `Line of sight cache seconds`, so 32+ avatars do not raycast every target every
  second.
- With `Guard safezones` enabled (the default), AI neither attack from a safezone
  nor target players standing in one. `Guard monument zones` additionally checks
  each safezone `MonumentInfo.IsInBounds` and the avatar's `WorldSpaceBounds`
  against `TriggerSafeZone` volumes, so edge overlap is not a free hit.
  `Raid window` (UTC `HH:mm-HH:mm`), `PvE only`, `Respect building privilege`,
  `Block no-respawn zones` and `Spawn protection seconds` add raid-window, PvE,
  TC/building, monument and spawn-protection guards. `Respect teams` prevents
  same-team friendly fire.
- Reports `ai_died`, `ai_killed_human`, `ai_damaged_human` and
  `ai_damage_received` events to
  `Genesis event URL` with AI/victim ids, killer weapon, damage, assists, loot
  item count, fight duration and death position. The event token falls back to
  the action acknowledgement token, and the event URL is derived from an action
  acknowledgement URL ending in `/v1/action/ack` when it is not set explicitly.
- Moves avatars toward deterministic points near their beach spawn point.
- Removes avatars when the player goes offline or leaves this server.
- When `Execute adaptive actions` is true, consumes resource-paid
  `base_upgrade_chosen`, `base_expansion_chosen` and `craft_decided` events.
  Core upgrades target the nearest `BuildingBlock`; expansion spawns the configured
  prefab at the AI base; crafts go into the nearest storage container or drop at
  the base when no container is available.
- Broadcasts public `chat` events with the configured AI prefix only when
  `show_ai_tag` is true. The default is false, so public chat is unprefixed while
  the entity remains declared AI in the adapter snapshot and telemetry.
- Does not create client accounts, Steam identities, or network connections.

## Adaptive action executor

The simulation emits exact, resource-paid `base_upgrade_chosen`,
`base_expansion_chosen` and `craft_decided` events (`gear_crafted` before adapter
translation). With `Execute adaptive actions` enabled, the bridge consumes those
events. The executor uses the snapshot `base_position`, falls back to the avatar
position, and rejects missing avatars, unsupported targets (including doors in
this starter), missing building blocks, unauthorized owners, unknown item
shortnames, and zero quantities. Core blocks and storage containers must belong to
`Executor owner id`, one of `Authorized base owner ids`, or be unowned while
`Allow unowned structures` is explicitly enabled (it defaults to false). Successful actions are written to
`Action receipt file`; on startup those receipt keys are loaded so a snapshot
replay does not apply the same action twice. The receipt key is the event's
top-level `command_id` (or the legacy tick/kind/AI/target/quantity fallback). It
does not charge resources again: GENESIS already deducted them.

When `Command signing secret` is set, the executor verifies the HMAC command
envelope before ownership checks. `Require signed commands` makes a missing
secret or envelope a hard rejection. Receipts rotate at
`Action receipt max bytes`; the previous file is retained as `.1` and loaded on
startup. `Allowed action targets` is an explicit prefix allow-list.

## Bridge acknowledgements

Set `Action acknowledgement URL` to the GENESIS service endpoint, for example
`http://127.0.0.1:8787/v1/action/ack`, and set `Action acknowledgement token` to
the service operator token. After every applied, rejected, unsigned or otherwise
refused action, the executor posts the command ID, result, tick, base tier (when
known), crafted items and placement to the service. The service marks the durable
action ledger `applied` or `rejected`; a rejection refunds the already-deducted
resources.

Acknowledgement delivery is asynchronous and deliberately non-blocking. A failed
POST only prints a warning; it does not repeat the physical action or charge the
AI again. The local receipt remains the audit fallback. If the service token is
enabled, the plugin token must match it exactly.

## Executor tests

```bash
dotnet run --project plugin/compile/KobaGenesisAgent.ExecutorTests.csproj --nologo
```

The fake-server harness covers fail-closed ownership, command-ID deduplication,
receipt reload after restart, unsupported actions, authorized container
insertion, drop fallback and replay after a simulated crash. It uses the stubs,
so it validates executor logic and C# syntax, not the real Rust API surface.

Before production use, validate building privilege, owner/TC authorization,
prefab compatibility and item-container capacity on the target Rust build. The
bridge should also report real gathering, loot, deaths and completed raids back
through `POST /v1/event` so learners and resource pools remain grounded in server
truth.

The starter only reconciles online/offline snapshot states. A production bridge
should also walk `player_returning_to_base` entities to `base_x/base_y/base_z` and
confirm arrival through `POST /v1/event` (`returned_to_base`), then despawn on
`player_left`; `player_joined`/`queue_promoted` should spawn queued AIs as slots
open.

For repeatable real-client checks, use
[`scripts/koba_client_harness.py`](../scripts/koba_client_harness.py). It launches
Steam app `252490`, watches the dedicated server log for the connection, and
writes a JSON artifact; see
[`docs/koba-client-harness.md`](../docs/koba-client-harness.md).

## Limits

This plugin is deliberately a starter bridge, not a complete AI-player client:

- The default prefab is a native scientist NPC; use a server-approved NPC prefab
  for the target Rust build.
- Beach spawning depends on the server's vanilla spawn-point API and a
  player-derived prefab (for example `NPCPlayer`/`BasePlayer`). A non-player
  prefab is rejected rather than silently spawning inland. Custom maps with no
  standard spawn points reject the spawn and log a warning.
- Combat uses the real equipped melee/ranged path and a navmesh destination, but
  does not drive client animations or verify every weapon-specific server
  cooldown on a live server. Validate those on the target Rust build.
- It does not drive quests or platform presence.
- The action executor is intentionally conservative: door targets, honeycomb
  geometry and exact base-piece placement need target-server validation.
- Acknowledgement POSTs are fire-and-forget; there is no durable retry outbox if
  the service is offline. The local receipt is retained for audit.
- The stub harness and the real Rust/Oxide assembly build pass locally; a live
  server remains required before deployment.
- The snapshot file must be produced atomically; GENESIS's local adapter already
  writes through a temporary file and rename.

## Compile check

```bash
DOTNET_CLI_TELEMETRY_OPTOUT=1 DOTNET_NOLOGO=1 \
  dotnet build plugin/compile/KobaGenesisAgent.Stubs.csproj -v:minimal --nologo
```

The stub project is a syntax/API-surface check only; compile against the target
server's Oxide/Rust assemblies before installing.
