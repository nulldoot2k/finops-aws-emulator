"""JWT verification boundary for the transaction API.

The API trusts only a signature-verified Keycloak access token.  The issuer is
the public local URL in the token while JWKS can use an internal Docker URL.
"""

import os
from functools import lru_cache
from typing import Any

import jwt
from fastapi import Header, HTTPException
from jwt import PyJWKClient

from trading_service.auth import AuthenticatedPrincipal, principal_from_claims


ISSUER = os.getenv("KEYCLOAK_ISSUER", "http://127.0.0.1:8180/realms/finops")
JWKS_URL = os.getenv("KEYCLOAK_JWKS_URL", f"{ISSUER}/protocol/openid-connect/certs")
AUDIENCE = os.getenv("KEYCLOAK_AUDIENCE", "finops-api")


@lru_cache
def jwks_client() -> PyJWKClient:
    return PyJWKClient(JWKS_URL)


def validate_access_token(token: str) -> dict[str, Any]:
    signing_key = jwks_client().get_signing_key_from_jwt(token)
    return jwt.decode(
        token,
        signing_key.key,
        algorithms=["RS256"],
        audience=AUDIENCE,
        issuer=ISSUER,
        options={"require": ["exp", "iat", "iss", "sub"]},
    )


def current_principal(authorization: str | None = Header(default=None)) -> AuthenticatedPrincipal:
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="bearer_token_required")
    try:
        claims = validate_access_token(authorization.removeprefix("Bearer ").strip())
        realm_roles = claims.get("realm_access", {}).get("roles", [])
        return principal_from_claims({**claims, "roles": realm_roles})
    except Exception as exc:
        raise HTTPException(status_code=401, detail="invalid_access_token") from exc
