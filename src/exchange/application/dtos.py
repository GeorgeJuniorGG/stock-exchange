"""Data transfer objects for the application layer.

Plain dataclasses so the use cases depend on neither Pydantic (web) nor
SQLAlchemy (persistence). The API layer maps HTTP schemas to/from these.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal

from exchange.domain.enums import OrderStatus, Side


@dataclass(frozen=True)
class SubmitOrderCommand:
    broker_id: str
    owner_document: str
    side: Side
    symbol: str
    price: Decimal
    quantity: int
    expires_at: datetime


@dataclass(frozen=True)
class TradeView:
    id: str
    price: Decimal
    quantity: int
    buy_order_id: str
    sell_order_id: str
    executed_at: datetime


@dataclass(frozen=True)
class OrderStatusView:
    id: str
    broker_id: str
    owner_document: str
    side: Side
    symbol: str
    price: Decimal
    quantity: int
    remaining_quantity: int
    filled_quantity: int
    status: OrderStatus
    average_execution_price: Decimal | None
    expires_at: datetime
    created_at: datetime
    trades: list[TradeView]
