"""M02 Supplier Management & DDR-01/DDR-07 sourcing service."""

from datetime import datetime, timezone
from decimal import Decimal
from typing import Any, List, Optional, Tuple
import uuid

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.models.product import Product
from app.models.supplier import Supplier
from app.models.supplier_product import SupplierProduct
from app.schemas.supplier import (
    ResolvedLeadTimeResponse,
    SupplierCreate,
    SupplierProductCreate,
    SupplierProductUpdate,
    SupplierUpdate,
)
from app.services.audit_service import AuditEventPayload, audit_service


class SupplierNotFoundError(LookupError):
    pass


class SupplierConflictError(ValueError):
    pass


def _utcnow_naive() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _emit_tier2(
    session: Session,
    *,
    action: str,
    entity_type: str,
    entity_id: str,
    workspace: Optional[str],
    operator_ref: Optional[str],
    before_values: Optional[dict[str, Any]] = None,
    after_values: Optional[dict[str, Any]] = None,
) -> None:
    audit_service.record_tier2_event(
        session,
        AuditEventPayload(
            module="M02_SUPPLIERS",
            action=action,
            entity_type=entity_type,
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
        val = getattr(payload, field)
        if val is not None:
            setattr(row, field, val.strip() if isinstance(val, str) and field == "supplier_name" else val)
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


def list_supplier_products(
    session: Session, supplier_id: int, *, include_inactive: bool = False
) -> List[SupplierProduct]:
    get_supplier(session, supplier_id)
    stmt = select(SupplierProduct).where(SupplierProduct.supplier_id == supplier_id)
    if not include_inactive:
        stmt = stmt.where(SupplierProduct.is_active.is_(True))
    return list(
        session.execute(
            stmt.order_by(SupplierProduct.product_id.asc(), SupplierProduct.effective_from.desc())
        ).scalars().all()
    )


def _clear_other_preferred(session: Session, *, product_id: int, tx_now: datetime) -> None:
    existing_pref = session.execute(
        select(SupplierProduct)
        .where(
            SupplierProduct.product_id == product_id,
            SupplierProduct.is_active.is_(True),
            SupplierProduct.is_preferred.is_(True),
        )
        .with_for_update()
    ).scalars().all()
    for pref in existing_pref:
        pref.is_preferred = False
        pref.effective_to = tx_now if not pref.is_active else pref.effective_to


def create_supplier_product(
    session: Session,
    supplier_id: int,
    payload: SupplierProductCreate,
    *,
    workspace: Optional[str] = None,
) -> SupplierProduct:
    sup = get_supplier(session, supplier_id)
    if not sup.is_active:
        raise SupplierConflictError(f"Supplier {supplier_id} is inactive.")
    prod = session.execute(select(Product).where(Product.id == payload.product_id)).scalar_one_or_none()
    if prod is None:
        raise SupplierNotFoundError(f"Product {payload.product_id} not found.")

    tx_now = _utcnow_naive()
    prior = session.execute(
        select(SupplierProduct)
        .where(
            SupplierProduct.supplier_id == supplier_id,
            SupplierProduct.product_id == payload.product_id,
            SupplierProduct.is_active.is_(True),
        )
        .with_for_update()
    ).scalar_one_or_none()
    if prior is not None:
        prior.is_active = False
        prior.is_preferred = False
        prior.effective_to = tx_now

    if payload.is_preferred:
        _clear_other_preferred(session, product_id=payload.product_id, tx_now=tx_now)

    row = SupplierProduct(
        supplier_id=supplier_id,
        product_id=payload.product_id,
        supplier_product_code=payload.supplier_product_code,
        purchase_price=payload.purchase_price.quantize(Decimal("0.01")),
        currency_code=payload.currency_code.upper(),
        lead_time_days=payload.lead_time_days,
        minimum_order_quantity=payload.minimum_order_quantity.quantize(Decimal("0.0001")),
        uom_code=payload.uom_code.strip(),
        is_preferred=payload.is_preferred,
        is_active=True,
        effective_from=tx_now,
        effective_to=None,
        selected_workspace=workspace,
        action_source="UI",
        operator_ref=payload.operator_ref,
    )
    session.add(row)
    session.flush()
    _emit_tier2(
        session,
        action="SUPPLIER_PRODUCT_MAPPED",
        entity_type="supplier_products",
        entity_id=str(row.id),
        workspace=workspace,
        operator_ref=payload.operator_ref,
        after_values={"supplier_id": supplier_id, "product_id": payload.product_id, "is_preferred": row.is_preferred},
    )
    return row


def update_supplier_product(
    session: Session,
    supplier_id: int,
    mapping_id: int,
    payload: SupplierProductUpdate,
    *,
    workspace: Optional[str] = None,
) -> SupplierProduct:
    prior = session.execute(
        select(SupplierProduct)
        .where(SupplierProduct.id == mapping_id, SupplierProduct.supplier_id == supplier_id)
        .with_for_update()
    ).scalar_one_or_none()
    if prior is None:
        raise SupplierNotFoundError(f"SupplierProduct {mapping_id} not found for supplier {supplier_id}.")

    tx_now = _utcnow_naive()
    prior.is_active = False
    prior.is_preferred = False
    prior.effective_to = tx_now

    new_pref = payload.is_preferred if payload.is_preferred is not None else False
    if new_pref:
        _clear_other_preferred(session, product_id=prior.product_id, tx_now=tx_now)

    new_row = SupplierProduct(
        supplier_id=supplier_id,
        product_id=prior.product_id,
        supplier_product_code=payload.supplier_product_code if payload.supplier_product_code is not None else prior.supplier_product_code,
        purchase_price=(payload.purchase_price if payload.purchase_price is not None else prior.purchase_price).quantize(Decimal("0.01")),
        currency_code=(payload.currency_code or prior.currency_code).upper(),
        lead_time_days=payload.lead_time_days if payload.lead_time_days is not None else prior.lead_time_days,
        minimum_order_quantity=(payload.minimum_order_quantity if payload.minimum_order_quantity is not None else prior.minimum_order_quantity).quantize(Decimal("0.0001")),
        uom_code=payload.uom_code.strip() if payload.uom_code is not None else prior.uom_code,
        is_preferred=new_pref,
        is_active=True,
        effective_from=tx_now,
        effective_to=None,
        selected_workspace=workspace,
        action_source="UI",
        operator_ref=payload.operator_ref,
    )
    session.add(new_row)
    session.flush()
    _emit_tier2(
        session,
        action="SUPPLIER_PRODUCT_ROLLED_OVER",
        entity_type="supplier_products",
        entity_id=str(new_row.id),
        workspace=workspace,
        operator_ref=payload.operator_ref,
        before_values={"closed_mapping_id": prior.id},
        after_values={"new_mapping_id": new_row.id, "purchase_price": str(new_row.purchase_price)},
    )
    return new_row


def set_supplier_product_status(
    session: Session,
    supplier_id: int,
    mapping_id: int,
    *,
    is_active: bool,
    workspace: Optional[str] = None,
    operator_ref: Optional[str] = None,
) -> SupplierProduct:
    row = session.execute(
        select(SupplierProduct)
        .where(SupplierProduct.id == mapping_id, SupplierProduct.supplier_id == supplier_id)
        .with_for_update()
    ).scalar_one_or_none()
    if row is None:
        raise SupplierNotFoundError(f"SupplierProduct {mapping_id} not found for supplier {supplier_id}.")
    tx_now = _utcnow_naive()
    row.is_active = is_active
    if not is_active:
        row.is_preferred = False
        row.effective_to = tx_now
    else:
        row.effective_from = tx_now
        row.effective_to = None
    session.flush()
    _emit_tier2(
        session,
        action="SUPPLIER_PRODUCT_STATUS_UPDATED",
        entity_type="supplier_products",
        entity_id=str(row.id),
        workspace=workspace,
        operator_ref=operator_ref,
        after_values={"is_active": is_active},
    )
    return row


def resolve_supplier_lead_time(
    session: Session, *, product_id: int, supplier_id: Optional[int] = None
) -> ResolvedLeadTimeResponse:
    """DDR-01 lead-time hierarchy: active supplier_products -> suppliers.lead_time_days -> UNAVAILABLE."""
    stmt = (
        select(SupplierProduct, Supplier)
        .join(Supplier, SupplierProduct.supplier_id == Supplier.id)
        .where(
            SupplierProduct.product_id == product_id,
            SupplierProduct.is_active.is_(True),
            Supplier.is_active.is_(True),
        )
    )
    if supplier_id is not None:
        stmt = stmt.where(SupplierProduct.supplier_id == supplier_id)
    else:
        stmt = stmt.order_by(SupplierProduct.is_preferred.desc(), SupplierProduct.id.asc())

    pair = session.execute(stmt).first()
    if pair is not None:
        sp, sup = pair
        if sp.lead_time_days is not None:
            return ResolvedLeadTimeResponse(
                product_id=product_id,
                supplier_id=sup.id,
                lead_time_days=int(sp.lead_time_days),
                source="supplier_product",
            )
        if sup.lead_time_days is not None:
            return ResolvedLeadTimeResponse(
                product_id=product_id,
                supplier_id=sup.id,
                lead_time_days=int(sup.lead_time_days),
                source="supplier_default",
            )
        return ResolvedLeadTimeResponse(
            product_id=product_id,
            supplier_id=sup.id,
            lead_time_days=None,
            source="UNAVAILABLE",
        )

    if supplier_id is not None:
        sup = session.execute(
            select(Supplier).where(Supplier.id == supplier_id, Supplier.is_active.is_(True))
        ).scalar_one_or_none()
        if sup is not None and sup.lead_time_days is not None:
            return ResolvedLeadTimeResponse(
                product_id=product_id,
                supplier_id=sup.id,
                lead_time_days=int(sup.lead_time_days),
                source="supplier_default",
            )

    return ResolvedLeadTimeResponse(
        product_id=product_id,
        supplier_id=supplier_id,
        lead_time_days=None,
        source="UNAVAILABLE",
    )
