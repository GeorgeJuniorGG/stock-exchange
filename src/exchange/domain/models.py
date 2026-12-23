"""Core domain entities: Order and Trade.

These are pure Python objects with no knowledge of the database or the web
layer. All monetary values use Decimal to avoid binary floating-point rounding
errors; quantities are integers (whole shares).
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from decimal import Decimal

from .enums import OrderStatus, Side


def _new_id() -> str:
    return str(uuid.uuid4())


def _now() -> datetime:
    return datetime.now(timezone.utc)


@dataclass
class Order:
    """A single buy or sell order submitted by a broker.

    Identity fields (broker_id, owner_document, side, symbol, price, original
    quantity, expires_at) are set at creation and never change. Only
    `remaining_quantity` and `status` evolve as the order is matched.
    """

    broker_id: str
    owner_document: str
    side: Side
    symbol: str
    price: Decimal
    quantity: int
    expires_at: datetime
    id: str = field(default_factory=_new_id)
    created_at: datetime = field(default_factory=_now)
    remaining_quantity: int | None = None
    status: OrderStatus = OrderStatus.OPEN

    def __post_init__(self) -> None:
        if self.quantity <= 0:
            raise ValueError("quantity must be positive")
        if self.price <= 0:
            raise ValueError("price must be positive")
        if self.remaining_quantity is None:
            self.remaining_quantity = self.quantity

    @property
    def filled_quantity(self) -> int:
        return self.quantity - self.remaining_quantity

    def is_expired(self, now: datetime) -> bool:
        # Treat a naive expires_at as UTC so comparison never raises on mixed
        # timezone awareness. The API normalizes input, but the domain stays
        # self-protecting for any caller.
        expires_at = self.expires_at
        if expires_at.tzinfo is None:
            expires_at = expires_at.replace(tzinfo=timezone.utc)
        return now >= expires_at

    def is_open(self) -> bool:
        """Still eligible to match (has remaining quantity and not terminal)."""
        return self.status in (OrderStatus.OPEN, OrderStatus.PARTIALLY_FILLED)

    def fill(self, quantity: int) -> None:
        """Reduce remaining quantity by `quantity` and advance the status."""
        if quantity <= 0:
            raise ValueError("fill quantity must be positive")
        if quantity > self.remaining_quantity:
            raise ValueError("cannot fill more than the remaining quantity")
        self.remaining_quantity -= quantity
        self.status = (
            OrderStatus.FILLED if self.remaining_quantity == 0 else OrderStatus.PARTIALLY_FILLED
        )

    def mark_expired(self) -> None:
        self.status = OrderStatus.EXPIRED


@dataclass(frozen=True)
class Trade:
    """An immutable record of a match between a buy order and a sell order.

    `price` is always the ask (seller) price, per the exchange rules.
    """

    symbol: str
    buy_order_id: str
    sell_order_id: str
    price: Decimal
    quantity: int
    id: str = field(default_factory=_new_id)
    executed_at: datetime = field(default_factory=_now)
