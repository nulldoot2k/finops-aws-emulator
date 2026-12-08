import os
import uuid
from decimal import Decimal
from typing import Any

import boto3
from botocore.config import Config
from fastapi import FastAPI, Header, HTTPException, status
from pydantic import BaseModel, Field


REGION = os.getenv("AWS_REGION", "us-west-2")
ENDPOINT = os.getenv("AWS_ENDPOINT_URL", "https://127.0.0.1:9297")
TRANSACTIONS_TABLE = os.getenv("TRANSACTIONS_TABLE", "finops-transactions")
IDEMPOTENCY_TABLE = os.getenv("IDEMPOTENCY_TABLE", "finops-idempotency")


class TransactionRequest(BaseModel):
    source_wallet_id: str = Field(min_length=3, max_length=64)
    destination_wallet_id: str = Field(min_length=3, max_length=64)
    amount_minor: int = Field(gt=0, le=10_000_000)
    currency: str = Field(pattern=r"^[A-Z]{3}$")


class TransactionResponse(BaseModel):
    transaction_id: str
    status: str
    source_wallet_id: str
    destination_wallet_id: str
    amount_minor: int
    currency: str


def dynamodb_resource():
    return boto3.resource(
        "dynamodb",
        region_name=REGION,
        endpoint_url=ENDPOINT,
        config=Config(retries={"max_attempts": 2}),
    )


def transaction_table():
    return dynamodb_resource().Table(TRANSACTIONS_TABLE)


def idempotency_table():
    return dynamodb_resource().Table(IDEMPOTENCY_TABLE)


app = FastAPI(title="FinOps Transaction Service", version="0.1.0")


@app.get("/healthz")
def healthz() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/readyz")
def readyz() -> dict[str, str]:
    try:
        transaction_table().load()
        idempotency_table().load()
    except Exception as exc:  # pragma: no cover - exercised by integration runtime
        raise HTTPException(status_code=503, detail="persistence_not_ready") from exc
    return {"status": "ready"}


@app.post("/v1/transactions", response_model=TransactionResponse, status_code=status.HTTP_201_CREATED)
def create_transaction(
    request: TransactionRequest,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
) -> TransactionResponse:
    if not idempotency_key or len(idempotency_key) > 128:
        raise HTTPException(status_code=400, detail="Idempotency-Key header is required")
    if request.source_wallet_id == request.destination_wallet_id:
        raise HTTPException(status_code=422, detail="source and destination must differ")

    key = {"idempotency_key": idempotency_key}
    existing = idempotency_table().get_item(Key=key).get("Item")
    if existing:
        return TransactionResponse(**existing["response"])

    transaction_id = str(uuid.uuid4())
    response: dict[str, Any] = {
        "transaction_id": transaction_id,
        "status": "POSTED",
        "source_wallet_id": request.source_wallet_id,
        "destination_wallet_id": request.destination_wallet_id,
        "amount_minor": request.amount_minor,
        "currency": request.currency,
    }
    transaction_table().put_item(
        Item={**response, "amount_minor": Decimal(request.amount_minor)},
        ConditionExpression="attribute_not_exists(transaction_id)",
    )
    idempotency_table().put_item(
        Item={"idempotency_key": idempotency_key, "response": response},
        ConditionExpression="attribute_not_exists(idempotency_key)",
    )
    return TransactionResponse(**response)


@app.get("/v1/transactions/{transaction_id}", response_model=TransactionResponse)
def get_transaction(transaction_id: str) -> TransactionResponse:
    result = transaction_table().get_item(Key={"transaction_id": transaction_id})
    item = result.get("Item")
    if not item:
        raise HTTPException(status_code=404, detail="transaction_not_found")
    item["amount_minor"] = int(item["amount_minor"])
    return TransactionResponse(**item)

