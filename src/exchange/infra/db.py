"""Database engine and session factory.

A single engine per process; sessions are created per request/use-case.
`create_all` is used to build the schema on startup -- adequate for this
exercise. A production system would use Alembic migrations instead (noted in
the README).
"""

from __future__ import annotations

from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from exchange.config import settings

from .orm import Base

engine = create_engine(settings.database_url, pool_pre_ping=True, future=True)
SessionFactory = sessionmaker(bind=engine, expire_on_commit=False, class_=Session)


def create_schema() -> None:
    Base.metadata.create_all(engine)
