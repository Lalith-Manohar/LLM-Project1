"""Inventory Management & Purchasing API routes.

Exposes RESTful endpoints under /api/v1/inventory for generating automated replenishment
recommendations, target stock calculations, and purchase order decision support.
"""

from datetime import datetime
import logging
from typing import Optional

from fastapi import APIRouter, Depends, Header, HTTPException, Path, Query, status
from sqlalchemy.orm import Session

from app.api.routes.categories import _normalize_workspace_header, get_audit_service
from app.db.session import get_db
from app.schemas.inventory import (
    InventoryAdjustmentCreate,
    InventoryAdjustmentResponse,
    InventoryRecommendationRequest,
    InventoryRecommendationResponse,
    InventorySettingsUpdate,
    InventoryStockItemResponse,
    PaginatedInventoryResponse,
)
from app.schemas.movement import PaginatedMovementResponse
from app.services.contracts import AuditServiceProtocol
from app.services.inventory_control_service import (
    InventoryConflictError,
    InventoryNotFoundError,
    InventoryValidationError,
    m09_inventory_control_service,
)
from app.services.inventory_service import inventory_service
from app.services.movement_service import (
    MovementNotFoundError,
    MovementValidationError,
    m10_movement_service,
)
from app.services.historical_data_service import (
    HistoricalDataNotFoundError,
    InsufficientHistoryError,
    DatasetUnavailableError
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/inventory", tags=["Inventory"])


@router.get(
    "",
    response_model=PaginatedInventoryResponse,
    summary="List inventory stock metrics",
)
def list_inventory(
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=100),
    search: Optional[str] = Query(default=None),
    category_id: Optional[int] = Query(default=None, ge=1),
    is_active: Optional[bool] = Query(default=None),
    is_uci_baseline: Optional[bool] = Query(default=None),
    stock_status: Optional[str] = Query(default=None),
    low_stock_only: Optional[bool] = Query(default=None),
    sort_by: str = Query(default="stock_code"),
    sort_dir: str = Query(default="asc"),
    x_nexora_workspace: Optional[str] = Header(default=None, alias="X-NEXORA-Workspace"),
    db: Session = Depends(get_db),
) -> PaginatedInventoryResponse:
    """List M09 inventory rows with Physical, Reserved, Available, Incoming, and Projected stock."""
    if x_nexora_workspace is not None:
        _normalize_workspace_header(x_nexora_workspace)
    try:
        items, total, cur_page, cur_size, total_pages = m09_inventory_control_service.list_inventory(
            db,
            page=page,
            page_size=page_size,
            search=search,
            category_id=category_id,
            is_active=is_active,
            is_uci_baseline=is_uci_baseline,
            stock_status=stock_status,
            low_stock_only=low_stock_only,
            sort_by=sort_by,
            sort_dir=sort_dir,
        )
    except InventoryValidationError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc))

    summary = m09_inventory_control_service.get_inventory_summary(db)

    return PaginatedInventoryResponse(
        items=items,
        total=total,
        page=cur_page,
        page_size=cur_size,
        total_pages=total_pages,
        summary=summary,
    )


@router.get(
    "/movements",
    response_model=PaginatedMovementResponse,
    summary="List global stock movement history (M10)",
)
def list_movements(
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=100),
    product_id: Optional[int] = Query(default=None, ge=1),
    movement_type: Optional[str] = Query(default=None),
    reference_type: Optional[str] = Query(default=None),
    reference_id: Optional[int] = Query(default=None, ge=1),
    selected_workspace: Optional[str] = Query(default=None),
    date_from: Optional[datetime] = Query(default=None),
    date_to: Optional[datetime] = Query(default=None),
    sort_by: str = Query(default="created_at"),
    sort_dir: str = Query(default="desc"),
    x_nexora_workspace: Optional[str] = Header(default=None, alias="X-NEXORA-Workspace"),
    db: Session = Depends(get_db),
) -> PaginatedMovementResponse:
    """Read-only paginated M10 physical stock movement ledger."""
    if x_nexora_workspace is not None:
        _normalize_workspace_header(x_nexora_workspace)
    try:
        items, total, cur_page, cur_size, total_pages = m10_movement_service.list_movements(
            db,
            page=page,
            page_size=page_size,
            product_id=product_id,
            movement_type=movement_type,
            reference_type=reference_type,
            reference_id=reference_id,
            selected_workspace=selected_workspace,
            date_from=date_from,
            date_to=date_to,
            sort_by=sort_by,
            sort_dir=sort_dir,
        )
    except MovementValidationError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc))

    return PaginatedMovementResponse(
        items=items,
        total=total,
        page=cur_page,
        page_size=cur_size,
        total_pages=total_pages,
    )


@router.get(
    "/{product_id}/movements",
    response_model=PaginatedMovementResponse,
    summary="List stock movement history for a product (M10)",
)
def list_product_movements(
    product_id: int = Path(..., ge=1),
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=100),
    movement_type: Optional[str] = Query(default=None),
    reference_type: Optional[str] = Query(default=None),
    reference_id: Optional[int] = Query(default=None, ge=1),
    selected_workspace: Optional[str] = Query(default=None),
    date_from: Optional[datetime] = Query(default=None),
    date_to: Optional[datetime] = Query(default=None),
    sort_by: str = Query(default="created_at"),
    sort_dir: str = Query(default="desc"),
    x_nexora_workspace: Optional[str] = Header(default=None, alias="X-NEXORA-Workspace"),
    db: Session = Depends(get_db),
) -> PaginatedMovementResponse:
    """Read-only paginated M10 movement history for a specific product."""
    if x_nexora_workspace is not None:
        _normalize_workspace_header(x_nexora_workspace)
    try:
        items, total, cur_page, cur_size, total_pages = m10_movement_service.list_product_movements(
            db,
            product_id,
            page=page,
            page_size=page_size,
            movement_type=movement_type,
            reference_type=reference_type,
            reference_id=reference_id,
            selected_workspace=selected_workspace,
            date_from=date_from,
            date_to=date_to,
            sort_by=sort_by,
            sort_dir=sort_dir,
        )
    except MovementNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))
    except MovementValidationError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc))

    return PaginatedMovementResponse(
        items=items,
        total=total,
        page=cur_page,
        page_size=cur_size,
        total_pages=total_pages,
    )


@router.get(
    "/{product_id}",
    response_model=InventoryStockItemResponse,
    summary="Get inventory stock metrics by product ID",
)
def get_inventory_item(
    product_id: int = Path(..., ge=1),
    x_nexora_workspace: Optional[str] = Header(default=None, alias="X-NEXORA-Workspace"),
    db: Session = Depends(get_db),
) -> InventoryStockItemResponse:
    """Retrieve a single product's M09 inventory record and all five stock metrics."""
    if x_nexora_workspace is not None:
        _normalize_workspace_header(x_nexora_workspace)
    try:
        return m09_inventory_control_service.get_inventory_by_product_id(db, product_id)
    except InventoryNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))


@router.post(
    "/adjustments",
    response_model=InventoryAdjustmentResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Apply a manual stock adjustment",
)
def create_inventory_adjustment(
    payload: InventoryAdjustmentCreate,
    db: Session = Depends(get_db),
    audit_service: AuditServiceProtocol = Depends(get_audit_service),
    x_nexora_workspace: Optional[str] = Header(default=None, alias="X-NEXORA-Workspace"),
    x_correlation_id: Optional[str] = Header(default=None, alias="X-Correlation-ID"),
) -> InventoryAdjustmentResponse:
    """Atomically update physical stock, record M10 movement, and write Tier 1 audit."""
    try:
        return m09_inventory_control_service.adjust_stock(
            db,
            payload,
            audit_service=audit_service,
            correlation_id=x_correlation_id,
            workspace_header=_normalize_workspace_header(x_nexora_workspace),
        )
    except InventoryNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))
    except InventoryConflictError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc))
    except InventoryValidationError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc))


@router.put(
    "/{product_id}/settings",
    response_model=InventoryStockItemResponse,
    summary="Update minimum stock and safety factor settings",
)
def update_inventory_settings(
    payload: InventorySettingsUpdate,
    product_id: int = Path(..., ge=1),
    db: Session = Depends(get_db),
    audit_service: AuditServiceProtocol = Depends(get_audit_service),
    x_nexora_workspace: Optional[str] = Header(default=None, alias="X-NEXORA-Workspace"),
    x_correlation_id: Optional[str] = Header(default=None, alias="X-Correlation-ID"),
) -> InventoryStockItemResponse:
    """Update per-SKU minimum_stock and/or safety_factor under Tier 1 fail-closed audit."""
    try:
        return m09_inventory_control_service.update_settings(
            db,
            product_id,
            payload,
            audit_service=audit_service,
            correlation_id=x_correlation_id,
            workspace_header=_normalize_workspace_header(x_nexora_workspace),
        )
    except InventoryNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))
    except InventoryValidationError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc))


@router.post(
    "/recommend",
    response_model=InventoryRecommendationResponse,
    summary="Generate inventory replenishment and purchase recommendation",
    description=(
        "Translates machine learning demand forecasts into an explainable purchase recommendation "
        "based on current on-hand stock, supplier lead times, review cycles, and safety stock days."
    ),
    responses={
        200: {"description": "Replenishment recommendation generated successfully"},
        404: {"description": "Product SKU not found in historical catalog"},
        422: {"description": "Validation error or insufficient historical sales data (< 29 days)"},
        503: {"description": "Forecasting service or historical dataset unavailable"}
    }
)
def get_inventory_recommendation(
    request: InventoryRecommendationRequest
) -> InventoryRecommendationResponse:
    """Generates an inventory replenishment recommendation with transparent mathematical explanation."""
    try:
        return inventory_service.get_recommendation(request)
    except HistoricalDataNotFoundError as e:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(e)
        )
    except InsufficientHistoryError as e:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(e)
        )
    except DatasetUnavailableError as e:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"Historical dataset unavailable: {str(e)}"
        )
    except (FileNotFoundError, RuntimeError) as e:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"Forecasting service unavailable: {str(e)}"
        )
    except Exception as e:
        logger.error(f"Unexpected failure generating inventory recommendation for '{request.stock_code}': {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Inventory recommendation calculation failed: {str(e)}"
        )
