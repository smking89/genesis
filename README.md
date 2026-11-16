# GENESIS

GENESIS is the internal simulation layer that combines the **AI Player
Network**, the **Genesis engine** and the **Advanced World Systems** into one
deterministic, persistent world model.

It is a simulation core, not a game client. A server adapter translates its
events into real spawns, quests, market prices, chat or cinematic cues. GENESIS
owns the decisions, state, memory and long-term consequences.

> **Internal-only tool.** GENESIS is operated by staff on loopback or a
> private management path. It has no customer accounts, public signup, billing,
> public plugin keys, or internet-facing deployment path. Do not put it behind a
> public reverse proxy.

```bash
.venv/bin/python -m koba_genesis demo --ticks 24 --players 18 --servers 4
.venv/bin/python -m koba_genesis inspect output/genesis_demo/state.json
```

The demo writes `state.json`, `telemetry.jsonl`, `report.json` and a
public-visibility event batch in `kobacore-inbox/`, then prints online population, server load,
event mix, active clans, quests and story arcs. Its deterministic incident
timeline adds a raid, war, festival, truce and counter-raid so the world systems
have something to react to. With the default unlimited servers the pool grows
to the configured boost demand (275 identities for the four defaults).

## What is implemented

| Layer | Module | Behaviour |
| --- | --- | --- |
| Network brain | `network.py` | identities, schedules, daily budgets, queueing, server scoring, migration and activity selection |
| Scheduling | `network.py` | regional local time, weekday windows, per-player deterministic jitter, daily play limits |
| Boost control | `network.py`, `config.py` | level 0–5 targets, optional integer caps, unlimited mode, seeding minimums |
| Friendship + clans | `social.py` | friendship growth/decay, rivalry, co-play overlap, connected-component clans |
| Activity + error | `social.py`, `network.py` | weighted activity selection and human-like aim/movement/building/timing/decision/navigation slips |
| Social simulation | `social.py` | profile-driven short chat, team/global channels, friendship updates |
| Genesis | `genesis.py` | personality seeds, emotion stack, memory, nightmare processing, utility decisions, emotional contagion |
| Player learning | `genesis.py` | tactic profiles, counterplay plans, companion XP and levels 1–6 |
| Adaptive learning | `learning.py` | anonymised username style, combat/route outcomes and base-durability templates |
| Resource autonomy | `autonomy.py` | gathered-resource pools, upkeep buffer, non-timed build/expansion/craft choices |
| Civilizations | `society.py` | stability, wealth, tech, regime change, laws and diplomacy |
| Economy | `society.py` | stocks, demand, prices, caravans, raids and shortage quests |
| Life cycle | `society.py` | aging, life stages, births, inheritance and legacy |
| Religion | `society.py` | rituals, piety, zealotry, tension and schism events |
| Crime + gangs | `society.py` | generation, detection, punishment, fear and stability effects |
| Story director | `society.py` | event clustering into arcs, cinematic cues and quests |
| Emotion map | `society.py` | per-zone fear/anger/grief/joy/awe, decay and neighbour diffusion |
| Culture + goals | `society.py` | cultural drift, two active goals per NPC, war/crime squads |
| Cross-server memory | `society.py` | player reputation, actions, favoured/hated NPCs and server history |
| Server adapter | `adapter.py` | declared-AI snapshot, translated world events, local JSON or HTTP transport |
| Operator service | `service.py` | authenticated tick/boost/event routes and a dependency-free HTTP server |
| KobaCore telemetry | `telemetry.py`, `plugin/KobaGenesisBridge.cs` | atomic public-event batches for `KobaCore.PublishLiveEvent` |
| Game-side avatars | `plugin/KobaGenesisAgent.cs` | declared-AI snapshot reconciliation into native NPC avatars |
| Operations dashboard | `panel.py` | staff-only Overview, Servers, Performance, Trends, AI citizens and game research |
| Cross-game research | `research.py`, `research_registry.json` | adapter status, formats, sources, blockers and promotion evidence |
| Configuration | `config.py`, `config/default_world.json` | schedules, servers, boost caps, profile ranges and chat styles |
| Persistence | `store.py` | typed JSON state, atomic writes, schema version |

## Architecture

```
GenesisEngine
├── NetworkBrain        identities, schedules, boost caps, migration, activity
│   ├── SocialGraph     friendships, rivalries, clans
│   ├── SocialSimulator chat profiles and messages
│   ├── GenesisAgent    personality, emotion, memory, decisions, learning
│   └── Learners        username style, playstyle outcomes, base durability
├── AutonomyPlanner     resource-gated base upgrades, expansion and crafting
└── SocietyEngine       civilizations, economy, religion, crime, lifecycle,
                        story, quests, emotion map, culture, goals, squads

GenesisService
├── GenesisEngine       one tick + full state snapshot
├── ServerAdapter       local JSON file or HTTP game-bridge publish
├── KobaCoreTelemetry    atomic public-event inbox batches
└── Operations dashboard  authenticated /v1/boost route and /panel page
```

Every tick returns a `TickReport` containing typed `GenesisEvent` records. The
engine keeps the latest 1,000 events in memory and the demo writes the same
events to JSONL. This is the integration seam for `KobaCore.PublishLiveEvent`:
the adapter publishes declared-AI snapshots and translated world events; internal
control identifiers stay out of game clients and server-owner panels.

## Run the service and dashboard

```bash
.venv/bin/python -m koba_genesis serve \
  --host 127.0.0.1 --port 8787 \
  --state output/genesis_service/state.json \
  --config koba_genesis/config/default_world.json
```

The command writes a generated operator access key to `<state>.token` with mode
`600` (or to `--token-file`). It never prints the key. Use `--token` to supply
one explicitly. Open `http://127.0.0.1:8787/panel`, paste the key from that file,
and use the Overview, Servers,
Performance, Trends and AI citizens views. The bottom action bar exposes
Overview, Find citizen, Add event, Publish and Profile actions.
The operator access key is required for every mutation and for state reads.
`/health` and `/panel` are reachable without a token only because the listener
is loopback; the service refuses non-loopback binds and refuses to start without
an operator token.

| Route | Auth | Purpose |
| --- | --- | --- |
| `GET /panel` | no | operations dashboard |
| `GET /health` | no | service health |
| `HEAD /panel`, `HEAD /health` | no | same headers as GET, without a body |
| `GET /v1/research/games` | yes | cross-game adapter research registry |
| `GET /v1/research/games/{id}` | yes | one research record |
| `GET /v1/servers` | yes | server rows, targets and host hardware |
| `GET /v1/state` | yes | summary, society state, hardware and recent events |
| `GET /v1/events?limit=50` | yes | telemetry events |
| `POST /v1/tick` | yes | run one world step and publish |
| `POST /v1/publish` | yes | publish the current snapshot without advancing the world |
| `POST /v1/boost` | yes | `{server_id, boost_level}` |
| `POST /v1/event` | yes | queue an external world event |
| `POST /v1/heartbeat` | yes | `{server_id, real_player_count or human_online_count, server_max_slots, fps, entity_count}` from the game bridge |
| `POST /v1/throttle` | yes | `{enabled}` soft throttle for automatic identity-pool expansion |

`--adapter http --endpoint https://bridge.example` posts the same contract to a
game-side bridge at `/v1/adapter/publish`. The default `local` adapter writes
`output/genesis_service/adapter.json`, which is useful for development and tests.
The contract contains the declared-AI snapshot (`schema_version`, servers, players,
society summary) plus translated events; it never contains a fabricated Steam ID.
The full contract, event vocabulary and bridge responsibilities are in
[`docs/koba-genesis-server-adapter.md`](docs/koba-genesis-server-adapter.md).

## Cross-game research

GENESIS ships the same read-only adapter research registry as Aiden's `/games`
surface. The dashboard's **Research** view and the authenticated API show which
targets are implemented or experimental, then list formats, sources, promotion
blockers and the next verification step. A fixture is evidence for review; the
registry never promotes an adapter automatically.

```bash
.venv/bin/python -m koba_genesis research
.venv/bin/python -m koba_genesis research --json
```

The data lives in `koba_genesis/research_registry.json` and is validated by
`research.py` on every read. See
[`docs/koba-genesis-research.md`](docs/koba-genesis-research.md).

## Internal-only posture

- `serve` accepts loopback hosts only (`127.0.0.1`, `::1`, `localhost`).
- An operator token is mandatory; empty-token servers are rejected.
- `/health` and `/panel` are intentionally unauthenticated but never exposed
  beyond loopback. Use an SSH tunnel for remote administration.
- The dashboard sends a per-response CSP nonce for its script and style
  elements, denies framing and objects, and restricts connections to `self`.
- The guest-facing path is the game bridge. This process is not a customer
  portal and must not be published through a public reverse proxy.

## KobaCore telemetry

Every service tick writes one atomic public-visibility event batch to
`output/genesis_service/kobacore-inbox` (override with `--kobacore-inbox`). The
batch is consumed by [`plugin/KobaGenesisBridge.cs`](plugin/KobaGenesisBridge.cs),
which calls `KobaCore.PublishLiveEvent("koba_genesis", event, payload)` and
archives the file. Internal events, player conversations and operator control
telemetry are excluded. The bridge marks every payload with `declared_ai: true`.
Legacy `KOBA_ETERNAL_*` and `KOBA_GENESIS_*` event names are canonicalized to
`GENESIS_*`; each batch event also lists its aliases in `event_aliases`.

```bash
.venv/bin/python -m koba_genesis serve --kobacore-inbox oxide/data/KobaGenesis/inbox
```

The bridge creates `inbox`, `archive` and `failed` directories under the Oxide
data directory. Its config also controls the KobaCore plugin name, namespace and
scan batch limit. See
[`plugin/KobaGenesisBridge.README.md`](plugin/KobaGenesisBridge.README.md).

For a starter game-side consumer that reconciles declared-AI snapshots into
native NPC avatars, see
[`plugin/KobaGenesisAgent.README.md`](plugin/KobaGenesisAgent.README.md). It is
disabled by default and does not create client accounts.

## Unlimited population and hardware warnings

`max_ai_players` is optional. Set it to `null` (the shipped default) for an
unlimited server: boost changes the population target but never rejects joins or
creates a queue. Set an integer to retain a hard online cap. When boost demand
exceeds the current identity pool, the engine generates and persists new
identities through the same name, region, profile and chat-style generators; the
default pool can grow beyond 250.

The service samples host CPU, RAM and available memory without blocking; Linux
falls back to `/proc` when `psutil` is unavailable. Heartbeats may add `fps` and
`entity_count`. `/v1/servers` and `/v1/state` expose a `hardware` object:

| State | Trigger |
| --- | --- |
| `warning` | CPU > 75%, RAM > 80%, or server FPS < 30 |
| `critical` | CPU > 90%, RAM > 90%, or server FPS < 15 |

The `/panel` Performance view renders live meters and a non-blocking warning
banner. The dashboard never refuses a manual AI-presence increase because of
hardware pressure; it tells the operator before they raise it.

## Human priority, capacity and queues

Each `ServerRecord` carries `human_online_count` (reported by the Rust server) and
an optional `server_max_slots`. Human players are never queued: admission and queue
promotion both require `human_online_count + ai_online_count < server_max_slots`
(and the optional `max_ai_players` cap, when set). AI citizens that cannot enter
remain in the server's ordered `queue` and are promoted in order as humans or AIs
leave.

When a human join pushes the combined population over capacity, the engine yields
exactly one AI per excess human. Idle and non-combat AIs are selected first. A
base-owning AI enters `returning_to_base` and emits `player_returning_to_base` with
its base coordinates; after the bridge confirms arrival, or the configurable
`return_to_base_timeout_ticks` expires, it becomes offline and emits `player_left`.
A baseless AI enters `logging_off_in_place` and emits `player_left` immediately.
The yielded identity is returned to its server queue while its schedule is active.

`/v1/state`, `/v1/servers` and `/panel` expose `active_roster` and `queued_roster`
per server, including `display_name`, `clan`, `family_name`, `faction`, `mood`,
`status` and `declared_ai`.

## Moods, families, relationships and beliefs

Each AI has a persistent `MoodState` (calm, excited, stressed, angry, vengeful,
grieving, generous) that shifts on raids, deaths, festivals, trade, rituals and
grudges. Mood changes activity weighting and chat tone.

Families are persistent groups with a shared surname and home zone. Family members
share base/zone context, are scored toward the same server, and receive shared
grudges and grieving or vengeful mood cascades. Social edges carry typed statuses
(`friend`, `best_friend`, `family`, `ally`, `trade_partner`, `rival`,
`blood_enemy`) and public social events are emitted for alliance, rivalry and
vendetta shifts.

`config/default_world.json` defines four belief systems and island factions:
Aethelgard stewardship, Cryos orbital science, Solaris temple mysticism and
Obsidian industrial deterrence. Faction membership affects server preference,
trust or distrust of server tags and the lore topics available to chat.

Offenses received through `POST /v1/event` are stored per AI citizen as persistent
grudges with severity, incident count and last-tick decay. Family and clan members
inherit a share of the grudge; an online target on the same server can trigger a
revenge activity choice and a public grudge callout.

## Adaptive learning from the live server

The bridge can teach the simulation without handing it real identities. Three
persistent learners live on `NetworkBrain` and survive save/load:

- `UsernameLearner` records aggregate prefix, suffix, number, capitalisation,
  length and word-count weights from `human_joined` display names. It stores only
  hashes of seen names and never returns an exact observed handle. New identities
  created by the dynamic pool are generated from those weights, so AI handles blend
  with the server's naming conventions without copying a real player.
- `PlaystyleMemory` records `ai_died`, `ai_killed_human`, `monument_contested` and
  `raid_outcome` by monument, island and gear tier, including group size, weapon,
  healing ratio and farming route. It reports escort demand, preferred weapon,
  healing ratio and the route with the best survival rate. A solo raider with a
  poor record is switched to farming until support is available.
- `BuildLearner` accepts `base_observed` and `raid_completed` telemetry with
  upgrade order, honeycomb count, door tier and survival duration. Templates are
  scored by observed durability, and a builder with raid evidence follows the
  best-performing upgrade sequence instead of a fixed order.

The `/panel` Trends view shows observed username samples, encounter count and the
current best base sequence. The same summary is available in `/v1/servers`,
`/v1/state` and `engine.learning_summary()`.

## Resource-owned base and gear decisions

`POST /v1/event` also accepts bridge resource telemetry: `resource_gathered` (or
`gathered`/`looted`/`loot`) adds `wood`, `stone`, `metal_fragments`, `hqm`,
`scrap` and `sulfur` to an AI or its clan pool; `ai_died`/`death`, `tc_destroyed`
and `base_destroyed` remove carried stock. There are no timed upgrades or crafts.
On each tick `AutonomyPlanner` checks the affordable action after reserving the
configured `upkeep_buffer`, then chooses one action based on mood, grudges,
builder traits and online clan/family support:

- defensive moods and active grudges upgrade core pieces or doors (twig → wood →
  stone → metal → armored) and, after a recent attack, metal garage doors first;
- builder traits and larger online groups expand rooms, honeycomb or outer walls;
- aggressive or vengeful AIs craft raid explosives/weapons/ammo, while stressed
  or recently attacked AIs craft doors, turrets and medical supplies.

`crafting_recipes` maps Rust item shortnames to costs, category and `max_batch`.
Quantity is limited by the post-upkeep pool, the recipe batch cap, online support,
and the target's base tier for revenge crafting. The exact cost is deducted before
the event is emitted. A learned upgrade sequence that skips tiers is charged for
the entire path, and `base_upgrade_chosen` includes that `upgrade_path`; no tier
jump can underpay. Base events are `base_upgrade_chosen` and
`base_expansion_chosen`; crafts are `gear_crafted` internally and are translated
to the bridge's public `craft_decided` event with `ai_id`, `item_shortname`,
`quantity`, `costs`, `reason` and a stable `command_id`. The bridge must execute
only the paid action;
`KobaGenesisAgent` has an opt-in adaptive-action executor for that purpose, with
owner checks and a durable action-receipt file for replay safety.

The service exposes a soft throttle at `POST /v1/throttle` (labelled "Pause auto
growth" in `/panel`). When enabled, automatic pool expansion pauses and
`/v1/tick` returns a warning; manual AI-presence changes remain available.

## Configuration

Operator settings live in `koba_genesis/config/default_world.json`: schedule
windows, servers, boost-level targets and optional caps, player-name/region pools,
profile ranges, chat styles, `crafting_recipes`, `upkeep_buffer` and
`show_ai_tag`. `show_ai_tag` is false by default: public bridge chat is unprefixed,
while the avatar remains declared AI in the snapshot, roster and telemetry. Set it
to true only when the server's AI-label policy requires the prefix. Pass
`--config path/to/world.json` to the demo, inspect or serve command. Invalid
schedules, duplicate server ids, out-of-range boost levels, malformed ranges and
recipe costs fail at startup rather than halfway through a simulation.

## Safety and presence boundary

GENESIS does **not** generate fake SteamID64 values, impersonate human accounts,
or hide that an entity is AI. `AIPlayerIdentity.declared_ai` is always true and
`platform_account_id` is only populated by an authorised presence adapter. The
simulation can model population, schedules and behaviour without deceiving a
platform or its players; a production adapter must use whatever bot/AI disclosure
the game platform permits.

The package also contains no credentials, tokens or hidden control endpoints.
`store.py` persists simulation state only.

## Determinism

All choices derive from the configured seed plus stable ids:

- schedules use a per-player/day random offset;
- migration ties break by server id;
- activity, errors, crimes, rituals, births and caravans use named RNG streams;
- the same seed and same event stream produce the same state.

This makes replays, regression tests and incident investigation possible.

## Tests

```bash
.venv/bin/python -m pytest -q tests/test_koba_genesis.py tests/test_koba_hardening.py \
  tests/test_koba_genesis_mobile.py
.venv/bin/python -m pytest -q tests/test_koba_genesis_browser_mobile.py  # Chromium
```

The suite covers scheduling, optional caps, dynamic pool expansion, deterministic migration, friendship and
clans, human-priority capacity and queues, base/in-place AI departures, moods,
families, typed relationships, grudges and factions/beliefs, username-style
generation, playstyle/route adaptation, build-sequence learning, resource gating
and deduction, mood/grudge build paths, craft quantities/upkeep, soft throttle,
error/social behaviour, Genesis decisions and nightmares, economy,
religion, crime, lifecycle, story/quests, cross-server memory, persistence, JSON
configuration, the adapter contract, HTTP/local adapters, KobaCore batches, the HTTP service, the
strengthened demo and the boost panel.

See [`docs/koba-genesis-code-review.md`](docs/koba-genesis-code-review.md) for
the code-review findings and residual risks.

## Hardening layer

The `actions`, `authorization`, `signing`, `construction`, `conformance`,
`migrations` and `scale` modules add a durable action lifecycle, fail-closed
owner/team policy, HMAC command envelopes, a pure construction-plan generator,
versioned contract checks and retention/lease helpers. The service exposes
`/v1/actions`, `/v1/action/ack` and `/metrics`; set `KOBA_COMMAND_SECRET` to sign
action envelopes. See [`docs/koba-genesis-operations.md`](docs/koba-genesis-operations.md)
for the bridge acknowledgement and staging-verification workflow.

## Deliberate next adapters

The simulation and its transport are ready for, but do not pretend to include:

1. A production game-side bridge with navmesh movement, combat, inventory and the
   `base_upgrade_chosen`/`base_expansion_chosen`/`craft_decided` executors.
2. An authorised presence adapter for a platform that permits AI accounts.
3. An LLM or authored dialogue adapter behind the existing `SocialSimulator`.

The transports must stay outside the simulation core so the rules remain testable
without a live server.
