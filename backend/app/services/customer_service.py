"""M03 Customer Management service (manual customer intake, search, soft status)."""

from decimal import Decimal
import logging
from typing import Any, List, Optional, Tuple
import uuid

from sqlalchemy import func, or_, select, text
from sqlalchemy.engine import Connection
from sqlalchemy.orm import Session

from app.db.session import get_engine, session_scope
from app.models.customer import Customer
from app.models.finance import CreditNote, Invoice
from app.models.transaction import Transaction
from app.schemas.customer import CurrencySpendSummary, CustomerCreate, CustomerUpdate
from app.services.audit_service import AuditEventPayload, audit_service

logger = logging.getLogger(__name__)

WALK_IN_GUEST_REF = "NEXORA_WALK_IN_GUEST"

_SORT_COLUMNS = {
    "id": Customer.id,
    "customer_name": Customer.customer_name,
    "city": Customer.city,
    "country": Customer.country,
    "created_at": Customer.created_at,
    "is_active": Customer.is_active,
}

_UPDATABLE_FIELDS = (
    "uci_customer_ref",
    "customer_name",
    "phone",
    "email",
    "billing_address",
    "shipping_address",
    "city",
    "state",
    "postal_code",
    "country",
)


class CustomerNotFoundError(LookupError):
    """Raised when a requested customer record does not exist."""


class CustomerConflictError(ValueError):
    """Raised when an operation violates a customer business invariant (HTTP 409)."""


class CustomerValidationError(ValueError):
    """Raised when query or domain parameters are invalid (HTTP 422)."""


def _emit_tier2(
    session: Session,
    *,
    action: str,
    entity_id: str,
    workspace: Optional[str],
    action_source: str,
    operator_ref: Optional[str],
    correlation_id: Optional[str],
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
            action_source=action_source,
            selected_workspace=workspace,
            operator_ref=operator_ref,
            correlation_id=correlation_id or f"req-{uuid.uuid4().hex[:12]}",
            before_values=before_values,
            after_values=after_values,
        ),
    )


def _lookup_or_insert_guest(session: Session) -> Customer:
    existing = (
        session.execute(
            select(Customer)
            .where(Customer.uci_customer_ref == WALK_IN_GUEST_REF)
            .order_by(Customer.id.asc())
        )
        .scalars()
        .first()
    )
    if existing is not None:
        return existing

    guest = Customer(
        uci_customer_ref=WALK_IN_GUEST_REF,
        customer_name="Walk-In Guest",
        billing_address="Store Counter / Walk-In",
        city="Bengaluru",
        state="Karnataka",
        postal_code="000000",
        country="India",
        is_active=True,
        action_source="SYSTEM",
    )
    session.add(guest)
    session.flush()
    return guest


def ensure_guest_customer_initialized(session: Optional[Session] = None) -> Customer:
    """Idempotently ensure the canonical Walk-In Guest customer exists (commit before lock release)."""
    if session is None:
        engine = get_engine()
        dialect = engine.dialect.name
    else:
        bind = session.get_bind() if session.bind is not None else None
        if isinstance(bind, Connection):
            if bind.dialect.name == "mysql":
                raise RuntimeError(
                    "ensure_guest_customer_initialized() requires an Engine-bound Session or session=None on MySQL."
                )
            engine = bind.engine
        else:
            engine = bind
        dialect = engine.dialect.name if engine is not None else ""
        if dialect == "mysql" and session.in_transaction():
            raise RuntimeError(
                "ensure_guest_customer_initialized() requires session=None or no active caller transaction on MySQL."
            )

    lock_conn: Optional[Connection] = None
    lock_acquired = False

    if dialect == "mysql" and engine is not None:
        lock_conn = engine.connect()
        try:
            locked = lock_conn.execute(
                text("SELECT GET_LOCK('nexora_walk_in_guest_seed', 10)")
            ).scalar()
            if locked == 0:
                raise CustomerConflictError("Timed out waiting for Walk-In Guest initialization lock.")
            if locked != 1:
                raise RuntimeError("Failed to acquire Walk-In Guest initialization lock.")
            lock_acquired = True
        except Exception:
            try:
                lock_conn.close()
            except Exception:
                logger.exception("Failed to close MySQL advisory-lock connection after GET_LOCK failure.")
            raise

    try:
        if session is None:
            with session_scope() as own_session:
                return _lookup_or_insert_guest(own_session)

        if not session.in_transaction():
            try:
                guest = _lookup_or_insert_guest(session)
                session.commit()
                return guest
            except Exception:
                session.rollback()
                raise

        return _lookup_or_insert_guest(session)
    finally:
        if lock_conn is not None:
            if lock_acquired:
                try:
                    released = lock_conn.execute(
                        text("SELECT RELEASE_LOCK('nexora_walk_in_guest_seed')")
                    ).scalar()
                    if released != 1:
                        logger.warning(
                            "Unexpected RELEASE_LOCK result (%r); invalidating MySQL connection.",
                            released,
                        )
                        lock_conn.invalidate()
                except Exception:
                    logger.exception(
                        "Failed to release Walk-In Guest advisory lock; invalidating MySQL connection."
                    )
                    try:
                        lock_conn.invalidate()
                    except Exception:
                        logger.exception("Failed to invalidate MySQL advisory-lock connection.")
            try:
                lock_conn.close()
            except Exception:
                logger.exception("Failed to close MySQL advisory-lock connection.")


def list_customers(
    session: Session,
    *,
    search: Optional[str] = None,
    country: Optional[str] = None,
    is_active: Optional[bool] = None,
    sort_by: str = "customer_name",
    sort_dir: str = "asc",
    page: int = 1,
    page_size: int = 25,
) -> Tuple[List[Customer], int]:
    """List customers with MySQL-compatible search, filters, sorting, and pagination."""
    sort_key = (sort_by or "customer_name").strip()
    sort_direction = (sort_dir or "asc").strip().lower()
    if sort_key not in _SORT_COLUMNS:
        allowed = ", ".join(_SORT_COLUMNS.keys())
        raise CustomerValidationError(f"Unsupported sort_by '{sort_key}'. Allowed: {allowed}.")
    if sort_direction not in ("asc", "desc"):
        raise CustomerValidationError("Unsupported sort_dir. Allowed: asc, desc.")

    stmt = select(Customer)
    if search and search.strip():
        like = f"%{search.strip().lower()}%"
        stmt = stmt.where(
            or_(
                func.lower(Customer.customer_name).like(like),
                func.lower(Customer.city).like(like),
                func.lower(func.coalesce(Customer.email, "")).like(like),
                func.lower(func.coalesce(Customer.phone, "")).like(like),
                func.lower(func.coalesce(Customer.uci_customer_ref, "")).like(like),
            )
        )
    if country and country.strip():
        stmt = stmt.where(func.lower(Customer.country) == country.strip().lower())
    if is_active is not None:
        stmt = stmt.where(Customer.is_active.is_(is_active))

    total = session.execute(select(func.count()).select_from(stmt.subquery())).scalar_one()

    primary_col = _SORT_COLUMNS[sort_key]
    order_clauses = [primary_col.desc() if sort_direction == "desc" else primary_col.asc()]
    if primary_col is not Customer.id:
        order_clauses.append(Customer.id.asc())

    items = (
        session.execute(
            stmt.order_by(*order_clauses)
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        .scalars()
        .all()
    )
    return list(items), int(total)


def get_customer(session: Session, customer_id: int) -> Customer:
    row = session.execute(select(Customer).where(Customer.id == customer_id)).scalar_one_or_none()
    if row is None:
        raise CustomerNotFoundError(f"Customer {customer_id} not found.")
    return row


def get_customer_spending_summary(session: Session, customer_id: int) -> List[CurrencySpendSummary]:
    """Return currency-separated realized sales and invoice totals (net of credit notes)."""
    summaries: dict[str, dict[str, Any]] = {}

    def _ensure_entry(code: str) -> dict[str, Any]:
        return summaries.setdefault(
            code,
            {
                "currency_code": code,
                "sales_count": 0,
                "total_sales_amount": Decimal("0.00"),
                "invoice_count": 0,
                "total_invoiced_amount": Decimal("0.00"),
                "total_credited_amount": Decimal("0.00"),
                "net_invoiced_amount": Decimal("0.00"),
            },
        )

    sales_rows = session.execute(
        select(
            Transaction.currency_code,
            func.count(Transaction.id),
            func.coalesce(func.sum(Transaction.total_amount), Decimal("0.00")),
        )
        .where(
            Transaction.customer_id == customer_id,
            Transaction.status == "completed",
        )
        .group_by(Transaction.currency_code)
    ).all()
    for currency_code, sales_count, total_sales in sales_rows:
        entry = _ensure_entry(currency_code)
        entry["sales_count"] = int(sales_count or 0)
        entry["total_sales_amount"] = Decimal(str(total_sales or "0.00"))

    invoice_rows = session.execute(
        select(
            Invoice.currency_code,
            func.count(Invoice.id),
            func.coalesce(func.sum(Invoice.grand_total), Decimal("0.00")),
        )
        .where(Invoice.customer_id == customer_id)
        .group_by(Invoice.currency_code)
    ).all()
    for currency_code, invoice_count, total_invoiced in invoice_rows:
        entry = _ensure_entry(currency_code)
        entry["invoice_count"] = int(invoice_count or 0)
        entry["total_invoiced_amount"] = Decimal(str(total_invoiced or "0.00"))

    credit_rows = session.execute(
        select(
            Invoice.currency_code,
            func.coalesce(func.sum(CreditNote.amount), Decimal("0.00")),
        )
        .join(Invoice, CreditNote.invoice_id == Invoice.id)
        .where(Invoice.customer_id == customer_id)
        .group_by(Invoice.currency_code)
    ).all()
    for currency_code, total_credited in credit_rows:
        entry = _ensure_entry(currency_code)
        entry["total_credited_amount"] = Decimal(str(total_credited or "0.00"))

    for entry in summaries.values():
        # Over-credit policy remains subject to M17 accounting rules; preserve actual net Decimal.
        entry["net_invoiced_amount"] = (
            entry["total_invoiced_amount"] - entry["total_credited_amount"]
        )

    return [CurrencySpendSummary(**summaries[code]) for code in sorted(summaries)]


def create_customer(
    session: Session,
    payload: CustomerCreate,
    *,
    workspace: Optional[str] = None,
    action_source: str = "UI",
    correlation_id: Optional[str] = None,
    operator_ref: Optional[str] = None,
) -> Customer:
    if payload.uci_customer_ref == WALK_IN_GUEST_REF:
        raise CustomerConflictError(
            f"uci_customer_ref '{WALK_IN_GUEST_REF}' is reserved for the system Walk-In Guest."
        )
    effective_operator = payload.operator_ref or operator_ref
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
        action_source=action_source,
        operator_ref=effective_operator,
    )
    session.add(row)
    session.flush()
    _emit_tier2(
        session,
        action="CUSTOMER_CREATED",
        entity_id=str(row.id),
        workspace=workspace,
        action_source=action_source,
        operator_ref=effective_operator,
        correlation_id=correlation_id,
        after_values={
            "customer_name": row.customer_name,
            "city": row.city,
            "country": row.country,
        },
    )
    return row


def update_customer(
    session: Session,
    customer_id: int,
    payload: CustomerUpdate,
    *,
    workspace: Optional[str] = None,
    action_source: str = "UI",
    correlation_id: Optional[str] = None,
    operator_ref: Optional[str] = None,
) -> Customer:
    row = session.execute(
        select(Customer).where(Customer.id == customer_id).with_for_update()
    ).scalar_one_or_none()
    if row is None:
        raise CustomerNotFoundError(f"Customer {customer_id} not found.")

    if row.uci_customer_ref == WALK_IN_GUEST_REF:
        if "uci_customer_ref" in payload.model_fields_set and payload.uci_customer_ref != WALK_IN_GUEST_REF:
            raise CustomerConflictError("Walk-In Guest uci_customer_ref cannot be modified.")
        if "customer_name" in payload.model_fields_set and payload.customer_name != row.customer_name:
            raise CustomerConflictError("Walk-In Guest customer_name cannot be modified.")
    elif payload.uci_customer_ref == WALK_IN_GUEST_REF:
        raise CustomerConflictError(
            f"uci_customer_ref '{WALK_IN_GUEST_REF}' is reserved for the system Walk-In Guest."
        )

    before = {
        "customer_name": row.customer_name,
        "city": row.city,
        "country": row.country,
    }
    for field in _UPDATABLE_FIELDS:
        if field in payload.model_fields_set:
            val = getattr(payload, field)
            setattr(row, field, val.strip() if isinstance(val, str) else val)

    effective_operator = payload.operator_ref or operator_ref
    row.selected_workspace = workspace or row.selected_workspace
    row.action_source = action_source or row.action_source
    row.operator_ref = effective_operator or row.operator_ref
    session.flush()
    _emit_tier2(
        session,
        action="CUSTOMER_UPDATED",
        entity_id=str(row.id),
        workspace=workspace,
        action_source=action_source,
        operator_ref=effective_operator,
        correlation_id=correlation_id,
        before_values=before,
        after_values={
            "customer_name": row.customer_name,
            "city": row.city,
            "country": row.country,
        },
    )
    return row


def set_customer_status(
    session: Session,
    customer_id: int,
    *,
    is_active: bool,
    workspace: Optional[str] = None,
    action_source: str = "UI",
    correlation_id: Optional[str] = None,
    operator_ref: Optional[str] = None,
) -> Customer:
    row = session.execute(
        select(Customer).where(Customer.id == customer_id).with_for_update()
    ).scalar_one_or_none()
    if row is None:
        raise CustomerNotFoundError(f"Customer {customer_id} not found.")
    if row.uci_customer_ref == WALK_IN_GUEST_REF and not is_active:
        raise CustomerConflictError("Walk-In Guest customer cannot be deactivated.")

    prev = bool(row.is_active)
    row.is_active = is_active
    row.selected_workspace = workspace or row.selected_workspace
    row.action_source = action_source or row.action_source
    row.operator_ref = operator_ref or row.operator_ref
    session.flush()
    _emit_tier2(
        session,
        action="CUSTOMER_REACTIVATED" if is_active else "CUSTOMER_DEACTIVATED",
        entity_id=str(row.id),
        workspace=workspace,
        action_source=action_source,
        operator_ref=operator_ref,
        correlation_id=correlation_id,
        before_values={"is_active": prev},
        after_values={"is_active": is_active},
    )
    return row
