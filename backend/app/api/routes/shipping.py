"""M18 Shipping & Delivery FastAPI routes (/api/v1/shipping)."""

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.core.provenance import RequestProvenance, get_request_provenance
from app.db.session import get_db
from app.schemas.shipping import (
    DispatchLabelResponse,
    PackingSlipCreate,
    PackingSlipResponse,
    PaginatedShipmentResponse,
    PaginatedShippingOrderResponse,
    PickListResponse,
    ShipmentCreate,
    ShipmentResponse,
    ShipmentStatusUpdate,
    ShippingStatusLiteral,
)
from app.services import shipping_service
from app.services.shipping_service import (
    ShippingConflictError,
    ShippingNotFoundError,
    ShippingValidationError,
)

router = APIRouter(prefix="/shipping", tags=["Shipping & Delivery (M18)"])


def _handle_err(exc: Exception) -> HTTPException:
    if isinstance(exc, ShippingNotFoundError):
        return HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))
    if isinstance(exc, ShippingConflictError):
        return HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc))
    if isinstance(exc, ShippingValidationError):
        return HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc))
    return HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(exc))


@router.get("/orders", response_model=PaginatedShippingOrderResponse)
def list_shipping_orders(
    search: Optional[str] = Query(default=None),
    order_status: Optional[str] = Query(default=None),
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=100),
    _provenance: RequestProvenance = Depends(get_request_provenance),
    db: Session = Depends(get_db),
):
    items, total = shipping_service.list_shipping_orders(
        db, search=search, order_status=order_status, page=page, page_size=page_size
    )
    return PaginatedShippingOrderResponse(items=items, total=total, page=page, page_size=page_size)


@router.get("/pick-lists", response_model=PickListResponse)
def get_pick_list(
    order_id: Optional[int] = Query(default=None, gt=0),
    _provenance: RequestProvenance = Depends(get_request_provenance),
    db: Session = Depends(get_db),
):
    return shipping_service.get_pick_list(db, order_id=order_id)


@router.get("", response_model=PaginatedShipmentResponse)
def list_shipments(
    order_id: Optional[int] = Query(default=None, gt=0),
    shipping_status: Optional[ShippingStatusLiteral] = Query(default=None),
    search: Optional[str] = Query(default=None),
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=100),
    _provenance: RequestProvenance = Depends(get_request_provenance),
    db: Session = Depends(get_db),
):
    items, total = shipping_service.list_shipments(
        db,
        order_id=order_id,
        shipping_status=shipping_status,
        search=search,
        page=page,
        page_size=page_size,
    )
    return PaginatedShipmentResponse(items=items, total=total, page=page, page_size=page_size)


@router.post("", response_model=ShipmentResponse, status_code=status.HTTP_201_CREATED)
def create_shipment(
    payload: ShipmentCreate,
    db: Session = Depends(get_db),
    provenance: RequestProvenance = Depends(get_request_provenance),
):
    try:
        with db.begin():
            return shipping_service.create_shipment(
                db,
                payload,
                workspace=provenance.selected_workspace,
                correlation_id=provenance.correlation_id,
            )
    except (ShippingNotFoundError, ShippingConflictError, ShippingValidationError) as exc:
        raise _handle_err(exc) from exc


@router.get("/{shipment_id}", response_model=ShipmentResponse)
def get_shipment(
    shipment_id: int,
    _provenance: RequestProvenance = Depends(get_request_provenance),
    db: Session = Depends(get_db),
):
    try:
        return shipping_service.get_shipment_detail(db, shipment_id)
    except ShippingNotFoundError as exc:
        raise _handle_err(exc) from exc


@router.post(
    "/{shipment_id}/packing-slip",
    response_model=PackingSlipResponse,
    status_code=status.HTTP_201_CREATED,
)
def generate_packing_slip(
    shipment_id: int,
    payload: Optional[PackingSlipCreate] = None,
    db: Session = Depends(get_db),
    provenance: RequestProvenance = Depends(get_request_provenance),
):
    try:
        with db.begin():
            return shipping_service.generate_packing_slip(
                db,
                shipment_id,
                payload,
                workspace=provenance.selected_workspace,
                correlation_id=provenance.correlation_id,
            )
    except (ShippingNotFoundError, ShippingConflictError, ShippingValidationError) as exc:
        raise _handle_err(exc) from exc


@router.get("/{shipment_id}/label", response_model=DispatchLabelResponse)
def get_dispatch_label(
    shipment_id: int,
    _provenance: RequestProvenance = Depends(get_request_provenance),
    db: Session = Depends(get_db),
):
    try:
        return shipping_service.get_dispatch_label(db, shipment_id)
    except (ShippingNotFoundError, ShippingConflictError) as exc:
        raise _handle_err(exc) from exc


@router.patch("/{shipment_id}/status", response_model=ShipmentResponse)
def update_shipment_status(
    shipment_id: int,
    payload: ShipmentStatusUpdate,
    db: Session = Depends(get_db),
    provenance: RequestProvenance = Depends(get_request_provenance),
):
    try:
        with db.begin():
            return shipping_service.update_shipment_status(
                db,
                shipment_id,
                payload,
                workspace=provenance.selected_workspace,
                correlation_id=provenance.correlation_id,
            )
    except (ShippingNotFoundError, ShippingConflictError, ShippingValidationError) as exc:
        raise _handle_err(exc) from exc
