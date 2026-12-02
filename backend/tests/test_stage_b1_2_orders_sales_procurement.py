"""Stage B1.2 unit, DDL compilation, and Alembic 0003/0004 accounting tests (offline)."""

import io
from pathlib import Path

from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy.dialects import mysql
from sqlalchemy.schema import CreateTable

from app.models import (
    Base,
    InventoryMovement,
    Order,
    OrderFulfillment,
    OrderFulfillmentItem,
    OrderItem,
    PurchaseOrder,
    PurchaseOrderApproval,
    PurchaseOrderItem,
    PurchaseOrderReceipt,
    PurchaseOrderReceiptItem,
    Transaction,
    TransactionItem,
)

BACKEND_DIR = Path(__file__).resolve().parent.parent

MIG_0003_TABLES = (
    "orders",
    "order_items",
    "order_fulfillments",
    "order_fulfillment_items",
    "inventory_movements",
)

MIG_0004_TABLES = (
    "transactions",
    "transaction_items",
    "purchase_orders",
    "purchase_order_items",
    "purchase_order_approvals",
    "purchase_order_receipts",
    "purchase_order_receipt_items",
)


def _alembic_config(db_url: str = "mysql+pymysql://u:p@localhost:3306/nexora_test") -> Config:
    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
    cfg.set_main_option("sqlalchemy.url", db_url)
    return cfg


def test_alembic_0003_0004_linear_chain_and_offline_upgrade_downgrade():
    cfg = _alembic_config()
    script = ScriptDirectory.from_config(cfg)
    assert script.get_revision("0004_sales_and_procurement") is not None

    walk = [(r.revision, r.down_revision) for r in script.walk_revisions()]
    for pair in (
        ("0004_sales_and_procurement", "0003_orders_and_movements"),
        ("0003_orders_and_movements", "0002_shared_config_and_parties"),
        ("0002_shared_config_and_parties", "0001_stage1_foundation"),
        ("0001_stage1_foundation", None),
    ):
        assert pair in walk

    # 0002 -> 0003 upgrade & reverse downgrade
    buf_up3 = io.StringIO()
    cfg_up3 = _alembic_config()
    cfg_up3.output_buffer = buf_up3
    command.upgrade(cfg_up3, "0002_shared_config_and_parties:0003_orders_and_movements", sql=True)
    sql_up3 = buf_up3.getvalue()
    for tbl in MIG_0003_TABLES:
        assert f"CREATE TABLE {tbl}" in sql_up3

    buf_dn3 = io.StringIO()
    cfg_dn3 = _alembic_config()
    cfg_dn3.output_buffer = buf_dn3
    command.downgrade(cfg_dn3, "0003_orders_and_movements:0002_shared_config_and_parties", sql=True)
    sql_dn3 = buf_dn3.getvalue()
    assert (
        sql_dn3.index("DROP TABLE inventory_movements")
        < sql_dn3.index("DROP TABLE order_fulfillment_items")
        < sql_dn3.index("DROP TABLE order_fulfillments")
        < sql_dn3.index("DROP TABLE order_items")
        < sql_dn3.index("DROP TABLE orders")
    )

    # 0003 -> 0004 upgrade & reverse downgrade
    buf_up4 = io.StringIO()
    cfg_up4 = _alembic_config()
    cfg_up4.output_buffer = buf_up4
    command.upgrade(cfg_up4, "0003_orders_and_movements:0004_sales_and_procurement", sql=True)
    sql_up4 = buf_up4.getvalue()
    for tbl in MIG_0004_TABLES:
        assert f"CREATE TABLE {tbl}" in sql_up4

    buf_dn4 = io.StringIO()
    cfg_dn4 = _alembic_config()
    cfg_dn4.output_buffer = buf_dn4
    command.downgrade(cfg_dn4, "0004_sales_and_procurement:0003_orders_and_movements", sql=True)
    sql_dn4 = buf_dn4.getvalue()
    assert (
        sql_dn4.index("DROP TABLE purchase_order_receipt_items")
        < sql_dn4.index("DROP TABLE purchase_order_receipts")
        < sql_dn4.index("DROP TABLE purchase_order_approvals")
        < sql_dn4.index("DROP TABLE purchase_order_items")
        < sql_dn4.index("DROP TABLE purchase_orders")
        < sql_dn4.index("DROP TABLE transaction_items")
        < sql_dn4.index("DROP TABLE transactions")
    )


def test_b1_2_table_fk_constraint_and_mysql_ddl_accounting():
    # All 12 tables from 0003 + 0004 must be registered in Base.metadata
    assert set(MIG_0003_TABLES).issubset(Base.metadata.tables.keys())
    assert set(MIG_0004_TABLES).issubset(Base.metadata.tables.keys())

    # Migration 0003: 5 tables, 8 ForeignKeyConstraints (all ON DELETE RESTRICT)
    fks_0003 = [
        fk
        for tbl in MIG_0003_TABLES
        for fk in Base.metadata.tables[tbl].foreign_key_constraints
    ]
    assert len(fks_0003) == 8
    assert {fk.name for fk in fks_0003} == {
        "fk_orders_customer",
        "fk_order_items_order",
        "fk_order_items_product",
        "fk_fulfillments_order",
        "fk_ofi_order",
        "fk_ofi_fulfill_order",
        "fk_ofi_item_order",
        "fk_im_product",
    }
    assert all(fk.ondelete == "RESTRICT" for fk in fks_0003)

    # Migration 0004: 7 tables, 18 ForeignKeyConstraints (all ON DELETE RESTRICT)
    fks_0004 = [
        fk
        for tbl in MIG_0004_TABLES
        for fk in Base.metadata.tables[tbl].foreign_key_constraints
    ]
    assert len(fks_0004) == 18
    assert {fk.name for fk in fks_0004} == {
        "fk_trans_order",
        "fk_trans_fulfill_order",
        "fk_trans_customer",
        "fk_trans_order_cust",
        "fk_ti_transaction",
        "fk_ti_trans_order",
        "fk_ti_oi_order_prod",
        "fk_ti_product",
        "fk_po_supplier",
        "fk_poi_po",
        "fk_poi_po_sup",
        "fk_poi_product",
        "fk_poi_sp_ver",
        "fk_poa_po",
        "fk_por_po",
        "fk_pori_po",
        "fk_pori_receipt_po",
        "fk_pori_item_po",
    }
    assert all(fk.ondelete == "RESTRICT" for fk in fks_0004)

    # Compile MySQL 8.x DDL for all 12 new models without error
    for model_cls in (
        Order,
        OrderItem,
        OrderFulfillment,
        OrderFulfillmentItem,
        InventoryMovement,
        Transaction,
        TransactionItem,
        PurchaseOrder,
        PurchaseOrderItem,
        PurchaseOrderApproval,
        PurchaseOrderReceipt,
        PurchaseOrderReceiptItem,
    ):
        ddl = str(CreateTable(model_cls.__table__).compile(dialect=mysql.dialect()))
        assert "ENGINE=InnoDB" in ddl
        assert "utf8mb4_unicode_ci" in ddl


def test_b1_2_exact_check_expressions_and_ordered_indexes():
    expected_checks = {
        # Migration 0003 (18 CHECK constraints)
        ("orders", "chk_orders_subtotal"): "subtotal >= 0.00",
        ("orders", "chk_orders_lifecycle_dates"): (
            "(order_status IN ('draft', 'pending') AND confirmed_at IS NULL AND cancelled_at IS NULL AND inventory_deducted = FALSE) "
            "OR (order_status = 'confirmed' AND confirmed_at IS NOT NULL AND cancelled_at IS NULL AND inventory_deducted = FALSE) "
            "OR (order_status IN ('partially_fulfilled', 'fulfilled') AND confirmed_at IS NOT NULL AND cancelled_at IS NULL AND inventory_deducted = TRUE) "
            "OR (order_status = 'cancelled' AND cancelled_at IS NOT NULL)"
        ),
        ("order_items", "chk_oi_qty"): "quantity > 0.0000",
        ("order_items", "chk_oi_fulfilled"): "fulfilled_quantity >= 0.0000 AND fulfilled_quantity <= quantity",
        ("order_items", "chk_oi_uom_factor"): "base_uom_conversion_factor > 0.000000",
        ("order_items", "chk_oi_base_qty"): "base_uom_quantity > 0.0000",
        ("order_items", "chk_oi_base_fulfilled"): "base_uom_fulfilled_quantity >= 0.0000 AND base_uom_fulfilled_quantity <= base_uom_quantity",
        ("order_items", "chk_oi_zero_fulfill_sync"): "(fulfilled_quantity = 0.0000) = (base_uom_fulfilled_quantity = 0.0000)",
        ("order_items", "chk_oi_full_fulfill_sync"): "(fulfilled_quantity = quantity) = (base_uom_fulfilled_quantity = base_uom_quantity)",
        ("order_items", "chk_oi_price"): "unit_price >= 0.00",
        ("order_items", "chk_oi_total"): "line_total >= 0.00",
        ("order_fulfillment_items", "chk_ofi_qty"): "quantity_fulfilled > 0.0000",
        ("order_fulfillment_items", "chk_ofi_base_qty"): "base_uom_quantity_fulfilled > 0.0000",
        ("inventory_movements", "chk_im_delta_nonzero"): "quantity_delta <> 0.0000",
        ("inventory_movements", "chk_im_prev_nonneg"): "previous_quantity >= 0.0000",
        ("inventory_movements", "chk_im_res_nonneg"): "resulting_quantity >= 0.0000",
        ("inventory_movements", "chk_im_math"): "resulting_quantity = previous_quantity + quantity_delta",
        ("inventory_movements", "chk_im_sign"): (
            "(movement_type NOT IN ('purchase_receipt', 'return_restock', 'fulfillment_reversal') OR quantity_delta > 0.0000) "
            "AND (movement_type NOT IN ('sale_fulfillment', 'damaged') OR quantity_delta < 0.0000)"
        ),
        # Migration 0004 (24 CHECK constraints)
        ("transactions", "chk_trans_fulfill_needs_order"): "order_fulfillment_id IS NULL OR order_id IS NOT NULL",
        ("transactions", "chk_trans_order_requires_cust"): "order_id IS NULL OR customer_id IS NOT NULL",
        ("transactions", "chk_trans_tax_rate"): "tax_rate >= 0.00",
        ("transaction_items", "chk_ti_oi_needs_order"): "order_item_id IS NULL OR order_id IS NOT NULL",
        ("transaction_items", "chk_ti_qty_nonzero"): "quantity <> 0.0000",
        ("transaction_items", "chk_ti_uom_factor"): "base_uom_conversion_factor > 0.000000",
        ("transaction_items", "chk_ti_base_nonzero"): "base_uom_quantity <> 0.0000",
        ("transaction_items", "chk_ti_sign_match"): "(quantity > 0.0000) = (base_uom_quantity > 0.0000)",
        ("purchase_orders", "chk_po_total"): "total_cost >= 0.00",
        ("purchase_orders", "chk_po_limit"): "applied_tier1_limit IS NULL OR applied_tier1_limit > 0.00",
        ("purchase_order_items", "chk_poi_ordered"): "ordered_quantity > 0.0000",
        ("purchase_order_items", "chk_poi_received"): "received_quantity >= 0.0000 AND received_quantity <= ordered_quantity",
        ("purchase_order_items", "chk_poi_uom_factor"): "base_uom_conversion_factor > 0.000000",
        ("purchase_order_items", "chk_poi_base_ordered"): "base_uom_ordered_quantity > 0.0000",
        ("purchase_order_items", "chk_poi_base_received"): "base_uom_received_quantity >= 0.0000 AND base_uom_received_quantity <= base_uom_ordered_quantity",
        ("purchase_order_items", "chk_poi_zero_rec_sync"): "(received_quantity = 0.0000) = (base_uom_received_quantity = 0.0000)",
        ("purchase_order_items", "chk_poi_full_rec_sync"): "(received_quantity = ordered_quantity) = (base_uom_received_quantity = base_uom_ordered_quantity)",
        ("purchase_order_items", "chk_poi_cost"): "unit_cost >= 0.00",
        ("purchase_order_items", "chk_poi_total"): "line_total >= 0.00",
        ("purchase_order_items", "chk_poi_lt_snap"): "lead_time_days_snapshot IS NULL OR (lead_time_days_snapshot BETWEEN 1 AND 365)",
        ("purchase_order_items", "chk_poi_moq_snap"): "moq_snapshot IS NULL OR moq_snapshot > 0.0000",
        ("purchase_order_approvals", "chk_poa_total"): "po_total_cost >= 0.00",
        ("purchase_order_receipt_items", "chk_pori_qty"): "quantity_received > 0.0000",
        ("purchase_order_receipt_items", "chk_pori_base_qty"): "base_uom_quantity_received > 0.0000",
    }

    actual_checks = {
        (tbl, c.name): str(c.sqltext)
        for tbl in MIG_0003_TABLES + MIG_0004_TABLES
        for c in Base.metadata.tables[tbl].constraints
        if c.__class__.__name__ == "CheckConstraint"
    }
    assert len(actual_checks) == 42
    assert set(actual_checks.keys()) == set(expected_checks.keys())
    for key, expected_expr in expected_checks.items():
        assert actual_checks[key] == expected_expr, f"CHECK mismatch for {key}"

    expected_indexes = {
        # Migration 0003 (9 explicit indexes)
        ("orders", "idx_orders_status_date"): ("order_status", "created_at"),
        ("orders", "idx_orders_demand_timing"): ("order_status", "order_demand_type", "requested_delivery_date", "created_at"),
        ("orders", "idx_orders_customer"): ("customer_id",),
        ("order_items", "idx_oi_product"): ("product_id",),
        ("order_fulfillments", "idx_fulfillments_order_time"): ("order_id", "fulfilled_at"),
        ("order_fulfillment_items", "idx_ofi_order_item"): ("order_item_id",),
        ("inventory_movements", "idx_im_product_time"): ("product_id", "created_at"),
        ("inventory_movements", "idx_im_type_time"): ("movement_type", "created_at"),
        ("inventory_movements", "idx_im_ref"): ("reference_type", "reference_id"),
        # Migration 0004 (12 explicit indexes)
        ("transactions", "idx_trans_invoice"): ("invoice_number",),
        ("transactions", "idx_trans_date_origin"): ("transaction_date", "source_origin", "transaction_type"),
        ("transactions", "idx_trans_fulfillment"): ("order_fulfillment_id",),
        ("transactions", "idx_trans_country"): ("country",),
        ("transactions", "idx_trans_customer"): ("customer_id",),
        ("transaction_items", "idx_ti_product"): ("product_id",),
        ("purchase_orders", "idx_po_status_supplier"): ("order_status", "supplier_id", "order_date"),
        ("purchase_orders", "idx_po_split_window"): ("supplier_id", "created_at", "order_status"),
        ("purchase_order_items", "idx_poi_product"): ("product_id",),
        ("purchase_order_approvals", "idx_poa_po_time"): ("purchase_order_id", "event_at"),
        ("purchase_order_receipts", "idx_por_po_time"): ("purchase_order_id", "received_at"),
        ("purchase_order_receipt_items", "idx_pori_poi"): ("purchase_order_item_id",),
    }

    actual_indexes = {
        (tbl, ix.name): tuple(col.name for col in ix.columns)
        for tbl in MIG_0003_TABLES + MIG_0004_TABLES
        for ix in Base.metadata.tables[tbl].indexes
    }
    assert len(actual_indexes) == 21
    assert set(actual_indexes.keys()) == set(expected_indexes.keys())
    for key, expected_cols in expected_indexes.items():
        assert actual_indexes[key] == expected_cols, f"Index column-order mismatch for {key}"
