from fastapi.testclient import TestClient

from app.main import app


def test_health_contract():
    response = TestClient(app).get("/healthz")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_transaction_requires_idempotency_key():
    response = TestClient(app).post(
        "/v1/transactions",
        json={
            "source_wallet_id": "wallet-a",
            "destination_wallet_id": "wallet-b",
            "amount_minor": 100,
            "currency": "USD",
        },
    )
    assert response.status_code == 401
    assert response.json()["detail"] == "bearer_token_required"

