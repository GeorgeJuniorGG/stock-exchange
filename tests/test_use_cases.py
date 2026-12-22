"""Use-case tests with in-memory fakes (no database).

These prove the application layer wires the domain and the ports correctly, and
that the hexagonal seam holds: the same use cases run against fakes here and
against SQLAlchemy adapters in the integration tests.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest

from exchange.application.dtos import SubmitOrderCommand
from exchange.application.use_cases import (
    GetOrderStatus,
    OrderNotFoundError,
    SubmitOrder,
)
from exchange.domain.enums import OrderStatus, Side

from tests.fakes import FakeUnitOfWork

FAR_FUTURE = datetime.now(timezone.utc) + timedelta(days=1)


@pytest.fixture
def uow() -> FakeUnitOfWork:
    return FakeUnitOfWork()


def cmd(side: Side, price: str, qty: int, **kw) -> SubmitOrderCommand:
    return SubmitOrderCommand(
        broker_id=kw.get("broker_id", "broker-1"),
        owner_document=kw.get("owner_document", "doc-1"),
        side=side,
        symbol=kw.get("symbol", "AAPL"),
        price=Decimal(price),
        quantity=qty,
        expires_at=kw.get("expires_at", FAR_FUTURE),
    )


def test_submit_returns_identifier_and_open_status(uow):
    result = SubmitOrder(uow).execute(cmd(Side.ASK, "10", 1000))

    assert result.id
    assert result.status is OrderStatus.OPEN
    assert result.remaining_quantity == 1000
    assert uow.locked == ["AAPL"]  # symbol was locked during matching


def test_submit_matches_against_resting_order(uow):
    SubmitOrder(uow).execute(cmd(Side.ASK, "10", 1000))
    result = SubmitOrder(uow).execute(cmd(Side.BID, "10", 1000))

    assert result.status is OrderStatus.FILLED
    assert result.filled_quantity == 1000
    assert result.average_execution_price == Decimal("10")
    assert len(result.trades) == 1


def test_average_price_across_multiple_fills(uow):
    # Two asks at different prices, swept by one larger bid.
    SubmitOrder(uow).execute(cmd(Side.ASK, "10", 500))
    SubmitOrder(uow).execute(cmd(Side.ASK, "12", 500))
    result = SubmitOrder(uow).execute(cmd(Side.BID, "15", 1000))

    assert result.status is OrderStatus.FILLED
    # (10*500 + 12*500) / 1000 = 11
    assert result.average_execution_price == Decimal("11")
    assert len(result.trades) == 2


def test_get_status_reports_fills(uow):
    submitted = SubmitOrder(uow).execute(cmd(Side.ASK, "10", 1000))
    SubmitOrder(uow).execute(cmd(Side.BID, "10", 400))

    status = GetOrderStatus(uow).execute(submitted.id)

    assert status.status is OrderStatus.PARTIALLY_FILLED
    assert status.filled_quantity == 400
    assert status.remaining_quantity == 600
    assert len(status.trades) == 1


def test_get_status_unknown_order_raises(uow):
    with pytest.raises(OrderNotFoundError):
        GetOrderStatus(uow).execute("does-not-exist")
