"""Stage B2 — M18 Shipping, M16 Returns & M17 Finance Operations Seed.

Executes shipping, return intake, invoicing, payments, credit notes, and refunds
through existing services against fulfilled Stage B2 orders.

Run independently:
    python -m app.seeds.operations_seed [--dry-run]
"""

from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP
from typing import Optional
import uuid

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.finance import CreditNote, Invoice, Payment, Refund
from app.models.order import Order, OrderFulfillment, OrderItem
from app.models.returns import Return
from app.models.shipping import PackingSlip, Shipment
from app.schemas.finance import (
    CreditNoteCreateInput,
    InvoiceCreateInput,
    InvoiceItemCreateInput,
    PaymentCreateInput,
    RefundCreateInput,
)
from app.schemas.returns import ReturnCreateInput, ReturnItemCreateInput
from app.schemas.shipping import (
    PackingSlipCreate,
    ShipmentCreate,
    ShipmentItemCreate,
    ShipmentStatusUpdate,
)
from app.seeds.common import SEED_OPERATOR_REF, SeedResult, run_seed_cli
from app.services import shipping_service
from app.services.audit_service import audit_service
from app.services.finance_service import M17FinanceService
from app.services.return_service import M16ReturnService


def _q2(val: Decimal) -> Decimal:
    return val.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def _ensure_shipment(
    session: Session,
    *,
    tracking_ref: str,
    order: Order,
    fulfillment: OrderFulfillment,
    invoice_id: Optional[int],
    items: list[ShipmentItemCreate],
    target_status: str,
    generate_slip: bool,
    corr_id: str,
    result: SeedResult,
) -> None:
    existing = session.execute(
        select(Shipment).where(Shipment.internal_tracking_ref == tracking_ref)
    ).scalar_one_or_none()

    if existing is None:
        ship = shipping_service.create_shipment(
            session,
            ShipmentCreate(
                order_id=order.id,
                order_fulfillment_id=fulfillment.id,
                invoice_id=invoice_id,
                delivery_method="Standard Delivery",
                internal_tracking_ref=tracking_ref,
                items=items,
                operator_ref=SEED_OPERATOR_REF,
            ),
            workspace="inventory_staff",
            correlation_id=corr_id,
        )
        ship_id = ship.id
        cur_status = ship.shipping_status
        result.created += 1
    else:
        ship_id = existing.id
        cur_status = existing.shipping_status
        if cur_status == target_status:
            result.skipped += 1
            return

    if generate_slip:
        has_slip = session.execute(
            select(PackingSlip.id).where(PackingSlip.shipment_id == ship_id).limit(1)
        ).scalar_one_or_none()
        if has_slip is None:
            shipping_service.generate_packing_slip(
                session,
                ship_id,
                PackingSlipCreate(operator_ref=SEED_OPERATOR_REF),
                workspace="inventory_staff",
                correlation_id=corr_id,
            )

    transitions = ("packed", "dispatched", "delivered")
    if target_status in transitions:
        start_idx = transitions.index(cur_status) + 1 if cur_status in transitions else 0
        end_idx = transitions.index(target_status) + 1
        for next_status in transitions[start_idx:end_idx]:
            shipping_service.update_shipment_status(
                session,
                ship_id,
                ShipmentStatusUpdate(
                    shipping_status=next_status,
                    internal_tracking_ref=tracking_ref,
                    notes=f"Seed shipment progression -> {next_status}",
                    operator_ref=SEED_OPERATOR_REF,
                ),
                workspace="inventory_staff",
                correlation_id=corr_id,
            )
        if existing is not None:
            result.updated += 1


def seed_operations(session: Session, *, dry_run: bool = False) -> SeedResult:
    """Idempotently seed M18 shipments, M16 returns, and M17 finance records."""
    result = SeedResult(unit_name="operations_seed", dry_run=dry_run)
    fin_service = M17FinanceService()
    ret_service = M16ReturnService()
    corr_id = f"seed-ops-{uuid.uuid4().hex[:10]}"

    tx = session.begin_nested() if session.in_transaction() else session.begin()
    try:
        ord1 = session.execute(
            select(Order).where(Order.operator_ref == f"{SEED_OPERATOR_REF}:ORD-FULFILLED-1")
        ).scalar_one_or_none()
        ord2 = session.execute(
            select(Order).where(Order.operator_ref == f"{SEED_OPERATOR_REF}:ORD-FULFILLED-2")
        ).scalar_one_or_none()

        if ord1 is None or ord2 is None:
            result.conflicts.append(
                "Missing ORD-FULFILLED-1 or ORD-FULFILLED-2; run orders_sales_seed first."
            )
            tx.rollback()
            return result

        # --- Scenario 1: ORD-FULFILLED-1 -> Full Invoice, Full Payment, Delivered Shipment, Excess Return, Credit Note & Refund ---
        ful1 = session.execute(
            select(OrderFulfillment).where(OrderFulfillment.order_id == ord1.id)
        ).scalar_one()
        oi1_list = list(
            session.execute(select(OrderItem).where(OrderItem.order_id == ord1.id).order_by(OrderItem.id.asc()))
            .scalars()
            .all()
        )

        inv1_exists = session.execute(
            select(Invoice).where(Invoice.idempotency_key == "seed-inv-ORD-FULFILLED-1")
        ).scalar_one_or_none()
        inv1 = fin_service.create_invoice(
            session,
            InvoiceCreateInput(
                customer_id=ord1.customer_id,
                order_id=ord1.id,
                order_fulfillment_id=ful1.id,
                idempotency_key="seed-inv-ORD-FULFILLED-1",
                items=[
                    InvoiceItemCreateInput(
                        product_id=oi.product_id,
                        order_item_id=oi.id,
                        quantity=oi.fulfilled_quantity,
                        unit_price=oi.unit_price,
                    )
                    for oi in oi1_list
                ],
                selected_workspace="finance_staff",
                action_source="SYSTEM",
                operator_ref=SEED_OPERATOR_REF,
            ),
            audit_service=audit_service,
            correlation_id=corr_id,
            workspace_header="finance_staff",
            commit=False,
        )
        result.skipped += 1 if inv1_exists is not None else 0
        result.created += 0 if inv1_exists is not None else 1

        pay1_exists = session.execute(
            select(Payment).where(Payment.idempotency_key == "seed-pay-ORD-FULFILLED-1")
        ).scalar_one_or_none()
        fin_service.record_payment(
            session,
            inv1.id,
            PaymentCreateInput(
                amount=inv1.grand_total,
                payment_method="bank_transfer",
                payment_reference="SEED-NEFT-001",
                idempotency_key="seed-pay-ORD-FULFILLED-1",
                selected_workspace="finance_staff",
                action_source="SYSTEM",
                operator_ref=SEED_OPERATOR_REF,
            ),
            audit_service=audit_service,
            correlation_id=corr_id,
            workspace_header="finance_staff",
            commit=False,
        )
        result.skipped += 1 if pay1_exists is not None else 0
        result.created += 0 if pay1_exists is not None else 1

        _ensure_shipment(
            session,
            tracking_ref="SEED-TRK-01",
            order=ord1,
            fulfillment=ful1,
            invoice_id=inv1.id,
            items=[ShipmentItemCreate(order_item_id=oi.id, quantity=oi.fulfilled_quantity) for oi in oi1_list],
            target_status="delivered",
            generate_slip=True,
            corr_id=corr_id,
            result=result,
        )

        ret1_exists = session.execute(
            select(Return).where(Return.idempotency_key == "seed-ret-ORD-FULFILLED-1")
        ).scalar_one_or_none()
        ret1 = ret_service.create_return(
            session,
            ReturnCreateInput(
                order_id=ord1.id,
                invoice_id=inv1.id,
                idempotency_key="seed-ret-ORD-FULFILLED-1",
                items=[
                    ReturnItemCreateInput(
                        order_item_id=oi1_list[0].id,
                        product_id=oi1_list[0].product_id,
                        quantity=Decimal("5.0000"),
                        return_classification="excess_stock",
                        disposition="restock",
                        reason="Excess stock returned in unopened condition.",
                    )
                ],
                selected_workspace="inventory_staff",
                action_source="SYSTEM",
                operator_ref=SEED_OPERATOR_REF,
            ),
            audit_service=audit_service,
            correlation_id=corr_id,
            workspace_header="inventory_staff",
            commit=False,
        )
        result.skipped += 1 if ret1_exists is not None else 0
        result.created += 0 if ret1_exists is not None else 1

        cn1_exists = session.execute(
            select(CreditNote).where(CreditNote.idempotency_key == "seed-cn-ORD-FULFILLED-1")
        ).scalar_one_or_none()
        cn1 = fin_service.create_credit_note(
            session,
            CreditNoteCreateInput(
                invoice_id=inv1.id,
                return_id=ret1.id,
                reason="Credit note for excess-stock return RET-1.",
                idempotency_key="seed-cn-ORD-FULFILLED-1",
                selected_workspace="finance_staff",
                action_source="SYSTEM",
                operator_ref=SEED_OPERATOR_REF,
            ),
            audit_service=audit_service,
            correlation_id=corr_id,
            workspace_header="finance_staff",
            commit=False,
        )
        result.skipped += 1 if cn1_exists is not None else 0
        result.created += 0 if cn1_exists is not None else 1

        ref1_exists = session.execute(
            select(Refund).where(Refund.idempotency_key == "seed-ref-ORD-FULFILLED-1")
        ).scalar_one_or_none()
        fin_service.create_refund(
            session,
            RefundCreateInput(
                invoice_id=inv1.id,
                credit_note_id=cn1.id,
                amount=cn1.amount,
                refund_method="bank_transfer",
                refund_reference="SEED-REFUND-001",
                idempotency_key="seed-ref-ORD-FULFILLED-1",
                selected_workspace="finance_staff",
                action_source="SYSTEM",
                operator_ref=SEED_OPERATOR_REF,
            ),
            audit_service=audit_service,
            correlation_id=corr_id,
            workspace_header="finance_staff",
            commit=False,
        )
        result.skipped += 1 if ref1_exists is not None else 0
        result.created += 0 if ref1_exists is not None else 1

        # --- Scenario 2: ORD-FULFILLED-2 -> Partial Payment, Split Shipments, Damaged Return & Credit Note ---
        ful2 = session.execute(
            select(OrderFulfillment).where(OrderFulfillment.order_id == ord2.id)
        ).scalar_one()
        oi2 = session.execute(select(OrderItem).where(OrderItem.order_id == ord2.id)).scalar_one()

        inv2_exists = session.execute(
            select(Invoice).where(Invoice.idempotency_key == "seed-inv-ORD-FULFILLED-2")
        ).scalar_one_or_none()
        inv2 = fin_service.create_invoice(
            session,
            InvoiceCreateInput(
                customer_id=ord2.customer_id,
                order_id=ord2.id,
                order_fulfillment_id=ful2.id,
                idempotency_key="seed-inv-ORD-FULFILLED-2",
                items=[
                    InvoiceItemCreateInput(
                        product_id=oi2.product_id,
                        order_item_id=oi2.id,
                        quantity=oi2.fulfilled_quantity,
                        unit_price=oi2.unit_price,
                    )
                ],
                selected_workspace="finance_staff",
                action_source="SYSTEM",
                operator_ref=SEED_OPERATOR_REF,
            ),
            audit_service=audit_service,
            correlation_id=corr_id,
            workspace_header="finance_staff",
            commit=False,
        )
        result.skipped += 1 if inv2_exists is not None else 0
        result.created += 0 if inv2_exists is not None else 1

        pay2_exists = session.execute(
            select(Payment).where(Payment.idempotency_key == "seed-pay-ORD-FULFILLED-2")
        ).scalar_one_or_none()
        fin_service.record_payment(
            session,
            inv2.id,
            PaymentCreateInput(
                amount=_q2(inv2.grand_total / Decimal("2.00")),
                payment_method="card_manual",
                payment_reference="SEED-CARD-002",
                idempotency_key="seed-pay-ORD-FULFILLED-2",
                selected_workspace="finance_staff",
                action_source="SYSTEM",
                operator_ref=SEED_OPERATOR_REF,
            ),
            audit_service=audit_service,
            correlation_id=corr_id,
            workspace_header="finance_staff",
            commit=False,
        )
        result.skipped += 1 if pay2_exists is not None else 0
        result.created += 0 if pay2_exists is not None else 1

        _ensure_shipment(
            session,
            tracking_ref="SEED-TRK-02A",
            order=ord2,
            fulfillment=ful2,
            invoice_id=inv2.id,
            items=[ShipmentItemCreate(order_item_id=oi2.id, quantity=Decimal("12.0000"))],
            target_status="packed",
            generate_slip=True,
            corr_id=corr_id,
            result=result,
        )
        _ensure_shipment(
            session,
            tracking_ref="SEED-TRK-02B",
            order=ord2,
            fulfillment=ful2,
            invoice_id=inv2.id,
            items=[ShipmentItemCreate(order_item_id=oi2.id, quantity=Decimal("8.0000"))],
            target_status="pending",
            generate_slip=False,
            corr_id=corr_id,
            result=result,
        )

        ret2_exists = session.execute(
            select(Return).where(Return.idempotency_key == "seed-ret-ORD-FULFILLED-2")
        ).scalar_one_or_none()
        ret2 = ret_service.create_return(
            session,
            ReturnCreateInput(
                order_id=ord2.id,
                invoice_id=inv2.id,
                idempotency_key="seed-ret-ORD-FULFILLED-2",
                items=[
                    ReturnItemCreateInput(
                        order_item_id=oi2.id,
                        product_id=oi2.product_id,
                        quantity=Decimal("3.0000"),
                        return_classification="damaged",
                        disposition="damaged",
                        reason="Transit damage reported; non-restockable.",
                    )
                ],
                selected_workspace="inventory_staff",
                action_source="SYSTEM",
                operator_ref=SEED_OPERATOR_REF,
            ),
            audit_service=audit_service,
            correlation_id=corr_id,
            workspace_header="inventory_staff",
            commit=False,
        )
        result.skipped += 1 if ret2_exists is not None else 0
        result.created += 0 if ret2_exists is not None else 1

        cn2_exists = session.execute(
            select(CreditNote).where(CreditNote.idempotency_key == "seed-cn-ORD-FULFILLED-2")
        ).scalar_one_or_none()
        fin_service.create_credit_note(
            session,
            CreditNoteCreateInput(
                invoice_id=inv2.id,
                return_id=ret2.id,
                reason="Credit note for damaged return RET-2.",
                idempotency_key="seed-cn-ORD-FULFILLED-2",
                selected_workspace="finance_staff",
                action_source="SYSTEM",
                operator_ref=SEED_OPERATOR_REF,
            ),
            audit_service=audit_service,
            correlation_id=corr_id,
            workspace_header="finance_staff",
            commit=False,
        )
        result.skipped += 1 if cn2_exists is not None else 0
        result.created += 0 if cn2_exists is not None else 1

        recon = fin_service.get_reconciliation(session, workspace="finance_staff")
        result.reconciliation = {
            "shipments": int(session.execute(select(func.count(Shipment.id))).scalar_one()),
            "returns": int(session.execute(select(func.count(Return.id))).scalar_one()),
            "invoices": recon.invoice_count,
            "total_invoiced_inr": str(recon.total_invoiced),
            "total_paid_inr": str(recon.total_paid),
            "total_credited_inr": str(recon.total_credited),
            "total_refunded_inr": str(recon.total_refunded),
            "outstanding_balance_inr": str(recon.outstanding_collectible_balance),
        }

        if dry_run:
            tx.rollback()
        else:
            tx.commit()
    except Exception:
        tx.rollback()
        raise

    return result


if __name__ == "__main__":
    raise SystemExit(
        run_seed_cli(
            "operations_seed",
            "Seed M18 shipping, M16 returns, and M17 finance records from fulfilled orders.",
            seed_operations,
        )
    )
