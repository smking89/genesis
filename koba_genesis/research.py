"""Cross-game map and skin adapter research registry.

The registry is generated from Aiden's adapter metadata and shipped as a JSON
document so GENESIS can expose the same research view without importing the
web application. It is read-only: this module never promotes an adapter.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

SCHEMA_VERSION = 1
REGISTRY_PATH = Path(__file__).with_name("research_registry.json")
_REQUIRED_GAME_FIELDS = (
    "id",
    "name",
    "status",
    "native",
    "engine_tested",
    "capabilities",
    "requirements",
    "legal",
    "research",
)
_REQUIRED_RESEARCH_FIELDS = ("formats", "sources", "blockers", "next_step")


class ResearchError(ValueError):
    """The shipped research registry is missing or malformed."""


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise ResearchError(message)


def validate_registry(document: Any) -> dict[str, Any]:
    _require(isinstance(document, dict), "research registry must be an object")
    _require(document.get("schema_version") == SCHEMA_VERSION, "unsupported research schema")
    games = document.get("games")
    _require(isinstance(games, list) and games, "research registry has no games")
    seen: set[str] = set()
    for game in games:
        _require(isinstance(game, dict), "each research game must be an object")
        for field in _REQUIRED_GAME_FIELDS:
            _require(field in game, f"research game is missing {field}")
        game_id = game["id"]
        _require(isinstance(game_id, str) and game_id, "research game id is invalid")
        _require(game_id not in seen, f"duplicate research game id: {game_id}")
        seen.add(game_id)
        research = game["research"]
        _require(isinstance(research, dict), f"{game_id} research must be an object")
        for field in _REQUIRED_RESEARCH_FIELDS:
            _require(bool(research.get(field)), f"{game_id} research is missing {field}")
        _require(isinstance(game["capabilities"], dict), f"{game_id} capabilities must be an object")
        _require(isinstance(game["requirements"], dict), f"{game_id} requirements must be an object")
        _require(isinstance(game["legal"], dict), f"{game_id} legal must be an object")
        for source in research["sources"]:
            _require(
                isinstance(source, dict)
                and isinstance(source.get("label"), str)
                and str(source.get("url", "")).startswith("https://"),
                f"{game_id} has an invalid research source",
            )
    return document


def load_registry(path: str | Path | None = None) -> dict[str, Any]:
    target = Path(path) if path is not None else REGISTRY_PATH
    try:
        document = json.loads(target.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ResearchError(f"cannot read research registry: {exc}") from exc
    return validate_registry(document)


def registry_document(path: str | Path | None = None) -> dict[str, Any]:
    """Return a fresh document so callers cannot mutate the on-disk source."""
    return load_registry(path)


def list_games(path: str | Path | None = None) -> list[dict[str, Any]]:
    return list(registry_document(path)["games"])


def game_detail(game_id: str, path: str | Path | None = None) -> dict[str, Any]:
    for game in list_games(path):
        if game["id"] == game_id:
            return game
    raise ResearchError(f"unknown research game: {game_id}")


def summary(path: str | Path | None = None) -> dict[str, Any]:
    games = list_games(path)
    counts: dict[str, int] = {}
    for game in games:
        status = str(game.get("status", "unknown"))
        counts[status] = counts.get(status, 0) + 1
    return {
        "schema_version": SCHEMA_VERSION,
        "games": len(games),
        "statuses": dict(sorted(counts.items())),
        "engine_tested": sum(1 for game in games if game.get("engine_tested") is True),
        "native": sum(1 for game in games if game.get("native") is True),
    }
