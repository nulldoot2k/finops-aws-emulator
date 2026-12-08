import os
from typing import Any

import httpx
from fastapi import Depends, FastAPI, Header, HTTPException, status
from pydantic import BaseModel, EmailStr, Field

from auth_service.jwt_validation import validate_access_token


KEYCLOAK_BASE_URL = os.getenv("KEYCLOAK_BASE_URL", "http://keycloak:8080")
REALM = os.getenv("KEYCLOAK_REALM", "finops")
CLIENT_ID = os.getenv("KEYCLOAK_CLIENT_ID", "finops-auth-adapter")
ADMIN_USERNAME = os.getenv("KEYCLOAK_ADMIN", "admin")
ADMIN_PASSWORD = os.getenv("KEYCLOAK_ADMIN_PASSWORD", "admin")


class RegisterRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=12, max_length=128)
    first_name: str = Field(min_length=1, max_length=80)
    last_name: str = Field(min_length=1, max_length=80)


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class RefreshRequest(BaseModel):
    refresh_token: str = Field(min_length=1)


class ForgotPasswordRequest(BaseModel):
    email: EmailStr


class ResetPasswordRequest(BaseModel):
    token: str = Field(min_length=1)
    new_password: str = Field(min_length=12, max_length=128)


app = FastAPI(title="FinOps Auth Service", version="0.1.0")


def keycloak_url(path: str) -> str:
    return f"{KEYCLOAK_BASE_URL.rstrip('/')}{path}"


def admin_token() -> str:
    response = httpx.post(
        keycloak_url("/realms/master/protocol/openid-connect/token"),
        data={
            "grant_type": "password",
            "client_id": "admin-cli",
            "username": ADMIN_USERNAME,
            "password": ADMIN_PASSWORD,
        },
        timeout=10,
    )
    if response.status_code != 200:
        raise HTTPException(status_code=503, detail="identity_provider_not_ready")
    return response.json()["access_token"]


def admin_headers() -> dict[str, str]:
    return {"Authorization": f"Bearer {admin_token()}"}


def token_request(data: dict[str, str]) -> dict[str, Any]:
    response = httpx.post(
        keycloak_url(f"/realms/{REALM}/protocol/openid-connect/token"),
        data={"client_id": CLIENT_ID, **data},
        timeout=10,
    )
    if response.status_code != 200:
        raise HTTPException(status_code=401, detail="authentication_failed")
    return response.json()


def bearer_claims(authorization: str | None = Header(default=None)) -> dict[str, Any]:
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="bearer_token_required")
    try:
        return validate_access_token(authorization.removeprefix("Bearer ").strip())
    except Exception as exc:
        raise HTTPException(status_code=401, detail="invalid_access_token") from exc


@app.get("/healthz")
def healthz() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/readyz")
def readyz() -> dict[str, str]:
    try:
        response = httpx.get(keycloak_url(f"/realms/{REALM}"), timeout=3)
        response.raise_for_status()
    except httpx.HTTPError as exc:
        raise HTTPException(status_code=503, detail="identity_provider_not_ready") from exc
    return {"status": "ready"}


@app.post("/v1/auth/register", status_code=status.HTTP_201_CREATED)
def register(request: RegisterRequest) -> dict[str, str]:
    response = httpx.post(
        keycloak_url(f"/admin/realms/{REALM}/users"),
        headers=admin_headers(),
        json={
            "username": request.email,
            "email": request.email,
            "firstName": request.first_name,
            "lastName": request.last_name,
            "enabled": True,
            "emailVerified": True,
            "credentials": [
                {"type": "password", "value": request.password, "temporary": False}
            ],
        },
        timeout=10,
    )
    if response.status_code == 409:
        raise HTTPException(status_code=409, detail="email_already_registered")
    if response.status_code != 201:
        raise HTTPException(status_code=502, detail="identity_provider_error")
    user_id = response.headers.get("Location", "").rstrip("/").split("/")[-1]
    role = httpx.get(
        keycloak_url(f"/admin/realms/{REALM}/roles/customer"),
        headers=admin_headers(),
        timeout=10,
    )
    if role.status_code == 200:
        mapping = httpx.post(
            keycloak_url(f"/admin/realms/{REALM}/users/{user_id}/role-mappings/realm"),
            headers=admin_headers(),
            json=[role.json()],
            timeout=10,
        )
        if mapping.status_code not in {201, 204}:
            raise HTTPException(status_code=502, detail="identity_provider_role_mapping_error")
    return {"user_id": user_id, "email": request.email, "status": "registered"}


@app.post("/v1/auth/login")
def login(request: LoginRequest) -> dict[str, Any]:
    return token_request(
        {
            "grant_type": "password",
            "username": request.email,
            "password": request.password,
            "scope": "openid",
        }
    )


@app.post("/v1/auth/refresh")
def refresh(request: RefreshRequest) -> dict[str, Any]:
    return token_request(
        {"grant_type": "refresh_token", "refresh_token": request.refresh_token}
    )


@app.post("/v1/auth/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(request: RefreshRequest) -> None:
    response = httpx.post(
        keycloak_url(f"/realms/{REALM}/protocol/openid-connect/logout"),
        data={"client_id": CLIENT_ID, "refresh_token": request.refresh_token},
        timeout=10,
    )
    if response.status_code not in {200, 204}:
        raise HTTPException(status_code=401, detail="logout_failed")


@app.get("/v1/auth/me")
def me(claims: dict[str, Any] = Depends(bearer_claims)) -> dict[str, Any]:
    return {
        "user_id": claims.get("sub"),
        "email": claims.get("email"),
        "preferred_username": claims.get("preferred_username"),
        "roles": claims.get("realm_access", {}).get("roles", []),
        "scope": claims.get("scope", "").split(),
    }


@app.post("/v1/auth/forgot-password", status_code=status.HTTP_202_ACCEPTED)
def forgot_password(request: ForgotPasswordRequest) -> dict[str, str]:
    users = httpx.get(
        keycloak_url(f"/admin/realms/{REALM}/users"),
        headers=admin_headers(),
        params={"email": request.email, "exact": "true"},
        timeout=10,
    )
    if users.status_code == 200 and users.json():
        user_id = users.json()[0]["id"]
        httpx.put(
            keycloak_url(f"/admin/realms/{REALM}/users/{user_id}/execute-actions-email"),
            headers=admin_headers(),
            params={
                "client_id": CLIENT_ID,
                "lifespan": "900",
                "redirect_uri": "http://127.0.0.1:8180",
            },
            json=["UPDATE_PASSWORD"],
            timeout=10,
        )
    return {"message": "If the account exists, a reset email has been sent"}


@app.post("/v1/auth/reset-password", status_code=status.HTTP_501_NOT_IMPLEMENTED)
def reset_password(_: ResetPasswordRequest) -> None:
    raise HTTPException(
        status_code=501,
        detail="Use the one time Keycloak reset link from Mailpit for the local MVP",
    )
