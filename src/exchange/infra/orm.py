"""SQLAlchemy ORM models.

These are deliberately separate from the domain entities. Repositories
translate between ORM rows and domain objects, so the domain never depends on
SQLAlchemy. The trade-off is a little mapping boilerplate in exchange for a
clean, framework-free core.
"""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal

from sqlalchemy import DateTime, Index, Integer, Numeric, String
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class OrderRow(Base):
    __tablename__ = "orders"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    broker_id: Mapped[str] = mapped_column(String(64))
    owner_document: Mapped[str] = mapped_column(String(64))
    side: Mapped[str] = mapped_column(String(3))
    symbol: Mapped[str] = mapped_column(String(16))
    price: Mapped[Decimal] = mapped_column(Numeric(18, 4))
    quantity: Mapped[int] = mapped_column(Integer)
    remaining_quantity: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(20))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))

    # Loading the matchable book for a symbol is the hot path.
    __table_args__ = (Index("ix_orders_symbol_status", "symbol", "status"),)


class TradeRow(Base):
    __tablename__ = "trades"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    symbol: Mapped[str] = mapped_column(String(16))
    buy_order_id: Mapped[str] = mapped_column(String(36), index=True)
    sell_order_id: Mapped[str] = mapped_column(String(36), index=True)
    price: Mapped[Decimal] = mapped_column(Numeric(18, 4))
    quantity: Mapped[int] = mapped_column(Integer)
    executed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
