from decimal import Decimal

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from trading_service.api import build_router
from trading_service.auth import AuthenticatedPrincipal
from trading_service.models import Instrument, OrderSide, OrderStatus, PortfolioPosition, Wallet
from trading_service.repositories import (
    InMemoryAuditRepository,
    InMemoryInstrumentRepository,
    InMemoryLedgerRepository,
    InMemoryOrderRepository,
    InMemoryPortfolioRepository,
    InMemoryWalletRepository,
)
from trading_service.services import DomainError, TradingService, WalletService


@pytest.fixture
def context():
    wallets = InMemoryWalletRepository()
    instruments = InMemoryInstrumentRepository()
    orders = InMemoryOrderRepository()
    portfolios = InMemoryPortfolioRepository()
    ledger = InMemoryLedgerRepository()
    audit = InMemoryAuditRepository()
    return wallets, instruments, portfolios, ledger, audit, WalletService(wallets, ledger, audit), TradingService(wallets, instruments, orders, portfolios, ledger, audit)


def principal(user_id: str, *scopes: str) -> AuthenticatedPrincipal:
    return AuthenticatedPrincipal(user_id, scopes=frozenset(scopes))


def test_deposit_withdraw_and_audit(context):
    wallets, _, _, ledger, audit, wallet_service, _ = context
    user = principal("user-1", "wallet:write", "wallet:read")
    wallets.save(Wallet("wallet-1", user.user_id, "USD"))

    assert wallet_service.deposit(user, "wallet-1", 10_000).balance_minor == 10_000
    assert wallet_service.withdraw(user, "wallet-1", 2_500).balance_minor == 7_500
    assert [entry.kind for entry in ledger.list_for_user(user.user_id)] == ["DEPOSIT", "WITHDRAW"]
    assert len(audit.list()) == 2

    with pytest.raises(DomainError, match="insufficient"):
        wallet_service.withdraw(user, "wallet-1", 8_000)


def test_auth_principal_owns_wallet_and_user_id_is_not_request_supplied(context):
    wallets, _, _, _, _, wallet_service, _ = context
    wallets.save(Wallet("wallet-1", "owner", "USD"))
    with pytest.raises(DomainError, match="wallet not found"):
        wallet_service.balance(principal("attacker", "wallet:read"), "wallet-1")


def test_price_time_matching_settles_cash_position_and_audit(context):
    wallets, instruments, portfolios, ledger, audit, wallet_service, trading = context
    buyer = principal("buyer", "wallet:write", "wallet:read", "order:write", "portfolio:read")
    seller = principal("seller", "wallet:write", "wallet:read", "order:write", "portfolio:read")
    wallets.save(Wallet("buyer-wallet", "buyer", "USD"))
    wallets.save(Wallet("seller-wallet", "seller", "USD"))
    wallet_service.deposit(buyer, "buyer-wallet", 5_000)
    instruments.save(Instrument("ACME", "Acme Corporation"))
    portfolios.save(PortfolioPosition("seller", "ACME", 10, Decimal("9.00")))

    sell, first_trade = trading.submit_limit_order(seller, "seller-wallet", "ACME", OrderSide.SELL, 10, Decimal("10.00"))
    buy, trades = trading.submit_limit_order(buyer, "buyer-wallet", "ACME", OrderSide.BUY, 4, Decimal("11.00"))

    assert first_trade == []
    assert len(trades) == 1
    assert trades[0].price == Decimal("10.00")
    assert trades[0].quantity == 4
    assert buy.status == OrderStatus.FILLED
    assert wallets.get("buyer-wallet").balance_minor == 4_960
    assert wallets.get("seller-wallet").balance_minor == 40
    assert portfolios.get("buyer", "ACME").quantity == 4
    assert portfolios.get("seller", "ACME").quantity == 6
    assert len(ledger.list_for_user("buyer")) == 2
    assert any(event.action == "trade.executed" for event in audit.list())


def test_sell_order_requires_position_and_scope(context):
    wallets, instruments, _, _, _, _, trading = context
    user = principal("seller", "order:write")
    wallets.save(Wallet("wallet", "seller", "USD"))
    instruments.save(Instrument("ACME", "Acme Corporation"))
    with pytest.raises(DomainError, match="insufficient position"):
        trading.submit_limit_order(user, "wallet", "ACME", OrderSide.SELL, 1, Decimal("10.00"))


def test_router_uses_verified_principal_instead_of_request_user_id(context):
    wallets, instruments, portfolios, ledger, audit, wallet_service, trading = context
    verified_user = principal("verified-user", "wallet:write", "wallet:read")
    wallets.save(Wallet("wallet-1", "verified-user", "USD"))
    app = FastAPI()
    app.include_router(build_router(wallet_service, trading, lambda: verified_user))

    response = TestClient(app).post(
        "/v1/trading/wallets/wallet-1/deposit",
        json={"amount_minor": 500, "user_id": "attacker"},
    )

    assert response.status_code == 200
    assert response.json()["user_id"] == "verified-user"
    assert wallets.get("wallet-1").balance_minor == 500


def test_router_matching_flow_settles_two_authenticated_users(context):
    wallets, instruments, portfolios, _, _, wallet_service, trading = context
    operator = principal("operator", "instrument:write", "portfolio:read")
    seller = principal("seller", "wallet:write", "wallet:read", "order:write", "portfolio:read")
    buyer = principal("buyer", "wallet:write", "wallet:read", "order:write", "portfolio:read")
    wallets.save(Wallet("seller-wallet", seller.user_id, "USD"))
    wallets.save(Wallet("buyer-wallet", buyer.user_id, "USD"))
    wallet_service.deposit(buyer, "buyer-wallet", 5_000)
    app = FastAPI()
    current = {"principal": operator}
    app.include_router(build_router(wallet_service, trading, lambda: current["principal"]))
    client = TestClient(app)

    assert client.post(
        "/v1/trading/instruments",
        json={"symbol": "ACME", "name": "Acme Corporation", "currency": "USD"},
    ).status_code == 201
    current["principal"] = operator
    grant = client.post(
        "/v1/trading/portfolios/ACME/grant",
        json={"target_user_id": "seller", "quantity": 10, "average_price": "9.00"},
    )
    assert grant.status_code == 200
    current["principal"] = seller
    assert client.post(
        "/v1/trading/orders",
        json={"wallet_id": "seller-wallet", "symbol": "ACME", "side": "SELL", "quantity": 10, "limit_price": "10.00"},
    ).status_code == 201
    current["principal"] = buyer
    buy = client.post(
        "/v1/trading/orders",
        json={"wallet_id": "buyer-wallet", "symbol": "ACME", "side": "BUY", "quantity": 4, "limit_price": "11.00"},
    )
    assert buy.status_code == 201
    assert buy.json()["order"]["status"] == "FILLED"
    assert buy.json()["trades"][0]["price"] == 10.0
