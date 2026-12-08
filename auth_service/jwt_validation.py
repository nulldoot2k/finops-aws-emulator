import os
from functools import lru_cache

import jwt
from jwt import PyJWKClient


KEYCLOAK_ISSUER = os.getenv(
    "KEYCLOAK_ISSUER", "http://127.0.0.1:8180/realms/finops"
)
EXPECTED_AUDIENCE = os.getenv("KEYCLOAK_AUDIENCE", "finops-api")
EXPECTED_CLIENT_ID = os.getenv("KEYCLOAK_CLIENT_ID", "finops-auth-adapter")
JWKS_URL = os.getenv(
    "KEYCLOAK_JWKS_URL",
    f"{KEYCLOAK_ISSUER.rstrip('/')}/protocol/openid-connect/certs",
)


@lru_cache(maxsize=1)
def jwks_client() -> PyJWKClient:
    return PyJWKClient(JWKS_URL)


def validate_access_token(token: str) -> dict:
    signing_key = jwks_client().get_signing_key_from_jwt(token)
    claims = jwt.decode(
        token,
        signing_key.key,
        algorithms=["RS256"],
        issuer=KEYCLOAK_ISSUER,
        options={"verify_aud": False, "require": ["exp", "iat", "iss"]},
    )
    audience = claims.get("aud")
    if audience:
        audiences = audience if isinstance(audience, list) else [audience]
        if EXPECTED_AUDIENCE not in audiences:
            raise jwt.InvalidAudienceError("unexpected audience")
    elif claims.get("azp") != EXPECTED_CLIENT_ID:
        raise jwt.InvalidAudienceError("missing expected audience")
    return claims
