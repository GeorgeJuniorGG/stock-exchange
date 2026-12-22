"""The resting order book for a single symbol.

Holds two sides. Ordering encodes price-time priority:

    bids: best (highest) price first; ties broken by earliest arrival.
    asks: best (lowest)  price first; ties broken by earliest arrival.

The book is intentionally a plain in-memory structure. The application layer
loads resting orders from the repository, builds a book, runs the engine, and
persists the results. Keeping the book free of I/O is what makes the matching
logic unit-testable without a database.
"""

from __future__ import annotations

from .enums import Side
from .models import Order


def _bid_rank(order: Order) -> tuple:
    # Higher price first -> negate price. Earlier time first -> created_at asc.
    return (-order.price, order.created_at)


def _ask_rank(order: Order) -> tuple:
    # Lower price first -> price asc. Earlier time first -> created_at asc.
    return (order.price, order.created_at)


class OrderBook:
    def __init__(self, symbol: str) -> None:
        self.symbol = symbol
        self._bids: list[Order] = []
        self._asks: list[Order] = []

    def _side_list(self, side: Side) -> list[Order]:
        return self._bids if side is Side.BID else self._asks

    def add(self, order: Order) -> None:
        if order.symbol != self.symbol:
            raise ValueError("order symbol does not match this book")
        side = self._side_list(order.side)
        side.append(order)
        side.sort(key=_bid_rank if order.side is Side.BID else _ask_rank)

    def best_bid(self) -> Order | None:
        return self._bids[0] if self._bids else None

    def best_ask(self) -> Order | None:
        return self._asks[0] if self._asks else None

    def remove(self, order: Order) -> None:
        self._side_list(order.side).remove(order)

    def bids(self) -> list[Order]:
        return list(self._bids)

    def asks(self) -> list[Order]:
        return list(self._asks)
