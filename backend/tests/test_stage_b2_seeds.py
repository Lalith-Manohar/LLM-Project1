"""Isolated SQLite tests for Stage B2 operational workflow seeds (M11, M05, M04, M18, M16, M17)."""

from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path

import pytest
from sqlalchemy import func, select, text

from app.models.customer import Customer
from app.models.finance import CreditNote, Invoice, Payment, Refund
from app.models.inventory import Inventory
from app.models.inventory_movement import InventoryMovement
from app.models.order import Order, OrderFulfillment, OrderItem
from app.models.product import Product
from app.models.purchase_order import PurchaseOrder
from app.models.returns import Return
from app.models.shipping import PackingSlip, Shipment, ShipmentEvent, ShipmentItem
from app.models.transaction import Transaction, TransactionItem
from app.schemas.order import OrderCreate, OrderItemCreate
from app.schemas.shipping import (
    PackingSlipCreate,
    ShipmentCreate,
    ShipmentItemCreate,
    ShipmentStatusUpdate,
)
from app.seeds.catalog_seed import seed_catalog
from app.seeds.common import SEED_OPERATOR_REF
from app.seeds.opening_inventory_seed import seed_opening_inventory
from app.seeds.operations_seed import seed_operations
from app.seeds.orders_sales_seed import DEMO_ORDER_SPECS, seed_orders_sales
from app.seeds.parties_seed import seed_parties
from app.seeds.procurement_seed import DEMO_PO_SPECS, seed_procurement
from app.services import order_service, shipping_service
from app.services.finance_service import M17FinanceService
from app.services.inventory_control_service import m09_inventory_control_service
from tests.test_stage_b1_seeds import _write_mini_uci_csv, b1_session_factory  # noqa: F401


@pytest.fixture()
def b2_session_factory(b1_session_factory):  # noqa: F811
    engine = b1_session_factory.kw["bind"]
    with engine.begin() as conn:
        for stmt in (
            "DROP TABLE IF EXISTS purchase_order_items",
            "DROP TABLE IF EXISTS purchase_orders",
            "DROP TABLE IF EXISTS shipments",
            "DROP TABLE IF EXISTS invoices",
            "DROP TABLE IF EXISTS credit_notes",
            "DROP TABLE IF EXISTS refunds",
            """
            CREATE TABLE operational_settings (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                setting_key VARCHAR(100) NOT NULL UNIQUE,
                setting_value VARCHAR(255) NOT NULL,
                default_value VARCHAR(255),
                min_bound VARCHAR(64),
                max_bound VARCHAR(64),
                value_type VARCHAR(16) NOT NULL,
                domain VARCHAR(32) NOT NULL,
                description VARCHAR(255),
                selected_workspace VARCHAR(32),
                action_source VARCHAR(16) NOT NULL DEFAULT 'UI',
                operator_ref VARCHAR(64),
                updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
            """,
            """
            CREATE TABLE purchase_orders (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                po_number VARCHAR(64) NOT NULL UNIQUE,
                supplier_id INTEGER NOT NULL,
                order_status VARCHAR(24) NOT NULL DEFAULT 'draft',
                order_date DATE NOT NULL,
                expected_delivery_date DATE,
                currency_code CHAR(3) NOT NULL DEFAULT 'INR',
                total_cost NUMERIC(12, 2) NOT NULL DEFAULT 0.00,
                approval_tier VARCHAR(32),
                applied_tier1_limit NUMERIC(12, 2),
                escalation_required BOOLEAN NOT NULL DEFAULT 0,
                escalation_reason VARCHAR(255),
                split_review_flagged BOOLEAN NOT NULL DEFAULT 0,
                created_workspace VARCHAR(32),
                created_action_source VARCHAR(16) NOT NULL DEFAULT 'UI',
                created_operator_ref VARCHAR(64),
                reviewed_workspace VARCHAR(32),
                reviewed_action_source VARCHAR(16),
                reviewed_operator_ref VARCHAR(64),
                review_notes TEXT,
                reviewed_at DATETIME,
                created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
            """,
            """
            CREATE TABLE purchase_order_items (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                purchase_order_id INTEGER NOT NULL,
                supplier_id INTEGER NOT NULL,
                product_id INTEGER NOT NULL,
                supplier_product_id INTEGER,
                supplier_product_code_snapshot VARCHAR(64),
                lead_time_days_snapshot INTEGER,
                moq_snapshot NUMERIC(14, 4),
                uom_code VARCHAR(32) NOT NULL DEFAULT 'unit',
                ordered_quantity NUMERIC(14, 4) NOT NULL,
                received_quantity NUMERIC(14, 4) NOT NULL DEFAULT 0.0000,
                base_uom_conversion_factor NUMERIC(12, 6) NOT NULL DEFAULT 1.000000,
                base_uom_ordered_quantity NUMERIC(14, 4) NOT NULL,
                base_uom_received_quantity NUMERIC(14, 4) NOT NULL DEFAULT 0.0000,
                unit_cost NUMERIC(10, 2) NOT NULL,
                line_total NUMERIC(12, 2) NOT NULL
            )
            """,
            """
            CREATE TABLE purchase_order_approvals (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                purchase_order_id INTEGER NOT NULL,
                idempotency_key VARCHAR(128) UNIQUE,
                decision_event VARCHAR(24) NOT NULL,
                approval_tier VARCHAR(32),
                po_total_cost NUMERIC(12, 2) NOT NULL,
                tier1_limit_snapshot NUMERIC(12, 2),
                escalation_reason VARCHAR(500),
                split_review_flagged BOOLEAN NOT NULL DEFAULT 0,
                review_notes TEXT,
                event_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                selected_workspace VARCHAR(32),
                action_source VARCHAR(16) NOT NULL DEFAULT 'UI',
                operator_ref VARCHAR(64)
            )
            """,
            """
            CREATE TABLE purchase_order_receipts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                purchase_order_id INTEGER NOT NULL,
                receipt_number VARCHAR(64) NOT NULL UNIQUE,
                idempotency_key VARCHAR(128) NOT NULL UNIQUE,
                notes VARCHAR(255),
                refunded_at DATETIME,
                cancelled_at DATETIME,
                selected_workspace VARCHAR(32),
                action_source VARCHAR(16) NOT NULL DEFAULT 'UI',
                operator_ref VARCHAR(64),
                received_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
            """,
            """
            CREATE TABLE purchase_order_receipt_items (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                receipt_id INTEGER NOT NULL,
                purchase_order_id INTEGER NOT NULL,
                purchase_order_item_id INTEGER NOT NULL,
                quantity_received NUMERIC(14, 4) NOT NULL,
                base_uom_quantity_received NUMERIC(14, 4) NOT NULL
            )
            """,
            """
            CREATE TABLE invoices (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                invoice_number VARCHAR(64) NOT NULL UNIQUE,
                idempotency_key VARCHAR(128) UNIQUE,
                order_id INTEGER,
                order_fulfillment_id INTEGER UNIQUE,
                customer_id INTEGER NOT NULL,
                billing_snapshot JSON NOT NULL,
                invoice_date DATE NOT NULL,
                currency_code CHAR(3) NOT NULL DEFAULT 'INR',
                subtotal NUMERIC(12, 2) NOT NULL,
                tax_rate NUMERIC(5, 2) NOT NULL DEFAULT 18.00,
                tax_amount NUMERIC(12, 2) NOT NULL DEFAULT 0.00,
                grand_total NUMERIC(12, 2) NOT NULL,
                amount_paid NUMERIC(12, 2) NOT NULL DEFAULT 0.00,
                credit_applied_total NUMERIC(12, 2) NOT NULL DEFAULT 0.00,
                refunded_total NUMERIC(12, 2) NOT NULL DEFAULT 0.00,
                payment_status VARCHAR(24) NOT NULL DEFAULT 'unpaid',
                selected_workspace VARCHAR(32),
                action_source VARCHAR(16) NOT NULL DEFAULT 'UI',
                operator_ref VARCHAR(64),
                created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
            """,
            """
            CREATE TABLE invoice_items (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                invoice_id INTEGER NOT NULL,
                order_id INTEGER,
                order_item_id INTEGER,
                product_id INTEGER NOT NULL,
                description VARCHAR(255) NOT NULL,
                uom_code VARCHAR(32) NOT NULL DEFAULT 'unit',
                quantity NUMERIC(14, 4) NOT NULL,
                base_uom_conversion_factor NUMERIC(12, 6) NOT NULL DEFAULT 1.000000,
                base_uom_quantity NUMERIC(14, 4) NOT NULL,
                unit_price NUMERIC(10, 2) NOT NULL,
                line_total NUMERIC(12, 2) NOT NULL
            )
            """,
            """
            CREATE TABLE payments (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                invoice_id INTEGER NOT NULL,
                idempotency_key VARCHAR(128) UNIQUE,
                payment_reference VARCHAR(100),
                currency_code CHAR(3) NOT NULL DEFAULT 'INR',
                amount NUMERIC(12, 2) NOT NULL,
                payment_method VARCHAR(24) NOT NULL,
                payment_date DATE NOT NULL,
                notes VARCHAR(255),
                refunded_at DATETIME,
                cancelled_at DATETIME,
                selected_workspace VARCHAR(32),
                action_source VARCHAR(16) NOT NULL DEFAULT 'UI',
                operator_ref VARCHAR(64),
                created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
            """,
            """
            CREATE TABLE returns (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                return_number VARCHAR(64) NOT NULL UNIQUE,
                idempotency_key VARCHAR(128) UNIQUE,
                order_id INTEGER,
                sale_id INTEGER,
                invoice_id INTEGER,
                return_status VARCHAR(24) NOT NULL DEFAULT 'completed',
                currency_code CHAR(3) NOT NULL DEFAULT 'INR',
                total_refund_amount NUMERIC(12, 2) NOT NULL DEFAULT 0.00,
                completed_at DATETIME,
                selected_workspace VARCHAR(32),
                action_source VARCHAR(16) NOT NULL DEFAULT 'UI',
                operator_ref VARCHAR(64),
                created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
            """,
            """
            CREATE TABLE return_items (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                return_id INTEGER NOT NULL,
                order_id INTEGER,
                order_item_id INTEGER,
                product_id INTEGER NOT NULL,
                uom_code VARCHAR(32) NOT NULL DEFAULT 'unit',
                quantity NUMERIC(14, 4) NOT NULL,
                base_uom_conversion_factor NUMERIC(12, 6) NOT NULL DEFAULT 1.000000,
                base_uom_quantity NUMERIC(14, 4) NOT NULL,
                unit_price NUMERIC(10, 2) NOT NULL,
                line_refund NUMERIC(12, 2) NOT NULL,
                return_classification VARCHAR(24) NOT NULL,
                disposition VARCHAR(16) NOT NULL,
                reason VARCHAR(255) NOT NULL
            )
            """,
            """
            CREATE TABLE demand_adjustments (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                adjustment_key VARCHAR(128) NOT NULL UNIQUE,
                order_id INTEGER,
                order_item_id INTEGER,
                return_id INTEGER,
                product_id INTEGER NOT NULL,
                uom_code VARCHAR(32) NOT NULL DEFAULT 'unit',
                adjustment_reason VARCHAR(32) NOT NULL,
                quantity_delta NUMERIC(14, 4) NOT NULL,
                base_uom_conversion_factor NUMERIC(12, 6) NOT NULL DEFAULT 1.000000,
                base_uom_quantity_delta NUMERIC(14, 4) NOT NULL,
                effective_date DATE NOT NULL,
                selected_workspace VARCHAR(32),
                action_source VARCHAR(16) NOT NULL DEFAULT 'UI',
                operator_ref VARCHAR(64),
                created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
            """,
            """
            CREATE TABLE credit_notes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                credit_note_number VARCHAR(64) NOT NULL UNIQUE,
                idempotency_key VARCHAR(128) UNIQUE,
                invoice_id INTEGER NOT NULL,
                return_id INTEGER,
                currency_code CHAR(3) NOT NULL DEFAULT 'INR',
                amount NUMERIC(12, 2) NOT NULL,
                reason TEXT NOT NULL,
                selected_workspace VARCHAR(32),
                action_source VARCHAR(16) NOT NULL DEFAULT 'UI',
                operator_ref VARCHAR(64),
                created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
            """,
            """
            CREATE TABLE refunds (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                refund_number VARCHAR(64) NOT NULL UNIQUE,
                idempotency_key VARCHAR(128) NOT NULL UNIQUE,
                payout_batch_ref VARCHAR(64),
                invoice_id INTEGER NOT NULL,
                credit_note_id INTEGER NOT NULL,
                currency_code CHAR(3) NOT NULL DEFAULT 'INR',
                amount NUMERIC(12, 2) NOT NULL,
                refund_method VARCHAR(24) NOT NULL,
                refund_reference VARCHAR(100),
                refund_status VARCHAR(32) NOT NULL DEFAULT 'completed',
                notes VARCHAR(255),
                refunded_at DATETIME,
                cancelled_at DATETIME,
                selected_workspace VARCHAR(32),
                action_source VARCHAR(16) NOT NULL DEFAULT 'UI',
                operator_ref VARCHAR(64),
                created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
            """,
            """
            CREATE TABLE shipments (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                shipment_number VARCHAR(64) NOT NULL UNIQUE,
                order_id INTEGER NOT NULL,
                order_fulfillment_id INTEGER,
                invoice_id INTEGER,
                shipping_address TEXT NOT NULL,
                delivery_method VARCHAR(50) NOT NULL DEFAULT 'Standard Delivery',
                internal_tracking_ref VARCHAR(100),
                shipping_status VARCHAR(24) NOT NULL DEFAULT 'pending',
                dispatched_at DATETIME,
                delivered_at DATETIME,
                selected_workspace VARCHAR(32),
                action_source VARCHAR(16) NOT NULL DEFAULT 'UI',
                operator_ref VARCHAR(64),
                created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
            """,
            """
            CREATE TABLE shipment_items (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                order_id INTEGER NOT NULL,
                shipment_id INTEGER NOT NULL,
                order_item_id INTEGER NOT NULL,
                order_fulfillment_id INTEGER,
                order_fulfillment_item_id INTEGER,
                quantity NUMERIC(14, 4) NOT NULL,
                base_uom_quantity NUMERIC(14, 4) NOT NULL,
                UNIQUE(shipment_id, order_item_id)
            )
            """,
            """
            CREATE TABLE packing_slips (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                slip_number VARCHAR(64) NOT NULL UNIQUE,
                shipment_id INTEGER NOT NULL,
                revision_no INTEGER NOT NULL DEFAULT 1,
                generated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                selected_workspace VARCHAR(32),
                action_source VARCHAR(16) NOT NULL DEFAULT 'UI',
                operator_ref VARCHAR(64),
                UNIQUE(shipment_id, revision_no)
            )
            """,
            """
            CREATE TABLE shipment_events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                shipment_id INTEGER NOT NULL,
                status VARCHAR(24) NOT NULL,
                notes VARCHAR(255),
                event_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                selected_workspace VARCHAR(32),
                action_source VARCHAR(16) NOT NULL DEFAULT 'UI',
                operator_ref VARCHAR(64)
            )
            """,
        ):
            conn.execute(text(stmt))
    return b1_session_factory


def test_b2_operational_workflows_reconciliation_and_reruns(b2_session_factory, tmp_path: Path):
    SessionLocal = b2_session_factory
    mini_csv = _write_mini_uci_csv(tmp_path)

    # Stage B1 setup
    with SessionLocal() as s:
        assert not seed_catalog(s, uci_csv_path=mini_csv).conflicts
        assert not seed_parties(s).conflicts
        assert not seed_opening_inventory(s).conflicts

    # Dry-run check on procurement
    with SessionLocal() as s:
        dry_po = seed_procurement(s, dry_run=True)
        assert dry_po.dry_run is True and dry_po.created == len(DEMO_PO_SPECS)
    with SessionLocal() as s:
        assert s.execute(select(func.count(PurchaseOrder.id))).scalar_one() == 0

    # 1. Procurement seed (M11) + exact incoming/physical reconciliation
    with SessionLocal() as s:
        po_res = seed_procurement(s)
        assert not po_res.conflicts
        assert po_res.reconciliation["total_purchase_orders"] == len(DEMO_PO_SPECS)
        # PO-PARTIAL (40) and PO-RECEIVED (50) -> 2 receipt movements totaling +90
        assert po_res.reconciliation["purchase_receipt_movements"] == 2
        rcv_sum = s.execute(
            select(func.sum(InventoryMovement.quantity_delta)).where(
                InventoryMovement.movement_type == "purchase_receipt"
            )
        ).scalar_one()
        assert Decimal(str(rcv_sum)) == Decimal("90.0000")

        def _inv_by_code(code: str):
            prod = s.execute(select(Product).where(Product.stock_code == code)).scalar_one()
            return m09_inventory_control_service.get_inventory_by_product_id(s, prod.id)

        assert _inv_by_code("84077").physical_stock == Decimal("0.0000")
        assert _inv_by_code("84077").incoming_stock == Decimal("120.0000")
        assert _inv_by_code("85099B").physical_stock == Decimal("55.0000")  # 15 opening + 40 received
        assert _inv_by_code("85099B").incoming_stock == Decimal("60.0000")
        assert _inv_by_code("85123A").physical_stock == Decimal("90.0000")  # 40 opening + 50 received
        assert _inv_by_code("85123A").incoming_stock == Decimal("0.0000")
        # Draft, submitted, rejected, and cancelled POs contribute zero incoming stock
        for no_inc_code in ("16225", "15044D", "21212", "15044C"):
            assert _inv_by_code(no_inc_code).incoming_stock == Decimal("0.0000")

    # Dry-run check on orders_sales
    with SessionLocal() as s:
        dry_ord = seed_orders_sales(s, dry_run=True)
        assert dry_ord.dry_run is True and dry_ord.created > 0
    with SessionLocal() as s:
        assert s.execute(select(func.count(Order.id))).scalar_one() == 0
        assert s.execute(select(func.count(Transaction.id))).scalar_one() == 0
        assert s.execute(select(func.sum(Inventory.reserved_quantity))).scalar_one() == Decimal("0.0000")

    # 2. Orders & Operational Sales seed (M05 -> M04) + exact line/reservation assertions
    with SessionLocal() as s:
        ord_res = seed_orders_sales(s)
        assert not ord_res.conflicts
        assert ord_res.reconciliation["total_orders"] == len(DEMO_ORDER_SPECS)
        # Only ORD-PARTIAL, ORD-FULFILLED-1, ORD-FULFILLED-2, SALE-WALKIN-1 produce operational INR sales
        assert ord_res.reconciliation["operational_transactions_inr"] == 4
        assert ord_res.reconciliation["reserved_gt_physical_violations"] == 0
        txs = s.execute(select(Transaction)).scalars().all()
        assert all(t.source_origin == "operational" and t.currency_code == "INR" for t in txs)

        # Verify ORD-PARTIAL transaction items (25 of 85123A, 10 of 22197) and order-specific reservations
        ord_partial = s.execute(
            select(Order).where(Order.operator_ref == f"{SEED_OPERATOR_REF}:ORD-PARTIAL")
        ).scalar_one()
        ful_partial = s.execute(
            select(OrderFulfillment).where(OrderFulfillment.order_id == ord_partial.id)
        ).scalar_one()
        tx_partial = s.execute(
            select(Transaction).where(Transaction.order_fulfillment_id == ful_partial.id)
        ).scalar_one()
        p_85123a = s.execute(select(Product).where(Product.stock_code == "85123A")).scalar_one()
        p_22197 = s.execute(select(Product).where(Product.stock_code == "22197")).scalar_one()

        ti_rows = {
            ti.product_id: Decimal(str(ti.quantity))
            for ti in s.execute(
                select(TransactionItem).where(TransactionItem.transaction_id == tx_partial.id)
            ).scalars().all()
        }
        assert ti_rows == {
            p_85123a.id: Decimal("25.0000"),
            p_22197.id: Decimal("10.0000"),
        }
        expected_partial_total = (
            Decimal("25") * Decimal(str(p_85123a.current_unit_price))
            + Decimal("10") * Decimal(str(p_22197.current_unit_price))
        ).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        assert Decimal(str(tx_partial.total_amount)) == expected_partial_total

        partial_remaining = {
            oi.product_id: Decimal(str(oi.quantity)) - Decimal(str(oi.fulfilled_quantity))
            for oi in s.execute(select(OrderItem).where(OrderItem.order_id == ord_partial.id)).scalars().all()
        }
        assert partial_remaining == {
            p_85123a.id: Decimal("15.0000"),
            p_22197.id: Decimal("10.0000"),
        }

        ord_confirmed = s.execute(
            select(Order).where(Order.operator_ref == f"{SEED_OPERATOR_REF}:ORD-CONFIRMED")
        ).scalar_one()
        confirmed_oi = s.execute(select(OrderItem).where(OrderItem.order_id == ord_confirmed.id)).scalar_one()
        assert Decimal(str(confirmed_oi.quantity)) - Decimal(str(confirmed_oi.fulfilled_quantity)) == Decimal("30.0000")

        inv_85123a = s.execute(select(Inventory).where(Inventory.product_id == p_85123a.id)).scalar_one()
        inv_22197 = s.execute(select(Inventory).where(Inventory.product_id == p_22197.id)).scalar_one()
        assert Decimal(str(inv_85123a.reserved_quantity)) == Decimal("15.0000")
        assert Decimal(str(inv_22197.reserved_quantity)) == Decimal("40.0000")  # 10 (ORD-PARTIAL) + 30 (ORD-CONFIRMED)

        # Capture pre-operations physical stock for return verification
        p_15044d = s.execute(select(Product).where(Product.stock_code == "15044D")).scalar_one()
        p_20697 = s.execute(select(Product).where(Product.stock_code == "20697")).scalar_one()
        phys_15044d_before = Decimal(
            str(s.execute(select(Inventory.current_quantity).where(Inventory.product_id == p_15044d.id)).scalar_one())
        )
        phys_20697_before = Decimal(
            str(s.execute(select(Inventory.current_quantity).where(Inventory.product_id == p_20697.id)).scalar_one())
        )

    # Dry-run check on operations
    with SessionLocal() as s:
        dry_ops = seed_operations(s, dry_run=True)
        assert dry_ops.dry_run is True and dry_ops.created > 0
    with SessionLocal() as s:
        assert s.execute(select(func.count(Shipment.id))).scalar_one() == 0
        assert s.execute(select(func.count(Return.id))).scalar_one() == 0
        assert s.execute(select(func.count(Invoice.id))).scalar_one() == 0
        assert s.execute(select(func.count(Payment.id))).scalar_one() == 0
        assert s.execute(select(func.count(CreditNote.id))).scalar_one() == 0
        assert s.execute(select(func.count(Refund.id))).scalar_one() == 0
        assert Decimal(
            str(s.execute(select(Inventory.current_quantity).where(Inventory.product_id == p_15044d.id)).scalar_one())
        ) == phys_15044d_before
        assert Decimal(
            str(s.execute(select(Inventory.current_quantity).where(Inventory.product_id == p_20697.id)).scalar_one())
        ) == phys_20697_before

    # 3. Operations seed (M18 Shipping, M16 Returns, M17 Finance)
    with SessionLocal() as s:
        ops_res = seed_operations(s)
        assert not ops_res.conflicts
        assert ops_res.reconciliation["shipments"] == 3
        assert ops_res.reconciliation["returns"] == 2
        assert ops_res.reconciliation["invoices"] == 2
        assert s.execute(select(func.count(PackingSlip.id))).scalar_one() == 2
        assert s.execute(select(func.count(ShipmentEvent.id))).scalar_one() >= 4

        # Verify split shipments on ORD-FULFILLED-2 (12 packed + 8 pending == 20 fulfilled)
        ship_2a = s.execute(select(Shipment).where(Shipment.internal_tracking_ref == "SEED-TRK-02A")).scalar_one()
        ship_2b = s.execute(select(Shipment).where(Shipment.internal_tracking_ref == "SEED-TRK-02B")).scalar_one()
        assert ship_2a.shipping_status == "packed"
        assert ship_2b.shipping_status == "pending"
        qty_2a = Decimal(str(s.execute(select(ShipmentItem.quantity).where(ShipmentItem.shipment_id == ship_2a.id)).scalar_one()))
        qty_2b = Decimal(str(s.execute(select(ShipmentItem.quantity).where(ShipmentItem.shipment_id == ship_2b.id)).scalar_one()))
        assert qty_2a == Decimal("12.0000") and qty_2b == Decimal("8.0000")
        assert qty_2a + qty_2b == Decimal("20.0000")

        # Verify excess_stock restocked (+5 on 15044D) while damaged did not restock (20697)
        restock_mvts = s.execute(
            select(InventoryMovement).where(InventoryMovement.movement_type == "return_restock")
        ).scalars().all()
        assert len(restock_mvts) == 1
        assert Decimal(str(restock_mvts[0].quantity_delta)) == Decimal("5.0000")
        phys_15044d_after = Decimal(
            str(s.execute(select(Inventory.current_quantity).where(Inventory.product_id == p_15044d.id)).scalar_one())
        )
        phys_20697_after = Decimal(
            str(s.execute(select(Inventory.current_quantity).where(Inventory.product_id == p_20697.id)).scalar_one())
        )
        assert phys_15044d_after == phys_15044d_before + Decimal("5.0000")
        assert phys_20697_after == phys_20697_before

        # Verify INV-1 and INV-2 exact persisted financial reconciliation in INR
        inv1 = s.execute(select(Invoice).where(Invoice.idempotency_key == "seed-inv-ORD-FULFILLED-1")).scalar_one()
        inv2 = s.execute(select(Invoice).where(Invoice.idempotency_key == "seed-inv-ORD-FULFILLED-2")).scalar_one()
        ret1 = s.execute(select(Return).where(Return.idempotency_key == "seed-ret-ORD-FULFILLED-1")).scalar_one()
        ret2 = s.execute(select(Return).where(Return.idempotency_key == "seed-ret-ORD-FULFILLED-2")).scalar_one()
        cn1 = s.execute(select(CreditNote).where(CreditNote.idempotency_key == "seed-cn-ORD-FULFILLED-1")).scalar_one()
        cn2 = s.execute(select(CreditNote).where(CreditNote.idempotency_key == "seed-cn-ORD-FULFILLED-2")).scalar_one()
        ref1 = s.execute(select(Refund).where(Refund.idempotency_key == "seed-ref-ORD-FULFILLED-1")).scalar_one()

        fin_svc = M17FinanceService()
        inv1_resp = fin_svc.get_invoice(s, inv1.id, workspace="finance_staff")
        inv2_resp = fin_svc.get_invoice(s, inv2.id, workspace="finance_staff")

        inv1_credited = Decimal(str(s.execute(select(func.coalesce(func.sum(CreditNote.amount), 0)).where(CreditNote.invoice_id == inv1.id)).scalar_one()))
        inv1_refunded = Decimal(str(s.execute(select(func.coalesce(func.sum(Refund.amount), 0)).where(Refund.invoice_id == inv1.id, Refund.refund_status != "cancelled")).scalar_one()))
        inv2_credited = Decimal(str(s.execute(select(func.coalesce(func.sum(CreditNote.amount), 0)).where(CreditNote.invoice_id == inv2.id)).scalar_one()))
        inv2_refunded = Decimal(str(s.execute(select(func.coalesce(func.sum(Refund.amount), 0)).where(Refund.invoice_id == inv2.id, Refund.refund_status != "cancelled")).scalar_one()))

        assert inv1_resp.currency_code == "INR" and inv2_resp.currency_code == "INR"
        assert inv1_resp.amount_paid == inv1_resp.grand_total
        assert inv1_credited == Decimal(str(cn1.amount)) == Decimal(str(ret1.total_refund_amount))
        assert inv1_refunded == Decimal(str(ref1.amount)) <= inv1_credited
        assert inv1_resp.payment_status == "refunded"

        expected_pay2 = (inv2_resp.grand_total / Decimal("2.00")).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        assert inv2_resp.amount_paid == expected_pay2
        assert inv2_credited == Decimal(str(cn2.amount)) == Decimal(str(ret2.total_refund_amount))
        assert inv2_refunded == Decimal("0.00")
        inv2_outstanding = inv2_resp.grand_total - inv2_resp.amount_paid - inv2_credited
        assert inv2_outstanding > Decimal("0.00")

        recon = fin_svc.get_reconciliation(s, workspace="finance_staff")
        assert recon.currency_code == "INR"
        assert recon.total_invoiced == inv1_resp.grand_total + inv2_resp.grand_total
        assert recon.total_paid == inv1_resp.amount_paid + inv2_resp.amount_paid
        assert recon.total_credited == inv1_credited + inv2_credited
        assert recon.total_refunded == inv1_refunded + inv2_refunded
        assert recon.outstanding_collectible_balance == inv2_outstanding

    # 4. Rerunning every B2 unit is a clean no-op
    with SessionLocal() as s:
        po_rerun = seed_procurement(s)
        assert po_rerun.created == 0 and po_rerun.updated == 0 and not po_rerun.conflicts
        ord_rerun = seed_orders_sales(s)
        assert ord_rerun.created == 0 and ord_rerun.updated == 0 and not ord_rerun.conflicts
        ops_rerun = seed_operations(s)
        assert ops_rerun.created == 0 and ops_rerun.updated == 0 and not ops_rerun.conflicts

        assert s.execute(select(func.count(PurchaseOrder.id))).scalar_one() == len(DEMO_PO_SPECS)
        assert s.execute(select(func.count(Order.id))).scalar_one() == 6
        assert s.execute(select(func.count(Transaction.id))).scalar_one() == 4
        assert s.execute(select(func.count(Shipment.id))).scalar_one() == 3
        assert s.execute(select(func.count(Return.id))).scalar_one() == 2
        assert s.execute(select(func.count(Invoice.id))).scalar_one() == 2
        assert s.execute(select(func.count(Payment.id))).scalar_one() == 2
        assert s.execute(select(func.count(CreditNote.id))).scalar_one() == 2
        assert s.execute(select(func.count(Refund.id))).scalar_one() == 1


def test_b2_partial_failure_recovery_resumes_intermediate_po_and_order(b2_session_factory, tmp_path: Path):
    SessionLocal = b2_session_factory
    mini_csv = _write_mini_uci_csv(tmp_path)

    with SessionLocal() as s:
        seed_catalog(s, uci_csv_path=mini_csv)
        seed_parties(s)
        seed_opening_inventory(s)

    # Run procurement, then simulate partial failure by reverting PO-APPROVED back to 'submitted'
    with SessionLocal() as s:
        seed_procurement(s)
        po_app = s.execute(
            select(PurchaseOrder).where(PurchaseOrder.created_operator_ref == f"{SEED_OPERATOR_REF}:PO-APPROVED")
        ).scalar_one()
        po_app.order_status = "submitted"
        s.commit()

    # Rerun must resume PO-APPROVED to 'approved' without creating a duplicate PO
    with SessionLocal() as s:
        res = seed_procurement(s)
        assert res.created == 0
        assert res.updated == 1
        assert s.execute(select(func.count(PurchaseOrder.id))).scalar_one() == len(DEMO_PO_SPECS)
        po_app = s.execute(
            select(PurchaseOrder).where(PurchaseOrder.created_operator_ref == f"{SEED_OPERATOR_REF}:PO-APPROVED")
        ).scalar_one()
        assert po_app.order_status == "approved"

    # Intermediate Order recovery: pre-create ORD-FULFILLED-1 at 'confirmed' (with reservation) before seed_orders_sales
    with SessionLocal() as s:
        cust = s.execute(select(Customer).where(Customer.customer_name == "Demo Coastal Stores — Chennai")).scalar_one()
        p_15044d = s.execute(select(Product).where(Product.stock_code == "15044D")).scalar_one()
        p_16225 = s.execute(select(Product).where(Product.stock_code == "16225")).scalar_one()
        ord_pre = order_service.create_order(
            s,
            OrderCreate(
                customer_id=cust.id,
                items=[
                    OrderItemCreate(product_id=p_15044d.id, quantity=Decimal("30.0000")),
                    OrderItemCreate(product_id=p_16225.id, quantity=Decimal("20.0000")),
                ],
                operator_ref=f"{SEED_OPERATOR_REF}:ORD-FULFILLED-1",
            ),
            workspace="store_manager",
        )
        order_service.confirm_order(
            s, ord_pre.id, workspace="store_manager", operator_ref=f"{SEED_OPERATOR_REF}:ORD-FULFILLED-1"
        )
        s.commit()

    with SessionLocal() as s:
        ord_res = seed_orders_sales(s)
        assert not ord_res.conflicts
        assert ord_res.reconciliation["total_orders"] == len(DEMO_ORDER_SPECS)
        assert ord_res.reconciliation["operational_transactions_inr"] == 4
        resumed_ord = s.execute(
            select(Order).where(Order.operator_ref == f"{SEED_OPERATOR_REF}:ORD-FULFILLED-1")
        ).scalar_one()
        assert resumed_ord.order_status == "fulfilled"
        assert s.execute(select(func.count(OrderFulfillment.id)).where(OrderFulfillment.order_id == resumed_ord.id)).scalar_one() == 1
        assert s.execute(select(Inventory.reserved_quantity).where(Inventory.product_id == p_15044d.id)).scalar_one() == Decimal("0.0000")
        assert s.execute(select(Inventory.reserved_quantity).where(Inventory.product_id == p_16225.id)).scalar_one() == Decimal("0.0000")

    # Intermediate Shipment recovery: pre-create SEED-TRK-01 at 'packed' with packing slip before seed_operations
    with SessionLocal() as s:
        ord1 = s.execute(select(Order).where(Order.operator_ref == f"{SEED_OPERATOR_REF}:ORD-FULFILLED-1")).scalar_one()
        ful1 = s.execute(select(OrderFulfillment).where(OrderFulfillment.order_id == ord1.id)).scalar_one()
        oi1 = list(s.execute(select(OrderItem).where(OrderItem.order_id == ord1.id).order_by(OrderItem.id.asc())).scalars().all())
        pre_ship = shipping_service.create_shipment(
            s,
            ShipmentCreate(
                order_id=ord1.id,
                order_fulfillment_id=ful1.id,
                delivery_method="Standard Delivery",
                internal_tracking_ref="SEED-TRK-01",
                items=[ShipmentItemCreate(order_item_id=oi.id, quantity=oi.fulfilled_quantity) for oi in oi1],
                operator_ref=SEED_OPERATOR_REF,
            ),
            workspace="inventory_staff",
        )
        shipping_service.generate_packing_slip(s, pre_ship.id, PackingSlipCreate(operator_ref=SEED_OPERATOR_REF), workspace="inventory_staff")
        shipping_service.update_shipment_status(
            s,
            pre_ship.id,
            ShipmentStatusUpdate(shipping_status="packed", internal_tracking_ref="SEED-TRK-01", operator_ref=SEED_OPERATOR_REF),
            workspace="inventory_staff",
        )
        s.commit()

    with SessionLocal() as s:
        ops_res = seed_operations(s)
        assert not ops_res.conflicts
        assert ops_res.reconciliation["shipments"] == 3
        resumed_ship = s.execute(select(Shipment).where(Shipment.internal_tracking_ref == "SEED-TRK-01")).scalar_one()
        assert resumed_ship.id == pre_ship.id
        assert resumed_ship.shipping_status == "delivered"
        assert s.execute(select(func.count(PackingSlip.id)).where(PackingSlip.shipment_id == resumed_ship.id)).scalar_one() == 1
        events = s.execute(select(ShipmentEvent).where(ShipmentEvent.shipment_id == resumed_ship.id).order_by(ShipmentEvent.id.asc())).scalars().all()
        assert [e.status for e in events] == ["pending", "packed", "dispatched", "delivered"]
        # Rerun is a no-op with zero duplicate events
        ops_rerun = seed_operations(s)
        assert ops_rerun.created == 0 and ops_rerun.updated == 0
        assert s.execute(select(func.count(ShipmentEvent.id)).where(ShipmentEvent.shipment_id == resumed_ship.id)).scalar_one() == 4
