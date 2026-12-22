"""Demo: drive the running API to show matching end to end.

Run the stack first (`docker compose up --build`), then in another shell:

    python scripts/demo.py

Walks through: resting a sell order, a crossing buy that executes at the ask
price, and a multi-seller sweep with price-time priority.
"""

from __future__ import annotations

import datetime as dt
import json
import os
import urllib.request

BASE = os.environ.get("BASE_URL", "http://localhost:8000")
FAR_FUTURE = (dt.datetime.now(dt.timezone.utc) + dt.timedelta(days=365)).isoformat()


def _post(path: str, payload: dict) -> dict:
    data = json.dumps(payload).encode()
    req = urllib.request.Request(
        BASE + path, data=data, headers={"Content-Type": "application/json"}
    )
    with urllib.request.urlopen(req) as resp:
        return json.load(resp)


def _get(path: str) -> dict:
    with urllib.request.urlopen(BASE + path) as resp:
        return json.load(resp)


def submit(side: str, price: str, qty: int, broker: str) -> dict:
    return _post(
        "/orders",
        {
            "broker_id": broker,
            "owner_document": f"doc-{broker}",
            "side": side,
            "symbol": "AAPL",
            "price": price,
            "quantity": qty,
            "expires_at": FAR_FUTURE,
        },
    )


def main() -> None:
    print("health:", _get("/health"))

    print("\n1) A rests an ASK 1000 @ 10")
    a = submit("ASK", "10.00", 1000, "A")
    print("   ->", a)

    print("\n2) B buys 1000 @ 20 -> executes at the ask price (10)")
    b = submit("BID", "20.00", 1000, "B")
    print("   ->", b)
    status = _get(f"/orders/{b['order_id']}")
    print("   fills:", [(t["quantity"], t["price"]) for t in status["trades"]])
    print("   average execution price:", status["average_execution_price"])


if __name__ == "__main__":
    main()
