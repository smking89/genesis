# Real-client CI plan

The Genesis Python, panel, service, and executor checks can run on GitHub-hosted
runners. The real Rust client cannot: it needs Steam authentication, a Rust
installation, a graphical session, and a dedicated server running the Oxide
plugin. This document describes the planned CI path for that check. It is a
plan, not a workflow that is enabled yet.

## Decision

Use a dedicated self-hosted runner and invoke the real-client job manually
first. Do not make it a required check for every pull request until it has a
stable pass record and the runner has enough capacity.

Proposed workflow file:

```text
.github/workflows/koba-genesis-real-client.yml
```

Do not run it on `push` or ordinary `pull_request` events. Start with
`workflow_dispatch`, optionally add a nightly schedule after the manual runs
are reliable.

## Why a self-hosted runner

GitHub-hosted runners do not provide:

- A signed-in Steam session.
- Rust app `252490` installed under a known Steam library.
- A running Rust dedicated server with Oxide and the Genesis plugin loaded.
- The display/screenshot tooling used by `scripts/koba_client_harness.py`.

The harness must continue to use a real Steam identity. It must not fabricate
one or bypass Steam authentication.

## Runner shape

Create a dedicated, long-lived runner labelled for this job, for example:

```text
[self-hosted, linux, x64, koba-rust-client]
```

The runner should have:

- A dedicated unprivileged account with a pre-authenticated Steam session.
- Rust installed and updated deliberately, not during a CI run.
- The Genesis staging server on loopback, managed outside the workflow or
  started by a separate service unit.
- Oxide plus the current Genesis plugin and config loaded.
- A virtual display such as Xvfb, plus at least one screenshot utility supported
  by the harness.
- Python 3.13 or a project-managed interpreter.

Keep the runner off the public internet path for pull requests from forks.
Restrict repository permissions so only trusted collaborators can dispatch the
workflow.

## Proposed workflow

```yaml
name: koba-genesis-real-client

on:
  workflow_dispatch:
    inputs:
      server_host:
        description: Rust server host
        default: 127.0.0.1
      server_port:
        description: Rust server game port
        default: "28020"
      server_log:
        description: Server log path on the runner
        required: false

permissions:
  contents: read

concurrency:
  group: koba-genesis-real-client
  cancel-in-progress: false

jobs:
  real-client:
    runs-on: [self-hosted, linux, x64, koba-rust-client]
    environment: real-client
    timeout-minutes: 20
    steps:
      - uses: actions/checkout@v4
      - name: Preflight the harness
        run: python scripts/koba_client_harness.py --dry-run
      - name: Verify the staging service
        env:
          KOBA_STAGING_BASE_URL: http://127.0.0.1:8787
          KOBA_STAGING_TOKEN: ${{ secrets.KOBA_STAGING_TOKEN }}
        run: bash scripts/smoke_koba_genesis_staging.sh
      - name: Launch the real client
        env:
          KOBA_STEAM: ${{ vars.KOBA_STEAM }}
          KOBA_RUST_CLIENT: ${{ vars.KOBA_RUST_CLIENT }}
        run: |
          python scripts/koba_client_harness.py \
            --host "${{ inputs.server_host }}" \
            --port "${{ inputs.server_port }}" \
            --server-log "${{ inputs.server_log }}" \
            --screenshot
      - name: Upload harness artifact
        if: always()
        uses: actions/upload-artifact@v4
        with:
          name: koba-real-client
          path: output/client-harness/
          if-no-files-found: warn
      - name: Upload server log
        if: always() && inputs.server_log != ''
        uses: actions/upload-artifact@v4
        with:
          name: koba-real-client-server-log
          path: ${{ inputs.server_log }}
          if-no-files-found: warn
```

The final workflow should also add a step summary and a cleanup step that only
targets processes started by this job. Do not use broad process-name kills:
they can terminate the runner or unrelated servers.

## Configuration and secrets

- Store `KOBA_STAGING_TOKEN` as an environment secret, not a repository file.
- Keep Steam credentials out of GitHub entirely. The runner owns the Steam
  session.
- Put executable paths in runner variables such as `KOBA_STEAM` and
  `KOBA_RUST_CLIENT`; do not commit machine-specific paths.
- Never upload Steam credentials, session files, or the full home directory.
- Keep the `real-client` environment restricted to trusted branches and
  require manual approval if the runner can reach production infrastructure.

## Rollout stages

### Stage 1: preflight only

Run `python scripts/koba_client_harness.py --dry-run` on the runner and verify
that it finds the executable and Steam library. This proves the runner shape
without launching the game.

### Stage 2: launch and observe

Run the harness against a disposable staging server, require a connection line
in the server log, and capture the JSON report and screenshot as artifacts.
Treat a missing connection as a failure, not a flaky retry.

### Stage 3: interaction checks

The harness currently gets a real client into the world but does not puppet
movement or combat. Add platform-specific input automation only after Stage 2 is
stable. The first checks should mirror the manual list in
[`koba-client-harness.md`](koba-client-harness.md):

1. Declared-AI avatar and starter weapon/ammo appear.
2. A drained magazine reloads from reserve.
3. A partial reserve loads only the available rounds.
4. An exhausted reserve dry-fires without damage.
5. Safe-zone and monument edge behavior match the executor tests.
6. Client disconnect causes the AI to yield or return to base.

### Stage 4: scheduled confidence

Once the manual job passes consistently, add a nightly run and keep it
non-blocking. Promote it to a required pull-request check only if runner
availability and runtime make that practical.

## Acceptance criteria

The real-client job is useful when all of the following hold:

- It runs on a dedicated runner without leaking Steam state.
- It fails clearly when the client, display, server, or plugin is missing.
- It always uploads the harness JSON, launch log, optional screenshot, and
  server log.
- It leaves the server running and terminates only the client processes it
  started.
- It has a documented retry policy; retries should not hide a missing
  prerequisite.
- Its result is distinguishable from the hosted Python, panel, service, and
  executor jobs.

## Current limitation

No real-client job is enabled in the repository yet. The existing hosted CI
covers the code-level contract; this plan covers the environment-level check.
