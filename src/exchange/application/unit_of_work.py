"""Unit-of-work port.

Groups the repositories and the per-symbol lock under one transactional scope.
The application layer depends on this abstraction; infrastructure supplies a
SQLAlchemy-backed implementation. Entering the context opens a transaction;
leaving it commits on success or rolls back on error.
"""

from __future__ import annotations

from typing import Protocol, runtime_checkable

from exchange.domain.ports import OrderRepository, TradeRepository


@runtime_checkable
class UnitOfWork(Protocol):
    orders: OrderRepository
    trades: TradeRepository

    def lock_symbol(self, symbol: str) -> None:
        """Serialize matching for a symbol for the duration of the transaction."""
        ...

    def __enter__(self) -> UnitOfWork: ...

    def __exit__(self, exc_type, exc, tb) -> None: ...
