"""M04 Sales Management FastAPI routes (/api/v1/sales)."""

from datetime import date
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.core.provenance import RequestProvenance, get_request_provenance
from app.db.session import get_db
from app.schemas.sale import (
    PaginatedSaleResponse,
    SaleCreate,
    SaleResponse,
    SaleReverseRequest,
    SalesSummaryResponse,
)
from app.services import sales_service
from app.services.sales_service import SaleConflictError, SaleNotFoundError, SaleValidationError

router = APIRouter(prefix="/sales", tags=["Sales (M04)"])


def _handle_err(exc: Exception) -> HTTPException:
    if isinstance(exc, SaleNotFoundError):
        return HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))
    if isinstance(exc, SaleConflictError):
        return HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc))
    return HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc))


@router.get("", response_model=PaginatedSaleResponse)
def list_sales(
    customer_id: Optional[int] = Query(default=None, gt=0),
    source_origin: Optional[str] = Query(default=None),
    transaction_type: Optional[str] = Query(default=None),
    search: Optional[str] = Query(default=None),
    date_from: Optional[date] = Query(default=None),
    date_to: Optional[date] = Query(default=None),
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=100),
    _provenance: RequestProvenance = Depends(get_request_provenance),
    db: Session = Depends(get_db),
):
    try:
        items, total = sales_service.list_sales(
            db,
            customer_id=customer_id,
            source_origin=source_origin,
            transaction_type=transaction_type,
            search=search,
            date_from=date_from,
            date_to=date_to,
            page=page,
            page_size=page_size,
        )
        return PaginatedSaleResponse(items=items, total=total, page=page, page_size=page_size)
    except SaleValidationError as exc:
        raise _handle_err(exc) from exc


@router.get("/summary", response_model=SalesSummaryResponse)
def get_sales_summary(
    source_origin: str = Query(default="operational"),
    _provenance: RequestProvenance = Depends(get_request_provenance),
    db: Session = Depends(get_db),
):
    return sales_service.get_sales_summary(db, source_origin=source_origin)


@router.get("/{sale_id}", response_model=SaleResponse)
def get_sale(
    sale_id: int,
    _provenance: RequestProvenance = Depends(get_request_provenance),
    db: Session = Depends(get_db),
):
    try:
        return sales_service.get_sale(db, sale_id)
    except SaleNotFoundError as exc:
        raise _handle_err(exc) from exc


@router.post("", response_model=SaleResponse, status_code=status.HTTP_201_CREATED)
def create_sale(
    payload: SaleCreate,
    db: Session = Depends(get_db),
    provenance: RequestProvenance = Depends(get_request_provenance),
):
    try:
        with db.begin():
            return sales_service.create_direct_sale(
                db, payload, workspace=provenance.selected_workspace
            )
    except (SaleNotFoundError, SaleConflictError, SaleValidationError) as exc:
        raise _handle_err(exc) from exc


@router.post("/{sale_id}/reverse", response_model=SaleResponse)
def reverse_sale(
    sale_id: int,
    payload: SaleReverseRequest,
    db: Session = Depends(get_db),
    provenance: RequestProvenance = Depends(get_request_provenance),
):
    try:
        with db.begin():
            return sales_service.reverse_sale(
                db,
                sale_id,
                reason=payload.reason,
                workspace=provenance.selected_workspace,
                operator_ref=payload.operator_ref,
            )
    except (SaleNotFoundError, SaleConflictError, SaleValidationError) as exc:
        raise _handle_err(exc) from exc
