# Contributing to KOBA GENESIS

## Local checks

```bash
python -m pytest -q tests/test_koba_genesis.py tests/test_koba_hardening.py
python -m ruff check koba_genesis tests
```

The optional C# checks require the .NET 8 SDK:

```bash
dotnet build plugin/compile/KobaGenesisAgent.Stubs.csproj --nologo
dotnet run --project plugin/compile/KobaGenesisAgent.ExecutorTests.csproj --nologo
dotnet build plugin/compile/KobaGenesisBridge.Stubs.csproj --nologo
```

The target-server compile is separate and requires the server's real
Oxide/Rust assemblies; see `scripts/compile_koba_genesis_real.sh`.

## Safety rules

- Do not add client identities, SteamIDs or platform credentials to fixtures.
- Do not enable unowned-structure mutation by default.
- Every new paid action needs a stable command ID, a lifecycle record and a
  bridge acknowledgement path.
- Keep GENESIS as the sole resource ledger. The bridge may report outcomes but
  must not charge twice.
- Run the deterministic replay/evaluation tests before changing learner or
  autonomy behavior.

## Pull requests

Keep changes focused, include tests for new state transitions or adapter fields,
and state which verification layers were actually run. A stub build does not
prove compatibility with a live Rust server.
