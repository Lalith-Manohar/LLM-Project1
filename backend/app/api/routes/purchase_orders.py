"""M11 Stage B Purchase Orders & Procurement Settings FastAPI routes."""

from typing import Optional

from fastapi import APIRouter, Depends, Header, HTTPException, Path, Query, status
from sqlalchemy.orm import Session

from app.api.routes.categories import _normalize_workspace_header, get_audit_service
from app.db.session import get_db
from app.schemas.purchase_order import (
    PaginatedPurchaseOrderResponse,
    ProcurementSettingsResponse,
    ProcurementSettingsUpdate,
    PurchaseOrderActionInput,
    PurchaseOrderCreate,
    PurchaseOrderReceiveInput,
    PurchaseOrderReceiveResponse,
    PurchaseOrderRejectInput,
    PurchaseOrderResponse,
    PurchaseOrderUpdate,
)
from app.services.contracts import AuditServiceProtocol
from app.services.purchase_order_service import (
    PurchaseOrderConflictError,
    PurchaseOrderForbiddenError,
    PurchaseOrderNotFoundError,
    PurchaseOrderValidationError,
    m11_purchase_order_service,
)

purchase_orders_router = APIRouter(prefix="/purchase-orders", tags=["Purchase Orders (M11)"])
procurement_settings_router = APIRouter(prefix="/settings", tags=["Procurement Settings (M11)"])


def _handle_po_error(exc: Exception) -> HTTPException:
    if isinstance(exc, PurchaseOrderNotFoundError):
        return HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))
    if isinstance(exc, PurchaseOrderForbiddenError):
        return HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc))
    if isinstance(exc, PurchaseOrderConflictError):
        return HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc))
    if isinstance(exc, PurchaseOrderValidationError):
        return HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc))
    return HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(exc))


@purchase_orders_router.post(
    "",
    response_model=PurchaseOrderResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a draft Purchase Order",
)
def create_purchase_order(
    payload: PurchaseOrderCreate,
    db: Session = Depends(get_db),
    audit_service: AuditServiceProtocol = Depends(get_audit_service),
    x_nexora_workspace: Optional[str] = Header(default=None, alias="X-NEXORA-Workspace"),
    x_correlation_id: Optional[str] = Header(default=None, alias="X-Correlation-ID"),
) -> PurchaseOrderResponse:
    try:
        return m11_purchase_order_service.create_draft(
            db,
            payload,
            audit_service=audit_service,
            correlation_id=x_correlation_id,
            workspace_header=_normalize_workspace_header(x_nexora_workspace),
        )
    except Exception as exc:
        raise _handle_po_error(exc)


@purchase_orders_router.get(
    "",
    response_model=PaginatedPurchaseOrderResponse,
    summary="List Purchase Orders",
)
def list_purchase_orders(
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=100),
    supplier_id: Optional[int] = Query(default=None, ge=1),
    order_status: Optional[str] = Query(default=None),
    split_review_flagged: Optional[bool] = Query(default=None),
    db: Session = Depends(get_db),
) -> PaginatedPurchaseOrderResponse:
    try:
        items, total, cur_page, cur_size, total_pages = m11_purchase_order_service.list_purchase_orders(
            db,
            page=page,
            page_size=page_size,
            supplier_id=supplier_id,
            order_status=order_status,
            split_review_flagged=split_review_flagged,
        )
    except PurchaseOrderValidationError as exc:
        raise _handle_po_error(exc)
    return PaginatedPurchaseOrderResponse(
        items=items, total=total, page=cur_page, page_size=cur_size, total_pages=total_pages
    )


@purchase_orders_router.get(
    "/{po_id}",
    response_model=PurchaseOrderResponse,
    summary="Get Purchase Order details",
)
def get_purchase_order(
    po_id: int = Path(..., ge=1),
    db: Session = Depends(get_db),
) -> PurchaseOrderResponse:
    try:
        return m11_purchase_order_service.get_purchase_order(db, po_id)
    except Exception as exc:
        raise _handle_po_error(exc)


@purchase_orders_router.put(
    "/{po_id}",
    response_model=PurchaseOrderResponse,
    summary="Update a draft/submitted/approved Purchase Order",
)
def update_purchase_order(
    payload: PurchaseOrderUpdate,
    po_id: int = Path(..., ge=1),
    db: Session = Depends(get_db),
    audit_service: AuditServiceProtocol = Depends(get_audit_service),
    x_nexora_workspace: Optional[str] = Header(default=None, alias="X-NEXORA-Workspace"),
    x_correlation_id: Optional[str] = Header(default=None, alias="X-Correlation-ID"),
) -> PurchaseOrderResponse:
    try:
        return m11_purchase_order_service.update_purchase_order(
            db,
            po_id,
            payload,
            audit_service=audit_service,
            correlation_id=x_correlation_id,
            workspace_header=_normalize_workspace_header(x_nexora_workspace),
        )
    except Exception as exc:
        raise _handle_po_error(exc)


@purchase_orders_router.post(
    "/{po_id}/submit",
    response_model=PurchaseOrderResponse,
    summary="Submit a draft Purchase Order for approval",
)
def submit_purchase_order(
    payload: PurchaseOrderActionInput,
    po_id: int = Path(..., ge=1),
    db: Session = Depends(get_db),
    audit_service: AuditServiceProtocol = Depends(get_audit_service),
    x_nexora_workspace: Optional[str] = Header(default=None, alias="X-NEXORA-Workspace"),
    x_correlation_id: Optional[str] = Header(default=None, alias="X-Correlation-ID"),
) -> PurchaseOrderResponse:
    try:
        return m11_purchase_order_service.submit_purchase_order(
            db,
            po_id,
            payload,
            audit_service=audit_service,
            correlation_id=x_correlation_id,
            workspace_header=_normalize_workspace_header(x_nexora_workspace),
        )
    except Exception as exc:
        raise _handle_po_error(exc)


@purchase_orders_router.post(
    "/{po_id}/approve",
    response_model=PurchaseOrderResponse,
    summary="Approve a submitted Purchase Order under DDR-09 governance",
)
def approve_purchase_order(
    payload: PurchaseOrderActionInput,
    po_id: int = Path(..., ge=1),
    db: Session = Depends(get_db),
    audit_service: AuditServiceProtocol = Depends(get_audit_service),
    x_nexora_workspace: Optional[str] = Header(default=None, alias="X-NEXORA-Workspace"),
    x_correlation_id: Optional[str] = Header(default=None, alias="X-Correlation-ID"),
) -> PurchaseOrderResponse:
    try:
        return m11_purchase_order_service.approve_purchase_order(
            db,
            po_id,
            payload,
            audit_service=audit_service,
            correlation_id=x_correlation_id,
            workspace_header=_normalize_workspace_header(x_nexora_workspace),
        )
    except Exception as exc:
        raise _handle_po_error(exc)


@purchase_orders_router.post(
    "/{po_id}/reject",
    response_model=PurchaseOrderResponse,
    summary="Reject a submitted Purchase Order",
)
def reject_purchase_order(
    payload: PurchaseOrderRejectInput,
    po_id: int = Path(..., ge=1),
    db: Session = Depends(get_db),
    audit_service: AuditServiceProtocol = Depends(get_audit_service),
    x_nexora_workspace: Optional[str] = Header(default=None, alias="X-NEXORA-Workspace"),
    x_correlation_id: Optional[str] = Header(default=None, alias="X-Correlation-ID"),
) -> PurchaseOrderResponse:
    try:
        return m11_purchase_order_service.reject_purchase_order(
            db,
            po_id,
            payload,
            audit_service=audit_service,
            correlation_id=x_correlation_id,
            workspace_header=_normalize_workspace_header(x_nexora_workspace),
        )
    except Exception as exc:
        raise _handle_po_error(exc)


@purchase_orders_router.post(
    "/{po_id}/cancel",
    response_model=PurchaseOrderResponse,
    summary="Cancel a pre-receipt Purchase Order",
)
def cancel_purchase_order(
    payload: PurchaseOrderActionInput,
    po_id: int = Path(..., ge=1),
    db: Session = Depends(get_db),
    audit_service: AuditServiceProtocol = Depends(get_audit_service),
    x_nexora_workspace: Optional[str] = Header(default=None, alias="X-NEXORA-Workspace"),
    x_correlation_id: Optional[str] = Header(default=None, alias="X-Correlation-ID"),
) -> PurchaseOrderResponse:
    try:
        return m11_purchase_order_service.cancel_purchase_order(
            db,
            po_id,
            payload,
            audit_service=audit_service,
            correlation_id=x_correlation_id,
            workspace_header=_normalize_workspace_header(x_nexora_workspace),
        )
    except Exception as exc:
        raise _handle_po_error(exc)


@purchase_orders_router.post(
    "/{po_id}/receive",
    response_model=PurchaseOrderReceiveResponse,
    summary="Atomically receive goods against an approved or partially_received Purchase Order",
)
def receive_purchase_order(
    payload: PurchaseOrderReceiveInput,
    po_id: int = Path(..., ge=1),
    db: Session = Depends(get_db),
    audit_service: AuditServiceProtocol = Depends(get_audit_service),
    x_nexora_workspace: Optional[str] = Header(default=None, alias="X-NEXORA-Workspace"),
    x_correlation_id: Optional[str] = Header(default=None, alias="X-Correlation-ID"),
) -> PurchaseOrderReceiveResponse:
    try:
        return m11_purchase_order_service.receive_purchase_order(
            db,
            po_id,
            payload,
            audit_service=audit_service,
            correlation_id=x_correlation_id,
            workspace_header=_normalize_workspace_header(x_nexora_workspace),
        )
    except Exception as exc:
        raise _handle_po_error(exc)


@procurement_settings_router.get(
    "/procurement",
    response_model=ProcurementSettingsResponse,
    summary="Get procurement approval governance settings",
)
def get_procurement_settings(db: Session = Depends(get_db)) -> ProcurementSettingsResponse:
    return m11_purchase_order_service.get_procurement_settings(db)


@procurement_settings_router.put(
    "/procurement",
    response_model=ProcurementSettingsResponse,
    summary="Update procurement approval governance settings (Store Manager only)",
)
def update_procurement_settings(
    payload: ProcurementSettingsUpdate,
    db: Session = Depends(get_db),
    audit_service: AuditServiceProtocol = Depends(get_audit_service),
    x_nexora_workspace: Optional[str] = Header(default=None, alias="X-NEXORA-Workspace"),
    x_correlation_id: Optional[str] = Header(default=None, alias="X-Correlation-ID"),
) -> ProcurementSettingsResponse:
    try:
        return m11_purchase_order_service.update_procurement_settings(
            db,
            payload,
            audit_service=audit_service,
            correlation_id=x_correlation_id,
            workspace_header=_normalize_workspace_header(x_nexora_workspace),
        )
    except Exception as exc:
        raise _handle_po_error(exc)
