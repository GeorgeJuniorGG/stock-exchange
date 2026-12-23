"""Pydantic schemas: validation and serialization at the HTTP boundary.

These live only in the API layer. They are mapped to application DTOs on the
way in and built from application views on the way out, so the web framework
never leaks into the core.
"""

from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from exchange.domain.enums import OrderStatus, Side


class SubmitOrderRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    broker_id: str = Field(min_length=1, description="Identifier of the submitting broker")
    owner_document: str = Field(
        min_length=1, description="Document number of the order's owner"
    )
    side: Side = Field(description="BID (buy) or ASK (sell)")
    symbol: str = Field(min_length=1, max_length=16, description="Stock symbol, e.g. AAPL")
    price: Decimal = Field(gt=0, description="Limit price: max for a bid, min for an ask")
    quantity: int = Field(gt=0, description="Number of shares")
    expires_at: datetime = Field(description="Instant after which the order is no longer valid")

    @field_validator("expires_at")
    @classmethod
    def _ensure_timezone(cls, value: datetime) -> datetime:
        # Accept both naive and aware input; treat naive input as UTC so the
        # domain can compare instants without raising on mixed awareness.
        if value.tzinfo is None:
            return value.replace(tzinfo=timezone.utc)
        return value


class SubmitOrderResponse(BaseModel):
    order_id: str
    status: OrderStatus


class TradeResponse(BaseModel):
    id: str
    price: Decimal
    quantity: int
    buy_order_id: str
    sell_order_id: str
    executed_at: datetime


class OrderStatusResponse(BaseModel):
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
    trades: list[TradeResponse]
