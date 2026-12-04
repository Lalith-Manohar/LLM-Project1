"""M02 Supplier Management service (suppliers CRUD + re-exports for supplier_products)."""

from typing import List, Optional, Tuple

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.models.supplier import Supplier
from app.schemas.supplier import SupplierCreate, SupplierUpdate
from app.services.supplier_product_service import (
    SupplierConflictError,
    SupplierNotFoundError,
    create_supplier_product,
    emit_supplier_tier2 as _emit_tier2,
    list_supplier_products,
    resolve_supplier_lead_time,
    set_supplier_product_status,
    update_supplier_product,
)


def list_suppliers(
    session: Session,
    *,
    search: Optional[str] = None,
    is_active: Optional[bool] = None,
    page: int = 1,
    page_size: int = 25,
) -> Tuple[List[Supplier], int]:
    stmt = select(Supplier)
    if search and search.strip():
        like = f"%{search.strip()}%"
        stmt = stmt.where(or_(Supplier.supplier_name.ilike(like), Supplier.contact_person.ilike(like)))
    if is_active is not None:
        stmt = stmt.where(Supplier.is_active.is_(is_active))
    total = session.execute(select(func.count()).select_from(stmt.subquery())).scalar_one()
    items = session.execute(
        stmt.order_by(Supplier.supplier_name.asc(), Supplier.id.asc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).scalars().all()
    return list(items), int(total)


def get_supplier(session: Session, supplier_id: int) -> Supplier:
    row = session.execute(select(Supplier).where(Supplier.id == supplier_id)).scalar_one_or_none()
    if row is None:
        raise SupplierNotFoundError(f"Supplier {supplier_id} not found.")
    return row


def create_supplier(
    session: Session, payload: SupplierCreate, *, workspace: Optional[str] = None
) -> Supplier:
    row = Supplier(
        supplier_name=payload.supplier_name.strip(),
        contact_person=payload.contact_person,
        email=payload.email,
        phone=payload.phone,
        address=payload.address,
        lead_time_days=payload.lead_time_days,
        is_active=True,
        selected_workspace=workspace,
        action_source="UI",
        operator_ref=payload.operator_ref,
    )
    session.add(row)
    session.flush()
    _emit_tier2(
        session,
        action="SUPPLIER_CREATED",
        entity_type="suppliers",
        entity_id=str(row.id),
        workspace=workspace,
        operator_ref=payload.operator_ref,
        after_values={"supplier_name": row.supplier_name, "lead_time_days": row.lead_time_days},
    )
    return row


def update_supplier(
    session: Session, supplier_id: int, payload: SupplierUpdate, *, workspace: Optional[str] = None
) -> Supplier:
    row = session.execute(
        select(Supplier).where(Supplier.id == supplier_id).with_for_update()
    ).scalar_one_or_none()
    if row is None:
        raise SupplierNotFoundError(f"Supplier {supplier_id} not found.")
    before = {"supplier_name": row.supplier_name, "lead_time_days": row.lead_time_days}
    for field in ("supplier_name", "contact_person", "email", "phone", "address", "lead_time_days"):
        if field not in payload.model_fields_set:
            continue
        val = getattr(payload, field)
        if field == "supplier_name" and val is None:
            continue
        setattr(row, field, val.strip() if isinstance(val, str) else val)
    row.selected_workspace = workspace or row.selected_workspace
    row.operator_ref = payload.operator_ref or row.operator_ref
    session.flush()
    _emit_tier2(
        session,
        action="SUPPLIER_UPDATED",
        entity_type="suppliers",
        entity_id=str(row.id),
        workspace=workspace,
        operator_ref=payload.operator_ref,
        before_values=before,
        after_values={"supplier_name": row.supplier_name, "lead_time_days": row.lead_time_days},
    )
    return row


def set_supplier_status(
    session: Session,
    supplier_id: int,
    *,
    is_active: bool,
    workspace: Optional[str] = None,
    operator_ref: Optional[str] = None,
) -> Supplier:
    row = session.execute(
        select(Supplier).where(Supplier.id == supplier_id).with_for_update()
    ).scalar_one_or_none()
    if row is None:
        raise SupplierNotFoundError(f"Supplier {supplier_id} not found.")
    prev = bool(row.is_active)
    row.is_active = is_active
    row.selected_workspace = workspace or row.selected_workspace
    row.operator_ref = operator_ref or row.operator_ref
    session.flush()
    _emit_tier2(
        session,
        action="SUPPLIER_STATUS_UPDATED",
        entity_type="suppliers",
        entity_id=str(row.id),
        workspace=workspace,
        operator_ref=operator_ref,
        before_values={"is_active": prev},
        after_values={"is_active": is_active},
    )
    return row


__all__ = [
    "SupplierConflictError",
    "SupplierNotFoundError",
    "create_supplier",
    "create_supplier_product",
    "get_supplier",
    "list_supplier_products",
    "list_suppliers",
    "resolve_supplier_lead_time",
    "set_supplier_product_status",
    "set_supplier_status",
    "update_supplier",
    "update_supplier_product",
]
