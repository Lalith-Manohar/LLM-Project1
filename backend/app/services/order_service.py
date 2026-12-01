"""M05 Order Management service (draft/edit, confirm reserve, cancel + fulfillment re-exports)."""

from decimal import Decimal
from typing import List, Optional, Tuple
import uuid

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.customer import Customer
from app.models.inventory import Inventory
from app.models.order import Order, OrderItem
from app.models.product import Product
from app.models.uom_conversion import UomConversion
from app.schemas.order import (
    OrderCreate,
    OrderItemCreate,
    OrderResponse,
    OrderUpdate,
)
from app.services.order_fulfillment_service import (
    OrderConflictError,
    OrderNotFoundError,
    OrderValidationError,
    emit_order_tier1 as _emit_tier1,
    fulfill_order,
    q2 as _q2,
    reverse_fulfillment,
    to_order_response as _to_order_response,
    utcnow_naive as _utcnow_naive,
)
from app.services.quantity_validation import compute_exact_base_quantity, validate_quantity_for_product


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


__all__ = [
    "OrderConflictError",
    "OrderNotFoundError",
    "OrderValidationError",
    "cancel_order",
    "confirm_order",
    "create_order",
    "fulfill_order",
    "get_order",
    "list_orders",
    "reverse_fulfillment",
    "update_order",
]
