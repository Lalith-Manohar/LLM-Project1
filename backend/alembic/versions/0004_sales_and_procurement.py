"""Migration 0004: transactions, transaction_items, purchase_orders, items, approvals, receipts.

Revision ID: 0004_sales_and_procurement
Revises: 0003_orders_and_movements
Create Date: 2026-11-30
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import mysql

revision: str = "0004_sales_and_procurement"
down_revision: Union[str, Sequence[str], None] = "0003_orders_and_movements"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

WORKSPACE_ENUM = sa.Enum(
    "store_manager",
    "inventory_staff",
    "purchase_manager",
    "finance_staff",
    name="selected_workspace_enum",
)
ACTION_SOURCE_ENUM = sa.Enum("UI", "API", "SYSTEM", "ML_ENGINE", name="action_source_enum")
TRANSACTION_TYPE_ENUM = sa.Enum(
    "standard", "cancellation", "return", "exceptional", name="transaction_type_enum"
)
SOURCE_ORIGIN_ENUM = sa.Enum("uci_historical", "operational", name="source_origin_enum")
TRANSACTION_STATUS_ENUM = sa.Enum("completed", "cancelled", "reversed", name="transaction_status_enum")
PO_STATUS_ENUM = sa.Enum(
    "draft",
    "submitted",
    "approved",
    "rejected",
    "partially_received",
    "received",
    "cancelled",
    name="po_status_enum",
)
PO_APPROVAL_TIER_ENUM = sa.Enum("tier1_routine", "tier2_store_manager", name="po_approval_tier_enum")
PO_DECISION_EVENT_ENUM = sa.Enum(
    "submitted",
    "escalated",
    "approved",
    "rejected",
    "invalidated",
    "cancelled",
    name="po_decision_event_enum",
)


def upgrade() -> None:
    # 1. transactions
    op.create_table(
        "transactions",
        sa.Column("id", mysql.BIGINT(unsigned=True), autoincrement=True, nullable=False),
        sa.Column("invoice_number", sa.String(length=64), nullable=False),
        sa.Column("order_id", mysql.BIGINT(unsigned=True), nullable=True),
        sa.Column("order_fulfillment_id", mysql.BIGINT(unsigned=True), nullable=True),
        sa.Column("customer_id", mysql.BIGINT(unsigned=True), nullable=True),
        sa.Column("uci_customer_ref", sa.String(length=64), nullable=True),
        sa.Column("transaction_date", sa.DateTime(), nullable=False),
        sa.Column("country", sa.String(length=100), server_default=sa.text("'India'"), nullable=False),
        sa.Column("transaction_type", TRANSACTION_TYPE_ENUM, server_default=sa.text("'standard'"), nullable=False),
        sa.Column("source_origin", SOURCE_ORIGIN_ENUM, server_default=sa.text("'operational'"), nullable=False),
        sa.Column("currency_code", sa.CHAR(length=3), server_default=sa.text("'INR'"), nullable=False),
        sa.Column("tax_rate", sa.Numeric(precision=5, scale=2), server_default=sa.text("0.00"), nullable=False),
        sa.Column("tax_amount", sa.Numeric(precision=12, scale=2), server_default=sa.text("0.00"), nullable=False),
        sa.Column("total_amount", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("status", TRANSACTION_STATUS_ENUM, server_default=sa.text("'completed'"), nullable=False),
        sa.Column("selected_workspace", WORKSPACE_ENUM, nullable=True),
        sa.Column("action_source", ACTION_SOURCE_ENUM, server_default=sa.text("'UI'"), nullable=False),
        sa.Column("operator_ref", sa.String(length=64), nullable=True),
        sa.Column("created_at", sa.DateTime(), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.CheckConstraint(
            "order_fulfillment_id IS NULL OR order_id IS NOT NULL",
            name="chk_trans_fulfill_needs_order",
        ),
        sa.CheckConstraint(
            "order_id IS NULL OR customer_id IS NOT NULL",
            name="chk_trans_order_requires_cust",
        ),
        sa.CheckConstraint("tax_rate >= 0.00", name="chk_trans_tax_rate"),
        sa.ForeignKeyConstraint(["order_id"], ["orders.id"], name="fk_trans_order", ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["order_id", "order_fulfillment_id"],
            ["order_fulfillments.order_id", "order_fulfillments.id"],
            name="fk_trans_fulfill_order",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(["customer_id"], ["customers.id"], name="fk_trans_customer", ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["order_id", "customer_id"],
            ["orders.id", "orders.customer_id"],
            name="fk_trans_order_cust",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("id", "order_id", name="uq_trans_id_order"),
        mysql_charset="utf8mb4",
        mysql_collate="utf8mb4_unicode_ci",
        mysql_engine="InnoDB",
    )
    op.create_index("idx_trans_invoice", "transactions", ["invoice_number"], unique=False)
    op.create_index(
        "idx_trans_date_origin",
        "transactions",
        ["transaction_date", "source_origin", "transaction_type"],
        unique=False,
    )
    op.create_index("idx_trans_fulfillment", "transactions", ["order_fulfillment_id"], unique=False)
    op.create_index("idx_trans_country", "transactions", ["country"], unique=False)
    op.create_index("idx_trans_customer", "transactions", ["customer_id"], unique=False)

    # 2. transaction_items
    op.create_table(
        "transaction_items",
        sa.Column("id", mysql.BIGINT(unsigned=True), autoincrement=True, nullable=False),
        sa.Column("transaction_id", mysql.BIGINT(unsigned=True), nullable=False),
        sa.Column("order_id", mysql.BIGINT(unsigned=True), nullable=True),
        sa.Column("order_item_id", mysql.BIGINT(unsigned=True), nullable=True),
        sa.Column("product_id", mysql.BIGINT(unsigned=True), nullable=False),
        sa.Column("uom_code", sa.String(length=32), server_default=sa.text("'unit'"), nullable=False),
        sa.Column("quantity", sa.Numeric(precision=14, scale=4), nullable=False),
        sa.Column(
            "base_uom_conversion_factor",
            sa.Numeric(precision=12, scale=6),
            server_default=sa.text("1.000000"),
            nullable=False,
        ),
        sa.Column("base_uom_quantity", sa.Numeric(precision=14, scale=4), nullable=False),
        sa.Column("unit_price", sa.Numeric(precision=10, scale=2), nullable=False),
        sa.Column("line_total", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.CheckConstraint("order_item_id IS NULL OR order_id IS NOT NULL", name="chk_ti_oi_needs_order"),
        sa.CheckConstraint("quantity <> 0.0000", name="chk_ti_qty_nonzero"),
        sa.CheckConstraint("base_uom_conversion_factor > 0.000000", name="chk_ti_uom_factor"),
        sa.CheckConstraint("base_uom_quantity <> 0.0000", name="chk_ti_base_nonzero"),
        sa.CheckConstraint("(quantity > 0.0000) = (base_uom_quantity > 0.0000)", name="chk_ti_sign_match"),
        sa.ForeignKeyConstraint(
            ["transaction_id"], ["transactions.id"], name="fk_ti_transaction", ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(
            ["transaction_id", "order_id"],
            ["transactions.id", "transactions.order_id"],
            name="fk_ti_trans_order",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["order_id", "order_item_id", "product_id"],
            ["order_items.order_id", "order_items.id", "order_items.product_id"],
            name="fk_ti_oi_order_prod",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(["product_id"], ["products.id"], name="fk_ti_product", ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        mysql_charset="utf8mb4",
        mysql_collate="utf8mb4_unicode_ci",
        mysql_engine="InnoDB",
    )
    op.create_index("idx_ti_product", "transaction_items", ["product_id"], unique=False)

    # 3. purchase_orders
    op.create_table(
        "purchase_orders",
        sa.Column("id", mysql.BIGINT(unsigned=True), autoincrement=True, nullable=False),
        sa.Column("po_number", sa.String(length=64), nullable=False),
        sa.Column("supplier_id", mysql.BIGINT(unsigned=True), nullable=False),
        sa.Column("order_status", PO_STATUS_ENUM, server_default=sa.text("'draft'"), nullable=False),
        sa.Column("order_date", sa.Date(), nullable=False),
        sa.Column("expected_delivery_date", sa.Date(), nullable=True),
        sa.Column("currency_code", sa.CHAR(length=3), server_default=sa.text("'INR'"), nullable=False),
        sa.Column("total_cost", sa.Numeric(precision=12, scale=2), server_default=sa.text("0.00"), nullable=False),
        sa.Column("approval_tier", PO_APPROVAL_TIER_ENUM, nullable=True),
        sa.Column("applied_tier1_limit", sa.Numeric(precision=12, scale=2), nullable=True),
        sa.Column("escalation_required", sa.Boolean(), server_default=sa.text("0"), nullable=False),
        sa.Column("escalation_reason", sa.String(length=255), nullable=True),
        sa.Column("split_review_flagged", sa.Boolean(), server_default=sa.text("0"), nullable=False),
        sa.Column("created_workspace", WORKSPACE_ENUM, nullable=True),
        sa.Column("created_action_source", ACTION_SOURCE_ENUM, server_default=sa.text("'UI'"), nullable=False),
        sa.Column("created_operator_ref", sa.String(length=64), nullable=True),
        sa.Column("reviewed_workspace", WORKSPACE_ENUM, nullable=True),
        sa.Column("reviewed_action_source", ACTION_SOURCE_ENUM, nullable=True),
        sa.Column("reviewed_operator_ref", sa.String(length=64), nullable=True),
        sa.Column("review_notes", sa.Text(), nullable=True),
        sa.Column("reviewed_at", mysql.DATETIME(fsp=6), nullable=True),
        sa.Column("created_at", sa.DateTime(), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column(
            "updated_at",
            sa.DateTime(),
            server_default=sa.text("CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.CheckConstraint("total_cost >= 0.00", name="chk_po_total"),
        sa.CheckConstraint(
            "applied_tier1_limit IS NULL OR applied_tier1_limit > 0.00",
            name="chk_po_limit",
        ),
        sa.ForeignKeyConstraint(["supplier_id"], ["suppliers.id"], name="fk_po_supplier", ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("po_number", name="uq_po_number"),
        sa.UniqueConstraint("supplier_id", "id", name="uq_po_sup_id"),
        mysql_charset="utf8mb4",
        mysql_collate="utf8mb4_unicode_ci",
        mysql_engine="InnoDB",
    )
    op.create_index(
        "idx_po_status_supplier",
        "purchase_orders",
        ["order_status", "supplier_id", "order_date"],
        unique=False,
    )
    op.create_index(
        "idx_po_split_window",
        "purchase_orders",
        ["supplier_id", "created_at", "order_status"],
        unique=False,
    )

    # 4. purchase_order_items
    op.create_table(
        "purchase_order_items",
        sa.Column("id", mysql.BIGINT(unsigned=True), autoincrement=True, nullable=False),
        sa.Column("purchase_order_id", mysql.BIGINT(unsigned=True), nullable=False),
        sa.Column("supplier_id", mysql.BIGINT(unsigned=True), nullable=False),
        sa.Column("product_id", mysql.BIGINT(unsigned=True), nullable=False),
        sa.Column("supplier_product_id", mysql.BIGINT(unsigned=True), nullable=True),
        sa.Column("supplier_product_code_snapshot", sa.String(length=64), nullable=True),
        sa.Column("lead_time_days_snapshot", sa.Integer(), nullable=True),
        sa.Column("moq_snapshot", sa.Numeric(precision=14, scale=4), nullable=True),
        sa.Column("uom_code", sa.String(length=32), server_default=sa.text("'unit'"), nullable=False),
        sa.Column("ordered_quantity", sa.Numeric(precision=14, scale=4), nullable=False),
        sa.Column(
            "received_quantity",
            sa.Numeric(precision=14, scale=4),
            server_default=sa.text("0.0000"),
            nullable=False,
        ),
        sa.Column(
            "base_uom_conversion_factor",
            sa.Numeric(precision=12, scale=6),
            server_default=sa.text("1.000000"),
            nullable=False,
        ),
        sa.Column("base_uom_ordered_quantity", sa.Numeric(precision=14, scale=4), nullable=False),
        sa.Column(
            "base_uom_received_quantity",
            sa.Numeric(precision=14, scale=4),
            server_default=sa.text("0.0000"),
            nullable=False,
        ),
        sa.Column("unit_cost", sa.Numeric(precision=10, scale=2), nullable=False),
        sa.Column("line_total", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.CheckConstraint("ordered_quantity > 0.0000", name="chk_poi_ordered"),
        sa.CheckConstraint(
            "received_quantity >= 0.0000 AND received_quantity <= ordered_quantity",
            name="chk_poi_received",
        ),
        sa.CheckConstraint("base_uom_conversion_factor > 0.000000", name="chk_poi_uom_factor"),
        sa.CheckConstraint("base_uom_ordered_quantity > 0.0000", name="chk_poi_base_ordered"),
        sa.CheckConstraint(
            "base_uom_received_quantity >= 0.0000 AND base_uom_received_quantity <= base_uom_ordered_quantity",
            name="chk_poi_base_received",
        ),
        sa.CheckConstraint(
            "(received_quantity = 0.0000) = (base_uom_received_quantity = 0.0000)",
            name="chk_poi_zero_rec_sync",
        ),
        sa.CheckConstraint(
            "(received_quantity = ordered_quantity) = (base_uom_received_quantity = base_uom_ordered_quantity)",
            name="chk_poi_full_rec_sync",
        ),
        sa.CheckConstraint("unit_cost >= 0.00", name="chk_poi_cost"),
        sa.CheckConstraint("line_total >= 0.00", name="chk_poi_total"),
        sa.CheckConstraint(
            "lead_time_days_snapshot IS NULL OR (lead_time_days_snapshot BETWEEN 1 AND 365)",
            name="chk_poi_lt_snap",
        ),
        sa.CheckConstraint("moq_snapshot IS NULL OR moq_snapshot > 0.0000", name="chk_poi_moq_snap"),
        sa.ForeignKeyConstraint(["purchase_order_id"], ["purchase_orders.id"], name="fk_poi_po", ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["supplier_id", "purchase_order_id"],
            ["purchase_orders.supplier_id", "purchase_orders.id"],
            name="fk_poi_po_sup",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(["product_id"], ["products.id"], name="fk_poi_product", ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["supplier_product_id", "supplier_id", "product_id"],
            ["supplier_products.id", "supplier_products.supplier_id", "supplier_products.product_id"],
            name="fk_poi_sp_ver",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("purchase_order_id", "id", name="uq_poi_po_item"),
        mysql_charset="utf8mb4",
        mysql_collate="utf8mb4_unicode_ci",
        mysql_engine="InnoDB",
    )
    op.create_index("idx_poi_product", "purchase_order_items", ["product_id"], unique=False)

    # 5. purchase_order_approvals
    op.create_table(
        "purchase_order_approvals",
        sa.Column("id", mysql.BIGINT(unsigned=True), autoincrement=True, nullable=False),
        sa.Column("purchase_order_id", mysql.BIGINT(unsigned=True), nullable=False),
        sa.Column("idempotency_key", sa.String(length=128), nullable=True),
        sa.Column("decision_event", PO_DECISION_EVENT_ENUM, nullable=False),
        sa.Column("approval_tier", PO_APPROVAL_TIER_ENUM, nullable=True),
        sa.Column("po_total_cost", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("tier1_limit_snapshot", sa.Numeric(precision=12, scale=2), nullable=True),
        sa.Column("escalation_reason", sa.String(length=255), nullable=True),
        sa.Column("split_review_flagged", sa.Boolean(), server_default=sa.text("0"), nullable=False),
        sa.Column("review_notes", sa.Text(), nullable=True),
        sa.Column("selected_workspace", WORKSPACE_ENUM, nullable=True),
        sa.Column("action_source", ACTION_SOURCE_ENUM, server_default=sa.text("'UI'"), nullable=False),
        sa.Column("operator_ref", sa.String(length=64), nullable=True),
        sa.Column(
            "event_at",
            mysql.DATETIME(fsp=6),
            server_default=sa.text("CURRENT_TIMESTAMP(6)"),
            nullable=False,
        ),
        sa.CheckConstraint("po_total_cost >= 0.00", name="chk_poa_total"),
        sa.ForeignKeyConstraint(["purchase_order_id"], ["purchase_orders.id"], name="fk_poa_po", ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("idempotency_key", name="uq_poa_idempotency"),
        mysql_charset="utf8mb4",
        mysql_collate="utf8mb4_unicode_ci",
        mysql_engine="InnoDB",
    )
    op.create_index(
        "idx_poa_po_time",
        "purchase_order_approvals",
        ["purchase_order_id", "event_at"],
        unique=False,
    )

    # 6. purchase_order_receipts
    op.create_table(
        "purchase_order_receipts",
        sa.Column("id", mysql.BIGINT(unsigned=True), autoincrement=True, nullable=False),
        sa.Column("purchase_order_id", mysql.BIGINT(unsigned=True), nullable=False),
        sa.Column("receipt_number", sa.String(length=64), nullable=False),
        sa.Column("idempotency_key", sa.String(length=128), nullable=False),
        sa.Column("notes", sa.String(length=255), nullable=True),
        sa.Column("selected_workspace", WORKSPACE_ENUM, nullable=True),
        sa.Column("action_source", ACTION_SOURCE_ENUM, server_default=sa.text("'UI'"), nullable=False),
        sa.Column("operator_ref", sa.String(length=64), nullable=True),
        sa.Column(
            "received_at",
            mysql.DATETIME(fsp=6),
            server_default=sa.text("CURRENT_TIMESTAMP(6)"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["purchase_order_id"], ["purchase_orders.id"], name="fk_por_po", ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("receipt_number", name="uq_por_number"),
        sa.UniqueConstraint("idempotency_key", name="uq_por_idempotency"),
        sa.UniqueConstraint("purchase_order_id", "id", name="uq_por_po_id"),
        mysql_charset="utf8mb4",
        mysql_collate="utf8mb4_unicode_ci",
        mysql_engine="InnoDB",
    )
    op.create_index(
        "idx_por_po_time",
        "purchase_order_receipts",
        ["purchase_order_id", "received_at"],
        unique=False,
    )

    # 7. purchase_order_receipt_items
    op.create_table(
        "purchase_order_receipt_items",
        sa.Column("id", mysql.BIGINT(unsigned=True), autoincrement=True, nullable=False),
        sa.Column("purchase_order_id", mysql.BIGINT(unsigned=True), nullable=False),
        sa.Column("receipt_id", mysql.BIGINT(unsigned=True), nullable=False),
        sa.Column("purchase_order_item_id", mysql.BIGINT(unsigned=True), nullable=False),
        sa.Column("quantity_received", sa.Numeric(precision=14, scale=4), nullable=False),
        sa.Column("base_uom_quantity_received", sa.Numeric(precision=14, scale=4), nullable=False),
        sa.CheckConstraint("quantity_received > 0.0000", name="chk_pori_qty"),
        sa.CheckConstraint("base_uom_quantity_received > 0.0000", name="chk_pori_base_qty"),
        sa.ForeignKeyConstraint(["purchase_order_id"], ["purchase_orders.id"], name="fk_pori_po", ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["purchase_order_id", "receipt_id"],
            ["purchase_order_receipts.purchase_order_id", "purchase_order_receipts.id"],
            name="fk_pori_receipt_po",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["purchase_order_id", "purchase_order_item_id"],
            ["purchase_order_items.purchase_order_id", "purchase_order_items.id"],
            name="fk_pori_item_po",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("receipt_id", "purchase_order_item_id", name="uq_pori_receipt_item"),
        mysql_charset="utf8mb4",
        mysql_collate="utf8mb4_unicode_ci",
        mysql_engine="InnoDB",
    )
    op.create_index("idx_pori_poi", "purchase_order_receipt_items", ["purchase_order_item_id"], unique=False)


def downgrade() -> None:
    op.drop_index("idx_pori_poi", table_name="purchase_order_receipt_items")
    op.drop_table("purchase_order_receipt_items")

    op.drop_index("idx_por_po_time", table_name="purchase_order_receipts")
    op.drop_table("purchase_order_receipts")

    op.drop_constraint("fk_poa_po", "purchase_order_approvals", type_="foreignkey")
    op.drop_index("idx_poa_po_time", table_name="purchase_order_approvals")
    op.drop_table("purchase_order_approvals")

    op.drop_constraint("fk_poi_product", "purchase_order_items", type_="foreignkey")
    op.drop_index("idx_poi_product", table_name="purchase_order_items")
    op.drop_table("purchase_order_items")

    op.drop_constraint("fk_po_supplier", "purchase_orders", type_="foreignkey")
    op.drop_index("idx_po_split_window", table_name="purchase_orders")
    op.drop_index("idx_po_status_supplier", table_name="purchase_orders")
    op.drop_table("purchase_orders")

    op.drop_constraint("fk_ti_product", "transaction_items", type_="foreignkey")
    op.drop_index("idx_ti_product", table_name="transaction_items")
    op.drop_table("transaction_items")

    op.drop_constraint("fk_trans_customer", "transactions", type_="foreignkey")
    op.drop_index("idx_trans_customer", table_name="transactions")
    op.drop_index("idx_trans_country", table_name="transactions")
    op.drop_index("idx_trans_fulfillment", table_name="transactions")
    op.drop_index("idx_trans_date_origin", table_name="transactions")
    op.drop_index("idx_trans_invoice", table_name="transactions")
    op.drop_table("transactions")
