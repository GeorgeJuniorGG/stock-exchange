"""HTTP routes for orders.

Routers are thin: validate (via Pydantic), map to an application command,
invoke the use case, map the result back. No business logic here.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status

from exchange.application.dtos import OrderStatusView, SubmitOrderCommand
from exchange.application.use_cases import (
    GetOrderStatus,
    OrderNotFoundError,
    SubmitOrder,
)

from .deps import get_order_status, get_submit_order
from .schemas import (
    OrderStatusResponse,
    SubmitOrderRequest,
    SubmitOrderResponse,
    TradeResponse,
)

router = APIRouter(prefix="/orders", tags=["orders"])


def _to_status_response(view: OrderStatusView) -> OrderStatusResponse:
    return OrderStatusResponse(
        id=view.id,
        broker_id=view.broker_id,
        owner_document=view.owner_document,
        side=view.side,
        symbol=view.symbol,
        price=view.price,
        quantity=view.quantity,
        remaining_quantity=view.remaining_quantity,
        filled_quantity=view.filled_quantity,
        status=view.status,
        average_execution_price=view.average_execution_price,
        expires_at=view.expires_at,
        created_at=view.created_at,
        trades=[
            TradeResponse(
                id=t.id,
                price=t.price,
                quantity=t.quantity,
                buy_order_id=t.buy_order_id,
                sell_order_id=t.sell_order_id,
                executed_at=t.executed_at,
            )
            for t in view.trades
        ],
    )


@router.post("", status_code=status.HTTP_201_CREATED, response_model=SubmitOrderResponse)
def submit_order(
    body: SubmitOrderRequest,
    use_case: SubmitOrder = Depends(get_submit_order),
) -> SubmitOrderResponse:
    command = SubmitOrderCommand(
        broker_id=body.broker_id,
        owner_document=body.owner_document,
        side=body.side,
        symbol=body.symbol,
        price=body.price,
        quantity=body.quantity,
        expires_at=body.expires_at,
    )
    result = use_case.execute(command)
    return SubmitOrderResponse(order_id=result.id, status=result.status)


@router.get("/{order_id}", response_model=OrderStatusResponse)
def get_order(
    order_id: str,
    use_case: GetOrderStatus = Depends(get_order_status),
) -> OrderStatusResponse:
    try:
        view = use_case.execute(order_id)
    except OrderNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)
        ) from exc
    return _to_status_response(view)
