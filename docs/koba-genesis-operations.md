# KOBA GENESIS operations

This document covers the hardening layer around the simulation. The simulation
still owns resources and decisions; the server bridge owns physical mutation.

## Action lifecycle

Every paid action has a stable `command_id` and a record in the durable action
ledger:

```text
proposed -> dispatched -> applied
                       -> rejected -> refund/reconciliation
proposed/dispatched -> expired -> dead_letter when retry budget is exhausted
```

The service exposes:

- `GET /v1/actions` — ledger summary and records
- `POST /v1/action/ack` — bridge acknowledgement
- `GET /metrics` — Prometheus text exposition
- `python -m koba_genesis receipts <file>` — summarize an Oxide receipt JSONL

Acknowledgement body:

```json
{
  "command_id": "na-main:42:ai:001:base_upgrade:base.core.wood:1",
  "result": "applied",
  "tick": 42,
  "base_tier": "wood",
  "crafted_items": {"ammo.rifle": 8},
  "placement": "base_storage",
  "detail": "bridge receipt"
}
```

A rejected acknowledgement refunds the deducted resources and, when the action
is still the latest matching mutation, rolls back the local base/craft state. A
terminal acknowledgement is idempotent: repeating it returns `changed: false`.

`KobaGenesisAgent` posts this body automatically when `Action acknowledgement
URL` is configured. Set `Action acknowledgement token` to the service operator
token; the service's `/v1/action/ack` route uses the same bearer authentication
as the other operator endpoints. The executor sends both applied and rejected
results, including failed signature and ownership checks, so rejected actions
can be refunded by GENESIS. The POST runs on a worker thread with a bounded
timeout and does not retry; a failure is logged and the local JSONL receipt
remains available for audit. Configure `Action acknowledgement timeout seconds`
when the service is remote.

## Command signing

Set `KOBA_COMMAND_SECRET` in the service environment. GENESIS signs action
envelopes with HMAC-SHA256 over:

- command id
- server id
- AI id
- target and quantity
- deducted costs
- issue/expiry timestamps
- nonce

The Oxide plugin verifies the signature before ownership checks when
`Command signing secret` is configured. Set `Require signed commands` to reject
unsigned actions even when a secret is missing. Nonces are rejected after first
use and applied receipt nonces are restored on restart.

## Ownership and authorization

The plugin is fail-closed:

- `Allow unowned structures` defaults to `false`.
- A structure must match `Executor owner id`, the AI's `base_owner_id`, its
  authorized users/team, or an operator allow-list.
- `Allowed action targets` must contain the target prefix.
- `Authorized team ids` can restrict which AI teams are eligible for the
  relationship-based team fallback.
- Storage containers use the same owner check.

This is still an owner-ID policy, not a complete TC privilege model. Add the
target server's construction-privilege check before enabling broad production
use.

## Receipts

The plugin writes JSONL receipts with command ID, nonce, applied/rejected result,
base/craft details and timestamps. Receipts rotate at
`Action receipt max bytes`; the previous file is retained as `.1` and both files
are loaded for deduplication. A receipt is written after each attempted action;
failed receipts are audit records and do not consume the applied key.

## Conformance and replay

- `schemas/adapter.schema.json` and `schemas/event.schema.json` define the
  versioned contract.
- `koba_genesis.conformance.check_adapter_payload` validates snapshots/events
  without third-party dependencies.
- `MockBridge` records and validates adapter traffic in tests.
- `koba_genesis.migrations.migrate_state` rejects future state versions and
  migrates legacy unversioned state.
- `tests/test_koba_hardening.py` contains deterministic replay, lifecycle,
  signature, authorization, construction, schema and retention tests.

## Evaluation and canary

`python -m koba_genesis eval --ticks 3 --players 4 --servers 1 --json` runs the
deterministic engineering scenario and prints action, survival, ledger and
construction metrics. `koba_genesis.evaluation.compare_results` refuses a
promotion when survival or resource totals regress. `CanaryPolicy` assigns AI
players to a stable percentage cohort by hashing the policy name and AI id, so a
cohort does not change when the roster order changes.

## Verification ladder

1. Python tests and Ruff on every change.
2. `KobaGenesisAgent.Stubs.csproj` compile.
3. `KobaGenesisAgent.ExecutorTests.csproj` fake-server executor tests.
4. Optional target-server compile:

   ```bash
   KOBA_RUST_DLL_DIR=/path/to/server/managed \
     scripts/compile_koba_genesis_real.sh
   ```

5. Optional self-hosted staging workflow:
   `koba-genesis-staging.yml`, using `KOBA_RUST_DLL_DIR`,
   `KOBA_STAGING_BASE_URL` and `KOBA_STAGING_TOKEN` on the runner.

The target-server and live staging layers cannot be replaced by the stub build.
