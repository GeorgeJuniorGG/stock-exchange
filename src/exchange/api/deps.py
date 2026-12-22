"""FastAPI dependency providers.

Centralizes construction of use cases so routers stay thin and tests can
override the unit of work with an in-memory fake.
"""

from __future__ import annotations

from collections.abc import Callable

from exchange.application.unit_of_work import UnitOfWork
from exchange.application.use_cases import GetOrderStatus, SubmitOrder
from exchange.infra.unit_of_work import SqlAlchemyUnitOfWork

# A factory returning a fresh UnitOfWork per call. Overridden in tests.
UowFactory = Callable[[], UnitOfWork]


def get_uow_factory() -> UowFactory:
    return SqlAlchemyUnitOfWork


def get_submit_order() -> SubmitOrder:
    return SubmitOrder(get_uow_factory()())


def get_order_status() -> GetOrderStatus:
    return GetOrderStatus(get_uow_factory()())
