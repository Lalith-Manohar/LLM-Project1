"""M03 Customer Management FastAPI routes (/api/v1/customers)."""

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.core.provenance import RequestProvenance, get_request_provenance
from app.db.session import get_db
from app.schemas.customer import (
    CustomerCreate,
    CustomerResponse,
    CustomerStatusUpdate,
    CustomerUpdate,
    PaginatedCustomerResponse,
)
from app.services import customer_service
from app.services.customer_service import (
    CustomerConflictError,
    CustomerNotFoundError,
    CustomerValidationError,
)

router = APIRouter(prefix="/customers", tags=["Customers (M03)"])


def _customer_response_with_summary(db: Session, customer_id: int, row) -> CustomerResponse:
    summary = customer_service.get_customer_spending_summary(db, customer_id)
    base = CustomerResponse.model_validate(row)
    return base.model_copy(update={"spending_summary": summary})


@router.get("", response_model=PaginatedCustomerResponse)
def list_customers(
    search: Optional[str] = Query(default=None),
    country: Optional[str] = Query(default=None),
    is_active: Optional[bool] = Query(default=None),
    sort_by: str = Query(default="customer_name"),
    sort_dir: str = Query(default="asc"),
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=100),
    _provenance: RequestProvenance = Depends(get_request_provenance),
    db: Session = Depends(get_db),
):
    try:
        items, total = customer_service.list_customers(
            db,
            search=search,
            country=country,
            is_active=is_active,
            sort_by=sort_by,
            sort_dir=sort_dir,
            page=page,
            page_size=page_size,
        )
    except CustomerValidationError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc
    return PaginatedCustomerResponse(items=items, total=total, page=page, page_size=page_size)


@router.get("/{customer_id}", response_model=CustomerResponse)
def get_customer(
    customer_id: int,
    _provenance: RequestProvenance = Depends(get_request_provenance),
    db: Session = Depends(get_db),
):
    try:
        row = customer_service.get_customer(db, customer_id)
        return _customer_response_with_summary(db, customer_id, row)
    except CustomerNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.post("", response_model=CustomerResponse, status_code=status.HTTP_201_CREATED)
def create_customer(
    payload: CustomerCreate,
    provenance: RequestProvenance = Depends(get_request_provenance),
    db: Session = Depends(get_db),
):
    try:
        with db.begin():
            row = customer_service.create_customer(
                db,
                payload,
                workspace=provenance.selected_workspace,
                action_source=provenance.action_source,
                correlation_id=provenance.correlation_id,
                operator_ref=provenance.operator_ref,
            )
            return CustomerResponse.model_validate(row)
    except CustomerConflictError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc


@router.put("/{customer_id}", response_model=CustomerResponse)
def update_customer(
    customer_id: int,
    payload: CustomerUpdate,
    provenance: RequestProvenance = Depends(get_request_provenance),
    db: Session = Depends(get_db),
):
    try:
        with db.begin():
            row = customer_service.update_customer(
                db,
                customer_id,
                payload,
                workspace=provenance.selected_workspace,
                action_source=provenance.action_source,
                correlation_id=provenance.correlation_id,
                operator_ref=provenance.operator_ref,
            )
            return _customer_response_with_summary(db, customer_id, row)
    except CustomerNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except CustomerConflictError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc


@router.patch("/{customer_id}/status", response_model=CustomerResponse)
def update_customer_status(
    customer_id: int,
    payload: CustomerStatusUpdate,
    provenance: RequestProvenance = Depends(get_request_provenance),
    db: Session = Depends(get_db),
):
    try:
        with db.begin():
            row = customer_service.set_customer_status(
                db,
                customer_id,
                is_active=payload.is_active,
                workspace=provenance.selected_workspace,
                action_source=provenance.action_source,
                correlation_id=provenance.correlation_id,
                operator_ref=payload.operator_ref or provenance.operator_ref,
            )
            return _customer_response_with_summary(db, customer_id, row)
    except CustomerNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except CustomerConflictError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
