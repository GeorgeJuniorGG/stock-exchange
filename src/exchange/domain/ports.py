"""Ports: the interfaces the domain/application layers depend on.

Infrastructure provides adapters that implement these. Depending on these
abstractions (rather than on SQLAlchemy directly) is what makes the core
testable in isolation and keeps external concerns at the edges.
"""

from __future__ import annotations

from typing import Protocol

from .models import Order, Trade


class OrderRepository(Protocol):
    def add(self, order: Order) -> None:
        """Persist a newly created order."""
        ...

    def get(self, order_id: str) -> Order | None:
        """Load a single order by id, or None if it does not exist."""
        ...

    def save(self, order: Order) -> None:
        """Persist mutations (remaining_quantity, status) to an existing order."""
        ...

    def open_orders_for_symbol(self, symbol: str) -> list[Order]:
        """Return all still-matchable (OPEN / PARTIALLY_FILLED) orders for a symbol."""
        ...


class TradeRepository(Protocol):
    def add_many(self, trades: list[Trade]) -> None:
        """Persist the trades produced by a matching run."""
        ...

    def for_order(self, order_id: str) -> list[Trade]:
        """Return all trades in which the given order participated."""
        ...
