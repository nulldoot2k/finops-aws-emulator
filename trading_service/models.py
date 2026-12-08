"""Immutable value objects and domain records for trading."""

from dataclasses import dataclass, field
from datetime import datetime, timezone
from decimal import Decimal
from enum import StrEnum
from uuid import UUID, uuid4


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class OrderSide(StrEnum):
    BUY = "BUY"
    SELL = "SELL"


class OrderType(StrEnum):
    LIMIT = "LIMIT"


class OrderStatus(StrEnum):
    OPEN = "OPEN"
    PARTIALLY_FILLED = "PARTIALLY_FILLED"
    FILLED = "FILLED"
    CANCELLED = "CANCELLED"


@dataclass(frozen=True)
class Wallet:
    wallet_id: str
    user_id: str
    currency: str
    balance_minor: int = 0
    version: int = 0


@dataclass(frozen=True)
class Instrument:
    symbol: str
    name: str
    currency: str = "USD"
    tick_size: Decimal = Decimal("0.01")
    active: bool = True


@dataclass
class Order:
    order_id: UUID
    user_id: str
    wallet_id: str
    symbol: str
    side: OrderSide
    order_type: OrderType
    quantity: int
    limit_price: Decimal
    remaining_quantity: int
    status: OrderStatus = OrderStatus.OPEN
    created_at: datetime = field(default_factory=utc_now)


@dataclass(frozen=True)
class Trade:
    trade_id: UUID
    symbol: str
    buy_order_id: UUID
    sell_order_id: UUID
    quantity: int
    price: Decimal
    executed_at: datetime = field(default_factory=utc_now)


@dataclass(frozen=True)
class LedgerEntry:
    entry_id: UUID
    user_id: str
    wallet_id: str
    kind: str
    amount_minor: int
    currency: str
    reference: str
    created_at: datetime = field(default_factory=utc_now)


@dataclass(frozen=True)
class PortfolioPosition:
    user_id: str
    symbol: str
    quantity: int = 0
    average_price: Decimal = Decimal("0")


@dataclass(frozen=True)
class AuditEvent:
    event_id: UUID
    actor_user_id: str
    action: str
    resource_type: str
    resource_id: str
    details: dict[str, str]
    created_at: datetime = field(default_factory=utc_now)
