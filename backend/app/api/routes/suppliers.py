"""M02 Supplier Management FastAPI routes (/api/v1/suppliers)."""

from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.core.provenance import RequestProvenance, get_request_provenance
from app.db.session import get_db
from app.schemas.supplier import (
    PaginatedSupplierResponse,
    ResolvedLeadTimeResponse,
    SupplierCreate,
    SupplierProductCreate,
    SupplierProductResponse,
    SupplierProductStatusUpdate,
    SupplierProductUpdate,
    SupplierResponse,
    SupplierStatusUpdate,
    SupplierUpdate,
)
from app.services import supplier_service
from app.services.supplier_service import SupplierConflictError, SupplierNotFoundError

router = APIRouter(prefix="/suppliers", tags=["Suppliers (M02)"])


def _handle_err(exc: Exception) -> HTTPException:
    if isinstance(exc, SupplierNotFoundError):
        return HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))
    if isinstance(exc, SupplierConflictError):
        return HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc))
    return HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc))


@router.get("", response_model=PaginatedSupplierResponse)
def list_suppliers(
    search: Optional[str] = Query(default=None),
    is_active: Optional[bool] = Query(default=None),
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=100),
    _provenance: RequestProvenance = Depends(get_request_provenance),
    db: Session = Depends(get_db),
):
    items, total = supplier_service.list_suppliers(
        db, search=search, is_active=is_active, page=page, page_size=page_size
    )
    return PaginatedSupplierResponse(items=items, total=total, page=page, page_size=page_size)


@router.get("/lead-time/{product_id}", response_model=ResolvedLeadTimeResponse)
def get_resolved_lead_time(
    product_id: int,
    supplier_id: Optional[int] = Query(default=None, gt=0),
    _provenance: RequestProvenance = Depends(get_request_provenance),
    db: Session = Depends(get_db),
):
    return supplier_service.resolve_supplier_lead_time(db, product_id=product_id, supplier_id=supplier_id)


@router.get("/{supplier_id}", response_model=SupplierResponse)
def get_supplier(
    supplier_id: int,
    _provenance: RequestProvenance = Depends(get_request_provenance),
    db: Session = Depends(get_db),
):
    try:
        return supplier_service.get_supplier(db, supplier_id)
    except (SupplierNotFoundError, SupplierConflictError) as exc:
        raise _handle_err(exc) from exc


@router.post("", response_model=SupplierResponse, status_code=status.HTTP_201_CREATED)
def create_supplier(
    payload: SupplierCreate,
    db: Session = Depends(get_db),
    provenance: RequestProvenance = Depends(get_request_provenance),
):
    try:
        with db.begin():
            return supplier_service.create_supplier(
                db, payload, workspace=provenance.selected_workspace
            )
    except (SupplierNotFoundError, SupplierConflictError) as exc:
        raise _handle_err(exc) from exc


@router.put("/{supplier_id}", response_model=SupplierResponse)
def update_supplier(
    supplier_id: int,
    payload: SupplierUpdate,
    db: Session = Depends(get_db),
    provenance: RequestProvenance = Depends(get_request_provenance),
):
    try:
        with db.begin():
            return supplier_service.update_supplier(
                db, supplier_id, payload, workspace=provenance.selected_workspace
            )
    except (SupplierNotFoundError, SupplierConflictError) as exc:
        raise _handle_err(exc) from exc


@router.patch("/{supplier_id}/status", response_model=SupplierResponse)
def update_supplier_status(
    supplier_id: int,
    payload: SupplierStatusUpdate,
    db: Session = Depends(get_db),
    provenance: RequestProvenance = Depends(get_request_provenance),
):
    try:
        with db.begin():
            return supplier_service.set_supplier_status(
                db,
                supplier_id,
                is_active=payload.is_active,
                workspace=provenance.selected_workspace,
                operator_ref=payload.operator_ref,
            )
    except (SupplierNotFoundError, SupplierConflictError) as exc:
        raise _handle_err(exc) from exc


@router.get("/{supplier_id}/products", response_model=List[SupplierProductResponse])
def list_supplier_products(
    supplier_id: int,
    include_inactive: bool = Query(default=False),
    _provenance: RequestProvenance = Depends(get_request_provenance),
    db: Session = Depends(get_db),
):
    try:
        return supplier_service.list_supplier_products(db, supplier_id, include_inactive=include_inactive)
    except (SupplierNotFoundError, SupplierConflictError) as exc:
        raise _handle_err(exc) from exc


@router.post("/{supplier_id}/products", response_model=SupplierProductResponse, status_code=status.HTTP_201_CREATED)
def create_supplier_product(
    supplier_id: int,
    payload: SupplierProductCreate,
    db: Session = Depends(get_db),
    provenance: RequestProvenance = Depends(get_request_provenance),
):
    try:
        with db.begin():
            return supplier_service.create_supplier_product(
                db, supplier_id, payload, workspace=provenance.selected_workspace
            )
    except (SupplierNotFoundError, SupplierConflictError) as exc:
        raise _handle_err(exc) from exc


@router.put("/{supplier_id}/products/{mapping_id}", response_model=SupplierProductResponse)
def update_supplier_product(
    supplier_id: int,
    mapping_id: int,
    payload: SupplierProductUpdate,
    db: Session = Depends(get_db),
    provenance: RequestProvenance = Depends(get_request_provenance),
):
    try:
        with db.begin():
            return supplier_service.update_supplier_product(
                db, supplier_id, mapping_id, payload, workspace=provenance.selected_workspace
            )
    except (SupplierNotFoundError, SupplierConflictError) as exc:
        raise _handle_err(exc) from exc


@router.patch("/{supplier_id}/products/{mapping_id}/status", response_model=SupplierProductResponse)
def update_supplier_product_status(
    supplier_id: int,
    mapping_id: int,
    payload: SupplierProductStatusUpdate,
    db: Session = Depends(get_db),
    provenance: RequestProvenance = Depends(get_request_provenance),
):
    try:
        with db.begin():
            return supplier_service.set_supplier_product_status(
                db,
                supplier_id,
                mapping_id,
                is_active=payload.is_active,
                workspace=provenance.selected_workspace,
                operator_ref=payload.operator_ref,
            )
    except (SupplierNotFoundError, SupplierConflictError) as exc:
        raise _handle_err(exc) from exc
