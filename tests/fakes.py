"""In-memory fakes shared across tests.

A single implementation of the repository/unit-of-work ports, used both by the
use-case unit tests and the API integration tests, so the fakes are defined
once. Mirrors the SQLAlchemy adapters' observable behavior.
"""

from __future__ import annotations

from exchange.domain.models import Order, Trade


class FakeOrderRepository:
    def __init__(self, orders: dict[str, Order]) -> None:
        self._orders = orders

    def add(self, order: Order) -> None:
        self._orders[order.id] = order

    def get(self, order_id: str) -> Order | None:
        return self._orders.get(order_id)

    def save(self, order: Order) -> None:
        self._orders[order.id] = order

    def open_orders_for_symbol(self, symbol: str) -> list[Order]:
        matchable = [o for o in self._orders.values() if o.symbol == symbol and o.is_open()]
        return sorted(matchable, key=lambda o: o.created_at)


class FakeTradeRepository:
    def __init__(self, trades: list[Trade]) -> None:
        self._trades = trades

    def add_many(self, trades: list[Trade]) -> None:
        self._trades.extend(trades)

    def for_order(self, order_id: str) -> list[Trade]:
        return [t for t in self._trades if order_id in (t.buy_order_id, t.sell_order_id)]


class FakeUnitOfWork:
    """UoW over a shared in-memory store that survives across entries.

    Each `with` block is a logical transaction; the backing dicts/lists persist
    between them, the way a real database would persist committed rows.
    """

    def __init__(self) -> None:
        self._orders: dict[str, Order] = {}
        self._trades: list[Trade] = []
        self.locked: list[str] = []
        self.committed = False

    def __enter__(self) -> FakeUnitOfWork:
        self.orders = FakeOrderRepository(self._orders)
        self.trades = FakeTradeRepository(self._trades)
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        self.committed = exc_type is None

    def lock_symbol(self, symbol: str) -> None:
        self.locked.append(symbol)
