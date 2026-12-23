"""SQLAlchemy repository adapters.

Each repository implements a domain port (see exchange.domain.ports) and owns
the translation between ORM rows and pure domain objects. Translation lives in
one place per entity so the mapping is not repeated across call sites.
"""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from exchange.domain.enums import OrderStatus, Side
from exchange.domain.models import Order, Trade

from .orm import OrderRow, TradeRow

_OPEN_STATUSES = (OrderStatus.OPEN.value, OrderStatus.PARTIALLY_FILLED.value)


def _row_to_order(row: OrderRow) -> Order:
    return Order(
        id=row.id,
        broker_id=row.broker_id,
        owner_document=row.owner_document,
        side=Side(row.side),
        symbol=row.symbol,
        price=row.price,
        quantity=row.quantity,
        remaining_quantity=row.remaining_quantity,
        status=OrderStatus(row.status),
        expires_at=row.expires_at,
        created_at=row.created_at,
    )


def _apply_order_to_row(order: Order, row: OrderRow) -> None:
    row.id = order.id
    row.broker_id = order.broker_id
    row.owner_document = order.owner_document
    row.side = order.side.value
    row.symbol = order.symbol
    row.price = order.price
    row.quantity = order.quantity
    row.remaining_quantity = order.remaining_quantity
    row.status = order.status.value
    row.expires_at = order.expires_at
    row.created_at = order.created_at


class SqlAlchemyOrderRepository:
    """Adapter implementing the OrderRepository port."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def add(self, order: Order) -> None:
        row = OrderRow()
        _apply_order_to_row(order, row)
        self._session.add(row)

    def get(self, order_id: str) -> Order | None:
        row = self._session.get(OrderRow, order_id)
        return _row_to_order(row) if row else None

    def save(self, order: Order) -> None:
        row = self._session.get(OrderRow, order.id)
        if row is None:
            raise KeyError(f"order {order.id} not found")
        _apply_order_to_row(order, row)

    def open_orders_for_symbol(self, symbol: str) -> list[Order]:
        stmt = (
            select(OrderRow)
            .where(OrderRow.symbol == symbol, OrderRow.status.in_(_OPEN_STATUSES))
            .order_by(OrderRow.created_at)
        )
        return [_row_to_order(r) for r in self._session.scalars(stmt)]


def _trade_to_row(trade: Trade) -> TradeRow:
    return TradeRow(
        id=trade.id,
        symbol=trade.symbol,
        buy_order_id=trade.buy_order_id,
        sell_order_id=trade.sell_order_id,
        price=trade.price,
        quantity=trade.quantity,
        executed_at=trade.executed_at,
    )


def _row_to_trade(row: TradeRow) -> Trade:
    return Trade(
        id=row.id,
        symbol=row.symbol,
        buy_order_id=row.buy_order_id,
        sell_order_id=row.sell_order_id,
        price=row.price,
        quantity=row.quantity,
        executed_at=row.executed_at,
    )


class SqlAlchemyTradeRepository:
    """Adapter implementing the TradeRepository port."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def add_many(self, trades: list[Trade]) -> None:
        self._session.add_all(_trade_to_row(t) for t in trades)

    def for_order(self, order_id: str) -> list[Trade]:
        stmt = select(TradeRow).where(
            (TradeRow.buy_order_id == order_id) | (TradeRow.sell_order_id == order_id)
        )
        return [_row_to_trade(r) for r in self._session.scalars(stmt)]
