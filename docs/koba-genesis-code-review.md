# GENESIS — code review

Reviewed the new `koba_genesis/` package, its JSON configuration, adapter, HTTP
service, boost panel and focused tests.

## Latest pass

- Generated operator tokens are written to `<state>.token` with mode `600` and
  are never printed. Explicit `--token` values are not written to disk.
- `HEAD` is supported on every `GET` route; the handler sends the same headers
  and `Content-Length` without writing a response body.
- `/favicon.ico` now returns `204` instead of a token challenge, so the browser
  console stays clean on the unauthenticated panel.
- Legacy `KOBA_ETERNAL_*` and `KOBA_GENESIS_*` event names are aliased to
  `GENESIS_*`; batches expose the alternatives in `event_aliases` and the
  KobaCore bridge canonicalizes legacy names before publishing.
- Added a real Chromium mobile test at 390px and 320px, plus static mobile and
  CSP contract tests.
- Removed the obsolete public SaaS concept and the stale copied workspace under
  `output/genesis-followups`.
- Residual: `/panel` and `/health` are unauthenticated by design but loopback
  only; the generated token file and `KOBA_COMMAND_SECRET` still need host-level
  protection. The C# bridge was source-reviewed but not compiled in this
  environment because `dotnet` is unavailable.

## Findings and fixes

### P1 — Operator routes had no mutation boundary

The first service draft exposed boost changes directly. The service now requires
an operator token for every mutation **and** state read (`/v1/boost`, `/v1/tick`,
`/v1/event`, `/v1/heartbeat`, `/v1/servers`, `/v1/state`, `/v1/events`). `/health`
and `/panel` remain unauthenticated but are loopback-only, and `/panel` contains
no state until a token is entered. `serve` writes a generated token to a private
`<state>.token` file and never prints it.

### P1 — A bridge outage could roll back a completed world tick

`GenesisService.tick()` originally published to the adapter before saving state.
A failed HTTP bridge would therefore leave the engine advanced but unpersisted.
State is now saved before the network hop, and adapter failures map to HTTP 502
without losing the tick.

### P1 — Configuration was code

Schedules, servers, boost caps, names, regions, profile ranges and chat styles
now live in `config/default_world.json` and are validated by `config.py`.
Malformed windows, duplicate server ids, out-of-range boost levels and invalid
ranges fail before seeding. The active config is persisted with the state so a
custom boost table survives `inspect`/`serve` reloads.

### P1 — Internal telemetry was reachable by the game bridge

The adapter now receives only `visibility == "public"` events. Connect/disconnect,
internal schedule state, aim-error records and other operator telemetry stay in the
local state/telemetry stream and are not published to game clients.

### P1 — Presence boundary

The adapter snapshot explicitly carries `declared_ai: true`. It never invents a
SteamID64 or presents an AI as a human account. `platform_account_id` is only
forwarded when an authorised adapter populated it. This is an intentional
departure from the original spec and must remain explicit in any game-side bridge.

### P2 — Persisted integer keys reloaded as strings

The generic JSON codec converted dictionary keys to strings but did not coerce
them back to their declared `int` type. Boost tables and other integer-keyed maps
still worked because lookups used parsed integers, but a reloaded config no longer
equalled the original. `from_value()` now restores `str`, `int`, `float` and `bool`
keys and values from their type hints.

### P2 — Concurrent reads could see a half-updated snapshot

`server_rows()`, `state()` and `events()` now take the same service lock as
`tick()` and `apply_boost()`. The HTTP panel therefore cannot mix pre-tick and
post-tick server counts.

### P2 — HTTP error handling stopped at validation errors

Adapter failures now return 502 instead of an unhandled connection drop.
Malformed JSON, invalid `Content-Length`, unknown server ids and non-integer boost
levels return 400.

### P2 — Schedule weekdays used UTC instead of player-local date

`schedule_offset()` now derives the weekday and date from the player’s regional
local time. This matters at midnight boundaries for NA/EU/ASIA schedules.

### P2 — Panel rendering used string-built HTML

Server names are inserted with `textContent` in generated DOM nodes, not
`innerHTML`. The token lives in `sessionStorage` and is sent as an Authorization
header rather than a cookie, so ordinary CSRF does not apply.

### P3 — Queueing can exceed the online cap by design

`max_ai_players` is a hard **online** cap. Offline players may queue at a
high-priority server; queue slots are visible but do not consume an online slot.
Lowering a cap below the current online count warns and drains on the next tick
instead of disconnecting players mid-session.

### P3 — Graphs are linear scans

Friendship, clan and event collections use small linear scans. This is deliberate
for the current ceiling of 250 seeded players. Before thousands of identities,
move friendship edges to an indexed store and batch event publication.

### P3 — HTTP adapter is intentionally simple

It has a four-second timeout and no retry/backoff/TLS termination. Run the
service behind a local reverse proxy if it leaves loopback, and add an outbox with
exponential backoff before production multi-server use.

### P3 — No game-side entity bridge yet

The adapter publishes a declared-AI snapshot and translated events. Turning those
into actual spawned/moving NPCs, quests, prices and chat remains a game-side
adapter. That boundary is intentional: the simulation stays testable without a
live server.

## Verification

```bash
.venv/bin/python -m pytest -q tests/test_koba_genesis.py
.venv/bin/python -m ruff check koba_genesis tests/test_koba_genesis.py
```

Covered: JSON config validation, boost caps, deterministic ticks, schedules,
adapter snapshots and translation, token auth, direct service boost, real HTTP
routes, heartbeat, panel content, persistence, society systems and Genesis
decisions.

Manual smoke test: `serve --once` produced state and adapter JSON; HTTP `/health`,
authenticated `/v1/servers`, `/v1/tick`, `/v1/boost` and `/panel` all answered.

## Second pass — demo, telemetry bridge and review fixes

### P1 — Demo incidents landed on the wrong tick

The old loop checked `engine.tick_number == 3` *before* calling `tick()`, so the
tick-3 raid was injected into tick 4 with a tick-3 payload, and the tick-5 war
followed one tick late. The demo now computes `next_tick = tick_number + 1` and
looks up the scenario before advancing. A regression test asserts the war and
festival events carry ticks 5 and 8.

### P1 — Operator incidents were invisible to telemetry

`SocietyEngine.tick()` applied an external event's zone emotion but only emitted
a war event. Raids, festivals and truces therefore changed state without entering
the telemetry stream. External events are now echoed as typed events, and a truce
actually changes the diplomatic relation. This was required for the demo and for
any KobaCore consumer.

### P1 — KobaCore transport needed a safe hand-off

Added `KobaCoreTelemetrySink` and `plugin/KobaGenesisBridge.cs`. The sink writes
one atomic batch (`.tmp` then rename), filters on `visibility == "public"`, caps
public-visibility events and retains the newest 200 batches when the bridge is offline. The
Oxide bridge re-checks `schema_version`, `source` and public visibility, calls
`KobaCore.PublishLiveEvent("koba_genesis", event, payload)`, adds
`declared_ai: true`, and moves batches to `archive/` or `failed/`. Malformed
batches are quarantined rather than retried forever.

### P2 — Demo was only a counter printer

`demo` now seeds an established three-person friend group so the clan layer is
visible, runs a deterministic incident timeline, and writes `report.json` with
server load, event mix, clans, story arcs, quests and the KobaCore receipt. The
terminal output prints server load, event mix, active arcs and quests.

### P2 — KobaCore was a side channel with no failure isolation

A telemetry-volume failure no longer fails an otherwise successful game-bridge
publish. Telemetry is written before the primary adapter hop, and
`GenesisService` records `last_telemetry_error`, exposes it on `/health` and
`/v1/state`, and leaves the primary adapter receipt intact. The same persistence
rule was applied to `/v1/heartbeat`: real-player counts are saved before the
adapter publish so a bridge outage cannot lose them.

### P3 — File transport has operational limits

- The bridge requires a shared filesystem (or a copy step) between the GENESIS
  service and the Rust server; it is not a remote authenticated API.
- Batch filenames and timestamps are intentionally not deterministic even though
  simulation state is deterministic.
- The bridge is stub-compiled against `plugin/compile/Stubs.cs`, not against a live
  Rust/Oxide/KobaCore assembly set. `scripts/compile_galactic_real.sh` can check the
  real API surface for the Galactic plugins; the same check is still required for
  this bridge.
- Retention deletes the oldest unprocessed batches once 200 are queued, bounding
  disk growth at the cost of losing stale telemetry.

### Verification for the second pass

```bash
.venv/bin/python -m pytest -q tests/test_koba_genesis.py
.venv/bin/python -m ruff check koba_genesis tests/test_koba_genesis.py
DOTNET_CLI_TELEMETRY_OPTOUT=1 dotnet build plugin/compile/KobaGenesisBridge.Stubs.csproj --nologo
```

The demo test asserts the incident ticks, report artifacts, KobaCore batch and
public-only envelope; the service test asserts the telemetry receipt and bounded
inbox. The C# bridge passed the stub build with zero warnings.

## Third pass — unlimited population, dynamic pools and hardware warnings

### P1 — A null cap could be silently converted back into a hard cap

`ServerRecord.from_boost()` always wrote the boost range's maximum into
`max_ai_players`. Even after JSON accepted `null`, changing boost would recreate
a hard cap. `max_ai_players` is now `int | None`, `from_boost()` takes the cap
explicitly, and `apply_boost()` preserves it. Config validation accepts `null`
and rejects negative integers. `default_world.json` now uses `null` for all four
servers while retaining optional integer-cap support.

### P1 — The 250-identity ceiling was enforced in two places

The demo seed clamped `players` to 250, and there was no runtime generator. The
seed clamp is gone, and `GenesisEngine.ensure_pool()` creates identities through
the same name, region, profile and chat-style generator used at startup. It is
called at the start of every tick, persists through the existing state codec,
and uses boost demand from either the optional cap or the configured boost
target. A regression test expands 251 identities to 300 and reloads them.

### P2 — Friend and clan lookups were linear at scale

`SocialGraph.friends_of()` and `strength()` now use a maintained adjacency index
plus a friendship lookup index. Internal `_friend_index` and `_adjacency` fields
are skipped by the persistence codec, so they are rebuilt from the durable
friendship records on load rather than duplicated in state JSON.

### P2 — Unlimited mode still queued when every server was capped

Network admission now checks `max_ai_players is not None`; a `null` server is
always a candidate, while an integer cap of `0` correctly rejects admission.
Unlimited servers never enter the queue path, and boost only changes their
population target and load-balancing score.

### P2 — Hardware warnings lacked an operator surface

Added `hardware.py` with `psutil` sampling and a Linux `/proc` fallback. CPU,
RAM, available GB and aggregate server FPS/entity count are returned from
`/v1/servers` and `/v1/state`. The panel renders live meters and a banner with
the documented thresholds: warning at CPU > 75%, RAM > 80%, FPS < 30; critical
at CPU > 90%, RAM > 90%, FPS < 15. Host warnings never block `/v1/boost`.

### P3 — Operational limits that remain deliberate

- Host CPU sampling is local to the Python service host, not every Rust host.
  FPS/entity metrics are optional and must be reported by each bridge heartbeat.
- The first `/proc` CPU sample is `0%` because it has no previous counter; the
  next sample is accurate. `psutil`, when installed, avoids that warm-up.
- Dynamic generation is unbounded by design. The requested safety mechanism is an
  operator warning, not a hard population ceiling; a future soft throttle can
  pause automatic growth during `critical` without blocking manual overrides.
- Telemetry is capped at 1,000 events, so the demo's report tracks all tick event
  counts instead of relying on the truncated telemetry list.

### P2 — The game-side bridge was only a telemetry forwarder

Added `plugin/KobaGenesisAgent.cs`, a separate starter bridge that reads the
atomic local adapter snapshot, reconciles declared-AI players into native NPC
avatars on one configured server, moves them within a spawn radius, and
broadcasts public chat events with an `[AI]` prefix. It is disabled by default,
does not create Steam accounts, and is stub-compiled only; navmesh movement,
combat, inventory and live Oxide/Rust validation remain follow-ups.

### P2 — The HTTP adapter was only exercised indirectly

Added a loopback capture server test that verifies `HttpServerAdapter` posts to
`/v1/adapter/publish`, sends `Bearer` auth, and preserves the schema/snapshot.
The operator service remains a dependency-free local HTTP server; the panel was
also loaded in a browser against the real service, boost applied from the UI, and
the critical banner/meters rendered from an injected hardware payload.

### Verification for the third pass

```bash
.venv/bin/python -m pytest -q tests/test_koba_genesis.py
.venv/bin/python -m ruff check koba_genesis tests/test_koba_genesis.py
```

Covered: null caps, unlimited no-queue admission, optional integer caps, 251→300
identity expansion and reload, friend lookups, and all six hardware threshold
edges plus a live host sample. The HTTP service test also checks hardware on
`/v1/servers`, FPS/entity heartbeat fields, and the panel warning markup; the
adapter test covers the outbound HTTP contract and token.

## Fourth pass — living society and human-priority capacity

### P1 — Human joins must outrank queued AI citizens

Server admission and queue promotion now share one combined check:
`human_online_count + ai_online_count < server_max_slots`, with the optional
`max_ai_players` cap still applied. Heartbeats and `human_joined` events update
the human count and immediately yield one AI per excess human, preferring idle
and non-combat citizens. Yielded base owners enter `returning_to_base`; baseless
citizens enter `logging_off_in_place`. Both remain queued while scheduled and
become `OFFLINE` after bridge confirmation or the configured timeout.

### P2 — The queue duplicated state in three places

`ServerRecord.queue` is now the single ordered queue. `promote_queue()` accepts
an AI that has completed a graceful departure but is still waiting, removes it
from the queue on admission, and emits `queue_promoted`. The adapter's queued
roster reads the server queue rather than guessing from status alone.

### P2 — Social state was too shallow to drive chat and revenge

Added persistent `MoodState`, `Family`, typed relationships and configured
belief/faction definitions. Moods shift on raids, deaths, festivals, trade and
rituals and feed activity weighting and chat tone. Families share surnames, home
zones, mood cascades and grudges. Offenses create per-AI grudges against AI or
human IDs, with severity, incidents, decay and family/clan propagation.

### P2 — The bridge could not see human-priority rosters or departures

`/v1/servers`, `/v1/state` and the panel now expose server-level
`active_roster`/`queued_roster` with `display_name`, clan, family, faction, mood,
status and `declared_ai`. Translated bridge events include the same public traits
and the `player_returning_to_base` / `player_left` / `queue_promoted` vocabulary.

### Verification for the fourth pass

```bash
.venv/bin/python -m pytest -q
.venv/bin/python -m ruff check koba_genesis tests/test_koba_genesis.py
.venv/bin/python -m koba_genesis demo --ticks 24 --players 18 --servers 4
```

Covered by `tests/test_koba_genesis.py`: human priority and queue preemption,
1-for-1 yields, idle-first selection, base-return timeout and offline transition,
baseless in-place logout, queue entry at combined capacity, queue promotion after
human disconnect, active/queued rosters, human and family grudges, typed
relationship shifts, mood changes, and faction/belief validation.

## Fifth pass — adaptive learning and resource-owned autonomy

### P1 — Learning must not become a name or identity store

`UsernameLearner` keeps aggregate formatting weights (prefix, suffix, number
placement, case, length and word count) plus hashes of observed names. It never
stores a raw display name or SteamID and refuses a generated handle whose hash or
case-folded spelling was observed. The bridge still reports names only on
`human_joined`; no platform identifier is copied into the simulation. A generated
name is a fresh stylistic candidate, not a claim to a real player's identity.

### P1 — Upgrades and crafts must be paid for before they are announced

`AutonomyPlanner` has no time-based upgrade path. It first subtracts the configured
`upkeep_buffer`, checks the recipe/base cost against the post-upkeep pool, and only
then calls the atomic `NetworkBrain.spend_resources()`. If the pool or clan storage
cannot cover the full `unit_cost * quantity`, no action and no event are emitted.
State (tier, door, honeycomb, inventory, last-decision tick) changes only after a
successful deduction, so a bridge cannot execute an unpaid command.

### P1 — Resource telemetry had to be part of the state transition

`resource_gathered` and its aliases add to the AI or clan pool; `ai_died`, `death`,
`tc_destroyed`, `base_destroyed` and `loot_stolen` remove carried stock. These
events are processed immediately by the operator route, saved with the engine, and
then published, rather than waiting for the next tick. A lost event therefore does
not silently reappear as a paid base upgrade later.

### P2 — Two event names are needed at two boundaries

Internally the planner emits `gear_crafted` so the action is explicit. The adapter
maps it to the bridge's public `craft_decided` event with `ai_id`,
`item_shortname`, `quantity`, total `costs`, unit costs and reason; the translation
also marks adaptive action events `declared_ai: true`. Base commands remain
`base_upgrade_chosen` and `base_expansion_chosen` with `target_piece`, target,
costs and reason. This keeps one execution vocabulary for the Rust bridge without
losing the settled/craft terminology.

### P2 — Raid telemetry is observational, not self-authenticating

`BuildLearner` scores templates by survival duration, survival outcome, honeycomb
count and door tier. A malicious bridge could inflate a template's score; the
simulation therefore treats it as advisory ordering and still caps every action by
the AI's real resources. Operators should reject implausible durations and
duplicate raid ids at the bridge boundary. The same caveat applies to
`PlaystyleMemory`: outcomes are only as trustworthy as the server telemetry.

### P2 — Soft throttle pauses growth, not manual control

The soft throttle is stored on the engine and exposed through `POST /v1/throttle`
and the panel. It pauses only `ensure_pool()` and makes `/v1/tick` return
`soft throttle enabled: automatic pool expansion is paused`. An operator can still
raise a manual boost; the next tick warns but does not create identities until the
throttle is cleared. The setting is persisted with the world state.

### P3 — The bridge still owns execution and inventory truth

This finding was addressed in the seventh pass: `KobaGenesisAgent.cs` now has an
opt-in adaptive-action executor. It still needs target-server validation for
building privilege, door/honeycomb placement and inventory insertion before
production use.

### Verification for the fifth pass

```bash
.venv/bin/python -m pytest -q tests/test_koba_genesis.py
.venv/bin/python -m ruff check koba_genesis tests/test_koba_genesis.py
.venv/bin/python -m pytest -q
.venv/bin/python -m koba_genesis demo --ticks 24 --players 18 --servers 4 --out output/genesis_demo
```

New coverage: anonymised username generation and exact-name rejection; solo-death
escort demand and route/weapon selection; build-sequence preference and builder
shift; insufficient-resource rejection, exact deduction and target payloads;
vengeful-versus-stressed build paths; craft quantity scaling, upkeep gating and
clan support; `gear_crafted` → `craft_decided` translation; bridge resource gain
and death loss; base telemetry into the learning summary; and the soft-throttle
warning with zero automatic pool expansion.

### Follow-up ideas

1. **Wipe-scoped learning:** keep lifetime style weights but decay combat/build
   evidence at wipe boundaries so a changed meta can overtake old raid templates.
2. **Confidence-aware advice:** require several monument/template samples before
   overriding default activity or upgrade order, and show sample counts in the
   panel rather than only the chosen sequence.
3. **Base fingerprints:** hash the real building/TC layout reported by the bridge
   instead of trusting a client-supplied template id; group equivalent layouts so
   durability scores aggregate across players.
4. **Crafting executor with idempotency:** add a command id to `gear_crafted` and
   `base_*_chosen`, keep an outbox on the Rust side, and confirm inventory insertion
   before acknowledging the event.
5. **Clan ledger views:** expose per-clan resource balances, reserved upkeep and
   recent paid actions in `/v1/state` so operators can audit a supplier's spending.
6. **Learned name safety review:** periodically compare generated handles against
   the server's current roster and reject near-duplicates, not just exact hashes.

## Sixth pass — show_ai_tag and bridge polish

### P2 — Public-chat labelling is now an explicit operator choice

`show_ai_tag` is a top-level world setting and defaults to `false`. The adapter
snapshot carries it, the panel displays the active mode, and the `/v1/servers`
response exposes it. `KobaGenesisAgent` reads its own `show_ai_tag` setting: true
prepends `Chat prefix`, false broadcasts the message with no prefix. The identity
is still marked `declared_ai: true` in the snapshot, roster and telemetry, so
hiding the chat prefix does not hide AI disclosure from operators or consumers.

### P2 — Default recipe costs had drifted from the JSON

`DEFAULT_RECIPES` still charged wood for `rifle.ak` and `smg.thompson` after the
shipped JSON moved those weapons to scrap. The in-code defaults now match the JSON,
so a `GenesisConfig()` constructed without a file behaves like the shipped world.

### P2 — Queue, family and human-grudge paths remain covered

FIFO queue promotion remains ordered by `ServerRecord.queue`; family membership
feeds shared surnames, home zones, mood cascades, grudge inheritance and craft
batch scaling; specific human grudges are keyed by `Grudge.target_kind == "human"`
and `target_id`, never by display name. The existing focused tests continue to
exercise these paths. No new identity or display-name storage was introduced for
the human-grudge or name-learning changes.

### Verification for the sixth pass

```bash
.venv/bin/python -m pytest -q tests/test_koba_genesis.py
.venv/bin/python -m ruff check koba_genesis tests/test_koba_genesis.py
node --check /tmp/koba_panel.js
```

The focused suite now checks the off-by-default setting, a custom true value,
snapshot exposure, service/panel exposure, and the C# conditional prefix. The
panel JavaScript is extracted from `render_panel()` and syntax-checked. C# was
checked through source assertions; the stub project was not run because the .NET
SDK is not installed. Real Oxide/Rust assembly compilation and a live-server
ingestion test remain the deployment gate.

### Remaining deployment follow-ups

1. **Prometheus / multi-host hardware:** `hardware.py` currently samples only the
   Python service host. Add per-server heartbeat gauges and a Prometheus scrape
   endpoint, or aggregate host metrics from each bridge, before claiming cluster
   capacity from one process sample.
2. **Oxide/Rust compile and live ingestion:** build `KobaGenesisAgent.cs` against
   the target server's real Oxide/Rust assemblies and run a staging server that
   exercises spawn, public chat, action-event receipt, reconnect and despawn.
3. **Large-pool load test:** expand beyond the current 300-identity test and add
   retention/compaction controls for telemetry, event history and saved identities.
4. **Bridge action executor hardening:** extend the new C# executor with
   target-server team/TC construction-privilege checks, door/honeycomb handling
   and inventory-confirmation acknowledgements. Persistent owner checks and
   receipt-backed idempotency are now in place; the Python side remains the
   resource ledger and the C# path is opt-in.
5. **Public chat surface:** keep the existing public-only chat translation and
   ensure the KobaCore sink continues to reject `visibility: internal` messages
   while the game bridge broadcasts only `declared_ai` public chat.

## Seventh pass — tier-jump charging and bridge execution

### P1 — Learned upgrade sequences could undercharge a skipped tier jump

`BuildLearner` may recommend an upgrade order that skips intermediate pieces (for
example, `twig` straight to `metal`). `AutonomyPlanner` previously charged only
`BASE_CORE_COSTS[current]`, so a jump received a later target for the price of the
first step. Core actions now compute the full path, sum every skipped tier's cost,
emit `upgrade_path`, and append every completed tier to
`state.base_upgrade_order`. A jump from twig to metal therefore costs
`twig -> wood -> stone -> metal`, and the action is rejected if any part of that
path is unaffordable. The focused regression test asserts both the full cost and
the no-action result when one resource is short.

### P1 — The C# bridge had no action execution path

`KobaGenesisAgent` now consumes public `base_upgrade_chosen`,
`base_expansion_chosen`, `craft_decided` and legacy `gear_crafted` events when
`Execute adaptive actions` is enabled. It uses the event command id (with a
tick/kind/AI/target/quantity fallback) and durable receipts for deduplication,
resolves the AI avatar and `base_position`, checks structure ownership, upgrades the
nearest building block for core targets, spawns the configured expansion prefab,
and inserts crafted items into a nearby storage container or drops them at the
base. Missing avatars, unsupported door targets, unknown items and zero quantities
are rejected with a warning. The Python side remains the sole resource ledger, so
the bridge never charges twice.

### P2 — Executor safety and target-server differences

The executor defaults to disabled and is conservative. Door upgrades, honeycomb
geometry and exact construction privilege checks still need validation against
the target Rust/Oxide build; nearest-block resolution is deliberately bounded by
`Max action distance`. The stub project was not compiled here because the .NET
SDK is unavailable, so the C# API surface remains a deployment gate.

### Verification for the seventh pass

```bash
.venv/bin/python -m pytest -q tests/test_koba_genesis.py
.venv/bin/python -m ruff check koba_genesis tests/test_koba_genesis.py
node --check /tmp/koba_panel.js
```

The new test covers a `twig -> metal` learned jump, full path cost, rejected
underfunded jump, `upgrade_path` telemetry, state upgrade order and event payload.
The C# source assertions cover the executor entry point, action vocabulary and
base-upgrade method. No live Rust server was available for an end-to-end test.

### Follow-up ideas for the executor

1. Require a stable `command_id` on externally-created action events too, and add
   outbox rotation/compaction so receipt history cannot grow without bound.
2. Resolve doors and honeycomb by prefab/grade metadata instead of the nearest
   generic building block; reject targets outside the AI's base privilege.
3. Return an explicit `craft_applied` / `base_upgrade_applied` receipt to GENESIS,
   then reconcile expected inventory and tier against the authoritative server.
4. Add a dry-run mode that logs paid actions without mutating the world, useful for
   staging and for validating event payloads before enabling the executor.
5. Add Prometheus counters for executed, rejected, duplicate and dropped actions,
   plus a multi-host hardware scrape, so bridge health is visible away from the
   Python service host.

## Eighth pass — executor ownership and durable receipts

### P1 — The executor could mutate a nearby player's structure

Nearest-block resolution alone was unsafe: an AI near another player's base could
upgrade that player's wall. Core blocks and storage containers now pass
`IsAuthorizedOwner` before mutation. An entity is allowed only when its `OwnerID`
matches `Executor owner id`, appears in `Authorized base owner ids`, or is unowned
while `Allow unowned structures` is explicitly enabled. That setting defaults to
false, so an unconfigured executor rejects all structures. Expansion also checks the nearest anchor
block and refuses an unauthorized anchor or a missing anchor when unowned
structures are disallowed. A rejected ownership check emits a warning and a
receipt with `applied: false`; it does not mutate or charge anything.

### P1 — Session-only dedupe could replay paid actions after restart

Successful actions are appended as JSONL to `Action receipt file` under the Oxide
data directory. Startup reads the receipt file and repopulates the idempotency set
from applied entries, so replaying the same snapshot cannot upgrade or craft the
same action twice. Failed receipts are recorded for operators but are not added to
the applied set, allowing a transient failure to retry on a later snapshot.

### P2 — Ownership and receipt limits

The current check is ownership-ID based, not a full team/TC privilege decision.
A production deployment must also validate building privilege, cupboard
authorization, entity ownership transfer and whether the selected block is the
intended core/door. Receipts use synchronous append; a high-volume server should
move them to an async outbox with stable command ids supplied by GENESIS.

### Verification for the eighth pass

```bash
.venv/bin/python -m pytest -q tests/test_koba_genesis.py
.venv/bin/python -m ruff check koba_genesis tests/test_koba_genesis.py
node --check /tmp/koba_panel.js
```

The source assertions cover ownership configuration, `OwnerID` checks, receipt
loading/writes and command-ID handling. The Python tests cover an internal action
ID through its adapter translation and receipt-key fallback. C# could not be
compiled or run on a target Rust server in this environment; the stub project
requires the .NET SDK and real Oxide/Rust assemblies.

### Brainstorm follow-ups after hardening

1. Add TC/team authorization checks and a server-configured owner map per AI base,
   instead of relying only on `OwnerID` allow-lists.
2. Use the new `command_id` on externally-created action events and add bounded
   receipt rotation plus an audit query surface.
3. Add a dry-run mode and structured action metrics (`applied`, `rejected_owner`,
   `rejected_target`, `replayed`) for staging and Prometheus.
4. Support door/honeycomb prefab mapping and verify inventory insertion with an
   acknowledgement event back to GENESIS.

## Ninth pass — fail-closed ownership, command IDs and static compile review

### P1 — Ownership was allow-by-default for unowned structures

`Allow unowned structures` now defaults to false. With the default empty owner
allow-list, the executor rejects every core block, storage container and expansion
anchor until an operator explicitly configures `Executor owner id`, an authorized
owner id, or opts into unowned structures. This is fail-closed: a missing or
partial configuration cannot mutate the world.

### P1 — Tick-derived action keys were not portable across events

GENESIS now emits a stable top-level `command_id` on resource actions, mirrored in
the payload. It is derived from server, tick, AI id, action kind, target and
quantity, so repeated snapshots of the same paid action produce the same value.
The adapter preserves it through `craft_decided` translation. The C# executor uses
it as the receipt key and falls back to the legacy tick/kind/AI/target/quantity
key only when an older event has no command id.

### Static compile review

The C# source and stub project were reviewed against the local Rust server
assemblies and a .NET 8 build. The executor's use of `OwnerID`,
`BuildingBlock.SetGrade`/`UpdateGrade`, `ItemContainer.GiveItem`,
`ItemManager.CreateByName`, `BaseNetworkable.serverEntities`, `File` and Newtonsoft
JSON is internally consistent with `plugin/compile/Stubs.cs`. The real-assembly
compile succeeds against the local server assemblies; a live server run and the
staging smoke test remain mandatory before deployment.

### Residual risks

- The command id assumes one planner action per AI per tick and includes target
  and quantity; a future multi-action tick must add a sequence component.
- Receipt append is synchronous and unbounded; rotate it before production.
- `OwnerID == 0` is accepted only when explicitly enabled, and even then a
  server-created world object could be targeted. Prefer explicit AI owner ids or
  TC/team authorization in production.

## Tenth pass — lifecycle, signing, authorization and verification

### Implemented

- A durable `ActionLedger` with proposed/dispatched/applied/rejected/expired/
  dead-letter transitions, persistence, retention and acknowledgement endpoints.
- Service reconciliation for applied base/inventory results and rejected-action
  refunds/rollback where the latest matching local mutation is still current.
- HMAC command envelopes covering command identity, target, quantity, deducted
  costs, issue/expiry time and nonce, with a Python replay guard and C# verifier.
- Fail-closed Python owner/team/target policy and C# use of per-AI owner/team/
  authorized-user fields plus an explicit target prefix allow-list.
- A pure construction planner for core pieces, doors and honeycomb, with the
  plan attached to base action payloads.
- Versioned adapter/event schemas, dependency-free conformance validation, a
  mock bridge, state migration hooks, fixed-seed evaluation and lease/retention
  helpers.
- A fake-server C# executor harness, a stub build in CI, a guarded real-assembly
  project/script and a self-hosted staging workflow.

### Remaining boundaries

- The stub C# project and executor harness compile and run on .NET 8. The
  real-assembly project still needs the target server's Oxide/Rust DLLs; a real
  compile and live-server test remain mandatory before deployment.
- The C# team fallback depends on `BasePlayer.FindByID` and `currentTeam`; a
  real TC privilege check and prefab/socket validation still belong in the target
  server build.
- The acknowledgement/refund path is conservative and local. It does not prove
  that a physical Rust mutation succeeded; the bridge must send truthful results.
- Action dispatch is not yet a background outbox with retry scheduling. Pending
  records are visible and expire, but automatic redelivery requires operator or
  future worker support.
- Schema files and migrations are present, but production schema evolution still
  needs a migration policy and compatibility fixtures for every released version.

### Final verification note

The Python hardening suite covers action state transitions, refund/rollback,
signatures and replay, fail-closed authorization, construction planning,
conformance, migration, leases, retention and deterministic evaluation. The demo,
panel JavaScript parse and full test suite pass locally. The C# stub build and
executor harness pass on .NET 8; the real target-server compile is still blocked
on the Oxide/Rust assemblies.

## Eleventh pass — acknowledgement wiring

### Implemented

- `KobaGenesisAgent` now posts `applied` and `rejected` results to
  `POST /v1/action/ack` when `Action acknowledgement URL` is configured.
- The request carries the command id, tick, AI/server/target, result, base tier,
  crafted items and storage/drop placement when known.
- `Action acknowledgement token` is sent as `Authorization: Bearer ...`, matching
  the service's operator-token check; the timeout is configurable.
- Acknowledgement POSTs run on a worker thread and never block the game tick or
  repeat the paid mutation. Receipt persistence no longer depends on the service
  being reachable.
- The C# harness now starts a loopback listener, asserts the request is posted,
  checks the bearer token, and verifies the body reports the applied base tier.

### Findings and limits

- Acknowledgement delivery is intentionally fire-and-forget. There is no durable
  retry outbox; if the service is down, the executor logs a warning and the
  action remains `dispatched` in the service until its TTL expires. The local
  JSONL receipt is retained for audit/replay investigation.
- `Action acknowledgement token` is stored in the Oxide configuration. Restrict
  file permissions and use a dedicated token, not the general operator secret.
- The worker calls `PrintWarning` on failure. Monitor server logs for repeated
  acknowledgement failures; a future release should add a bounded local ack
  spool and retry with backoff.
- The service still trusts the bridge's result. A compromised bridge can mark a
  rejected physical action as applied; the HMAC envelope authenticates commands,
  not result receipts.
