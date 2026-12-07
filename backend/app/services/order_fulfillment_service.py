"""M05 Order Fulfillment & Section 6.2b Compensating Reversal service.

Reserves stock on order confirmation, deducts physical stock only on actual fulfilled
batches, and reverses unshipped batches atomically under Tier 1 audit logging.
"""

from datetime import datetime, timezone
from decimal import Decimal, ROUND_HALF_UP
from typing import Optional
import uuid

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.customer import Customer
from app.models.finance import CreditNote, Invoice, Refund
from app.models.inventory import Inventory
from app.models.inventory_movement import InventoryMovement
from app.models.order import Order, OrderFulfillment, OrderFulfillmentItem, OrderItem
from app.models.shipping import Shipment
from app.models.transaction import Transaction, TransactionItem
from app.schemas.order import (
    OrderFulfillRequest,
    OrderResponse,
    OrderReverseFulfillmentRequest,
)
from app.services.audit_service import AuditEventPayload, audit_service
from app.services.idempotency import compute_request_hash, idempotency_service
from app.services.quantity_validation import compute_exact_base_quantity


class OrderNotFoundError(LookupError):
    pass


class OrderConflictError(ValueError):
    pass


class OrderValidationError(ValueError):
    pass


def utcnow_naive() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def q2(val: Decimal) -> Decimal:
    return val.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def to_order_response(session: Session, order: Order) -> OrderResponse:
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


def emit_order_tier1(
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
        order_existing = session.execute(select(Order).where(Order.id == order_id)).scalar_one()
        return to_order_response(session, order_existing)

    order = session.execute(select(Order).where(Order.id == order_id).with_for_update()).scalar_one_or_none()
    if order is None:
        raise OrderNotFoundError(f"Order {order_id} not found.")
    if order.order_status not in ("confirmed", "partially_fulfilled"):
        raise OrderConflictError(f"Order {order_id} cannot be fulfilled in '{order.order_status}' state.")

    tx_now = utcnow_naive()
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
        line_amt = q2(req_item.quantity_fulfilled * Decimal(str(oi.unit_price)))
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
        total_amount=q2(tx_total),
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

    emit_order_tier1(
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
    return to_order_response(session, order)


def _assert_reversal_guards(session: Session, fulfillment_id: int) -> None:
    """Enforce DATABASE_SCHEMA.md v2.9 Section 6.2b Shipment & Finance guards."""
    active_shipment = session.execute(
        select(Shipment.id).where(
            Shipment.order_fulfillment_id == fulfillment_id,
            Shipment.shipping_status != "cancelled",
        )
    ).first()
    if active_shipment is not None:
        raise OrderConflictError(
            f"Fulfillment {fulfillment_id} has non-cancelled shipment(s); use M16 Return Intelligence instead."
        )

    inv_row = session.execute(
        select(Invoice.id, Invoice.invoice_number, Invoice.grand_total, Invoice.amount_paid)
        .where(Invoice.order_fulfillment_id == fulfillment_id)
        .with_for_update()
    ).first()
    if inv_row is not None:
        inv_id, inv_number, inv_grand_total, inv_amount_paid = inv_row
        cn_amounts = session.execute(
            select(CreditNote.amount).where(CreditNote.invoice_id == inv_id)
        ).scalars().all()
        credited_total = sum((Decimal(str(a)) for a in cn_amounts), Decimal("0.00"))
        grand_total = Decimal(str(inv_grand_total))
        if credited_total != grand_total:
            raise OrderConflictError(
                f"Fulfillment {fulfillment_id} is invoiced ({inv_number}); full credit note ({grand_total}) required before reversal."
            )
        completed_refunds = session.execute(
            select(Refund.amount).where(Refund.invoice_id == inv_id, Refund.refund_status == "completed")
        ).scalars().all()
        refunded_total = sum((Decimal(str(a)) for a in completed_refunds), Decimal("0.00"))
        open_refund_payable = max(Decimal("0.00"), Decimal(str(inv_amount_paid)) - refunded_total)
        if open_refund_payable != Decimal("0.00"):
            raise OrderConflictError(
                f"Fulfillment {fulfillment_id} has open refund payable ({open_refund_payable}) on {inv_number}."
            )
        pending_refund = session.execute(
            select(Refund.id).where(
                Refund.invoice_id == inv_id,
                Refund.refund_status.in_(("pending", "reconciliation_required")),
            )
        ).first()
        if pending_refund is not None:
            raise OrderConflictError(
                f"Fulfillment {fulfillment_id} has unresolved refund(s) on {inv_number}."
            )


def _compensate_fulfillment_transaction(
    session: Session,
    *,
    order: Order,
    ful: OrderFulfillment,
    tx_now: datetime,
    workspace: Optional[str],
    operator_ref: Optional[str],
) -> None:
    orig_tx = session.execute(
        select(Transaction)
        .where(Transaction.order_fulfillment_id == ful.id, Transaction.transaction_type == "standard")
        .with_for_update()
    ).scalar_one_or_none()
    if orig_tx is None:
        return

    rev_invoice = f"REV-{orig_tx.invoice_number}"
    existing_rev = session.execute(
        select(Transaction.id).where(Transaction.invoice_number == rev_invoice)
    ).scalar_one_or_none()
    if existing_rev is not None:
        return

    orig_items = list(
        session.execute(
            select(TransactionItem)
            .where(TransactionItem.transaction_id == orig_tx.id)
            .order_by(TransactionItem.id.asc())
        ).scalars().all()
    )
    rev_tx = Transaction(
        invoice_number=rev_invoice,
        order_id=order.id,
        order_fulfillment_id=None,
        customer_id=orig_tx.customer_id,
        transaction_date=tx_now,
        country=orig_tx.country,
        transaction_type="return",
        source_origin="operational",
        currency_code=orig_tx.currency_code,
        tax_rate=orig_tx.tax_rate,
        tax_amount=-Decimal(str(orig_tx.tax_amount)),
        total_amount=-Decimal(str(orig_tx.total_amount)),
        status="completed",
        selected_workspace=workspace,
        action_source="UI",
        operator_ref=operator_ref,
    )
    session.add(rev_tx)
    session.flush()
    for oi in orig_items:
        session.add(
            TransactionItem(
                transaction_id=rev_tx.id,
                order_id=order.id,
                order_item_id=oi.order_item_id,
                product_id=oi.product_id,
                uom_code=oi.uom_code,
                quantity=-Decimal(str(oi.quantity)),
                base_uom_conversion_factor=oi.base_uom_conversion_factor,
                base_uom_quantity=-Decimal(str(oi.base_uom_quantity)),
                unit_price=oi.unit_price,
                line_total=-Decimal(str(oi.line_total)),
            )
        )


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
        order_existing = session.execute(select(Order).where(Order.id == order_id)).scalar_one()
        return to_order_response(session, order_existing)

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

    _assert_reversal_guards(session, ful.id)

    tx_now = utcnow_naive()
    ful.fulfillment_status = "reversed"
    session.flush()
    fitems = list(
        session.execute(
            select(OrderFulfillmentItem)
            .where(OrderFulfillmentItem.order_fulfillment_id == ful.id)
            .order_by(OrderFulfillmentItem.id.asc())
        ).scalars().all()
    )
    reversal_movements = []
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
        mv = InventoryMovement(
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
        session.add(mv)
        reversal_movements.append(mv)

    _compensate_fulfillment_transaction(
        session,
        order=order,
        ful=ful,
        tx_now=tx_now,
        workspace=workspace,
        operator_ref=payload.operator_ref,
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

    emit_order_tier1(
        session,
        action="ORDER_FULFILLMENT_REVERSED",
        entity_id=str(order.id),
        workspace=workspace,
        operator_ref=payload.operator_ref,
        idempotency_key=payload.idempotency_key,
        after_values={
            "reversed_fulfillment_id": ful.id,
            "movement_ids": [mv.id for mv in reversal_movements],
            "order_status": order.order_status,
        },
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
    return to_order_response(session, order)
