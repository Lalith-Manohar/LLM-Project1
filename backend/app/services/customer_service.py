"""M03 Customer Management service (manual customer intake, search, soft status)."""

from typing import Any, List, Optional, Tuple
import uuid

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.models.customer import Customer
from app.schemas.customer import CustomerCreate, CustomerUpdate
from app.services.audit_service import AuditEventPayload, audit_service


class CustomerNotFoundError(LookupError):
    pass


def _emit_tier2(
    session: Session,
    *,
    action: str,
    entity_id: str,
    workspace: Optional[str],
    operator_ref: Optional[str],
    before_values: Optional[dict[str, Any]] = None,
    after_values: Optional[dict[str, Any]] = None,
) -> None:
    audit_service.record_tier2_event(
        session,
        AuditEventPayload(
            module="M03_CUSTOMERS",
            action=action,
            entity_type="customers",
            entity_id=entity_id,
            outcome="SUCCESS",
            action_source="UI",
            selected_workspace=workspace,
            operator_ref=operator_ref,
            correlation_id=str(uuid.uuid4()),
            before_values=before_values,
            after_values=after_values,
        ),
    )


def list_customers(
    session: Session,
    *,
    search: Optional[str] = None,
    is_active: Optional[bool] = None,
    page: int = 1,
    page_size: int = 25,
) -> Tuple[List[Customer], int]:
    stmt = select(Customer)
    if search and search.strip():
        like = f"%{search.strip()}%"
        stmt = stmt.where(
            or_(
                Customer.customer_name.ilike(like),
                Customer.city.ilike(like),
                Customer.email.ilike(like),
            )
        )
    if is_active is not None:
        stmt = stmt.where(Customer.is_active.is_(is_active))
    total = session.execute(select(func.count()).select_from(stmt.subquery())).scalar_one()
    items = session.execute(
        stmt.order_by(Customer.customer_name.asc(), Customer.id.asc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).scalars().all()
    return list(items), int(total)


def get_customer(session: Session, customer_id: int) -> Customer:
    row = session.execute(select(Customer).where(Customer.id == customer_id)).scalar_one_or_none()
    if row is None:
        raise CustomerNotFoundError(f"Customer {customer_id} not found.")
    return row


def create_customer(
    session: Session, payload: CustomerCreate, *, workspace: Optional[str] = None
) -> Customer:
    row = Customer(
        uci_customer_ref=payload.uci_customer_ref,
        customer_name=payload.customer_name.strip(),
        phone=payload.phone,
        email=payload.email,
        billing_address=payload.billing_address.strip(),
        shipping_address=payload.shipping_address,
        city=payload.city.strip(),
        state=payload.state,
        postal_code=payload.postal_code.strip(),
        country=payload.country.strip(),
        is_active=True,
        selected_workspace=workspace,
        action_source="UI",
        operator_ref=payload.operator_ref,
    )
    session.add(row)
    session.flush()
    _emit_tier2(
        session,
        action="CUSTOMER_CREATED",
        entity_id=str(row.id),
        workspace=workspace,
        operator_ref=payload.operator_ref,
        after_values={"customer_name": row.customer_name, "city": row.city},
    )
    return row


def update_customer(
    session: Session, customer_id: int, payload: CustomerUpdate, *, workspace: Optional[str] = None
) -> Customer:
    row = session.execute(
        select(Customer).where(Customer.id == customer_id).with_for_update()
    ).scalar_one_or_none()
    if row is None:
        raise CustomerNotFoundError(f"Customer {customer_id} not found.")
    before = {"customer_name": row.customer_name, "city": row.city}
    for field in (
        "customer_name",
        "phone",
        "email",
        "billing_address",
        "shipping_address",
        "city",
        "state",
        "postal_code",
        "country",
    ):
        val = getattr(payload, field)
        if val is not None:
            setattr(row, field, val.strip() if isinstance(val, str) else val)
    row.selected_workspace = workspace or row.selected_workspace
    row.operator_ref = payload.operator_ref or row.operator_ref
    session.flush()
    _emit_tier2(
        session,
        action="CUSTOMER_UPDATED",
        entity_id=str(row.id),
        workspace=workspace,
        operator_ref=payload.operator_ref,
        before_values=before,
        after_values={"customer_name": row.customer_name, "city": row.city},
    )
    return row


def set_customer_status(
    session: Session,
    customer_id: int,
    *,
    is_active: bool,
    workspace: Optional[str] = None,
    operator_ref: Optional[str] = None,
) -> Customer:
    row = session.execute(
        select(Customer).where(Customer.id == customer_id).with_for_update()
    ).scalar_one_or_none()
    if row is None:
        raise CustomerNotFoundError(f"Customer {customer_id} not found.")
    prev = bool(row.is_active)
    row.is_active = is_active
    row.selected_workspace = workspace or row.selected_workspace
    row.operator_ref = operator_ref or row.operator_ref
    session.flush()
    _emit_tier2(
        session,
        action="CUSTOMER_STATUS_UPDATED",
        entity_id=str(row.id),
        workspace=workspace,
        operator_ref=operator_ref,
        before_values={"is_active": prev},
        after_values={"is_active": is_active},
    )
    return row
