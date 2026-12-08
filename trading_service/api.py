"""Optional FastAPI router for the trading domain.

The host application supplies a verified authentication dependency. Request
models intentionally do not contain user_id; ownership comes from the
authenticated principal only.
"""

from collections.abc import Callable
from decimal import Decimal
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field

from .auth import AuthenticatedPrincipal, require_scope
from .models import Instrument, OrderSide, Wallet
from .services import DomainError, TradingService, WalletService


class AmountRequest(BaseModel):
    amount_minor: int = Field(gt=0)


class OrderRequest(BaseModel):
    wallet_id: str = Field(min_length=3, max_length=64)
    symbol: str = Field(min_length=1, max_length=16)
    side: OrderSide
    quantity: int = Field(gt=0)
    limit_price: Decimal = Field(gt=0)


class InstrumentRequest(BaseModel):
    symbol: str = Field(min_length=1, max_length=16)
    name: str = Field(min_length=1, max_length=200)
    currency: str = Field(pattern=r"^[A-Z]{3}$")


class WalletRequest(BaseModel):
    wallet_id: str = Field(min_length=3, max_length=64)
    currency: str = Field(default="USD", pattern=r"^[A-Z]{3}$")


class PositionGrantRequest(BaseModel):
    target_user_id: str = Field(min_length=1, max_length=128)
    quantity: int = Field(gt=0)
    average_price: Decimal = Field(default=Decimal("0"), ge=0)


def build_router(
    wallet_service: WalletService,
    trading_service: TradingService,
    current_principal: Callable[[], AuthenticatedPrincipal],
) -> APIRouter:
    router = APIRouter(prefix="/v1/trading", tags=["trading"])
    principal = Annotated[AuthenticatedPrincipal, Depends(current_principal)]

    def domain_call(call):
        try:
            return call()
        except PermissionError as exc:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
        except DomainError as exc:
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc

    @router.post("/wallets", status_code=status.HTTP_201_CREATED)
    def create_wallet(request: WalletRequest, user: principal):
        domain_call(lambda: require_scope(user, "wallet:write"))
        if wallet_service.wallets.get(request.wallet_id):
            raise HTTPException(status_code=409, detail="wallet_already_exists")
        wallet = Wallet(request.wallet_id, user.user_id, request.currency)
        wallet_service.wallets.save(wallet)
        return wallet

    @router.get("/wallets/{wallet_id}")
    def get_wallet(wallet_id: str, user: principal):
        return domain_call(lambda: wallet_service.balance(user, wallet_id))

    @router.post("/wallets/{wallet_id}/deposit")
    def deposit(wallet_id: str, request: AmountRequest, user: principal):
        return domain_call(lambda: wallet_service.deposit(user, wallet_id, request.amount_minor))

    @router.post("/wallets/{wallet_id}/withdraw")
    def withdraw(wallet_id: str, request: AmountRequest, user: principal):
        return domain_call(lambda: wallet_service.withdraw(user, wallet_id, request.amount_minor))

    @router.post("/instruments", status_code=status.HTTP_201_CREATED)
    def create_instrument(request: InstrumentRequest, user: principal):
        instrument = Instrument(request.symbol, request.name, request.currency)
        domain_call(lambda: trading_service.add_instrument(user, instrument))
        return instrument

    @router.get("/instruments")
    def list_instruments(user: principal):
        domain_call(lambda: require_scope(user, "portfolio:read"))
        return trading_service.instruments.list()

    @router.post("/portfolios/{symbol}/grant")
    def grant_position(symbol: str, request: PositionGrantRequest, user: principal):
        return domain_call(
            lambda: trading_service.grant_position(
                user,
                request.target_user_id,
                symbol,
                request.quantity,
                request.average_price,
            )
        )

    @router.post("/orders", status_code=status.HTTP_201_CREATED)
    def create_order(request: OrderRequest, user: principal):
        order, trades = domain_call(lambda: trading_service.submit_limit_order(user, request.wallet_id, request.symbol, request.side, request.quantity, request.limit_price))
        return {"order": order, "trades": trades}

    @router.delete("/orders/{order_id}")
    def cancel_order(order_id: UUID, user: principal):
        return domain_call(lambda: trading_service.cancel_order(user, order_id))

    @router.get("/portfolios/{symbol}")
    def portfolio(symbol: str, user: principal):
        return domain_call(lambda: trading_service.portfolio(user, symbol))

    return router
