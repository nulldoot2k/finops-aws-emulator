from fastapi.testclient import TestClient

from auth_service import main


client = TestClient(main.app)


def test_healthz() -> None:
    response = client.get("/healthz")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_me_requires_bearer_token() -> None:
    response = client.get("/v1/auth/me")
    assert response.status_code == 401
    assert response.json()["detail"] == "bearer_token_required"


def test_forgot_password_is_neutral(monkeypatch) -> None:
    class FakeResponse:
        status_code = 200

        def json(self):
            return []

    monkeypatch.setattr(main, "admin_headers", lambda: {})
    monkeypatch.setattr(main.httpx, "get", lambda *args, **kwargs: FakeResponse())
    response = client.post(
        "/v1/auth/forgot-password", json={"email": "missing@example.com"}
    )
    assert response.status_code == 202
    assert "If the account exists" in response.json()["message"]
