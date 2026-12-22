"""Application use cases.

These orchestrate the flow (transaction, lock, load, match, persist) but hold
no matching rules themselves -- all business logic lives in the domain engine.
"""

from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal

from exchange.domain.engine import MatchingEngine
from exchange.domain.models import Order, Trade
from exchange.domain.order_book import OrderBook

from .dtos import OrderStatusView, SubmitOrderCommand, TradeView
from .unit_of_work import UnitOfWork


class OrderNotFoundError(Exception):
    def __init__(self, order_id: str) -> None:
        super().__init__(f"order {order_id} not found")
        self.order_id = order_id


def _now() -> datetime:
    return datetime.now(timezone.utc)


class SubmitOrder:
    """Submit an order and match it against the resting book on arrival."""

    def __init__(self, uow: UnitOfWork, engine: MatchingEngine | None = None) -> None:
        self._uow = uow
        self._engine = engine or MatchingEngine()

    def execute(self, command: SubmitOrderCommand) -> OrderStatusView:
        order = Order(
            broker_id=command.broker_id,
            owner_document=command.owner_document,
            side=command.side,
            symbol=command.symbol,
            price=command.price,
            quantity=command.quantity,
            expires_at=command.expires_at,
        )

        with self._uow as uow:
            # Serialize matching for this symbol before reading the book, so
            # concurrent submissions cannot interleave and corrupt priority.
            uow.lock_symbol(order.symbol)

            book = OrderBook(order.symbol)
            resting = uow.orders.open_orders_for_symbol(order.symbol)
            for existing in resting:
                book.add(existing)

            trades = self._engine.match(order, book, _now())

            uow.orders.add(order)
            for existing in resting:
                uow.orders.save(existing)
            if trades:
                uow.trades.add_many(trades)

        # `trades` are exactly the fills this submission produced, so the view
        # is built from them directly -- no query needed after commit.
        return _build_status_view(order, trades)


class GetOrderStatus:
    """Fetch an order's current status together with its trades."""

    def __init__(self, uow: UnitOfWork) -> None:
        self._uow = uow

    def execute(self, order_id: str) -> OrderStatusView:
        with self._uow as uow:
            order = uow.orders.get(order_id)
            if order is None:
                raise OrderNotFoundError(order_id)
            trades = uow.trades.for_order(order_id)
        return _build_status_view(order, trades)


def _build_status_view(order: Order, trades: list[Trade]) -> OrderStatusView:
    trade_views = [
        TradeView(
            id=t.id,
            price=t.price,
            quantity=t.quantity,
            buy_order_id=t.buy_order_id,
            sell_order_id=t.sell_order_id,
            executed_at=t.executed_at,
        )
        for t in trades
    ]
    return OrderStatusView(
        id=order.id,
        broker_id=order.broker_id,
        owner_document=order.owner_document,
        side=order.side,
        symbol=order.symbol,
        price=order.price,
        quantity=order.quantity,
        remaining_quantity=order.remaining_quantity,
        filled_quantity=order.filled_quantity,
        status=order.status,
        average_execution_price=_average_price(trades),
        expires_at=order.expires_at,
        created_at=order.created_at,
        trades=trade_views,
    )


def _average_price(trades: list[Trade]) -> Decimal | None:
    total_qty = sum(t.quantity for t in trades)
    if total_qty == 0:
        return None
    total_value = sum(t.price * t.quantity for t in trades)
    return total_value / total_qty
