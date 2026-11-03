"""Identity comes only from the bearer token mapped in server config.

A role or actor sent in a request body is never consulted (request models forbid such fields).
"""
from __future__ import annotations

import hmac
from dataclasses import dataclass

from .errors import ApiError


@dataclass(frozen=True)
class Identity:
    actor: str
    role: str  # "analyst" | "reviewer"


def resolve(authorization: str | None, identities: dict[str, tuple[str, str]]) -> Identity:
    if not authorization or not authorization.lower().startswith("bearer "):
        raise ApiError(401, "UNAUTHENTICATED", "Missing bearer token")
    token = authorization[7:].strip()
    for known, (actor, role) in identities.items():
        if hmac.compare_digest(known.encode(), token.encode()):
            return Identity(actor, role)
    raise ApiError(401, "UNAUTHENTICATED", "Unknown token")


def login(username: str, password: str, accounts: dict[str, tuple[str, str]],
          identities: dict[str, tuple[str, str]]) -> tuple[str, Identity]:
    """Exchange configured credentials for that identity's token. Same error for unknown user and bad password."""
    entry = accounts.get(username.strip().lower())
    ok = entry is not None and hmac.compare_digest(entry[0].encode(), password.encode())
    if not ok:
        raise ApiError(401, "INVALID_CREDENTIALS", "Username or password is incorrect")
    token = entry[1]
    actor, role = identities[token]
    return token, Identity(actor, role)


def require(identity: Identity, *roles: str) -> None:
    if identity.role not in roles:
        raise ApiError(403, "FORBIDDEN_ROLE",
                       f"Role '{identity.role}' may not perform this action",
                       {"required_roles": list(roles), "actor": identity.actor})
