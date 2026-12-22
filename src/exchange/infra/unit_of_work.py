"""SQLAlchemy-backed unit of work.

Implements the application's UnitOfWork port: opens a session/transaction,
exposes the repositories and the per-symbol lock, commits on clean exit and
rolls back on error.
"""

from __future__ import annotations

from sqlalchemy.orm import Session, sessionmaker

from .db import SessionFactory
from .locking import lock_symbol
from .repositories import SqlAlchemyOrderRepository, SqlAlchemyTradeRepository


class SqlAlchemyUnitOfWork:
    def __init__(self, session_factory: sessionmaker[Session] = SessionFactory) -> None:
        self._session_factory = session_factory

    def __enter__(self) -> SqlAlchemyUnitOfWork:
        self._session: Session = self._session_factory()
        self.orders = SqlAlchemyOrderRepository(self._session)
        self.trades = SqlAlchemyTradeRepository(self._session)
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        try:
            if exc_type is None:
                self._session.commit()
            else:
                self._session.rollback()
        finally:
            self._session.close()

    def lock_symbol(self, symbol: str) -> None:
        lock_symbol(self._session, symbol)
