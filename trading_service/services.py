"""Wallet, order matching, settlement, portfolio and audit services."""

from decimal import Decimal
from threading import RLock
from uuid import UUID, uuid4

from .auth import AuthenticatedPrincipal, require_scope
from .models import (
    AuditEvent,
    Instrument,
    LedgerEntry,
    Order,
    OrderSide,
    OrderStatus,
    OrderType,
    PortfolioPosition,
    Trade,
    Wallet,
)
from .repositories import (
    AuditRepository,
    InstrumentRepository,
    LedgerRepository,
    OrderRepository,
    PortfolioRepository,
    WalletRepository,
)


class DomainError(ValueError):
    pass


class WalletService:
    def __init__(self, wallets: WalletRepository, ledger: LedgerRepository, audit: AuditRepository) -> None:
        self.wallets = wallets
        self.ledger = ledger
        self.audit = audit
        self._lock = RLock()

    def deposit(self, principal: AuthenticatedPrincipal, wallet_id: str, amount_minor: int) -> Wallet:
        require_scope(principal, "wallet:write")
        if amount_minor <= 0:
            raise DomainError("deposit amount must be positive")
        with self._lock:
            wallet = self._owned_wallet(principal, wallet_id)
            updated = Wallet(wallet.wallet_id, wallet.user_id, wallet.currency, wallet.balance_minor + amount_minor, wallet.version + 1)
            self.wallets.save(updated)
            self._record(principal.user_id, wallet, "DEPOSIT", amount_minor, f"deposit:{updated.version}")
            return updated

    def withdraw(self, principal: AuthenticatedPrincipal, wallet_id: str, amount_minor: int) -> Wallet:
        require_scope(principal, "wallet:write")
        if amount_minor <= 0:
            raise DomainError("withdrawal amount must be positive")
        with self._lock:
            wallet = self._owned_wallet(principal, wallet_id)
            if wallet.balance_minor < amount_minor:
                raise DomainError("insufficient wallet balance")
            updated = Wallet(wallet.wallet_id, wallet.user_id, wallet.currency, wallet.balance_minor - amount_minor, wallet.version + 1)
            self.wallets.save(updated)
            self._record(principal.user_id, wallet, "WITHDRAW", -amount_minor, f"withdraw:{updated.version}")
            return updated

    def balance(self, principal: AuthenticatedPrincipal, wallet_id: str) -> Wallet:
        require_scope(principal, "wallet:read")
        return self._owned_wallet(principal, wallet_id)

    def _owned_wallet(self, principal: AuthenticatedPrincipal, wallet_id: str) -> Wallet:
        wallet = self.wallets.get(wallet_id)
        if not wallet or wallet.user_id != principal.user_id:
            raise DomainError("wallet not found")
        return wallet

    def _record(self, user_id: str, wallet: Wallet, kind: str, amount: int, reference: str) -> None:
        self.ledger.append(LedgerEntry(uuid4(), user_id, wallet.wallet_id, kind, amount, wallet.currency, reference))
        self.audit.append(AuditEvent(uuid4(), user_id, kind.lower(), "wallet", wallet.wallet_id, {"amount_minor": str(amount)}))


class TradingService:
    def __init__(self, wallets: WalletRepository, instruments: InstrumentRepository, orders: OrderRepository, portfolios: PortfolioRepository, ledger: LedgerRepository, audit: AuditRepository) -> None:
        self.wallets = wallets
        self.instruments = instruments
        self.orders = orders
        self.portfolios = portfolios
        self.ledger = ledger
        self.audit = audit
        self._lock = RLock()

    def add_instrument(self, principal: AuthenticatedPrincipal, instrument: Instrument) -> None:
        require_scope(principal, "instrument:write")
        if not instrument.symbol.isupper() or not instrument.symbol.isalnum():
            raise DomainError("instrument symbol must be uppercase alphanumeric")
        self.instruments.save(instrument)
        self.audit.append(AuditEvent(uuid4(), principal.user_id, "instrument.created", "instrument", instrument.symbol, {}))

    def submit_limit_order(self, principal: AuthenticatedPrincipal, wallet_id: str, symbol: str, side: OrderSide, quantity: int, limit_price: Decimal) -> tuple[Order, list[Trade]]:
        require_scope(principal, "order:write")
        if quantity <= 0 or limit_price <= 0:
            raise DomainError("quantity and price must be positive")
        instrument = self.instruments.get(symbol)
        wallet = self.wallets.get(wallet_id)
        if not instrument or not instrument.active:
            raise DomainError("instrument not found or inactive")
        if not wallet or wallet.user_id != principal.user_id or wallet.currency != instrument.currency:
            raise DomainError("wallet is not owned by user or currency is invalid")
        if side == OrderSide.BUY and wallet.balance_minor < int(limit_price * quantity):
            raise DomainError("insufficient wallet balance for order")
        if side == OrderSide.SELL and self.portfolios.get(principal.user_id, symbol).quantity < quantity:
            raise DomainError("insufficient position")
        order = Order(uuid4(), principal.user_id, wallet_id, instrument.symbol, side, OrderType.LIMIT, quantity, limit_price, quantity)
        with self._lock:
            self.orders.save(order)
            trades = self._match(order)
            self.audit.append(AuditEvent(uuid4(), principal.user_id, "order.submitted", "order", str(order.order_id), {"symbol": symbol, "side": side.value}))
            return order, trades

    def cancel_order(self, principal: AuthenticatedPrincipal, order_id: UUID) -> Order:
        require_scope(principal, "order:write")
        order = self.orders.get(order_id)
        if not order or order.user_id != principal.user_id:
            raise DomainError("order not found")
        if order.status in {OrderStatus.FILLED, OrderStatus.CANCELLED}:
            raise DomainError("order cannot be cancelled")
        order.status = OrderStatus.CANCELLED
        self.orders.save(order)
        self.audit.append(AuditEvent(uuid4(), principal.user_id, "order.cancelled", "order", str(order_id), {}))
        return order

    def portfolio(self, principal: AuthenticatedPrincipal, symbol: str) -> PortfolioPosition:
        require_scope(principal, "portfolio:read")
        return self.portfolios.get(principal.user_id, symbol)

    def grant_position(
        self,
        principal: AuthenticatedPrincipal,
        target_user_id: str,
        symbol: str,
        quantity: int,
        average_price: Decimal,
    ) -> PortfolioPosition:
        """Issue simulated stock for a local operator demo.

        This is deliberately an operator-only local fixture. A production
        system would source positions from issuance/custody settlement rather
        than exposing a direct grant endpoint.
        """

        require_scope(principal, "instrument:write")
        if quantity <= 0 or average_price < 0:
            raise DomainError("quantity and average price must be non-negative")
        instrument = self.instruments.get(symbol)
        if not instrument or not instrument.active:
            raise DomainError("instrument not found or inactive")
        current = self.portfolios.get(target_user_id, instrument.symbol)
        updated = PortfolioPosition(
            target_user_id,
            instrument.symbol,
            current.quantity + quantity,
            average_price,
        )
        self.portfolios.save(updated)
        self.audit.append(
            AuditEvent(
                uuid4(),
                principal.user_id,
                "position.granted.local",
                "portfolio",
                instrument.symbol,
                {
                    "target_user_id": target_user_id,
                    "quantity": str(quantity),
                    "average_price": str(average_price),
                },
            )
        )
        return updated

    def _match(self, incoming: Order) -> list[Trade]:
        opposite = OrderSide.SELL if incoming.side == OrderSide.BUY else OrderSide.BUY
        candidates = self.orders.open_orders(incoming.symbol, opposite.value)
        if incoming.side == OrderSide.BUY:
            candidates = [order for order in candidates if incoming.limit_price >= order.limit_price]
        else:
            candidates = [order for order in candidates if incoming.limit_price <= order.limit_price]
        candidates.sort(key=lambda order: (order.limit_price if incoming.side == OrderSide.BUY else -order.limit_price, order.created_at))
        trades: list[Trade] = []
        for resting in candidates:
            if incoming.remaining_quantity == 0:
                break
            quantity = min(incoming.remaining_quantity, resting.remaining_quantity)
            trade = Trade(uuid4(), incoming.symbol, incoming.order_id if incoming.side == OrderSide.BUY else resting.order_id, resting.order_id if incoming.side == OrderSide.BUY else incoming.order_id, quantity, resting.limit_price)
            self._settle(trade, incoming, resting)
            incoming.remaining_quantity -= quantity
            resting.remaining_quantity -= quantity
            resting.status = OrderStatus.FILLED if resting.remaining_quantity == 0 else OrderStatus.PARTIALLY_FILLED
            self.orders.save(resting)
            trades.append(trade)
        incoming.status = OrderStatus.FILLED if incoming.remaining_quantity == 0 else (OrderStatus.PARTIALLY_FILLED if incoming.remaining_quantity < incoming.quantity else OrderStatus.OPEN)
        self.orders.save(incoming)
        return trades

    def _settle(self, trade: Trade, incoming: Order, resting: Order) -> None:
        buyer = incoming if incoming.side == OrderSide.BUY else resting
        seller = resting if incoming.side == OrderSide.BUY else incoming
        value = int(trade.price * trade.quantity)
        buyer_wallet = self.wallets.get(buyer.wallet_id)
        seller_wallet = self.wallets.get(seller.wallet_id)
        if not buyer_wallet or buyer_wallet.balance_minor < value:
            raise DomainError("buyer balance changed before settlement")
        seller_position = self.portfolios.get(seller.user_id, trade.symbol)
        if seller_position.quantity < trade.quantity:
            raise DomainError("seller position changed before settlement")
        self.wallets.save(Wallet(buyer_wallet.wallet_id, buyer_wallet.user_id, buyer_wallet.currency, buyer_wallet.balance_minor - value, buyer_wallet.version + 1))
        self.wallets.save(Wallet(seller_wallet.wallet_id, seller_wallet.user_id, seller_wallet.currency, seller_wallet.balance_minor + value, seller_wallet.version + 1))
        buyer_position = self.portfolios.get(buyer.user_id, trade.symbol)
        self.portfolios.save(PortfolioPosition(buyer.user_id, trade.symbol, buyer_position.quantity + trade.quantity, trade.price))
        self.portfolios.save(PortfolioPosition(seller.user_id, trade.symbol, seller_position.quantity - trade.quantity, seller_position.average_price))
        self.ledger.append(LedgerEntry(uuid4(), buyer.user_id, buyer.wallet_id, "TRADE_BUY", -value, buyer_wallet.currency, str(trade.trade_id)))
        self.ledger.append(LedgerEntry(uuid4(), seller.user_id, seller.wallet_id, "TRADE_SELL", value, seller_wallet.currency, str(trade.trade_id)))
        self.audit.append(AuditEvent(uuid4(), buyer.user_id, "trade.executed", "trade", str(trade.trade_id), {"symbol": trade.symbol, "quantity": str(trade.quantity), "price": str(trade.price)}))
