# Mini Stock Exchange

A matching engine that receives buy (bid) and sell (ask) orders from brokers,
stores them, and matches them on submission. Built with FastAPI and PostgreSQL
in a hexagonal (ports-and-adapters) architecture.

## Matching rules

Implemented exactly as specified:

- **Match condition:** opposite sides of the same symbol where `bid.price >= ask.price`.
- **Execution price:** always the ask (seller) price. When a buyer bids above
  the ask, the buyer gets price improvement.
- **Price-time priority:** best price first; ties broken by earliest submission.
- **Partial fills:** each match trades the smaller of the bid's and the ask's
  quantities; whichever order has quantity left over keeps it open for later
  matches (sell 1000 meets buy 400 → 400 trade, the sell keeps 600 resting).
- **Expiration (lazy):** an order past its validity instant is never matched.
  Expired resting orders are marked `EXPIRED` when encountered; an order that is
  already expired on arrival trades nothing.
- **Match on submit:** every incoming order is matched against the resting book
  immediately, then any remainder rests for future orders.

## Architecture

Dependencies point inward. The domain knows nothing of the database or HTTP.

```
src/exchange/
  domain/        pure matching logic + repository ports (interfaces)
    models.py      Order, Trade
    order_book.py  price-time ordered book
    engine.py      MatchingEngine (all matching rules)
    ports.py       OrderRepository, TradeRepository (Protocols)
  application/   use cases that orchestrate domain + persistence
    use_cases.py   SubmitOrder, GetOrderStatus
    dtos.py        framework-free command/result objects
    unit_of_work.py  transactional boundary port
  infra/         adapters that implement the ports (PostgreSQL)
    orm.py         SQLAlchemy models (separate from domain entities)
    repositories.py  translate rows <-> domain objects
    locking.py     per-symbol advisory lock
    unit_of_work.py  SQLAlchemy-backed unit of work
    db.py          engine / session factory
  api/           FastAPI routers + Pydantic schemas
```

Why this shape: the matching engine is the part that must be correct, so it is
isolated as pure code with no I/O and tested exhaustively on its own. External
concerns (web, database) sit at the edges behind interfaces the core defines.

## Key design decisions

- **Money as `Decimal`, quantities as `int`.** Never floats for prices.
- **PostgreSQL is the source of truth.** On each submission the resting book is
  rebuilt from the database inside one transaction, matched, and the results
  persisted. State survives restarts.
- **Per-symbol serialization via Postgres advisory locks**
  (`pg_advisory_xact_lock`, keyed by a hash of the symbol). Matching for a
  symbol runs under this lock so concurrent submissions cannot corrupt
  price-time priority or quantity accounting. The lock is held for the
  transaction and works across multiple app instances.
- **Separate ORM models from domain entities.** Repositories translate between
  them, keeping SQLAlchemy out of the core. The cost is a little mapping code.
- **Schema via `create_all` on startup.** Fine for this exercise; production
  would use Alembic migrations.

## API

Interactive docs at `http://localhost:8000/docs` once running.

| Method | Path            | Purpose                                  |
|--------|-----------------|------------------------------------------|
| POST   | `/orders`       | Submit a bid/ask order; returns its id   |
| GET    | `/orders/{id}`  | Order status, fills, average price       |
| GET    | `/health`       | Liveness check                           |

Submit body:

```json
{
  "broker_id": "broker-1",
  "owner_document": "123.456.789-00",
  "side": "BID",
  "symbol": "AAPL",
  "price": "10.00",
  "quantity": 1000,
  "expires_at": "2030-01-01T00:00:00Z"
}
```

Response: `201 { "order_id": "<uuid>", "status": "OPEN" }`.

`expires_at` accepts ISO 8601 with or without a timezone; a naive value is
interpreted as UTC. An order already past its expiry is accepted but trades
nothing (lazy expiration).

## Running

Requires Docker with Compose.

```bash
docker compose up --build
```

The app waits for Postgres to be healthy, creates the schema, and serves on
port 8000. Try it:

```bash
curl -s localhost:8000/health

# submit a sell order
curl -s -X POST localhost:8000/orders -H 'content-type: application/json' -d '{
  "broker_id":"b1","owner_document":"doc","side":"ASK",
  "symbol":"AAPL","price":"10.00","quantity":1000,
  "expires_at":"2030-01-01T00:00:00Z"}'

# submit a matching buy order (executes at the ask price, 10.00)
curl -s -X POST localhost:8000/orders -H 'content-type: application/json' -d '{
  "broker_id":"b2","owner_document":"doc2","side":"BID",
  "symbol":"AAPL","price":"20.00","quantity":1000,
  "expires_at":"2030-01-01T00:00:00Z"}'

# check status (use an id returned above)
curl -s localhost:8000/orders/<order_id>
```

## Testing

```bash
# inside the container (recommended; matches the runtime)
docker compose run --rm app pytest -v

# or locally with Python 3.11+ and dev extras
pip install -e ".[dev]"
pytest -v
```

- `tests/test_matching_engine.py` — the engine against every rule and worked
  example in the spec. Each worked example from the brief maps to a named test:

  | Spec example | Test |
  |---|---|
  | Same price: sell 1000@10, buy 1000@10 → both @10 | `test_same_price_full_execution` |
  | No match: sell 1000@20, buy 1000@10 → none | `test_no_match_when_bid_below_ask` |
  | Price gap: sell 1000@10, buy 1000@20 → both @10 | `test_price_gap_executes_at_ask_price` (and `_when_bid_rests_first`) |
  | Partial: sell 1000, buy 500 → 500 traded | `test_partial_fill_seller_has_remainder` |
  | Multi-seller: sell 500 + sell 500, buy 1500 → 500 each, 500 left | `test_buyer_sweeps_two_sellers_with_remainder` |
  | Chronological: two sells 1000@10, buy 1000@10 → earliest fills | `test_chronological_priority_earliest_fills_first` |
  | Required order fields + returned id | `test_order_carries_all_required_spec_fields` |

  Plus price priority and both expiration cases.
- `tests/test_use_cases.py` — the use cases over in-memory fakes.
- `tests/test_api.py` — the HTTP layer end to end (validation, status codes,
  matching across requests), with the unit of work overridden by a fake so the
  tests need no database.
- `tests/test_integration_db.py` — the SQLAlchemy repositories, advisory lock,
  and transaction boundary against a real PostgreSQL. These run inside the
  container and skip automatically when no database is reachable, so the local
  suite stays hermetic.

The fakes live in `tests/fakes.py` and implement the same ports as the
SQLAlchemy adapters, which is what lets the same use cases run in tests and in
production.

## Scaling notes

- **Partition by symbol.** Each symbol's book is independent, so symbols can be
  sharded across worker processes/instances; a given symbol is always handled
  by one owner to preserve ordering. The advisory lock already makes
  multi-instance operation correct today.
- **Hot book in memory.** For throughput, keep each symbol's book in memory in
  its owning worker and persist asynchronously via an append-only event log,
  rather than rebuilding from the database per order.
- **Horizontal reads.** `GET /orders/{id}` is read-only and scales with read
  replicas.

## Scope (deliberately out)

These were left out to keep the exercise focused; each is a straightforward
extension:

- Authentication / authorization of brokers.
- Order cancellation and amendment.
- Market orders (all orders here are limit orders with a price).
- Real-time push of fills (WebSocket); status is polled via `GET`.
- Alembic migrations (schema is created on startup instead).
- A background sweeper for expired orders (expiration is handled lazily at match
  time, which is sufficient for correctness).
