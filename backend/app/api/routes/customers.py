"""M03 Customer Management FastAPI routes (/api/v1/customers)."""

from typing import Optional

from fastapi import APIRouter, Depends, Header, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.core.provenance import normalize_workspace_header
from app.db.session import get_db
from app.schemas.customer import (
    CustomerCreate,
    CustomerResponse,
    CustomerStatusUpdate,
    CustomerUpdate,
    PaginatedCustomerResponse,
)
from app.services import customer_service
from app.services.customer_service import CustomerNotFoundError

router = APIRouter(prefix="/customers", tags=["Customers (M03)"])


@router.get("", response_model=PaginatedCustomerResponse)
def list_customers(
    search: Optional[str] = Query(default=None),
    is_active: Optional[bool] = Query(default=None),
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=100),
    db: Session = Depends(get_db),
):
    items, total = customer_service.list_customers(
        db, search=search, is_active=is_active, page=page, page_size=page_size
    )
    return PaginatedCustomerResponse(items=items, total=total, page=page, page_size=page_size)


@router.get("/{customer_id}", response_model=CustomerResponse)
def get_customer(customer_id: int, db: Session = Depends(get_db)):
    try:
        return customer_service.get_customer(db, customer_id)
    except CustomerNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.post("", response_model=CustomerResponse, status_code=status.HTTP_201_CREATED)
def create_customer(
    payload: CustomerCreate,
    x_nexora_workspace: Optional[str] = Header(default=None),
    db: Session = Depends(get_db),
):
    ws = normalize_workspace_header(x_nexora_workspace)
    with db.begin():
        return customer_service.create_customer(db, payload, workspace=ws)


@router.put("/{customer_id}", response_model=CustomerResponse)
def update_customer(
    customer_id: int,
    payload: CustomerUpdate,
    x_nexora_workspace: Optional[str] = Header(default=None),
    db: Session = Depends(get_db),
):
    ws = normalize_workspace_header(x_nexora_workspace)
    try:
        with db.begin():
            return customer_service.update_customer(db, customer_id, payload, workspace=ws)
    except CustomerNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.patch("/{customer_id}/status", response_model=CustomerResponse)
def update_customer_status(
    customer_id: int,
    payload: CustomerStatusUpdate,
    x_nexora_workspace: Optional[str] = Header(default=None),
    db: Session = Depends(get_db),
):
    ws = normalize_workspace_header(x_nexora_workspace)
    try:
        with db.begin():
            return customer_service.set_customer_status(
                db,
                customer_id,
                is_active=payload.is_active,
                workspace=ws,
                operator_ref=payload.operator_ref,
            )
    except CustomerNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
