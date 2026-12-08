"""Repository contracts and thread-safe in-memory implementations.

The interfaces map cleanly to DynamoDB repositories later: each record has a
stable identifier and no service depends on storage-specific behavior.
"""

from collections.abc import Iterable
from threading import RLock
from typing import Generic, Protocol, TypeVar
from uuid import UUID

from .models import (
    AuditEvent,
    Instrument,
    LedgerEntry,
    Order,
    PortfolioPosition,
    Wallet,
)

T = TypeVar("T")


class WalletRepository(Protocol):
    def get(self, wallet_id: str) -> Wallet | None: ...
    def save(self, wallet: Wallet) -> None: ...


class InstrumentRepository(Protocol):
    def get(self, symbol: str) -> Instrument | None: ...
    def save(self, instrument: Instrument) -> None: ...
    def list(self) -> list[Instrument]: ...


class OrderRepository(Protocol):
    def get(self, order_id: UUID) -> Order | None: ...
    def save(self, order: Order) -> None: ...
    def open_orders(self, symbol: str, side: str) -> list[Order]: ...


class PortfolioRepository(Protocol):
    def get(self, user_id: str, symbol: str) -> PortfolioPosition: ...
    def save(self, position: PortfolioPosition) -> None: ...


class LedgerRepository(Protocol):
    def append(self, entry: LedgerEntry) -> None: ...
    def list_for_user(self, user_id: str) -> list[LedgerEntry]: ...


class AuditRepository(Protocol):
    def append(self, event: AuditEvent) -> None: ...
    def list(self) -> list[AuditEvent]: ...


class InMemoryRepository(Generic[T]):
    def __init__(self) -> None:
        self._items: dict[object, T] = {}
        self._lock = RLock()

    def get_by_key(self, key: object) -> T | None:
        with self._lock:
            return self._items.get(key)

    def save_by_key(self, key: object, item: T) -> None:
        with self._lock:
            self._items[key] = item

    def values(self) -> list[T]:
        with self._lock:
            return list(self._items.values())


class InMemoryWalletRepository(InMemoryRepository[Wallet]):
    def get(self, wallet_id: str) -> Wallet | None:
        return self.get_by_key(wallet_id)

    def save(self, wallet: Wallet) -> None:
        self.save_by_key(wallet.wallet_id, wallet)


class InMemoryInstrumentRepository(InMemoryRepository[Instrument]):
    def get(self, symbol: str) -> Instrument | None:
        return self.get_by_key(symbol.upper())

    def save(self, instrument: Instrument) -> None:
        self.save_by_key(instrument.symbol.upper(), instrument)

    def list(self) -> list[Instrument]:
        return self.values()


class InMemoryOrderRepository(InMemoryRepository[Order]):
    def get(self, order_id: UUID) -> Order | None:
        return self.get_by_key(order_id)

    def save(self, order: Order) -> None:
        self.save_by_key(order.order_id, order)

    def open_orders(self, symbol: str, side: str) -> list[Order]:
        return sorted(
            (order for order in self.values() if order.symbol == symbol and order.side.value == side and order.status in {"OPEN", "PARTIALLY_FILLED"}),
            key=lambda order: order.created_at,
        )


class InMemoryPortfolioRepository(InMemoryRepository[PortfolioPosition]):
    def get(self, user_id: str, symbol: str) -> PortfolioPosition:
        return self.get_by_key((user_id, symbol)) or PortfolioPosition(user_id=user_id, symbol=symbol)

    def save(self, position: PortfolioPosition) -> None:
        self.save_by_key((position.user_id, position.symbol), position)


class InMemoryLedgerRepository:
    def __init__(self) -> None:
        self._entries: list[LedgerEntry] = []
        self._lock = RLock()

    def append(self, entry: LedgerEntry) -> None:
        with self._lock:
            self._entries.append(entry)

    def list_for_user(self, user_id: str) -> list[LedgerEntry]:
        with self._lock:
            return [entry for entry in self._entries if entry.user_id == user_id]


class InMemoryAuditRepository:
    def __init__(self) -> None:
        self._events: list[AuditEvent] = []
        self._lock = RLock()

    def append(self, event: AuditEvent) -> None:
        with self._lock:
            self._events.append(event)

    def list(self) -> list[AuditEvent]:
        with self._lock:
            return list(self._events)
