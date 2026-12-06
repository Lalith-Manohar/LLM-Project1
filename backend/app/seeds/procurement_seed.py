"""Stage B2 — M11 Procurement Seed (PO Lifecycle, DDR-09 Governance & Goods Receipt).

Uses M11PurchaseOrderService exclusively so all approvals, incoming stock,
M09/M10 inventory movements, and Tier 1/2 audit logs remain consistent.

Run independently:
    python -m app.seeds.procurement_seed [--dry-run]
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal
from typing import Optional, Tuple
import uuid

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.inventory_movement import InventoryMovement
from app.models.product import Product
from app.models.purchase_order import PurchaseOrder
from app.models.supplier import Supplier
from app.schemas.purchase_order import (
    PurchaseOrderActionInput,
    PurchaseOrderCreate,
    PurchaseOrderItemInput,
    PurchaseOrderReceiveInput,
    PurchaseOrderReceiveItemInput,
    PurchaseOrderRejectInput,
)
from app.seeds.common import SEED_OPERATOR_REF, SeedResult, run_seed_cli
from app.services.audit_service import audit_service
from app.services.purchase_order_service import M11PurchaseOrderService


@dataclass(frozen=True)
class DemoPOSpec:
    key: str
    supplier_name: str
    stock_code: str
    ordered_quantity: Decimal
    target_status: str  # draft | submitted | approved | rejected | partially_received | received | cancelled
    receive_quantity: Optional[Decimal] = None
    approver_workspace: str = "purchase_manager"
    expected_days_offset: int = 7
    notes: str = ""


DEMO_PO_SPECS: Tuple[DemoPOSpec, ...] = (
    DemoPOSpec(
        key="PO-DRAFT",
        supplier_name="Demo Crescent Paper & Crafts",
        stock_code="16225",
        ordered_quantity=Decimal("24.0000"),
        target_status="draft",
        notes="Draft replenishment scratchpad PO.",
    ),
    DemoPOSpec(
        key="PO-SUBMITTED",
        supplier_name="Demo Horizon Imports Co",
        stock_code="15044D",
        ordered_quantity=Decimal("12.0000"),
        target_status="submitted",
        expected_days_offset=21,
        notes="Submitted PO awaiting Purchase Manager review.",
    ),
    DemoPOSpec(
        key="PO-APPROVED",
        supplier_name="Demo Northstar Wholesale Ltd",
        stock_code="84077",
        ordered_quantity=Decimal("120.0000"),
        target_status="approved",
        expected_days_offset=3,
        notes="Urgent approved replenishment for out-of-stock 84077 (Incoming Stock).",
    ),
    DemoPOSpec(
        key="PO-REJECTED",
        supplier_name="Demo Crescent Paper & Crafts",
        stock_code="21212",
        ordered_quantity=Decimal("24.0000"),
        target_status="rejected",
        notes="Rejected duplicate PO in demo review.",
    ),
    DemoPOSpec(
        key="PO-PARTIAL",
        supplier_name="Demo Meridian Homewares Pvt Ltd",
        stock_code="85099B",
        ordered_quantity=Decimal("100.0000"),
        target_status="partially_received",
        receive_quantity=Decimal("40.0000"),
        expected_days_offset=5,
        notes="Partially received urgent replenishment (40 received, 60 incoming).",
    ),
    DemoPOSpec(
        key="PO-RECEIVED",
        supplier_name="Demo Meridian Homewares Pvt Ltd",
        stock_code="85123A",
        ordered_quantity=Decimal("50.0000"),
        target_status="received",
        receive_quantity=Decimal("50.0000"),
        expected_days_offset=7,
        notes="Fully received PO updating M09 Physical Stock and M10 ledger.",
    ),
    DemoPOSpec(
        key="PO-CANCELLED",
        supplier_name="Demo Horizon Imports Co",
        stock_code="15044C",
        ordered_quantity=Decimal("18.0000"),
        target_status="cancelled",
        notes="Cancelled draft PO before submission.",
    ),
    DemoPOSpec(
        key="PO-ESCALATED",
        supplier_name="Demo Northstar Wholesale Ltd",
        stock_code="22197",
        ordered_quantity=Decimal("36.0000"),
        target_status="approved",
        approver_workspace="store_manager",  # Split-review flagged (2nd PO to Northstar within 7d)
        expected_days_offset=4,
        notes="Split-flagged PO escalated to Store Manager (Admin).",
    ),
)


def _po_operator_ref(key: str) -> str:
    return f"{SEED_OPERATOR_REF}:{key}"


def seed_procurement(session: Session, *, dry_run: bool = False) -> SeedResult:
    """Idempotently seed M11 purchase orders across full lifecycle via M11PurchaseOrderService."""
    result = SeedResult(unit_name="procurement_seed", dry_run=dry_run)
    po_service = M11PurchaseOrderService()
    corr_id = f"seed-po-{uuid.uuid4().hex[:10]}"

    tx = session.begin_nested() if session.in_transaction() else session.begin()
    try:
        for spec in DEMO_PO_SPECS:
            op_ref = _po_operator_ref(spec.key)
            existing_po = session.execute(
                select(PurchaseOrder).where(PurchaseOrder.created_operator_ref == op_ref)
            ).scalar_one_or_none()

            if existing_po is not None and existing_po.order_status == spec.target_status:
                result.skipped += 1
                continue

            if existing_po is None:
                supplier = session.execute(
                    select(Supplier).where(Supplier.supplier_name == spec.supplier_name)
                ).scalar_one_or_none()
                product = session.execute(
                    select(Product).where(Product.stock_code == spec.stock_code)
                ).scalar_one_or_none()
                if supplier is None or product is None:
                    result.conflicts.append(
                        f"{spec.key}: missing supplier '{spec.supplier_name}' or product '{spec.stock_code}'."
                    )
                    continue

                po_resp = po_service.create_draft(
                    session,
                    PurchaseOrderCreate(
                        supplier_id=supplier.id,
                        order_date=date.today(),
                        expected_delivery_date=date.today() + timedelta(days=spec.expected_days_offset),
                        items=[
                            PurchaseOrderItemInput(
                                product_id=product.id,
                                ordered_quantity=spec.ordered_quantity,
                            )
                        ],
                        selected_workspace="purchase_manager",
                        action_source="SYSTEM",
                        operator_ref=op_ref,
                    ),
                    audit_service=audit_service,
                    correlation_id=corr_id,
                    workspace_header="purchase_manager",
                    commit=False,
                )
                po_id = po_resp.id
                current_status = po_resp.order_status
                item_id = po_resp.items[0].id
                result.created += 1
            else:
                po_resp = po_service.get_purchase_order(session, existing_po.id)
                po_id = po_resp.id
                current_status = po_resp.order_status
                item_id = po_resp.items[0].id

            # Advance state machine resumptively from current_status to target_status
            if spec.target_status == "cancelled" and current_status in ("draft", "submitted", "approved"):
                po_service.cancel_purchase_order(
                    session,
                    po_id,
                    PurchaseOrderActionInput(
                        review_notes=spec.notes,
                        selected_workspace="purchase_manager",
                        action_source="SYSTEM",
                        operator_ref=op_ref,
                    ),
                    audit_service=audit_service,
                    correlation_id=corr_id,
                    workspace_header="purchase_manager",
                    commit=False,
                )
                if existing_po is not None:
                    result.updated += 1
                continue

            if current_status == "draft" and spec.target_status in (
                "submitted",
                "approved",
                "rejected",
                "partially_received",
                "received",
            ):
                po_resp = po_service.submit_purchase_order(
                    session,
                    po_id,
                    PurchaseOrderActionInput(
                        review_notes=spec.notes,
                        selected_workspace="purchase_manager",
                        action_source="SYSTEM",
                        operator_ref=op_ref,
                    ),
                    audit_service=audit_service,
                    correlation_id=corr_id,
                    workspace_header="purchase_manager",
                    commit=False,
                )
                current_status = po_resp.order_status

            if current_status == "submitted" and spec.target_status == "rejected":
                po_service.reject_purchase_order(
                    session,
                    po_id,
                    PurchaseOrderRejectInput(
                        review_notes=spec.notes or "Rejected in demo procurement review.",
                        selected_workspace=spec.approver_workspace,
                        action_source="SYSTEM",
                        operator_ref=op_ref,
                    ),
                    audit_service=audit_service,
                    correlation_id=corr_id,
                    workspace_header=spec.approver_workspace,
                    commit=False,
                )
                if existing_po is not None:
                    result.updated += 1
                continue

            if current_status == "submitted" and spec.target_status in (
                "approved",
                "partially_received",
                "received",
            ):
                approver_ws = "store_manager" if po_resp.escalation_required else spec.approver_workspace
                po_resp = po_service.approve_purchase_order(
                    session,
                    po_id,
                    PurchaseOrderActionInput(
                        review_notes=spec.notes,
                        selected_workspace=approver_ws,
                        action_source="SYSTEM",
                        operator_ref=op_ref,
                    ),
                    audit_service=audit_service,
                    correlation_id=corr_id,
                    workspace_header=approver_ws,
                    commit=False,
                )
                current_status = po_resp.order_status

            if current_status == "approved" and spec.target_status in ("partially_received", "received"):
                qty_to_rcv = spec.receive_quantity or spec.ordered_quantity
                po_service.receive_purchase_order(
                    session,
                    po_id,
                    PurchaseOrderReceiveInput(
                        items=[
                            PurchaseOrderReceiveItemInput(
                                purchase_order_item_id=item_id,
                                quantity_received=qty_to_rcv,
                            )
                        ],
                        notes=spec.notes,
                        idempotency_key=f"seed-po-rcv-{spec.key}",
                        selected_workspace="inventory_staff",
                        action_source="SYSTEM",
                        operator_ref=op_ref,
                    ),
                    audit_service=audit_service,
                    correlation_id=corr_id,
                    workspace_header="inventory_staff",
                    commit=False,
                )

            if existing_po is not None:
                result.updated += 1

        # Reconciliation snapshot
        total_pos = int(session.execute(select(func.count(PurchaseOrder.id))).scalar_one())
        receipt_mvts = int(
            session.execute(
                select(func.count(InventoryMovement.id)).where(
                    InventoryMovement.movement_type == "purchase_receipt"
                )
            ).scalar_one()
        )
        result.reconciliation = {
            "total_purchase_orders": total_pos,
            "purchase_receipt_movements": receipt_mvts,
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
            "procurement_seed",
            "Seed M11 Purchase Orders across draft, submitted, approved, rejected, partial, received, and cancelled.",
            seed_procurement,
        )
    )
