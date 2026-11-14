"""JSON persistence for KOBA GENESIS state.

State files contain no credentials, platform tokens or control secrets.  The
generic codec walks the typed dataclasses so new simulation fields persist
without a parallel hand-written schema.
"""

from __future__ import annotations

import json
import os
import types
from dataclasses import fields, is_dataclass
from datetime import datetime
from enum import Enum
from pathlib import Path
from typing import Any, Union, get_args, get_origin, get_type_hints

SCHEMA_VERSION = 1


def to_jsonable(value: Any) -> Any:
    if is_dataclass(value) and not isinstance(value, type):
        return {
            field.name: to_jsonable(getattr(value, field.name))
            for field in fields(value)
            if not field.name.startswith("_")
        }
    if isinstance(value, Enum):
        return value.value
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, dict):
        return {str(key): to_jsonable(item) for key, item in value.items()}
    if isinstance(value, (list, tuple, set)):
        return [to_jsonable(item) for item in value]
    if isinstance(value, Path):
        return str(value)
    return value


def from_dict(cls: type, data: dict[str, Any]) -> Any:
    hints = get_type_hints(cls)
    kwargs: dict[str, Any] = {}
    for field in fields(cls):
        if field.name in data:
            kwargs[field.name] = from_value(hints[field.name], data[field.name])
    return cls(**kwargs)


def from_value(tp: Any, value: Any) -> Any:
    if value is None:
        return None
    origin = get_origin(tp)
    if origin is Union or origin is types.UnionType:
        options = [arg for arg in get_args(tp) if arg is not type(None)]
        if not options:
            return value
        for option in options:
            if option is type(None):
                continue
            return from_value(option, value)
        return value
    if tp is Any:
        return value
    if isinstance(tp, type) and issubclass(tp, Enum):
        return tp(value)
    if tp is datetime:
        return datetime.fromisoformat(str(value))
    if tp is bool:
        return bool(value)
    if tp is int:
        return int(value)
    if tp is float:
        return float(value)
    if tp is str:
        return str(value)
    if is_dataclass(tp):
        return from_dict(tp, value)
    if origin in (list, tuple, set):
        args = get_args(tp)
        item_type = args[0] if args else Any
        items = [from_value(item_type, item) for item in value]
        return tuple(items) if origin is tuple else set(items) if origin is set else items
    if origin is dict:
        args = get_args(tp)
        key_type = args[0] if args else str
        value_type = args[1] if len(args) > 1 else Any
        return {
            from_value(key_type, key): from_value(value_type, item)
            for key, item in value.items()
        }
    return value


def save_state(state: dict[str, Any], path: str | Path) -> Path:
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    payload = {"schema_version": SCHEMA_VERSION, **state}
    temporary = target.with_suffix(target.suffix + ".tmp")
    temporary.write_text(json.dumps(to_jsonable(payload), indent=2, sort_keys=True), encoding="utf-8")
    os.replace(temporary, target)
    return target


def load_state(path: str | Path) -> dict[str, Any]:
    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    version = int(payload.get("schema_version", 0))
    if version != SCHEMA_VERSION:
        raise ValueError(f"unsupported KOBA GENESIS state schema {version}")
    return payload
