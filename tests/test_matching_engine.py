"""Unit tests for the matching engine.

Each test maps to a rule or worked example from the specification. The engine
is exercised with plain domain objects only -- no database, no web layer.
"""

from __future__ import annotations

import itertools
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest

from exchange.domain.engine import MatchingEngine
from exchange.domain.enums import OrderStatus, Side
from exchange.domain.models import Order
from exchange.domain.order_book import OrderBook

SYMBOL = "AAPL"
NOW = datetime(2026, 1, 1, 12, 0, 0, tzinfo=timezone.utc)
FAR_FUTURE = NOW + timedelta(days=1)

# Monotonic clock so created_at reflects submission order deterministically.
_clock = itertools.count()


def make_order(
    side: Side,
    price: str | Decimal,
    quantity: int,
    *,
    created_at: datetime | None = None,
    expires_at: datetime = FAR_FUTURE,
    broker_id: str = "broker-1",
    owner_document: str = "doc-1",
    symbol: str = SYMBOL,
) -> Order:
    seq = next(_clock)
    order = Order(
        broker_id=broker_id,
        owner_document=owner_document,
        side=side,
        symbol=symbol,
        price=Decimal(price),
        quantity=quantity,
        expires_at=expires_at,
    )
    # Deterministic ordering: default created_at increments per call.
    order.created_at = created_at or (NOW + timedelta(microseconds=seq))
    return order


@pytest.fixture
def engine() -> MatchingEngine:
    return MatchingEngine()


@pytest.fixture
def book() -> OrderBook:
    return OrderBook(SYMBOL)


def submit(engine, book, order):
    return engine.match(order, book, NOW)


# --- Spec example: same price -------------------------------------------------
# PDF: "A wants to sell 1000 AAPL stock at $10 / B wants to buy 1000 AAPL stock
#       at $10 / A and B's orders both get executed at $10."


def test_same_price_full_execution(engine, book):
    ask = make_order(Side.ASK, "10", 1000)
    submit(engine, book, ask)

    bid = make_order(Side.BID, "10", 1000)
    trades = submit(engine, book, bid)

    assert len(trades) == 1
    assert trades[0].price == Decimal("10")
    assert trades[0].quantity == 1000
    assert ask.status is OrderStatus.FILLED
    assert bid.status is OrderStatus.FILLED
    assert ask.remaining_quantity == 0
    assert bid.remaining_quantity == 0


# --- Spec example: no match ---------------------------------------------------
# PDF: "A wants to sell 1000 AAPL stock at $20 / B wants to buy 1000 AAPL stock
#       at $10 / None of the orders are executed."


def test_no_match_when_bid_below_ask(engine, book):
    ask = make_order(Side.ASK, "20", 1000)
    submit(engine, book, ask)

    bid = make_order(Side.BID, "10", 1000)
    trades = submit(engine, book, bid)

    assert trades == []
    assert ask.status is OrderStatus.OPEN
    assert bid.status is OrderStatus.OPEN
    assert book.best_ask() is ask
    assert book.best_bid() is bid


# --- Spec example: price gap -> executes at ask price -------------------------
# PDF: "A wants to sell 1000 AAPL stock at $10 / B wants to buy 1000 AAPL stock
#       at $20 / A and B's orders both get executed at $10."


def test_price_gap_executes_at_ask_price(engine, book):
    ask = make_order(Side.ASK, "10", 1000)
    submit(engine, book, ask)

    bid = make_order(Side.BID, "20", 1000)
    trades = submit(engine, book, bid)

    assert len(trades) == 1
    assert trades[0].price == Decimal("10")  # seller price, not 20
    assert trades[0].quantity == 1000


def test_price_gap_when_bid_rests_first(engine, book):
    # Reverse arrival order: resting buyer at 20, incoming seller at 10.
    bid = make_order(Side.BID, "20", 1000)
    submit(engine, book, bid)

    ask = make_order(Side.ASK, "10", 1000)
    trades = submit(engine, book, ask)

    assert len(trades) == 1
    assert trades[0].price == Decimal("10")  # still the ask price


# --- Spec example: partial fill (one maker, smaller taker) --------------------
# PDF: "If A wants to sell 1000 and B wants to buy 500 with matching prices,
#       A will sell 500 to B."


def test_partial_fill_seller_has_remainder(engine, book):
    ask = make_order(Side.ASK, "10", 1000)
    submit(engine, book, ask)

    bid = make_order(Side.BID, "10", 500)
    trades = submit(engine, book, bid)

    assert len(trades) == 1
    assert trades[0].quantity == 500
    assert bid.status is OrderStatus.FILLED
    assert ask.status is OrderStatus.PARTIALLY_FILLED
    assert ask.remaining_quantity == 500
    assert book.best_ask() is ask  # remainder still resting


# --- Spec example: multiple sellers, one larger buyer -------------------------
# PDF: "If A wants to sell 500, B wants to sell 500 and C wants to buy 1500 with
#       matching prices, A and B will sell 500 each and C will have 500
#       remaining to be bought."


def test_buyer_sweeps_two_sellers_with_remainder(engine, book):
    a = make_order(Side.ASK, "10", 500, broker_id="A")
    b = make_order(Side.ASK, "10", 500, broker_id="B")
    submit(engine, book, a)
    submit(engine, book, b)

    c = make_order(Side.BID, "10", 1500, broker_id="C")
    trades = submit(engine, book, c)

    assert len(trades) == 2
    assert sum(t.quantity for t in trades) == 1000
    assert trades[0].quantity == 500  # A sells 500
    assert trades[1].quantity == 500  # B sells 500
    assert trades[0].sell_order_id == a.id  # A (earlier) fills before B
    assert trades[1].sell_order_id == b.id
    assert a.status is OrderStatus.FILLED
    assert b.status is OrderStatus.FILLED
    assert c.status is OrderStatus.PARTIALLY_FILLED
    assert c.remaining_quantity == 500
    assert book.best_bid() is c  # buyer's remainder now rests


# --- Spec example: chronological priority breaks price ties -------------------
# PDF: "If both A and B want to sell 1000 at $10 and C wants to buy 1000 at $10,
#       whoever submitted their order first between A and B would get executed."


def test_chronological_priority_earliest_fills_first(engine, book):
    first = make_order(Side.ASK, "10", 1000, broker_id="A")
    second = make_order(Side.ASK, "10", 1000, broker_id="B")
    submit(engine, book, first)
    submit(engine, book, second)

    buyer = make_order(Side.BID, "10", 1000, broker_id="C")
    trades = submit(engine, book, buyer)

    assert len(trades) == 1
    assert trades[0].sell_order_id == first.id  # A (earlier) filled, not B
    assert first.status is OrderStatus.FILLED
    assert second.status is OrderStatus.OPEN


# --- Price priority: best price fills before worse price ----------------------


def test_best_priced_ask_fills_first(engine, book):
    expensive = make_order(Side.ASK, "12", 1000)
    cheap = make_order(Side.ASK, "10", 1000)
    submit(engine, book, expensive)
    submit(engine, book, cheap)

    buyer = make_order(Side.BID, "15", 1000)
    trades = submit(engine, book, buyer)

    assert len(trades) == 1
    assert trades[0].sell_order_id == cheap.id
    assert trades[0].price == Decimal("10")


# --- Expiration (lazy) --------------------------------------------------------


def test_expired_resting_order_is_not_matched(engine, book):
    stale = make_order(Side.ASK, "10", 1000, expires_at=NOW - timedelta(seconds=1))
    # Place it directly in the book (bypassing match, which would expire on submit).
    book.add(stale)

    buyer = make_order(Side.BID, "10", 1000)
    trades = submit(engine, book, buyer)

    assert trades == []
    assert stale.status is OrderStatus.EXPIRED
    assert book.best_bid() is buyer  # buyer rests, nothing to trade with


def test_incoming_expired_order_trades_nothing(engine, book):
    resting = make_order(Side.ASK, "10", 1000)
    submit(engine, book, resting)

    expired_buyer = make_order(Side.BID, "10", 1000, expires_at=NOW - timedelta(seconds=1))
    trades = submit(engine, book, expired_buyer)

    assert trades == []
    assert expired_buyer.status is OrderStatus.EXPIRED
    assert resting.status is OrderStatus.OPEN


def test_naive_expires_at_does_not_crash_matching(engine, book):
    # A naive (timezone-less) expires_at must not raise when compared to the
    # timezone-aware match clock. Here the naive instant is far in the future,
    # so the order matches normally rather than being treated as expired.
    naive_future = datetime(2999, 1, 1)  # no tzinfo on purpose
    assert naive_future.tzinfo is None

    ask = make_order(Side.ASK, "10", 1000, expires_at=naive_future)
    submit(engine, book, ask)
    bid = make_order(Side.BID, "10", 1000, expires_at=naive_future)
    trades = submit(engine, book, bid)

    assert len(trades) == 1
    assert trades[0].price == Decimal("10")


# --- Invariants ---------------------------------------------------------------


def test_order_carries_all_required_spec_fields():
    # PDF: an order should at least contain a broker identifier, the owner's
    # document number, the order type (bid/ask), the validity instant, the
    # stock symbol, the submitted value, and the quantity. Submitting also
    # returns an identifier.
    order = Order(
        broker_id="broker-9",
        owner_document="123.456.789-00",
        side=Side.ASK,
        symbol="AAPL",
        price=Decimal("12.34"),
        quantity=250,
        expires_at=FAR_FUTURE,
    )

    assert order.broker_id == "broker-9"
    assert order.owner_document == "123.456.789-00"
    assert order.side is Side.ASK
    assert order.expires_at == FAR_FUTURE
    assert order.symbol == "AAPL"
    assert order.price == Decimal("12.34")
    assert order.quantity == 250
    assert order.id  # identifier returned to the broker


def test_order_rejects_non_positive_quantity():
    with pytest.raises(ValueError):
        make_order(Side.BID, "10", 0)


def test_order_rejects_non_positive_price():
    with pytest.raises(ValueError):
        make_order(Side.BID, "0", 100)
