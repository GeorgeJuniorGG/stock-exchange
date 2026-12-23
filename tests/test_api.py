"""API integration tests.

Exercise the full HTTP stack (routing, Pydantic validation, status codes,
serialization) with the unit of work overridden by an in-memory fake, so the
tests are hermetic and need no database. The same use cases run here over the
fake and in production over the SQLAlchemy adapters -- the hexagonal seam.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

from exchange.api import deps
from exchange.api.main import create_app
from tests.fakes import FakeUnitOfWork

FAR_FUTURE = (datetime.now(timezone.utc) + timedelta(days=1)).isoformat()
PAST = (datetime.now(timezone.utc) - timedelta(days=1)).isoformat()


@pytest.fixture
def client() -> TestClient:
    app = create_app()
    # One shared fake store for the lifetime of the test, wired into both
    # use cases via a single factory override.
    shared_uow = FakeUnitOfWork()
    app.dependency_overrides[deps.get_submit_order] = lambda: _submit(shared_uow)
    app.dependency_overrides[deps.get_order_status] = lambda: _status(shared_uow)
    # Avoid hitting the real database during app startup.
    app.router.lifespan_context = _noop_lifespan
    return TestClient(app)


def _submit(uow):
    from exchange.application.use_cases import SubmitOrder

    return SubmitOrder(uow)


def _status(uow):
    from exchange.application.use_cases import GetOrderStatus

    return GetOrderStatus(uow)


from contextlib import asynccontextmanager  # noqa: E402


@asynccontextmanager
async def _noop_lifespan(app):
    yield


def order_payload(side: str, price: str, quantity: int, **overrides) -> dict:
    payload = {
        "broker_id": "broker-1",
        "owner_document": "doc-1",
        "side": side,
        "symbol": "AAPL",
        "price": price,
        "quantity": quantity,
        "expires_at": FAR_FUTURE,
    }
    payload.update(overrides)
    return payload


def test_submit_order_returns_201_and_id(client):
    resp = client.post("/orders", json=order_payload("ASK", "10", 1000))

    assert resp.status_code == 201
    body = resp.json()
    assert body["order_id"]
    assert body["status"] == "OPEN"


def test_submit_then_get_status(client):
    created = client.post("/orders", json=order_payload("ASK", "10", 1000)).json()

    resp = client.get(f"/orders/{created['order_id']}")

    assert resp.status_code == 200
    body = resp.json()
    assert body["id"] == created["order_id"]
    assert body["status"] == "OPEN"
    assert body["remaining_quantity"] == 1000
    assert body["trades"] == []


def test_matching_across_two_requests_produces_a_trade(client):
    client.post("/orders", json=order_payload("ASK", "10", 1000))
    buy = client.post("/orders", json=order_payload("BID", "20", 1000)).json()

    assert buy["status"] == "FILLED"

    status = client.get(f"/orders/{buy['order_id']}").json()
    assert status["filled_quantity"] == 1000
    assert len(status["trades"]) == 1
    assert float(status["trades"][0]["price"]) == 10.0  # executed at ask price


def test_get_unknown_order_returns_404(client):
    resp = client.get("/orders/nonexistent")
    assert resp.status_code == 404


def test_invalid_payload_returns_422(client):
    # Negative price violates gt=0.
    resp = client.post("/orders", json=order_payload("BID", "-5", 1000))
    assert resp.status_code == 422


def test_unknown_field_rejected(client):
    payload = order_payload("BID", "10", 1000)
    payload["unexpected"] = "nope"
    resp = client.post("/orders", json=payload)
    assert resp.status_code == 422



def test_naive_expires_at_is_accepted(client):
    # A timezone-less expires_at is valid ISO 8601; it must be accepted and
    # normalized, not cause a 500 when the engine compares instants.
    payload = order_payload("ASK", "10", 1000, expires_at="2999-01-01T00:00:00")
    resp = client.post("/orders", json=payload)
    assert resp.status_code == 201
    assert resp.json()["status"] == "OPEN"
