"""HMAC command envelopes for game-bridge actions.

The signature covers the action fields and its already-deducted cost.  Receipts
protect against accidental replay; the nonce guard protects against deliberate
replay while the envelope is still inside its validity window.
"""

from __future__ import annotations

import hashlib
import hmac
import secrets
import time
from collections.abc import Iterable
from dataclasses import dataclass, field
from typing import Any

COMMAND_AUTH_VERSION = 1
SECRET_ENV = "KOBA_COMMAND_SECRET"


def _costs_text(costs: dict[str, Any]) -> str:
    return ";".join(
        f"{str(key)}={float(value):.6f}"
        for key, value in sorted(costs.items(), key=lambda item: str(item[0]))
    )


def command_signing_text(
    *,
    command_id: str,
    server_id: str,
    ai_id: str,
    target: str,
    quantity: int,
    costs: dict[str, Any],
    issued_at: int,
    expires_at: int,
    nonce: str,
) -> str:
    return "|".join(
        (
            str(command_id),
            str(server_id),
            str(ai_id),
            str(target),
            str(int(quantity)),
            _costs_text(costs),
            str(int(issued_at)),
            str(int(expires_at)),
            str(nonce),
        )
    )


def signature_for(
    *,
    command_id: str,
    server_id: str,
    ai_id: str,
    target: str,
    quantity: int,
    costs: dict[str, Any],
    issued_at: int,
    expires_at: int,
    nonce: str,
    secret: str,
) -> str:
    if not secret:
        raise ValueError("command signing secret is empty")
    text = command_signing_text(
        command_id=command_id,
        server_id=server_id,
        ai_id=ai_id,
        target=target,
        quantity=quantity,
        costs=costs,
        issued_at=issued_at,
        expires_at=expires_at,
        nonce=nonce,
    )
    return hmac.new(secret.encode("utf-8"), text.encode("utf-8"), hashlib.sha256).hexdigest()


def command_fields(event: dict[str, Any]) -> dict[str, Any]:
    payload = dict(event.get("payload", {}) or {})
    return {
        "command_id": str(event.get("command_id", "") or ""),
        "server_id": str(event.get("server_id", "") or ""),
        "ai_id": str(payload.get("ai_id", "") or event.get("actor", "") or ""),
        "target": str(event.get("target", "") or ""),
        "quantity": int(payload.get("quantity", 1) or 1),
        "costs": {
            str(key): float(value)
            for key, value in dict(payload.get("costs", {}) or {}).items()
        },
    }


def sign_command(
    event: dict[str, Any],
    secret: str,
    *,
    now: float | None = None,
    ttl_seconds: int = 30,
) -> dict[str, Any]:
    fields = command_fields(event)
    if not fields["command_id"]:
        return dict(event)
    issued_at = int(now if now is not None else time.time())
    expires_at = issued_at + max(1, int(ttl_seconds))
    nonce = secrets.token_hex(12)
    signature = signature_for(
        **fields,
        issued_at=issued_at,
        expires_at=expires_at,
        nonce=nonce,
        secret=secret,
    )
    signed = dict(event)
    signed["auth"] = {
        "version": COMMAND_AUTH_VERSION,
        "issued_at": issued_at,
        "expires_at": expires_at,
        "nonce": nonce,
        "signature": signature,
    }
    return signed


def verify_command(
    event: dict[str, Any],
    secret: str,
    *,
    now: float | None = None,
    replay_guard: ReplayGuard | None = None,
) -> tuple[bool, str]:
    if not secret:
        return False, "signing_secret_missing"
    auth = event.get("auth")
    if not isinstance(auth, dict):
        return False, "missing_auth"
    try:
        version = int(auth.get("version", 0))
        issued_at = int(auth.get("issued_at", 0))
        expires_at = int(auth.get("expires_at", 0))
        nonce = str(auth.get("nonce", ""))
        signature = str(auth.get("signature", ""))
    except (TypeError, ValueError):
        return False, "invalid_auth"
    if version != COMMAND_AUTH_VERSION or not nonce or not signature:
        return False, "invalid_auth"
    current = int(now if now is not None else time.time())
    if issued_at > current + 5:
        return False, "not_yet_valid"
    if expires_at < current:
        return False, "expired"
    fields = command_fields(event)
    expected = signature_for(
        **fields,
        issued_at=issued_at,
        expires_at=expires_at,
        nonce=nonce,
        secret=secret,
    )
    if not hmac.compare_digest(expected, signature):
        return False, "bad_signature"
    if replay_guard is not None and not replay_guard.accept(nonce, expires_at, current):
        return False, "replayed_nonce"
    return True, "ok"


@dataclass(slots=True)
class ReplayGuard:
    max_entries: int = 10000
    nonces: dict[str, int] = field(default_factory=dict)

    def accept(self, nonce: str, expires_at: int, now: int) -> bool:
        self._purge(now)
        if nonce in self.nonces:
            return False
        self.nonces[nonce] = int(expires_at)
        while len(self.nonces) > self.max_entries:
            self.nonces.pop(next(iter(self.nonces)))
        return True

    def _purge(self, now: int) -> None:
        for nonce, expires_at in list(self.nonces.items()):
            if expires_at < now:
                self.nonces.pop(nonce, None)


def sign_events(
    events: Iterable[dict[str, Any]],
    secret: str,
    *,
    now: float | None = None,
    ttl_seconds: int = 30,
) -> list[dict[str, Any]]:
    if not secret:
        return [dict(event) for event in events]
    return [
        sign_command(event, secret, now=now, ttl_seconds=ttl_seconds)
        for event in events
    ]
