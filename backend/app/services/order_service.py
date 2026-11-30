"""M05 Order Management service (draft/edit, confirm reserve, partial/full fulfill, reversal, cancel)."""

from datetime import datetime, timezone
from decimal import Decimal, ROUND_HALF_UP
from typing import List, Optional, Tuple
import uuid

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.customer import Customer
from app.models.inventory import Inventory
from app.models.inventory_movement import InventoryMovement
from app.models.order import Order, OrderFulfillment, OrderFulfillmentItem, OrderItem
from app.models.product import Product
from app.models.transaction import Transaction, TransactionItem
from app.models.uom_conversion import UomConversion
from app.schemas.order import (
    OrderCreate,
    OrderFulfillRequest,
    OrderItemCreate,
    OrderResponse,
    OrderReverseFulfillmentRequest,
    OrderUpdate,
)
from app.services.audit_service import AuditEventPayload, audit_service
from app.services.idempotency import compute_request_hash, idempotency_service
from app.services.quantity_validation import compute_exact_base_quantity, validate_quantity_for_product


class OrderNotFoundError(LookupError):
    pass


class OrderConflictError(ValueError):
    pass


class OrderValidationError(ValueError):
    pass


def _utcnow_naive() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _q2(val: Decimal) -> Decimal:
    return val.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def _to_order_response(session: Session, order: Order) -> OrderResponse:
    items = list(
        session.execute(select(OrderItem).where(OrderItem.order_id == order.id).order_by(OrderItem.id.asc()))
        .scalars()
        .all()
    )
    fulfillments = list(
        session.execute(
            select(OrderFulfillment)
            .where(OrderFulfillment.order_id == order.id)
            .order_by(OrderFulfillment.fulfilled_at.asc(), OrderFulfillment.id.asc())
        )
        .scalars()
        .all()
    )
    resp = OrderResponse.model_validate(order)
    resp.items = items  # type: ignore[assignment]
    resp.fulfillments = fulfillments  # type: ignore[assignment]
    return resp


def _emit_tier1(
    session: Session,
    *,
    action: str,
    entity_id: str,
    workspace: Optional[str],
    operator_ref: Optional[str],
    before_values: Optional[dict] = None,
    after_values: Optional[dict] = None,
    idempotency_key: Optional[str] = None,
) -> None:
    audit_service.record_tier1_event(
        session,
        AuditEventPayload(
            module="M05_ORDERS",
            action=action,
            entity_type="orders",
            entity_id=entity_id,
            outcome="SUCCESS",
            action_source="UI",
            selected_workspace=workspace,
            operator_ref=operator_ref,
            correlation_id=str(uuid.uuid4()),
            idempotency_key=idempotency_key,
            before_values=before_values,
            after_values=after_values,
        ),
    )


def _build_order_items(session: Session, order_id: int, items: List[OrderItemCreate]) -> Decimal:
    subtotal = Decimal("0.00")
    for item in items:
        prod = session.execute(select(Product).where(Product.id == item.product_id)).scalar_one_or_none()
        if prod is None:
            raise OrderNotFoundError(f"Product {item.product_id} not found.")
        if not prod.is_active or prod.lifecycle_stage == "Discontinued":
            raise OrderConflictError(f"Product {prod.stock_code} is inactive or Discontinued.")

        qty = validate_quantity_for_product(item.quantity, allow_fractional_qty=bool(prod.allow_fractional_qty))
        factor = Decimal("1.000000")
        if item.uom_code != prod.base_uom:
            conv = session.execute(
                select(UomConversion).where(
                    UomConversion.product_id == prod.id,
                    UomConversion.uom_code == item.uom_code,
                    UomConversion.is_active.is_(True),
                )
            ).scalar_one_or_none()
            if conv is None:
                raise OrderValidationError(f"No active UoM conversion '{item.uom_code}' for product {prod.id}.")
            factor = Decimal(str(conv.conversion_to_base))
        base_qty = compute_exact_base_quantity(qty, factor, allow_fractional_qty=bool(prod.allow_fractional_qty))
        unit_price = _q2(item.unit_price if item.unit_price is not None else Decimal(str(prod.current_unit_price)))
        line_total = _q2(qty * unit_price)
        subtotal += line_total
        session.add(
            OrderItem(
                order_id=order_id,
                product_id=prod.id,
                uom_code=item.uom_code,
                quantity=qty,
                base_uom_conversion_factor=factor,
                base_uom_quantity=base_qty,
                unit_price=unit_price,
                line_total=line_total,
            )
        )
    return _q2(subtotal)


def list_orders(
    session: Session,
    *,
    customer_id: Optional[int] = None,
    order_status: Optional[str] = None,
    search: Optional[str] = None,
    page: int = 1,
    page_size: int = 25,
) -> Tuple[List[OrderResponse], int]:
    stmt = select(Order)
    if customer_id is not None:
        stmt = stmt.where(Order.customer_id == customer_id)
    if order_status:
        stmt = stmt.where(Order.order_status == order_status)
    if search and search.strip():
        stmt = stmt.where(Order.order_number.ilike(f"%{search.strip()}%"))
    total = session.execute(select(func.count()).select_from(stmt.subquery())).scalar_one()
    orders = session.execute(
        stmt.order_by(Order.created_at.desc(), Order.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).scalars().all()
    return [_to_order_response(session, o) for o in orders], int(total)


def get_order(session: Session, order_id: int) -> OrderResponse:
    order = session.execute(select(Order).where(Order.id == order_id)).scalar_one_or_none()
    if order is None:
        raise OrderNotFoundError(f"Order {order_id} not found.")
    return _to_order_response(session, order)


def create_order(session: Session, payload: OrderCreate, *, workspace: Optional[str] = None) -> OrderResponse:
    cust = session.execute(select(Customer).where(Customer.id == payload.customer_id)).scalar_one_or_none()
    if cust is None:
        raise OrderNotFoundError(f"Customer {payload.customer_id} not found.")
    if not cust.is_active:
        raise OrderConflictError(f"Customer {payload.customer_id} is inactive.")

    order = Order(
        order_number=f"ORD-{uuid.uuid4().hex[:10].upper()}",
        customer_id=payload.customer_id,
        order_status="draft",
        order_demand_type=payload.order_demand_type,
        requested_delivery_date=payload.requested_delivery_date,
        notes=payload.notes,
        selected_workspace=workspace,
        action_source="UI",
        operator_ref=payload.operator_ref,
    )
    session.add(order)
    session.flush()
    order.subtotal = _build_order_items(session, order.id, payload.items)
    session.flush()
    return _to_order_response(session, order)


def update_order(
    session: Session, order_id: int, payload: OrderUpdate, *, workspace: Optional[str] = None
) -> OrderResponse:
    order = session.execute(select(Order).where(Order.id == order_id).with_for_update()).scalar_one_or_none()
    if order is None:
        raise OrderNotFoundError(f"Order {order_id} not found.")
    if order.order_status not in ("draft", "pending"):
        raise OrderConflictError(f"Cannot edit order in '{order.order_status}' status.")
    if payload.order_demand_type is not None:
        order.order_demand_type = payload.order_demand_type
    if payload.requested_delivery_date is not None:
        order.requested_delivery_date = payload.requested_delivery_date
    if payload.notes is not None:
        order.notes = payload.notes
    if payload.items is not None:
        existing = session.execute(select(OrderItem).where(OrderItem.order_id == order.id)).scalars().all()
        for row in existing:
            session.delete(row)
        session.flush()
        order.subtotal = _build_order_items(session, order.id, payload.items)
    order.selected_workspace = workspace or order.selected_workspace
    order.operator_ref = payload.operator_ref or order.operator_ref
    session.flush()
    return _to_order_response(session, order)


def confirm_order(
    session: Session, order_id: int, *, workspace: Optional[str] = None, operator_ref: Optional[str] = None
) -> OrderResponse:
    order = session.execute(select(Order).where(Order.id == order_id).with_for_update()).scalar_one_or_none()
    if order is None:
        raise OrderNotFoundError(f"Order {order_id} not found.")
    if order.order_status not in ("draft", "pending"):
        raise OrderConflictError(f"Order {order_id} cannot be confirmed from '{order.order_status}'.")
    cust = session.execute(select(Customer).where(Customer.id == order.customer_id)).scalar_one()
    if not cust.is_active:
        raise OrderConflictError(f"Customer {order.customer_id} is inactive; cannot confirm order.")

    items = list(
        session.execute(select(OrderItem).where(OrderItem.order_id == order.id).order_by(OrderItem.product_id.asc()))
        .scalars()
        .all()
    )
    for item in items:
        inv = session.execute(
            select(Inventory).where(Inventory.product_id == item.product_id).with_for_update()
        ).scalar_one_or_none()
        if inv is None:
            raise OrderConflictError(f"Inventory missing for product {item.product_id}.")
        available = Decimal(str(inv.current_quantity)) - Decimal(str(inv.reserved_quantity))
        need = Decimal(str(item.base_uom_quantity))
        if available < need:
            raise OrderConflictError(
                f"Insufficient available stock for product {item.product_id}: available={available}, need={need}."
            )
        inv.reserved_quantity = Decimal(str(inv.reserved_quantity)) + need

    order.order_status = "confirmed"
    order.confirmed_at = _utcnow_naive()
    session.flush()
    _emit_tier1(
        session,
        action="ORDER_CONFIRMED",
        entity_id=str(order.id),
        workspace=workspace,
        operator_ref=operator_ref,
        before_values={"order_status": "draft"},
        after_values={"order_status": "confirmed"},
    )
    return _to_order_response(session, order)


def fulfill_order(
    session: Session,
    order_id: int,
    payload: OrderFulfillRequest,
    *,
    workspace: Optional[str] = None,
) -> OrderResponse:
    req_hash = compute_request_hash(payload.model_dump(mode="json"))
    replay = idempotency_service.lookup_for_replay(
        session,
        module="M05_ORDERS",
        operation="FULFILL_ORDER",
        scope_key=f"order:{order_id}",
        idempotency_key=payload.idempotency_key,
        request_hash=req_hash,
    )
    if replay is not None:
        return get_order(session, order_id)

    order = session.execute(select(Order).where(Order.id == order_id).with_for_update()).scalar_one_or_none()
    if order is None:
        raise OrderNotFoundError(f"Order {order_id} not found.")
    if order.order_status not in ("confirmed", "partially_fulfilled"):
        raise OrderConflictError(f"Order {order_id} cannot be fulfilled in '{order.order_status}' state.")

    tx_now = _utcnow_naive()
    item_map = {
        oi.id: oi
        for oi in session.execute(
            select(OrderItem).where(OrderItem.order_id == order.id).order_by(OrderItem.product_id.asc()).with_for_update()
        ).scalars().all()
    }
    cust = session.execute(select(Customer).where(Customer.id == order.customer_id)).scalar_one()

    ful = OrderFulfillment(
        order_id=order.id,
        fulfillment_number=f"FUL-{uuid.uuid4().hex[:10].upper()}",
        idempotency_key=payload.idempotency_key,
        fulfillment_status="completed",
        notes=payload.notes,
        fulfilled_at=tx_now,
        selected_workspace=workspace,
        action_source="UI",
        operator_ref=payload.operator_ref,
    )
    session.add(ful)
    session.flush()

    tx_total = Decimal("0.00")
    tx_lines = []
    for req_item in payload.items:
        oi = item_map.get(req_item.order_item_id)
        if oi is None:
            raise OrderNotFoundError(f"OrderItem {req_item.order_item_id} not found on order {order.id}.")
        remaining = Decimal(str(oi.quantity)) - Decimal(str(oi.fulfilled_quantity))
        if req_item.quantity_fulfilled > remaining:
            raise OrderValidationError(
                f"Cannot fulfill {req_item.quantity_fulfilled}; only {remaining} remaining on item {oi.id}."
            )
        base_ful = compute_exact_base_quantity(
            req_item.quantity_fulfilled, Decimal(str(oi.base_uom_conversion_factor)), allow_fractional_qty=True
        )
        inv = session.execute(
            select(Inventory).where(Inventory.product_id == oi.product_id).with_for_update()
        ).scalar_one()
        prev_phys = Decimal(str(inv.current_quantity))
        inv.current_quantity = prev_phys - base_ful
        inv.reserved_quantity = max(Decimal("0.0000"), Decimal(str(inv.reserved_quantity)) - base_ful)
        inv.last_stock_update = tx_now

        oi.fulfilled_quantity = Decimal(str(oi.fulfilled_quantity)) + req_item.quantity_fulfilled
        oi.base_uom_fulfilled_quantity = Decimal(str(oi.base_uom_fulfilled_quantity)) + base_ful

        session.add(
            OrderFulfillmentItem(
                order_id=order.id,
                order_fulfillment_id=ful.id,
                order_item_id=oi.id,
                quantity_fulfilled=req_item.quantity_fulfilled,
                base_uom_quantity_fulfilled=base_ful,
            )
        )
        session.add(
            InventoryMovement(
                product_id=oi.product_id,
                movement_type="sale_fulfillment",
                quantity_delta=-base_ful,
                previous_quantity=prev_phys,
                resulting_quantity=inv.current_quantity,
                reference_type="order_fulfillment",
                reference_id=ful.id,
                selected_workspace=workspace,
                action_source="UI",
                operator_ref=payload.operator_ref,
            )
        )
        line_amt = _q2(req_item.quantity_fulfilled * Decimal(str(oi.unit_price)))
        tx_total += line_amt
        tx_lines.append((oi, req_item.quantity_fulfilled, base_ful, line_amt))

    tx = Transaction(
        invoice_number=f"INV-{ful.fulfillment_number}",
        order_id=order.id,
        order_fulfillment_id=ful.id,
        customer_id=order.customer_id,
        transaction_date=tx_now,
        country=cust.country,
        transaction_type="standard",
        source_origin="operational",
        currency_code="INR",
        total_amount=_q2(tx_total),
        status="completed",
        selected_workspace=workspace,
        action_source="UI",
        operator_ref=payload.operator_ref,
    )
    session.add(tx)
    session.flush()
    for oi, q_ful, base_ful, line_amt in tx_lines:
        session.add(
            TransactionItem(
                transaction_id=tx.id,
                order_id=order.id,
                order_item_id=oi.id,
                product_id=oi.product_id,
                uom_code=oi.uom_code,
                quantity=q_ful,
                base_uom_conversion_factor=oi.base_uom_conversion_factor,
                base_uom_quantity=base_ful,
                unit_price=oi.unit_price,
                line_total=line_amt,
            )
        )

    all_done = all(Decimal(str(oi.fulfilled_quantity)) == Decimal(str(oi.quantity)) for oi in item_map.values())
    order.inventory_deducted = True
    order.order_status = "fulfilled" if all_done else "partially_fulfilled"
    session.flush()

    _emit_tier1(
        session,
        action="ORDER_FULFILLED",
        entity_id=str(order.id),
        workspace=workspace,
        operator_ref=payload.operator_ref,
        idempotency_key=payload.idempotency_key,
        after_values={"fulfillment_id": ful.id, "order_status": order.order_status},
    )
    idempotency_service.record_completed(
        session,
        module="M05_ORDERS",
        operation="FULFILL_ORDER",
        scope_key=f"order:{order_id}",
        idempotency_key=payload.idempotency_key,
        request_hash=req_hash,
        http_status=200,
        response_body={"order_id": order.id, "fulfillment_id": ful.id},
    )
    return _to_order_response(session, order)


def reverse_fulfillment(
    session: Session,
    order_id: int,
    fulfillment_id: int,
    payload: OrderReverseFulfillmentRequest,
    *,
    workspace: Optional[str] = None,
) -> OrderResponse:
    req_hash = compute_request_hash(payload.model_dump(mode="json"))
    replay = idempotency_service.lookup_for_replay(
        session,
        module="M05_ORDERS",
        operation="REVERSE_FULFILLMENT",
        scope_key=f"fulfillment:{fulfillment_id}",
        idempotency_key=payload.idempotency_key,
        request_hash=req_hash,
    )
    if replay is not None:
        return get_order(session, order_id)

    order = session.execute(select(Order).where(Order.id == order_id).with_for_update()).scalar_one_or_none()
    ful = session.execute(
        select(OrderFulfillment)
        .where(OrderFulfillment.id == fulfillment_id, OrderFulfillment.order_id == order_id)
        .with_for_update()
    ).scalar_one_or_none()
    if order is None or ful is None:
        raise OrderNotFoundError(f"Fulfillment {fulfillment_id} for order {order_id} not found.")
    if ful.fulfillment_status == "reversed":
        raise OrderConflictError(f"Fulfillment {fulfillment_id} is already reversed.")

    tx_now = _utcnow_naive()
    ful.fulfillment_status = "reversed"
    session.flush()
    fitems = list(
        session.execute(
            select(OrderFulfillmentItem)
            .where(OrderFulfillmentItem.order_fulfillment_id == ful.id)
            .order_by(OrderFulfillmentItem.id.asc())
        ).scalars().all()
    )
    for fi in fitems:
        oi = session.execute(select(OrderItem).where(OrderItem.id == fi.order_item_id).with_for_update()).scalar_one()
        inv = session.execute(select(Inventory).where(Inventory.product_id == oi.product_id).with_for_update()).scalar_one()
        delta = Decimal(str(fi.base_uom_quantity_fulfilled))
        prev_phys = Decimal(str(inv.current_quantity))
        inv.current_quantity = prev_phys + delta
        inv.reserved_quantity = Decimal(str(inv.reserved_quantity)) + delta
        inv.last_stock_update = tx_now
        oi.fulfilled_quantity = Decimal(str(oi.fulfilled_quantity)) - Decimal(str(fi.quantity_fulfilled))
        oi.base_uom_fulfilled_quantity = Decimal(str(oi.base_uom_fulfilled_quantity)) - delta
        session.add(
            InventoryMovement(
                product_id=oi.product_id,
                movement_type="fulfillment_reversal",
                quantity_delta=delta,
                previous_quantity=prev_phys,
                resulting_quantity=inv.current_quantity,
                reference_type="order_fulfillment",
                reference_id=ful.id,
                reason=payload.reason,
                selected_workspace=workspace,
                action_source="UI",
                operator_ref=payload.operator_ref,
            )
        )

    other_active = session.execute(
        select(func.count(OrderFulfillment.id)).where(
            OrderFulfillment.order_id == order.id,
            OrderFulfillment.fulfillment_status == "completed",
        )
    ).scalar_one()
    if other_active == 0:
        order.inventory_deducted = False
        order.order_status = "confirmed"
    else:
        order.order_status = "partially_fulfilled"
    session.flush()

    _emit_tier1(
        session,
        action="FULFILLMENT_REVERSED",
        entity_id=str(order.id),
        workspace=workspace,
        operator_ref=payload.operator_ref,
        idempotency_key=payload.idempotency_key,
        after_values={"reversed_fulfillment_id": ful.id, "order_status": order.order_status},
    )
    idempotency_service.record_completed(
        session,
        module="M05_ORDERS",
        operation="REVERSE_FULFILLMENT",
        scope_key=f"fulfillment:{fulfillment_id}",
        idempotency_key=payload.idempotency_key,
        request_hash=req_hash,
        http_status=200,
        response_body={"order_id": order.id, "reversed_fulfillment_id": ful.id},
    )
    return _to_order_response(session, order)


def cancel_order(
    session: Session,
    order_id: int,
    *,
    reason: Optional[str] = None,
    workspace: Optional[str] = None,
    operator_ref: Optional[str] = None,
) -> OrderResponse:
    order = session.execute(select(Order).where(Order.id == order_id).with_for_update()).scalar_one_or_none()
    if order is None:
        raise OrderNotFoundError(f"Order {order_id} not found.")
    if order.order_status in ("fulfilled", "cancelled"):
        raise OrderConflictError(f"Order {order_id} cannot be cancelled from '{order.order_status}'.")
    if order.order_status == "partially_fulfilled":
        raise OrderConflictError("Partially fulfilled orders require fulfillment reversal before cancellation.")

    prev_status = order.order_status
    if prev_status == "confirmed":
        items = list(
            session.execute(select(OrderItem).where(OrderItem.order_id == order.id).order_by(OrderItem.product_id.asc()))
            .scalars()
            .all()
        )
        for oi in items:
            inv = session.execute(
                select(Inventory).where(Inventory.product_id == oi.product_id).with_for_update()
            ).scalar_one_or_none()
            if inv is not None:
                inv.reserved_quantity = max(
                    Decimal("0.0000"), Decimal(str(inv.reserved_quantity)) - Decimal(str(oi.base_uom_quantity))
                )

    order.order_status = "cancelled"
    order.cancelled_at = _utcnow_naive()
    session.flush()
    _emit_tier1(
        session,
        action="ORDER_CANCELLED",
        entity_id=str(order.id),
        workspace=workspace,
        operator_ref=operator_ref,
        before_values={"order_status": prev_status},
        after_values={"order_status": "cancelled", "reason": reason},
    )
    return _to_order_response(session, order)
