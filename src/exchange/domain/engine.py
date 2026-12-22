"""The matching engine.

Matching runs on submit: each incoming order is matched against the resting
book for its symbol until it can no longer trade, then any remainder rests.

Rules implemented here (straight from the specification):

* Match condition: opposite sides, same symbol, and bid.price >= ask.price.
* Execution price: always the ask (seller) price. When the buyer bid higher
  than the ask, the buyer gets price improvement.
* Price-time priority: the book is ordered so the top entry is always the
  best-priced, earliest order. Chronological order breaks price ties.
* Partial fills: each match trades min(remaining of the two orders).
* Expiration (lazy): an order whose validity window has passed is never matched.
  Expired resting orders are marked EXPIRED and dropped when encountered; an
  incoming order that is already expired rests as EXPIRED and trades nothing.
"""

from __future__ import annotations

from datetime import datetime

from .enums import Side
from .models import Order, Trade
from .order_book import OrderBook


class MatchingEngine:
    def match(self, incoming: Order, book: OrderBook, now: datetime) -> list[Trade]:
        """Match `incoming` against `book`. Mutates orders; returns new trades.

        The caller is responsible for persisting the incoming order, the
        mutated resting orders, and the returned trades inside one transaction.
        """
        if incoming.is_expired(now):
            incoming.mark_expired()
            return []

        trades: list[Trade] = []

        while incoming.is_open() and incoming.remaining_quantity > 0:
            resting = self._best_counterparty(incoming, book, now)
            if resting is None:
                break
            if not self._prices_cross(incoming, resting):
                break

            trades.append(self._execute(incoming, resting, book))

        # Whatever did not trade now rests in the book for future orders.
        if incoming.is_open() and incoming.remaining_quantity > 0:
            book.add(incoming)

        return trades

    def _best_counterparty(
        self, incoming: Order, book: OrderBook, now: datetime
    ) -> Order | None:
        """Return the best eligible resting order on the opposite side.

        Expired tops are marked and removed lazily until a live order surfaces.
        """
        picker = book.best_ask if incoming.side is Side.BID else book.best_bid
        while (resting := picker()) is not None:
            if resting.is_expired(now):
                resting.mark_expired()
                book.remove(resting)
                continue
            return resting
        return None

    @staticmethod
    def _prices_cross(incoming: Order, resting: Order) -> bool:
        bid, ask = MatchingEngine._as_bid_ask(incoming, resting)
        return bid.price >= ask.price

    def _execute(self, incoming: Order, resting: Order, book: OrderBook) -> Trade:
        bid, ask = self._as_bid_ask(incoming, resting)
        quantity = min(incoming.remaining_quantity, resting.remaining_quantity)
        price = ask.price  # execution always at the seller's price

        incoming.fill(quantity)
        resting.fill(quantity)
        if resting.remaining_quantity == 0:
            book.remove(resting)

        return Trade(
            symbol=incoming.symbol,
            buy_order_id=bid.id,
            sell_order_id=ask.id,
            price=price,
            quantity=quantity,
        )

    @staticmethod
    def _as_bid_ask(a: Order, b: Order) -> tuple[Order, Order]:
        """Return (bid, ask) regardless of which argument is which side."""
        return (a, b) if a.side is Side.BID else (b, a)
