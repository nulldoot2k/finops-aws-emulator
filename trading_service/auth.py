"""Authentication boundary used by the trading domain.

The trading domain receives an authenticated principal from the API layer. It
never accepts a user id from a business request body.
"""

from dataclasses import dataclass, field
from typing import Protocol, Sequence


@dataclass(frozen=True)
class AuthenticatedPrincipal:
    user_id: str
    roles: frozenset[str] = field(default_factory=frozenset)
    scopes: frozenset[str] = field(default_factory=frozenset)

    def can(self, scope: str) -> bool:
        if scope in self.scopes or "admin" in self.roles:
            return True
        role_grants = {
            "customer": {"wallet:read", "wallet:write", "order:write", "portfolio:read"},
            "operator": {"wallet:read", "portfolio:read", "instrument:write"},
        }
        return any(scope in role_grants.get(role, set()) for role in self.roles)


class AuthDependency(Protocol):
    """Interface implemented by a verified JWT or session adapter."""

    def __call__(self) -> AuthenticatedPrincipal:
        ...


def require_scope(principal: AuthenticatedPrincipal, scope: str) -> None:
    if not principal.user_id:
        raise PermissionError("authenticated user is required")
    if not principal.can(scope):
        raise PermissionError(f"scope required: {scope}")


def principal_from_claims(claims: dict[str, object]) -> AuthenticatedPrincipal:
    """Build a principal after an upstream adapter has verified the token."""

    user_id = claims.get("sub")
    if not isinstance(user_id, str) or not user_id:
        raise ValueError("verified claims must contain a subject")
    roles = claims.get("roles", ())
    scopes = claims.get("scope", ())
    if isinstance(scopes, str):
        scopes = scopes.split()
    if not isinstance(roles, Sequence) or isinstance(roles, str):
        roles = ()
    if not isinstance(scopes, Sequence) or isinstance(scopes, str):
        scopes = ()
    return AuthenticatedPrincipal(
        user_id=user_id,
        roles=frozenset(str(role) for role in roles),
        scopes=frozenset(str(scope) for scope in scopes),
    )
