"""M05 Order Management FastAPI routes (/api/v1/orders)."""

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.core.provenance import RequestProvenance, get_request_provenance
from app.db.session import get_db
from app.schemas.order import (
    OrderActionRequest,
    OrderCreate,
    OrderFulfillRequest,
    OrderResponse,
    OrderReverseFulfillmentRequest,
    OrderUpdate,
    PaginatedOrderResponse,
)
from app.services import order_service
from app.services.order_service import OrderConflictError, OrderNotFoundError, OrderValidationError

router = APIRouter(prefix="/orders", tags=["Orders (M05)"])


def _handle_err(exc: Exception) -> HTTPException:
    if isinstance(exc, OrderNotFoundError):
        return HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))
    if isinstance(exc, OrderConflictError):
        return HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc))
    return HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc))


@router.get("", response_model=PaginatedOrderResponse)
def list_orders(
    customer_id: Optional[int] = Query(default=None, gt=0),
    order_status: Optional[str] = Query(default=None),
    search: Optional[str] = Query(default=None),
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=100),
    _provenance: RequestProvenance = Depends(get_request_provenance),
    db: Session = Depends(get_db),
):
    items, total = order_service.list_orders(
        db, customer_id=customer_id, order_status=order_status, search=search, page=page, page_size=page_size
    )
    return PaginatedOrderResponse(items=items, total=total, page=page, page_size=page_size)


@router.get("/{order_id}", response_model=OrderResponse)
def get_order(
    order_id: int,
    _provenance: RequestProvenance = Depends(get_request_provenance),
    db: Session = Depends(get_db),
):
    try:
        return order_service.get_order(db, order_id)
    except OrderNotFoundError as exc:
        raise _handle_err(exc) from exc


@router.post("", response_model=OrderResponse, status_code=status.HTTP_201_CREATED)
def create_order(
    payload: OrderCreate,
    provenance: RequestProvenance = Depends(get_request_provenance),
    db: Session = Depends(get_db),
):
    try:
        with db.begin():
            return order_service.create_order(db, payload, workspace=provenance.selected_workspace)
    except (OrderNotFoundError, OrderConflictError, OrderValidationError) as exc:
        raise _handle_err(exc) from exc


@router.put("/{order_id}", response_model=OrderResponse)
def update_order(
    order_id: int,
    payload: OrderUpdate,
    provenance: RequestProvenance = Depends(get_request_provenance),
    db: Session = Depends(get_db),
):
    try:
        with db.begin():
            return order_service.update_order(db, order_id, payload, workspace=provenance.selected_workspace)
    except (OrderNotFoundError, OrderConflictError, OrderValidationError) as exc:
        raise _handle_err(exc) from exc


@router.post("/{order_id}/confirm", response_model=OrderResponse)
def confirm_order(
    order_id: int,
    payload: Optional[OrderActionRequest] = None,
    provenance: RequestProvenance = Depends(get_request_provenance),
    db: Session = Depends(get_db),
):
    try:
        with db.begin():
            return order_service.confirm_order(
                db,
                order_id,
                workspace=provenance.selected_workspace,
                operator_ref=payload.operator_ref if payload else None,
            )
    except (OrderNotFoundError, OrderConflictError, OrderValidationError) as exc:
        raise _handle_err(exc) from exc


@router.post("/{order_id}/fulfill", response_model=OrderResponse)
def fulfill_order(
    order_id: int,
    payload: OrderFulfillRequest,
    provenance: RequestProvenance = Depends(get_request_provenance),
    db: Session = Depends(get_db),
):
    try:
        with db.begin():
            return order_service.fulfill_order(
                db, order_id, payload, workspace=provenance.selected_workspace
            )
    except (OrderNotFoundError, OrderConflictError, OrderValidationError) as exc:
        raise _handle_err(exc) from exc


@router.post("/{order_id}/fulfillments/{fulfillment_id}/reverse", response_model=OrderResponse)
def reverse_fulfillment(
    order_id: int,
    fulfillment_id: int,
    payload: OrderReverseFulfillmentRequest,
    provenance: RequestProvenance = Depends(get_request_provenance),
    db: Session = Depends(get_db),
):
    try:
        with db.begin():
            return order_service.reverse_fulfillment(
                db, order_id, fulfillment_id, payload, workspace=provenance.selected_workspace
            )
    except (OrderNotFoundError, OrderConflictError, OrderValidationError) as exc:
        raise _handle_err(exc) from exc


@router.post("/{order_id}/cancel", response_model=OrderResponse)
def cancel_order(
    order_id: int,
    payload: Optional[OrderActionRequest] = None,
    provenance: RequestProvenance = Depends(get_request_provenance),
    db: Session = Depends(get_db),
):
    try:
        with db.begin():
            return order_service.cancel_order(
                db,
                order_id,
                reason=payload.reason if payload else None,
                workspace=provenance.selected_workspace,
                operator_ref=payload.operator_ref if payload else None,
            )
    except (OrderNotFoundError, OrderConflictError, OrderValidationError) as exc:
        raise _handle_err(exc) from exc
