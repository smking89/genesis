# GENESIS — server adapter contract

The adapter is the boundary between the GENESIS simulation and a game server. It
publishes a **declared-AI snapshot** plus translated world events. It does not
create platform accounts, fabricate SteamIDs, or connect clients on the player's
behalf.

## Transports

| Transport | Use |
| --- | --- |
| `local` | development and tests; writes `output/genesis_service/adapter.json` |
| `http` | game-side bridge; `POST {endpoint}/v1/adapter/publish` |

The bridge receives one JSON document:

```json
{
  "schema_version": 1,
  "published_at": "2026-11-13T22:34:07+00:00",
  "snapshot": {
    "schema_version": 1,
    "generated_tick": 24,
    "show_ai_tag": false,
    "servers": [
      {
        "id": "na-main",
        "name": "Aethelgard Public",
        "region": "NA",
        "boost_level": 4,
        "min_ai_players": 75,
        "max_ai_players": null,
        "target_ai_players": 150,
        "real_player_count": 64,
        "human_online_count": 64,
        "server_max_slots": 70,
        "online_ai": 3,
        "queued_ai": 0,
        "queue_depth": 0,
        "fps": 48.5,
        "entity_count": 18240,
        "active_roster": [],
        "queued_roster": []
      }
    ],
    "players": [
      {
        "ai_player_id": "ai:004",
        "koba_id": "koba:ai:004",
        "koba_username": "Vesna01",
        "server_id": "na-main",
        "status": "online",
        "activity": "building",
        "display_name": "Vesna01",
        "clan": "Kestrel",
        "family_name": "Vesna",
        "faction": "Aethelgard Stewards",
        "faction_id": "aethelgard",
        "belief_id": "stewardship",
        "mood": "calm",
        "mood_intensity": 0.1,
        "has_base": true,
        "base_position": [112.5, 8.0, -44.2],
        "base_owner_id": 76561198000000000,
        "base_team_id": 12345,
        "base_authorized_user_ids": [76561198000000001],
        "base_tier": "wood",
        "honeycomb_count": 4,
        "door_tier": "metal",
        "resources": {"wood": 320.0, "stone": 180.0},
        "inventory": {"ammo.rifle": 64},
        "declared_ai": true,
        "platform_account_id": null
      }
    ],
    "society": {
      "civilizations": 2,
      "npcs": 13,
      "markets": 3
    }
  },
  "events": [
    {
      "kind": "cinematic",
      "source_kind": "story_arc",
      "tick": 24,
      "zone_id": "obsidian_capital",
      "visibility": "public",
      "command_id": "",
      "payload": {"kind": "war_escalation"}
    }
  ]
}
```

`players` is a full current-state list, not a connect/disconnect delta. A bridge
can reconcile it against its own entity roster. `platform_account_id` is null until
an authorised presence adapter populates it.

`show_ai_tag` is the operator's public-chat labelling preference. It defaults to
`false`; the game bridge must then omit the configured `[AI]` prefix from public
chat. Declared-AI status, roster flags and telemetry remain unchanged so the
entity is still disclosed to operators and KobaCore consumers.

Public chat is generated during the world tick but is not forwarded immediately.
`ChatPipeline` holds it for a later simulation tick, caps replies at one per
`event_id` incident, and drops pending chat when the speaking AI takes damage or
dies. The bridge can optionally truncate an already-delivered line when a new
combat event arrives; it must not trust client-supplied chat payloads.

## Game-side responsibilities

1. Expose `POST /v1/adapter/publish` and validate the bearer token.
2. Reconcile the declared-AI snapshot with server-side entities.
3. Apply only platform-permitted AI/NPC behaviours.
4. Report real population back to GENESIS:

```http
POST /v1/heartbeat
Authorization: Bearer <operator-token>
Content-Type: application/json

{"server_id": "na-main", "human_online_count": 64, "server_max_slots": 70, "fps": 48.5, "entity_count": 18240}
```

`human_online_count` is preferred; `real_player_count` remains accepted for
older bridges. The service immediately yields one AI per excess human, then
promotes queued AIs if capacity remains. `POST /v1/event` with `human_joined`
does the same when it carries `human_online_count` and optionally
`server_max_slots`.

Graceful departures are bridge-visible: a base-owning AI emits
`player_returning_to_base` with `base_x`, `base_y`, `base_z` and a deadline, then
`player_left` after the bridge reports `returned_to_base` or the timeout expires.
A baseless AI emits `player_left` immediately after `logging_off_in_place`. The
identity stays in `queued_roster` while its schedule is active.

5. Do not trust client-supplied `declared_ai`, boost levels or event payloads.
   Those are server-operator values.

## Event vocabulary

| Source event | Game event | Suggested handling |
| --- | --- | --- |
| `story_arc` | `cinematic` | non-intrusive cue, broadcast, sky/audio |
| `war` / `truce` | `world_state` | HUD, announcement, faction state |
| `ritual` | `ambient` | ritual marker/audio at the zone |
| `quest` | `quest` | offer to eligible players |
| `crime` / `crime_punished` | `world_event` | guard response, notice |
| `caravan_ambushed` | `world_event` | spawn ambush marker / loot |
| `caravan_arrived` | `economy` | update market stock |
| `birth` / `death` | `population` | population ledger |
| `regime_change` | `government` | law/leader display |
| `chat` | `chat` | only if the bridge accepts disclosed AI chat; delayed one tick and incident-grouped |
| `player_returning_to_base` | `player_returning_to_base` | walk the declared AI to its base, then confirm |
| `player_left` | `player_left` | despawn or sleep the declared AI entity |
| `queue_promoted` | `player_joined` | spawn a formerly queued declared AI |
| `base_upgrade_chosen` | `base_upgrade_chosen` | upgrade only the paid core/door target; validate building privilege |
| `base_expansion_chosen` | `base_expansion_chosen` | place only the paid honeycomb/outer-wall piece |
| `gear_crafted` | `craft_decided` | spawn exactly `quantity` of `item_shortname` into the AI or base storage |

New declared-AI avatars spawn at the server's vanilla beach spawn point
(`ServerMgr.FindSpawnPoint`, with `SpawnHandler.GetSpawnPoint` as fallback) when
`Spawn on beach` is enabled. The executor clears the prefab/NPC loadout and then
places the configured `Starter items` (`rock` and `torch` by default) in the AI's belt, matching a fresh Rust player.
`Starter ammo` maps ammo shortnames to quantities placed in the main inventory, so an equipped firearm can reload. Reloads consume the reserve and cap the magazine to the rounds actually removed: a seven-round reserve loads seven rounds, and an exhausted reserve dry-fires without a phantom reload.
Set the prefab to a player-derived NPC
such as the default scientist; an entity without a `PlayerInventory` is rejected
rather than spawned in the wrong biome. Operator-configured `Spawn x/y/z` is
only a legacy/custom-map fallback when beach spawning is disabled.

Killed avatars are detected through `BasePlayer.IsDead()` (or destruction) and
respawn at the beach after `Respawn seconds` (default 5), with the same starter
loadout. The respawn timer runs every second, independent of snapshot writes, so
a server-side death does not require a new snapshot before the AI returns.

When `Combat enabled` is true (the default), an avatar acquires the nearest
connected non-NPC player within `Aggro range`, remembers that target for
`Aggro memory seconds`, and moves toward it every second. `Use navmesh` sends a
`BaseNavigator` destination so terrain, walls and doorways are routed around;
`Retreat distance` backs the avatar off when a player gets too close, and
`Peek distance` sidesteps when line of sight is blocked. `Leash range` returns the
avatar home when the fight strays too far, which limits spawn camping. A prefab
without a navigator falls back to the legacy direct move.

Attacks use the equipped active item rather than a synthetic blunt hit. Melee
weapons (rock, torch) build a real `HitInfo` and call `BaseMelee.DoAttackShared`,
so weapon damage, condition wear, hit effects and sounds follow the server's
normal path. Ranged weapons call `BaseProjectile.ServerUse` after aiming the
avatar's eyes; an empty `primaryMagazine` is reloaded from `Starter ammo` when
configured, consuming the reserve and leaving an exhausted reserve empty. Partial
reserves load only the rounds available, and a zero-reserve dry-fire does not
reload or deal damage. This
keeps future guns on the real ammo, reload, durability and projectile path. The
AI remains a killable `BasePlayer` avatar.

`Require line of sight` (default true) checks the attacker-to-target eye line with
`BaseEntity.IsVisible(Ray, layerMask, distance)` over world/construction layers,
not every player entity. Results are cached per avatar for
`Line of sight cache seconds` and raycasts are throttled, so a 32+ avatar fight
does not raycast every target every second. `Guard safezones` (default true)
checks `BaseEntity.InSafeZone()` on both the attacker and target and skips
acquisition and damage while either is inside a safezone. `Guard monument zones`
(default true) tightens that check with exact `MonumentInfo.IsInBounds` volume
tests and an avatar `WorldSpaceBounds`/`TriggerSafeZone` OBB overlap test, so a
target cannot stand half inside a monument trigger and still be attacked.

Additional operator guards are opt-in/configurable: `Raid window` accepts a UTC
`HH:mm-HH:mm` window (empty means always open), `PvE only` disables AI attacks,
`Respect building privilege` skips players in a building-privilege volume,
`Block no-respawn zones` skips monument/no-respawn volumes via
`InNoRespawnZone()`, `Spawn protection seconds` protects a freshly spawned AI
from outgoing and incoming damage, and `Respect teams` prevents same-team
friendly fire. These use `BasePlayer.IsBuildingBlocked()`,
`InNoRespawnZone()`, `currentTeam` and the snapshot's `base_team_id`; validate
the exact monument volume on the target map before enabling them globally.

With `Report AI deaths` enabled, the bridge reports deaths to GENESIS:

```http
POST /v1/event
Authorization: Bearer <operator-token>
Content-Type: application/json

{"kind": "ai_died", "actor": "ai:001", "target": "human:76561198000000000",
 "server_id": "na-main", "visibility": "public", "payload": {
   "ai_id": "ai:001", "killed_by": "human:76561198000000000",
   "killer_id": 76561198000000000, "killer_name": "Raider",
   "death_cause": "combat", "weapon": "rifle.ak", "loot_items": 2,
   "damage_dealt": 34.5, "fight_duration_seconds": 6.2,
   "position": [112.5, 8.0, -44.2]}}
```

When the AI damages a human, the bridge reports `ai_damaged_human` at most once
per second with the weapon, hit damage, accumulated damage and fight duration.
When a human damages an AI, it reports `ai_damage_received` at the same rate so
GENESIS can cancel that AI's queued chat.
When the AI kills a human, `ai_killed_human` carries the victim id/name, killer
weapon, accumulated damage, assist ids, loot item count/loss and fight duration.
Set `Genesis event URL` and `Genesis event token`; they fall back to the action
acknowledgement URL/token, with the event URL derived when the acknowledgement
URL ends in `/v1/action/ack`. Death reports are also emitted from the one-second
death poll when a server death hook is unavailable, with `killed_by: "world"` if
no killer is known.

Adaptive actions carry `declared_ai: true`, the exact `costs` already deducted by
the simulation, a stable top-level `command_id` (also mirrored in the payload), and a `reason` (`defensive_core_upgrade`,
`defensive_door_upgrade`, `builder_growth`, `vengeful_grudge`,
`recent_attack_defense`, `clan_supply`, `aggressive_loadout`, `general_supply`).
The bridge must not charge the player again or execute an action when the target,
item or quantity is missing. Treat `command_id` as the idempotency key: the bridge
may receive the same paid action again after reconnecting. The starter executor
falls back to an event-derived key for older events without a command id.

`KobaGenesisAgent` exposes `Execute adaptive actions` (default false). When
enabled, it deduplicates by `command_id` (or a legacy event-key fallback), resolves the declared-AI avatar
and `base_position`, upgrades the nearest core building block, spawns the
configured expansion prefab, and stores crafted items in a nearby storage
container or drops them at the base. Core blocks and storage containers must pass
an owner check (`Executor owner id`, `Authorized base owner ids`, or explicitly
allowed unowned structures; unowned structures are disabled by default). Successful actions are written to
`Action receipt file` and reloaded on startup so snapshots cannot replay an
already-applied paid action. Door and exact honeycomb placement remain
target-build validation work; the executor never re-charges the AI's resources.

Action events are also recorded in the durable GENESIS ledger as `proposed`,
then `dispatched`, and finally `applied` or `rejected` from the bridge. Send
acknowledgements to `POST /v1/action/ack` with the command ID and result; include
`base_tier`, `crafted_items` and `placement` when known. Rejections refund the
deducted resource cost and roll back the latest matching local mutation where
safe. Unacknowledged actions expire and can become `dead_letter` entries.

`KobaGenesisAgent` sends those acknowledgements automatically when `Action
acknowledgement URL` and, for a protected service, `Action acknowledgement
token` are configured. The executor posts applied and rejected results on a
bounded worker thread; receipt persistence remains local and is not conditional
on the service being reachable.

When `KOBA_COMMAND_SECRET` is configured in the service, action events carry a
top-level `auth` envelope:

```json
{
  "version": 1,
  "issued_at": 1763150400,
  "expires_at": 1763150430,
  "nonce": "9f6c...",
  "signature": "hex-hmac"
}
```

The signature covers the command ID, server, AI, target, quantity, deducted
costs, timestamps and nonce. The bridge rejects expired, tampered or replayed
envelopes before ownership checks. Players now carry `base_owner_id`,
`base_team_id` and `base_authorized_user_ids` so the bridge can apply a
per-AI ownership policy.

## Learning and resource telemetry

The bridge can improve future decisions by reporting anonymised observations:

```http
POST /v1/event
Authorization: Bearer <operator-token>
Content-Type: application/json

{"kind": "human_joined", "actor": "human:1", "server_id": "na-main", "payload": {"display_name": "[TAG]Shadow99"}}
```

`human_joined` teaches only username formatting. Do not send an exact name unless
the bridge already has it for admission; the learner stores hashes and aggregate
weights, and generated AI names never reproduce the observed handle.

```http
{"kind": "raid_completed", "target": "ai:001", "server_id": "na-main", "payload": {
  "upgrade_order": ["wood", "stone", "metal"], "honeycomb_count": 8,
  "door_tier": "garage", "survival_duration": 640, "survived": true}}
```

```http
{"kind": "resource_gathered", "actor": "ai:001", "server_id": "na-main",
 "payload": {"resources": {"wood": 120, "stone": 60, "metal_fragments": 15}}}
```

`ai_died`, `death`, `tc_destroyed`, `base_destroyed` and `loot_stolen` remove
carried stock (death defaults to all carried resources; `loss_fraction` can
override). `ai_died`, `ai_killed_human`, `monument_contested` and `raid_outcome`
also update escort, weapon, healing and route memory by monument/island/gear tier.
`base_observed` and `raid_completed` update base-template durability. All resource
events are processed before the next tick's autonomous decision.

Events carry `visibility`; internal events should not be copied to public HUD or
chat surfaces.

## KobaCore telemetry transport

For KobaCore, GENESIS writes atomic public-event batches instead of requiring an
inbound HTTP listener on the game server:

```
output/genesis_service/kobacore-inbox/batch-00000024-<time>.json
        │
        ▼
KobaGenesisBridge.cs (Oxide, every 2 s)
        │  KobaCore.PublishLiveEvent("koba_genesis", event, payload)
        ▼
archive/ or failed/
```

Start the service with `--kobacore-inbox oxide/data/KobaGenesis/inbox` when the
bridge and service share a host. The plugin filters on `visibility == public`
again, adds `declared_ai: true`, and never publishes internal or operator-control
events. Public chat is included only after `ChatPipeline` releases it. Install and config details are in
[`plugin/KobaGenesisBridge.README.md`](../plugin/KobaGenesisBridge.README.md).

## Failure behavior

- GENESIS persists a tick before publishing; a bridge outage does not roll back
  simulation state.
- HTTP publishing has a four-second timeout. A production bridge should add an
  outbox, exponential backoff and idempotency keys around this endpoint.
- The service binds loopback by default. If exposed remotely, terminate TLS in a
  reverse proxy, keep the operator token secret and rate-limit mutations.
