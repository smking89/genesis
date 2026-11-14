"""Fail-closed authorization for bridge actions.

The simulation decides what an AI wants to do; this module decides whether the
resulting server action is allowed to touch a structure.  It deliberately has no
game-server imports so the policy can be unit-tested without Rust or Oxide.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any

DEFAULT_ALLOWED_TARGETS = ("base.core.", "base.door.", "base.expansion.")


@dataclass(frozen=True, slots=True)
class AuthorizationDecision:
    allowed: bool
    reason: str

    def as_dict(self) -> dict[str, Any]:
        return {"allowed": self.allowed, "reason": self.reason}


@dataclass(frozen=True, slots=True)
class BaseAccessPolicy:
    """Owner/team policy for one AI base.

    ``allow_unowned`` is intentionally false by default.  A missing owner id
    therefore rejects the action rather than falling back to "any nearby block".
    """

    owner_id: int = 0
    team_id: int = 0
    authorized_user_ids: tuple[int, ...] = ()
    allow_unowned: bool = False
    allowed_targets: tuple[str, ...] = DEFAULT_ALLOWED_TARGETS
    target_suffixes: tuple[str, ...] = (
        ".twig",
        ".wood",
        ".stone",
        ".metal",
        ".armored",
    )

    def authorize_target(self, target: str) -> AuthorizationDecision:
        normalized = (target or "").strip().lower()
        if not normalized:
            return AuthorizationDecision(False, "missing_target")
        if self.allowed_targets and not any(
            normalized.startswith(prefix) for prefix in self.allowed_targets
        ):
            return AuthorizationDecision(False, "target_not_allowed")
        if normalized.startswith(("base.core.", "base.door.")) and self.target_suffixes:
            if not any(normalized.endswith(suffix) for suffix in self.target_suffixes):
                return AuthorizationDecision(False, "target_grade_not_allowed")
        return AuthorizationDecision(True, "target_allowed")

    def authorize_structure(
        self,
        *,
        owner_id: int,
        team_id: int = 0,
        target: str = "",
    ) -> AuthorizationDecision:
        target_decision = self.authorize_target(target)
        if not target_decision.allowed:
            return target_decision
        if owner_id == 0:
            if self.allow_unowned:
                return AuthorizationDecision(True, "unowned_allowed")
            return AuthorizationDecision(False, "unowned_structure_rejected")
        if self.owner_id and owner_id == self.owner_id:
            return AuthorizationDecision(True, "owner_allowed")
        if owner_id in self.authorized_user_ids:
            return AuthorizationDecision(True, "authorized_user_allowed")
        if self.team_id and team_id and team_id == self.team_id:
            return AuthorizationDecision(True, "team_allowed")
        return AuthorizationDecision(False, "owner_not_authorized")

    def authorize_craft(self, item_shortname: str) -> AuthorizationDecision:
        if not item_shortname:
            return AuthorizationDecision(False, "missing_item")
        return AuthorizationDecision(True, "craft_allowed")

    def as_dict(self) -> dict[str, Any]:
        return {
            "owner_id": self.owner_id,
            "team_id": self.team_id,
            "authorized_user_ids": list(self.authorized_user_ids),
            "allow_unowned": self.allow_unowned,
            "allowed_targets": list(self.allowed_targets),
            "target_suffixes": list(self.target_suffixes),
        }

    @classmethod
    def from_state(cls, state: Any) -> BaseAccessPolicy:
        return cls(
            owner_id=int(getattr(state, "base_owner_id", 0) or 0),
            team_id=int(getattr(state, "base_team_id", 0) or 0),
            authorized_user_ids=tuple(
                int(value)
                for value in getattr(state, "base_authorized_user_ids", ()) or ()
            ),
            allow_unowned=bool(getattr(state, "allow_unowned_structures", False)),
        )


def merge_policies(
    policies: Iterable[BaseAccessPolicy],
    *,
    allow_unowned: bool = False,
) -> BaseAccessPolicy:
    """Combine operator allow-lists without weakening the default deny."""
    items = tuple(policies)
    if not items:
        return BaseAccessPolicy(allow_unowned=allow_unowned)
    return BaseAccessPolicy(
        owner_id=items[0].owner_id,
        team_id=items[0].team_id,
        authorized_user_ids=tuple(
            sorted({user for policy in items for user in policy.authorized_user_ids})
        ),
        allow_unowned=allow_unowned,
        allowed_targets=tuple(
            sorted({prefix for policy in items for prefix in policy.allowed_targets})
        ),
        target_suffixes=tuple(
            sorted({suffix for policy in items for suffix in policy.target_suffixes})
        ),
    )
