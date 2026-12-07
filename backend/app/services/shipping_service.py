"""M18 Shipping & Delivery service (DDR-05, EXCL-02, Tier 1 DDR-10 audit).

Concurrency & Integrity Invariants:
- Split shipments lock order/fulfillment rows (`with_for_update()`) inside an atomic transaction
  so concurrent sessions cannot collectively oversell fulfilled quantities.
- Tier 1 `M18_SHIPPING` audit failures roll back shipment creation atomically.
"""

from collections import defaultdict
from datetime import datetime, timezone
from decimal import Decimal
from typing import Dict, List, Optional, Tuple
import uuid

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.customer import Customer
from app.models.finance import Invoice
from app.models.order import Order, OrderFulfillment, OrderFulfillmentItem, OrderItem
from app.models.product import Product
from app.models.shipping import PackingSlip, Shipment, ShipmentEvent, ShipmentItem
from app.schemas.shipping import (
    DispatchLabelResponse,
    PackingSlipCreate,
    PackingSlipResponse,
    PickListItemResponse,
    PickListResponse,
    ShipmentCreate,
    ShipmentItemResponse,
    ShipmentResponse,
    ShipmentStatusUpdate,
    ShippingOrderItemSummary,
    ShippingOrderSummary,
)
from app.services.audit_service import AuditEventPayload, audit_service
from app.services.quantity_validation import QuantityValidationError, compute_exact_base_quantity


class ShippingNotFoundError(LookupError):
    pass


class ShippingConflictError(ValueError):
    pass


class ShippingValidationError(ValueError):
    pass


ALLOWED_TRANSITIONS: dict[str, set[str]] = {
    "pending": {"packed", "cancelled"},
    "packed": {"dispatched", "cancelled"},
    "dispatched": {"delivered"},
    "delivered": set(),
    "cancelled": set(),
}


def _utcnow_naive() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _resolve_customer_address(cust: Customer) -> str:
    """Resolve shipping_address or deterministic billing fallback; raise 422 if unusable."""
    if cust.shipping_address and cust.shipping_address.strip():
        return cust.shipping_address.strip()

    billing = (cust.billing_address or "").strip()
    city = (cust.city or "").strip()
    postal = (cust.postal_code or "").strip()
    country = (cust.country or "").strip()
    state = (cust.state or "").strip()
    if not (billing and city and postal and country):
        raise ShippingValidationError(
            f"Customer {cust.id} has no valid shipping or complete billing destination address."
        )
    parts = [billing, city]
    if state:
        parts.append(state)
    parts.extend([postal, country])
    return ", ".join(parts)


def _emit_shipping_tier1(
    session: Session,
    *,
    action: str,
    entity_type: str,
    entity_id: str,
    workspace: Optional[str],
    operator_ref: Optional[str],
    correlation_id: str,
    before_values: Optional[dict] = None,
    after_values: Optional[dict] = None,
) -> None:
    audit_service.record_tier1_event(
        session,
        AuditEventPayload(
            module="M18_SHIPPING",
            action=action,
            entity_type=entity_type,
            entity_id=entity_id,
            outcome="SUCCESS",
            action_source="UI",
            selected_workspace=workspace,
            operator_ref=operator_ref,
            correlation_id=correlation_id,
            before_values=before_values,
            after_values=after_values,
        ),
    )


def _build_item_responses(session: Session, shipment_id: int) -> List[ShipmentItemResponse]:
    rows = session.execute(
        select(ShipmentItem, OrderItem, Product)
        .join(OrderItem, ShipmentItem.order_item_id == OrderItem.id)
        .join(Product, OrderItem.product_id == Product.id)
        .where(ShipmentItem.shipment_id == shipment_id)
        .order_by(ShipmentItem.id.asc())
    ).all()
    return [
        ShipmentItemResponse(
            id=si.id,
            order_id=si.order_id,
            shipment_id=si.shipment_id,
            order_item_id=si.order_item_id,
            order_fulfillment_id=si.order_fulfillment_id,
            order_fulfillment_item_id=si.order_fulfillment_item_id,
            product_id=oi.product_id,
            stock_code=prod.stock_code,
            description=prod.description,
            uom_code=oi.uom_code,
            quantity=si.quantity,
            base_uom_quantity=si.base_uom_quantity,
        )
        for si, oi, prod in rows
    ]


def _to_shipment_response(
    session: Session,
    shipment: Shipment,
    *,
    include_details: bool = True,
) -> ShipmentResponse:
    order_number = session.execute(
        select(Order.order_number).where(Order.id == shipment.order_id)
    ).scalar_one_or_none()
    resp = ShipmentResponse.model_validate(shipment)
    resp.order_number = order_number
    if include_details:
        resp.items = _build_item_responses(session, shipment.id)
        events = list(
            session.execute(
                select(ShipmentEvent)
                .where(ShipmentEvent.shipment_id == shipment.id)
                .order_by(ShipmentEvent.event_at.asc(), ShipmentEvent.id.asc())
            )
            .scalars()
            .all()
        )
        slips = list(
            session.execute(
                select(PackingSlip)
                .where(PackingSlip.shipment_id == shipment.id)
                .order_by(PackingSlip.revision_no.desc())
            )
            .scalars()
            .all()
        )
        resp.events = events  # type: ignore[assignment]
        resp.packing_slips = [
            PackingSlipResponse(
                id=ps.id,
                shipment_id=ps.shipment_id,
                shipment_number=shipment.shipment_number,
                order_id=shipment.order_id,
                order_number=order_number,
                shipping_address=shipment.shipping_address,
                delivery_method=shipment.delivery_method,
                slip_number=ps.slip_number,
                revision_no=ps.revision_no,
                selected_workspace=ps.selected_workspace,
                action_source=ps.action_source,
                operator_ref=ps.operator_ref,
                generated_at=ps.generated_at,
                items=resp.items,
            )
            for ps in slips
        ]
    return resp


def list_shipping_orders(
    session: Session,
    *,
    search: Optional[str] = None,
    order_status: Optional[str] = None,
    page: int = 1,
    page_size: int = 25,
) -> Tuple[List[ShippingOrderSummary], int]:
    """List fulfilled/partially_fulfilled orders with remaining shippable quantities."""
    stmt = (
        select(Order, Customer)
        .join(Customer, Order.customer_id == Customer.id)
        .where(Order.order_status.in_(("partially_fulfilled", "fulfilled")))
    )
    if order_status:
        stmt = stmt.where(Order.order_status == order_status)
    if search and search.strip():
        like = f"%{search.strip()}%"
        stmt = stmt.where(Order.order_number.ilike(like) | Customer.customer_name.ilike(like))

    total = int(session.execute(select(func.count()).select_from(stmt.subquery())).scalar_one())
    rows = session.execute(
        stmt.order_by(Order.created_at.desc(), Order.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()

    summaries: List[ShippingOrderSummary] = []
    for order, cust in rows:
        oi_rows = session.execute(
            select(OrderItem, Product)
            .join(Product, OrderItem.product_id == Product.id)
            .where(OrderItem.order_id == order.id)
            .order_by(OrderItem.id.asc())
        ).all()
        shipped_rows = session.execute(
            select(ShipmentItem.order_item_id, func.coalesce(func.sum(ShipmentItem.quantity), 0))
            .join(Shipment, ShipmentItem.shipment_id == Shipment.id)
            .where(Shipment.order_id == order.id, Shipment.shipping_status != "cancelled")
            .group_by(ShipmentItem.order_item_id)
        ).all()
        shipped_by_oi = {oi_id: Decimal(str(qty)) for oi_id, qty in shipped_rows}
        shipment_count = int(
            session.execute(
                select(func.count(Shipment.id)).where(
                    Shipment.order_id == order.id, Shipment.shipping_status != "cancelled"
                )
            ).scalar_one()
        )
        try:
            addr: Optional[str] = _resolve_customer_address(cust)
        except ShippingValidationError:
            addr = None

        item_summaries = []
        for oi, prod in oi_rows:
            fulfilled = Decimal(str(oi.fulfilled_quantity))
            shipped = shipped_by_oi.get(oi.id, Decimal("0.0000"))
            item_summaries.append(
                ShippingOrderItemSummary(
                    order_item_id=oi.id,
                    product_id=oi.product_id,
                    stock_code=prod.stock_code,
                    description=prod.description,
                    uom_code=oi.uom_code,
                    ordered_quantity=oi.quantity,
                    fulfilled_quantity=fulfilled,
                    shipped_quantity=shipped,
                    remaining_to_ship=max(Decimal("0.0000"), fulfilled - shipped),
                )
            )
        summaries.append(
            ShippingOrderSummary(
                order_id=order.id,
                order_number=order.order_number,
                customer_id=cust.id,
                customer_name=cust.customer_name,
                order_status=order.order_status,
                resolved_shipping_address=addr,
                shipment_count=shipment_count,
                items=item_summaries,
            )
        )
    return summaries, total


def get_pick_list(session: Session, *, order_id: Optional[int] = None) -> PickListResponse:
    """Aggregate pending shipment item quantities for warehouse picking without mutating stock."""
    stmt = (
        select(Shipment, ShipmentItem, OrderItem, Product)
        .join(ShipmentItem, Shipment.id == ShipmentItem.shipment_id)
        .join(OrderItem, ShipmentItem.order_item_id == OrderItem.id)
        .join(Product, OrderItem.product_id == Product.id)
        .where(Shipment.shipping_status == "pending")
    )
    if order_id is not None:
        stmt = stmt.where(Shipment.order_id == order_id)

    rows = session.execute(stmt.order_by(Product.stock_code.asc(), Shipment.id.asc())).all()
    grouped: Dict[Tuple[int, str], dict] = {}
    pending_shipments: set[int] = set()
    for ship, si, oi, prod in rows:
        pending_shipments.add(ship.id)
        key = (prod.id, oi.uom_code)
        entry = grouped.setdefault(
            key,
            {
                "product_id": prod.id,
                "stock_code": prod.stock_code,
                "description": prod.description,
                "uom_code": oi.uom_code,
                "total_qty": Decimal("0.0000"),
                "total_base": Decimal("0.0000"),
                "shipments": set(),
            },
        )
        entry["total_qty"] += Decimal(str(si.quantity))
        entry["total_base"] += Decimal(str(si.base_uom_quantity))
        entry["shipments"].add(ship.shipment_number)

    items = [
        PickListItemResponse(
            product_id=e["product_id"],
            stock_code=e["stock_code"],
            description=e["description"],
            uom_code=e["uom_code"],
            total_quantity_to_pick=e["total_qty"],
            total_base_uom_quantity=e["total_base"],
            shipment_count=len(e["shipments"]),
            shipment_numbers=sorted(e["shipments"]),
        )
        for e in grouped.values()
    ]
    return PickListResponse(pending_shipment_count=len(pending_shipments), items=items)


def create_shipment(
    session: Session,
    payload: ShipmentCreate,
    *,
    workspace: Optional[str] = None,
    correlation_id: Optional[str] = None,
) -> ShipmentResponse:
    """Create a split shipment with FOR UPDATE cumulative quantity & address snapshot locking."""
    corr_id = correlation_id or str(uuid.uuid4())
    order = session.execute(
        select(Order).where(Order.id == payload.order_id).with_for_update()
    ).scalar_one_or_none()
    if order is None:
        raise ShippingNotFoundError(f"Order {payload.order_id} not found.")
    if order.order_status not in ("partially_fulfilled", "fulfilled"):
        raise ShippingConflictError(
            f"Order {order.id} cannot be shipped in '{order.order_status}' state."
        )

    order_items = {
        oi.id: oi
        for oi in session.execute(
            select(OrderItem)
            .where(OrderItem.order_id == order.id)
            .order_by(OrderItem.product_id.asc(), OrderItem.id.asc())
            .with_for_update()
        )
        .scalars()
        .all()
    }

    if payload.order_fulfillment_id is not None:
        ful = session.execute(
            select(OrderFulfillment)
            .where(OrderFulfillment.id == payload.order_fulfillment_id)
            .with_for_update()
        ).scalar_one_or_none()
        if ful is None or ful.order_id != order.id:
            raise ShippingNotFoundError(
                f"OrderFulfillment {payload.order_fulfillment_id} not found on order {order.id}."
            )
        if ful.fulfillment_status != "completed":
            raise ShippingConflictError(
                f"OrderFulfillment {ful.id} is '{ful.fulfillment_status}' and cannot be shipped."
            )

    if payload.invoice_id is not None:
        inv = session.execute(
            select(Invoice).where(Invoice.id == payload.invoice_id)
        ).scalar_one_or_none()
        if inv is None:
            raise ShippingNotFoundError(f"Invoice {payload.invoice_id} not found.")
        if inv.order_id != order.id:
            raise ShippingConflictError(
                f"Invoice {inv.id} belongs to order {inv.order_id}, not order {order.id}."
            )

    # Lock existing non-cancelled shipments and their items for cumulative bound checks
    existing_ship_ids = list(
        session.execute(
            select(Shipment.id)
            .where(Shipment.order_id == order.id, Shipment.shipping_status != "cancelled")
            .order_by(Shipment.id.asc())
            .with_for_update()
        )
        .scalars()
        .all()
    )
    shipped_qty_by_oi: Dict[int, Decimal] = defaultdict(lambda: Decimal("0.0000"))
    shipped_base_by_oi: Dict[int, Decimal] = defaultdict(lambda: Decimal("0.0000"))
    shipped_qty_by_ofi: Dict[int, Decimal] = defaultdict(lambda: Decimal("0.0000"))
    if existing_ship_ids:
        existing_items = session.execute(
            select(ShipmentItem)
            .where(ShipmentItem.shipment_id.in_(existing_ship_ids))
            .order_by(ShipmentItem.id.asc())
            .with_for_update()
        ).scalars().all()
        for esi in existing_items:
            shipped_qty_by_oi[esi.order_item_id] += Decimal(str(esi.quantity))
            shipped_base_by_oi[esi.order_item_id] += Decimal(str(esi.base_uom_quantity))
            if esi.order_fulfillment_item_id is not None:
                shipped_qty_by_ofi[esi.order_fulfillment_item_id] += Decimal(str(esi.quantity))

    cust = session.execute(select(Customer).where(Customer.id == order.customer_id)).scalar_one_or_none()
    if cust is None:
        raise ShippingNotFoundError(f"Customer {order.customer_id} not found.")
    resolved_address = _resolve_customer_address(cust)

    seen_oi_ids: set[int] = set()
    prepared_lines: list[tuple[OrderItem, Optional[int], Optional[int], Decimal, Decimal]] = []
    for req_item in payload.items:
        if req_item.order_item_id in seen_oi_ids:
            raise ShippingValidationError(
                f"Duplicate order_item_id {req_item.order_item_id} in the same shipment."
            )
        seen_oi_ids.add(req_item.order_item_id)

        oi = order_items.get(req_item.order_item_id)
        if oi is None:
            raise ShippingNotFoundError(
                f"OrderItem {req_item.order_item_id} not found on order {order.id}."
            )

        ofi_id = req_item.order_fulfillment_item_id
        ful_id_for_item: Optional[int] = None
        if ofi_id is not None:
            ofi = session.execute(
                select(OrderFulfillmentItem).where(OrderFulfillmentItem.id == ofi_id)
            ).scalar_one_or_none()
            if ofi is None or ofi.order_id != order.id or ofi.order_item_id != oi.id:
                raise ShippingConflictError(
                    f"OrderFulfillmentItem {ofi_id} does not match order {order.id} and item {oi.id}."
                )
            if payload.order_fulfillment_id is not None and ofi.order_fulfillment_id != payload.order_fulfillment_id:
                raise ShippingConflictError(
                    f"OrderFulfillmentItem {ofi_id} does not belong to fulfillment {payload.order_fulfillment_id}."
                )
            if shipped_qty_by_ofi[ofi.id] + req_item.quantity > Decimal(str(ofi.quantity_fulfilled)):
                raise ShippingValidationError(
                    f"Cumulative shipment quantity exceeds fulfillment item {ofi.id} quantity {ofi.quantity_fulfilled}."
                )
            ful_id_for_item = ofi.order_fulfillment_id

        fulfilled = Decimal(str(oi.fulfilled_quantity))
        already_shipped = shipped_qty_by_oi[oi.id]
        remaining = fulfilled - already_shipped
        if req_item.quantity > remaining:
            raise ShippingValidationError(
                f"Cannot ship {req_item.quantity} for order item {oi.id}; "
                f"only {remaining} of {fulfilled} fulfilled units remain unshipped."
            )

        try:
            base_qty = compute_exact_base_quantity(
                req_item.quantity,
                Decimal(str(oi.base_uom_conversion_factor)),
                allow_fractional_qty=True,
            )
        except QuantityValidationError as exc:
            raise ShippingValidationError(str(exc)) from exc

        if already_shipped + req_item.quantity == fulfilled:
            residual_base = Decimal(str(oi.base_uom_fulfilled_quantity)) - shipped_base_by_oi[oi.id]
            if residual_base > Decimal("0.0000"):
                base_qty = residual_base

        prepared_lines.append((oi, ful_id_for_item, ofi_id, req_item.quantity, base_qty))

    tx_now = _utcnow_naive()
    shipment = Shipment(
        shipment_number=f"SHP-{uuid.uuid4().hex[:10].upper()}",
        order_id=order.id,
        order_fulfillment_id=payload.order_fulfillment_id,
        invoice_id=payload.invoice_id,
        shipping_address=resolved_address,
        delivery_method=payload.delivery_method.strip(),
        shipping_status="pending",
        internal_tracking_ref=payload.internal_tracking_ref.strip() if payload.internal_tracking_ref else None,
        selected_workspace=workspace,
        action_source="UI",
        operator_ref=payload.operator_ref,
    )
    session.add(shipment)
    try:
        session.flush()
    except IntegrityError as exc:
        raise ShippingConflictError("Could not create shipment due to constraint conflict.") from exc

    for oi, ful_id_for_item, ofi_id, qty, base_qty in prepared_lines:
        session.add(
            ShipmentItem(
                order_id=order.id,
                shipment_id=shipment.id,
                order_item_id=oi.id,
                order_fulfillment_id=ful_id_for_item,
                order_fulfillment_item_id=ofi_id,
                quantity=qty,
                base_uom_quantity=base_qty,
            )
        )

    session.add(
        ShipmentEvent(
            shipment_id=shipment.id,
            status="pending",
            notes="Shipment prepared for picking/packing.",
            selected_workspace=workspace,
            action_source="UI",
            operator_ref=payload.operator_ref,
            event_at=tx_now,
        )
    )
    try:
        session.flush()
    except IntegrityError as exc:
        raise ShippingConflictError("Could not persist shipment items or initial event due to constraint conflict.") from exc

    _emit_shipping_tier1(
        session,
        action="SHIPMENT_CREATED",
        entity_type="shipments",
        entity_id=str(shipment.id),
        workspace=workspace,
        operator_ref=payload.operator_ref,
        correlation_id=corr_id,
        after_values={
            "shipment_number": shipment.shipment_number,
            "order_id": order.id,
            "shipping_status": "pending",
            "item_count": len(prepared_lines),
        },
    )
    return _to_shipment_response(session, shipment, include_details=True)


def list_shipments(
    session: Session,
    *,
    order_id: Optional[int] = None,
    shipping_status: Optional[str] = None,
    search: Optional[str] = None,
    page: int = 1,
    page_size: int = 25,
) -> Tuple[List[ShipmentResponse], int]:
    stmt = select(Shipment)
    if order_id is not None:
        stmt = stmt.where(Shipment.order_id == order_id)
    if shipping_status:
        stmt = stmt.where(Shipment.shipping_status == shipping_status)
    if search and search.strip():
        like = f"%{search.strip()}%"
        stmt = stmt.where(
            Shipment.shipment_number.ilike(like) | Shipment.internal_tracking_ref.ilike(like)
        )
    total = int(session.execute(select(func.count()).select_from(stmt.subquery())).scalar_one())
    rows = list(
        session.execute(
            stmt.order_by(Shipment.created_at.desc(), Shipment.id.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        .scalars()
        .all()
    )
    return [_to_shipment_response(session, row, include_details=False) for row in rows], total


def get_shipment_detail(session: Session, shipment_id: int) -> ShipmentResponse:
    shipment = session.execute(
        select(Shipment).where(Shipment.id == shipment_id)
    ).scalar_one_or_none()
    if shipment is None:
        raise ShippingNotFoundError(f"Shipment {shipment_id} not found.")
    return _to_shipment_response(session, shipment, include_details=True)


def generate_packing_slip(
    session: Session,
    shipment_id: int,
    payload: Optional[PackingSlipCreate] = None,
    *,
    workspace: Optional[str] = None,
    correlation_id: Optional[str] = None,
) -> PackingSlipResponse:
    """Generate a unique, revision-numbered packing slip for a non-cancelled shipment."""
    corr_id = correlation_id or str(uuid.uuid4())
    op_ref = payload.operator_ref if payload else None
    shipment = session.execute(
        select(Shipment).where(Shipment.id == shipment_id).with_for_update()
    ).scalar_one_or_none()
    if shipment is None:
        raise ShippingNotFoundError(f"Shipment {shipment_id} not found.")
    if shipment.shipping_status == "cancelled":
        raise ShippingConflictError(f"Cannot generate packing slip for cancelled shipment {shipment.id}.")

    max_rev = session.execute(
        select(func.coalesce(func.max(PackingSlip.revision_no), 0)).where(
            PackingSlip.shipment_id == shipment.id
        )
    ).scalar_one()
    next_rev = int(max_rev) + 1
    slip_number = f"PSL-{shipment.id}-R{next_rev:02d}-{uuid.uuid4().hex[:6].upper()}"

    ps = PackingSlip(
        shipment_id=shipment.id,
        slip_number=slip_number,
        revision_no=next_rev,
        selected_workspace=workspace,
        action_source="UI",
        operator_ref=op_ref,
    )
    session.add(ps)
    try:
        session.flush()
    except IntegrityError as exc:
        raise ShippingConflictError("Could not persist shipment items or initial event due to constraint conflict.") from exc

    _emit_shipping_tier1(
        session,
        action="PACKING_SLIP_GENERATED",
        entity_type="packing_slips",
        entity_id=str(ps.id),
        workspace=workspace,
        operator_ref=op_ref,
        correlation_id=corr_id,
        after_values={"shipment_id": shipment.id, "slip_number": slip_number, "revision_no": next_rev},
    )

    order_number = session.execute(
        select(Order.order_number).where(Order.id == shipment.order_id)
    ).scalar_one_or_none()
    items = _build_item_responses(session, shipment.id)
    return PackingSlipResponse(
        id=ps.id,
        shipment_id=ps.shipment_id,
        shipment_number=shipment.shipment_number,
        order_id=shipment.order_id,
        order_number=order_number,
        shipping_address=shipment.shipping_address,
        delivery_method=shipment.delivery_method,
        slip_number=ps.slip_number,
        revision_no=ps.revision_no,
        selected_workspace=ps.selected_workspace,
        action_source=ps.action_source,
        operator_ref=ps.operator_ref,
        generated_at=ps.generated_at,
        items=items,
    )


def get_dispatch_label(session: Session, shipment_id: int) -> DispatchLabelResponse:
    """Return internal routing label using persisted shipment & frozen address (EXCL-02)."""
    shipment = session.execute(
        select(Shipment).where(Shipment.id == shipment_id)
    ).scalar_one_or_none()
    if shipment is None:
        raise ShippingNotFoundError(f"Shipment {shipment_id} not found.")
    if shipment.shipping_status == "cancelled":
        raise ShippingConflictError(f"Cannot generate dispatch label for cancelled shipment {shipment.id}.")

    order_number = session.execute(
        select(Order.order_number).where(Order.id == shipment.order_id)
    ).scalar_one()
    item_count = int(
        session.execute(
            select(func.count(ShipmentItem.id)).where(ShipmentItem.shipment_id == shipment.id)
        ).scalar_one()
    )
    return DispatchLabelResponse(
        shipment_id=shipment.id,
        shipment_number=shipment.shipment_number,
        order_id=shipment.order_id,
        order_number=order_number,
        shipping_address=shipment.shipping_address,
        delivery_method=shipment.delivery_method,
        internal_tracking_ref=shipment.internal_tracking_ref,
        shipping_status=shipment.shipping_status,  # type: ignore[arg-type]
        total_items=item_count,
        generated_at=_utcnow_naive(),
    )


def update_shipment_status(
    session: Session,
    shipment_id: int,
    payload: ShipmentStatusUpdate,
    *,
    workspace: Optional[str] = None,
    correlation_id: Optional[str] = None,
) -> ShipmentResponse:
    """Transition shipment status along Schema v2.9 states and append ShipmentEvent + Tier 1 audit."""
    corr_id = correlation_id or str(uuid.uuid4())
    shipment = session.execute(
        select(Shipment).where(Shipment.id == shipment_id).with_for_update()
    ).scalar_one_or_none()
    if shipment is None:
        raise ShippingNotFoundError(f"Shipment {shipment_id} not found.")

    current = shipment.shipping_status
    target = payload.shipping_status
    if target not in ALLOWED_TRANSITIONS.get(current, set()):
        raise ShippingConflictError(
            f"Invalid shipment status transition from '{current}' to '{target}'."
        )

    before = {
        "shipping_status": current,
        "internal_tracking_ref": shipment.internal_tracking_ref,
        "delivery_method": shipment.delivery_method,
    }
    shipment.shipping_status = target
    if payload.internal_tracking_ref is not None:
        cleaned_ref = payload.internal_tracking_ref.strip()
        shipment.internal_tracking_ref = cleaned_ref or shipment.internal_tracking_ref
    if payload.delivery_method is not None:
        shipment.delivery_method = payload.delivery_method.strip()
    shipment.selected_workspace = workspace or shipment.selected_workspace
    shipment.operator_ref = payload.operator_ref or shipment.operator_ref

    tx_now = _utcnow_naive()
    session.add(
        ShipmentEvent(
            shipment_id=shipment.id,
            status=target,
            notes=payload.notes.strip() if payload.notes else None,
            selected_workspace=workspace,
            action_source="UI",
            operator_ref=payload.operator_ref,
            event_at=tx_now,
        )
    )
    try:
        session.flush()
    except IntegrityError as exc:
        raise ShippingConflictError("Could not persist shipment items or initial event due to constraint conflict.") from exc

    action_map = {
        "packed": "SHIPMENT_STATUS_UPDATED",
        "dispatched": "SHIPMENT_DISPATCHED",
        "delivered": "SHIPMENT_DELIVERED",
        "cancelled": "SHIPMENT_CANCELLED",
    }
    _emit_shipping_tier1(
        session,
        action=action_map.get(target, "SHIPMENT_STATUS_UPDATED"),
        entity_type="shipments",
        entity_id=str(shipment.id),
        workspace=workspace,
        operator_ref=payload.operator_ref,
        correlation_id=corr_id,
        before_values=before,
        after_values={
            "shipping_status": target,
            "internal_tracking_ref": shipment.internal_tracking_ref,
            "delivery_method": shipment.delivery_method,
        },
    )
    return _to_shipment_response(session, shipment, include_details=True)
