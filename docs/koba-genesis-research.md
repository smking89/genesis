# Cross-game research registry

GENESIS exposes the adapter research that started in Aiden as a read-only
registry. It answers one question without pretending that a serializer is a
finished adapter: **what can GENESIS export for this game, and what evidence is
still missing before it can be promoted?**

The registry is intentionally separate from the runtime adapters. It does not
install anything, load a game, promote a target, or change a server record.

## Surfaces

| Surface | Access | Purpose |
| --- | --- | --- |
| `GET /v1/research/games` | operator token | full registry plus summary |
| `GET /v1/research/games/{id}` | operator token | one target or `404` |
| `/panel` → **Research** | operator token in session | cards with status, capabilities, sources and blockers |
| `python -m koba_genesis research` | local CLI | compact status table |
| `python -m koba_genesis research --json` | local CLI | exact registry document |

The routes use the same `Authorization: Bearer <operator-token>` header as the
rest of `/v1`. They are loopback-only because the service is loopback-only.

## Record shape

```json
{
  "schema_version": 1,
  "games": [
    {
      "id": "gmod",
      "name": "Garry's Mod",
      "status": "experimental",
      "native": false,
      "engine_tested": false,
      "capabilities": {"placements": true, "skins": false},
      "research": {
        "formats": ["VMF", "BSP"],
        "blockers": ["No engine-loaded fixture"],
        "next_step": "Load a generated map in GMod.",
        "sources": [{"label": "Valve Developer Community", "url": "https://developer.valvesoftware.com/"}]
      },
      "legal": {"distribution": "check EULA"}
    }
  ]
}
```

`research.py` validates the schema version, required fields, unique IDs and
HTTPS source URLs when the registry is read. Invalid data fails closed with a
`ResearchError` instead of rendering a partial registry.

## Status language

- **implemented** — a serializer and a passing engine-loaded fixture exist.
- **experimental** — structural output exists, but the engine or official tool
  has not loaded it. This is not a claim of compatibility.
- **planned** — research only; no adapter is shipped.

`engine_tested` is the promotion evidence. A structural fixture can be useful
for reviewing the file shape, but it must never be described as an engine test.

## Updating the registry

The JSON is generated from Aiden's platform `registry_document()` and committed
here as a stable snapshot. When Aiden's research changes, regenerate the JSON,
run the Genesis tests, and review the diff as data rather than hand-editing
individual records.

```bash
# From Aiden
.venv/bin/python -m koba_platform export-game-registry > /tmp/game-registry.json

# From Genesis
cp /tmp/game-registry.json koba_genesis/research_registry.json
.venv/bin/python -m pytest -q
```

Distribution and monetization notes are research notes, not legal advice.
