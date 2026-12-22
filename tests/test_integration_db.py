"""Integration tests against a real PostgreSQL database.

These exercise the SQLAlchemy repositories, the per-symbol advisory lock, and
the transaction boundary -- the parts the in-memory fakes cannot cover. They
run automatically inside the container (where `docker compose` provides
Postgres) and skip cleanly when no database is reachable, so the default local
suite stays hermetic.

Each test uses a unique symbol so runs do not interfere via the shared tables.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

from exchange.application.dtos import SubmitOrderCommand
from exchange.application.use_cases import GetOrderStatus, SubmitOrder
from exchange.config import settings
from exchange.domain.enums import OrderStatus, Side
from exchange.infra.orm import Base
from exchange.infra.unit_of_work import SqlAlchemyUnitOfWork

FAR_FUTURE = datetime.now(timezone.utc) + timedelta(days=1)


def _engine_or_skip():
    """Return an engine connected to the configured database, or skip."""
    try:
        engine = create_engine(settings.database_url, pool_pre_ping=True, future=True)
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        return engine
    except Exception as exc:  # noqa: BLE001 - any connection failure means skip
        pytest.skip(f"PostgreSQL not reachable ({exc!r}); skipping integration tests")


@pytest.fixture(scope="module")
def session_factory():
    engine = _engine_or_skip()
    Base.metadata.create_all(engine)
    return sessionmaker(bind=engine, expire_on_commit=False)


@pytest.fixture
def make_uow(session_factory):
    # A fresh UoW per logical transaction, all bound to the test engine.
    return lambda: SqlAlchemyUnitOfWork(session_factory=session_factory)


def _symbol() -> str:
    return "T" + uuid.uuid4().hex[:8].upper()


def _cmd(symbol: str, side: Side, price: str, qty: int) -> SubmitOrderCommand:
    return SubmitOrderCommand(
        broker_id="broker-1",
        owner_document="doc-1",
        side=side,
        symbol=symbol,
        price=Decimal(price),
        quantity=qty,
        expires_at=FAR_FUTURE,
    )


def test_submit_persists_and_status_roundtrips(make_uow):
    symbol = _symbol()
    submitted = SubmitOrder(make_uow()).execute(_cmd(symbol, Side.ASK, "10", 1000))

    status = GetOrderStatus(make_uow()).execute(submitted.id)

    assert status.id == submitted.id
    assert status.status is OrderStatus.OPEN
    assert status.remaining_quantity == 1000
    assert status.trades == []


def test_match_executes_at_ask_price_over_real_db(make_uow):
    symbol = _symbol()
    SubmitOrder(make_uow()).execute(_cmd(symbol, Side.ASK, "10", 1000))
    buy = SubmitOrder(make_uow()).execute(_cmd(symbol, Side.BID, "20", 1000))

    assert buy.status is OrderStatus.FILLED
    assert buy.average_execution_price == Decimal("10.0000")  # ask price, Numeric(18,4)
    assert len(buy.trades) == 1
    assert buy.trades[0].quantity == 1000


def test_partial_fill_persisted(make_uow):
    symbol = _symbol()
    sell = SubmitOrder(make_uow()).execute(_cmd(symbol, Side.ASK, "10", 1000))
    SubmitOrder(make_uow()).execute(_cmd(symbol, Side.BID, "10", 400))

    status = GetOrderStatus(make_uow()).execute(sell.id)

    assert status.status is OrderStatus.PARTIALLY_FILLED
    assert status.filled_quantity == 400
    assert status.remaining_quantity == 600
    assert len(status.trades) == 1


def test_price_time_priority_over_real_db(make_uow):
    symbol = _symbol()
    first = SubmitOrder(make_uow()).execute(_cmd(symbol, Side.ASK, "10", 1000))
    second = SubmitOrder(make_uow()).execute(_cmd(symbol, Side.ASK, "10", 1000))
    SubmitOrder(make_uow()).execute(_cmd(symbol, Side.BID, "10", 1000))

    first_status = GetOrderStatus(make_uow()).execute(first.id)
    second_status = GetOrderStatus(make_uow()).execute(second.id)

    assert first_status.status is OrderStatus.FILLED  # earlier order filled
    assert second_status.status is OrderStatus.OPEN
