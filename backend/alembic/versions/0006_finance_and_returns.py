"""Migration 0006: invoices, invoice_items, payments, returns, return_items, credit_notes, refunds, demand_adjustments.

Revision ID: 0006_finance_and_returns
Revises: 0005_intelligence_and_alerts
Create Date: 2026-11-30
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import mysql

revision: str = "0006_finance_and_returns"
down_revision: Union[str, Sequence[str], None] = "0005_intelligence_and_alerts"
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
INVOICE_PAYMENT_STATUS_ENUM = sa.Enum(
    "unpaid",
    "partially_paid",
    "paid",
    "partially_credited",
    "fully_credited",
    "refunded",
    name="invoice_payment_status_enum",
)
PAYMENT_METHOD_ENUM = sa.Enum(
    "cash", "card_manual", "bank_transfer", "cheque", "other", name="payment_method_enum"
)
RETURN_STATUS_ENUM = sa.Enum(
    "requested", "approved", "completed", "rejected", name="return_status_enum"
)
RETURN_CLASSIFICATION_ENUM = sa.Enum(
    "excess_stock", "defective", "damaged", "other", name="return_classification_enum"
)
RETURN_DISPOSITION_ENUM = sa.Enum("restock", "damaged", name="return_disposition_enum")
REFUND_STATUS_ENUM = sa.Enum(
    "pending", "reconciliation_required", "completed", "cancelled", name="refund_status_enum"
)
DEMAND_ADJUSTMENT_REASON_ENUM = sa.Enum(
    "excess_stock_return",
    "full_cancellation",
    "partial_open_cancellation",
    name="demand_adjustment_reason_enum",
)


def upgrade() -> None:
    # 1. invoices
    op.create_table(
        "invoices",
        sa.Column("id", mysql.BIGINT(unsigned=True), autoincrement=True, nullable=False),
        sa.Column("invoice_number", sa.String(length=64), nullable=False),
        sa.Column("idempotency_key", sa.String(length=128), nullable=True),
        sa.Column("order_id", mysql.BIGINT(unsigned=True), nullable=True),
        sa.Column("order_fulfillment_id", mysql.BIGINT(unsigned=True), nullable=True),
        sa.Column("customer_id", mysql.BIGINT(unsigned=True), nullable=False),
        sa.Column("billing_snapshot", sa.JSON(), nullable=False),
        sa.Column("currency_code", sa.CHAR(length=3), server_default=sa.text("'INR'"), nullable=False),
        sa.Column("invoice_date", sa.Date(), nullable=False),
        sa.Column("subtotal", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("tax_rate", sa.Numeric(precision=5, scale=2), nullable=False),
        sa.Column("tax_amount", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("grand_total", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("amount_paid", sa.Numeric(precision=12, scale=2), server_default=sa.text("0.00"), nullable=False),
        sa.Column(
            "payment_status", INVOICE_PAYMENT_STATUS_ENUM, server_default=sa.text("'unpaid'"), nullable=False
        ),
        sa.Column("selected_workspace", WORKSPACE_ENUM, nullable=True),
        sa.Column("action_source", ACTION_SOURCE_ENUM, server_default=sa.text("'UI'"), nullable=False),
        sa.Column("operator_ref", sa.String(length=64), nullable=True),
        sa.Column("created_at", sa.DateTime(), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.CheckConstraint(
            "order_fulfillment_id IS NULL OR order_id IS NOT NULL",
            name="chk_inv_fulfill_needs_order",
        ),
        sa.CheckConstraint("subtotal >= 0.00", name="chk_inv_subtotal"),
        sa.CheckConstraint("tax_rate >= 0.00 AND tax_rate <= 100.00", name="chk_inv_tax_rate"),
        sa.CheckConstraint("tax_amount >= 0.00", name="chk_inv_tax_amt"),
        sa.CheckConstraint("grand_total >= 0.00", name="chk_inv_grand"),
        sa.CheckConstraint("grand_total = subtotal + tax_amount", name="chk_inv_grand_eq"),
        sa.CheckConstraint("amount_paid >= 0.00 AND amount_paid <= grand_total", name="chk_inv_paid"),
        sa.ForeignKeyConstraint(["order_id"], ["orders.id"], name="fk_inv_order", ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["order_id", "order_fulfillment_id"],
            ["order_fulfillments.order_id", "order_fulfillments.id"],
            name="fk_inv_fulfill_order",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(["customer_id"], ["customers.id"], name="fk_inv_customer", ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["order_id", "customer_id"],
            ["orders.id", "orders.customer_id"],
            name="fk_inv_order_cust",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("invoice_number", name="uq_invoices_number"),
        sa.UniqueConstraint("idempotency_key", name="uq_invoices_idempotency"),
        sa.UniqueConstraint("order_fulfillment_id", name="uq_inv_fulfillment"),
        sa.UniqueConstraint("id", "order_id", name="uq_inv_id_order"),
        mysql_charset="utf8mb4",
        mysql_collate="utf8mb4_unicode_ci",
        mysql_engine="InnoDB",
    )
    op.create_index("idx_invoices_customer_date", "invoices", ["customer_id", "invoice_date"], unique=False)
    op.create_index("idx_invoices_status", "invoices", ["payment_status", "invoice_date"], unique=False)

    # 2. invoice_items
    op.create_table(
        "invoice_items",
        sa.Column("id", mysql.BIGINT(unsigned=True), autoincrement=True, nullable=False),
        sa.Column("invoice_id", mysql.BIGINT(unsigned=True), nullable=False),
        sa.Column("order_id", mysql.BIGINT(unsigned=True), nullable=True),
        sa.Column("order_item_id", mysql.BIGINT(unsigned=True), nullable=True),
        sa.Column("product_id", mysql.BIGINT(unsigned=True), nullable=False),
        sa.Column("description", sa.String(length=255), nullable=False),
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
        sa.CheckConstraint("order_item_id IS NULL OR order_id IS NOT NULL", name="chk_ii_oi_needs_order"),
        sa.CheckConstraint("quantity > 0.0000", name="chk_ii_qty"),
        sa.CheckConstraint("base_uom_conversion_factor > 0.000000", name="chk_ii_uom_factor"),
        sa.CheckConstraint("base_uom_quantity > 0.0000", name="chk_ii_base_qty"),
        sa.CheckConstraint("unit_price >= 0.00", name="chk_ii_price"),
        sa.CheckConstraint("line_total >= 0.00", name="chk_ii_total"),
        sa.ForeignKeyConstraint(["invoice_id"], ["invoices.id"], name="fk_ii_invoice", ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["invoice_id", "order_id"],
            ["invoices.id", "invoices.order_id"],
            name="fk_ii_inv_order",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["order_id", "order_item_id", "product_id"],
            ["order_items.order_id", "order_items.id", "order_items.product_id"],
            name="fk_ii_oi_order_prod",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(["product_id"], ["products.id"], name="fk_ii_product", ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        mysql_charset="utf8mb4",
        mysql_collate="utf8mb4_unicode_ci",
        mysql_engine="InnoDB",
    )
    op.create_index("idx_ii_product", "invoice_items", ["product_id"], unique=False)

    # 3. payments
    op.create_table(
        "payments",
        sa.Column("id", mysql.BIGINT(unsigned=True), autoincrement=True, nullable=False),
        sa.Column("invoice_id", mysql.BIGINT(unsigned=True), nullable=False),
        sa.Column("idempotency_key", sa.String(length=128), nullable=True),
        sa.Column("payment_reference", sa.String(length=100), nullable=True),
        sa.Column("currency_code", sa.CHAR(length=3), server_default=sa.text("'INR'"), nullable=False),
        sa.Column("amount", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("payment_method", PAYMENT_METHOD_ENUM, nullable=False),
        sa.Column("payment_date", sa.Date(), nullable=False),
        sa.Column("notes", sa.String(length=255), nullable=True),
        sa.Column("selected_workspace", WORKSPACE_ENUM, nullable=True),
        sa.Column("action_source", ACTION_SOURCE_ENUM, server_default=sa.text("'UI'"), nullable=False),
        sa.Column("operator_ref", sa.String(length=64), nullable=True),
        sa.Column("created_at", sa.DateTime(), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.CheckConstraint("amount > 0.00", name="chk_pay_amount"),
        sa.ForeignKeyConstraint(["invoice_id"], ["invoices.id"], name="fk_pay_invoice", ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("idempotency_key", name="uq_pay_idempotency"),
        mysql_charset="utf8mb4",
        mysql_collate="utf8mb4_unicode_ci",
        mysql_engine="InnoDB",
    )
    op.create_index("idx_payments_invoice_date", "payments", ["invoice_id", "payment_date"], unique=False)

    # 4. returns
    op.create_table(
        "returns",
        sa.Column("id", mysql.BIGINT(unsigned=True), autoincrement=True, nullable=False),
        sa.Column("return_number", sa.String(length=64), nullable=False),
        sa.Column("idempotency_key", sa.String(length=128), nullable=True),
        sa.Column("order_id", mysql.BIGINT(unsigned=True), nullable=True),
        sa.Column("sale_id", mysql.BIGINT(unsigned=True), nullable=True),
        sa.Column("invoice_id", mysql.BIGINT(unsigned=True), nullable=True),
        sa.Column("return_status", RETURN_STATUS_ENUM, server_default=sa.text("'requested'"), nullable=False),
        sa.Column("currency_code", sa.CHAR(length=3), server_default=sa.text("'INR'"), nullable=False),
        sa.Column(
            "total_refund_amount",
            sa.Numeric(precision=12, scale=2),
            server_default=sa.text("0.00"),
            nullable=False,
        ),
        sa.Column("selected_workspace", WORKSPACE_ENUM, nullable=True),
        sa.Column("action_source", ACTION_SOURCE_ENUM, server_default=sa.text("'UI'"), nullable=False),
        sa.Column("operator_ref", sa.String(length=64), nullable=True),
        sa.Column("created_at", sa.DateTime(), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("completed_at", sa.DateTime(), nullable=True),
        sa.CheckConstraint(
            "order_id IS NOT NULL OR sale_id IS NOT NULL OR invoice_id IS NOT NULL",
            name="chk_ret_parent_present",
        ),
        sa.CheckConstraint("total_refund_amount >= 0.00", name="chk_ret_refund_nonneg"),
        sa.CheckConstraint(
            "(return_status = 'completed' AND completed_at IS NOT NULL) OR "
            "(return_status <> 'completed' AND completed_at IS NULL)",
            name="chk_ret_completed_state",
        ),
        sa.ForeignKeyConstraint(["order_id"], ["orders.id"], name="fk_ret_order", ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["sale_id"], ["transactions.id"], name="fk_ret_sale", ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["sale_id", "order_id"],
            ["transactions.id", "transactions.order_id"],
            name="fk_ret_sale_order",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(["invoice_id"], ["invoices.id"], name="fk_ret_invoice", ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["invoice_id", "order_id"],
            ["invoices.id", "invoices.order_id"],
            name="fk_ret_inv_order",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("return_number", name="uq_returns_number"),
        sa.UniqueConstraint("idempotency_key", name="uq_returns_idempotency"),
        sa.UniqueConstraint("id", "order_id", name="uq_ret_id_order"),
        sa.UniqueConstraint("id", "invoice_id", name="uq_ret_id_inv"),
        mysql_charset="utf8mb4",
        mysql_collate="utf8mb4_unicode_ci",
        mysql_engine="InnoDB",
    )
    op.create_index("idx_returns_order", "returns", ["order_id"], unique=False)
    op.create_index("idx_returns_status", "returns", ["return_status", "created_at"], unique=False)

    # 5. return_items
    op.create_table(
        "return_items",
        sa.Column("id", mysql.BIGINT(unsigned=True), autoincrement=True, nullable=False),
        sa.Column("return_id", mysql.BIGINT(unsigned=True), nullable=False),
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
        sa.Column("line_refund", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("return_classification", RETURN_CLASSIFICATION_ENUM, nullable=False),
        sa.Column("disposition", RETURN_DISPOSITION_ENUM, nullable=False),
        sa.Column("reason", sa.String(length=255), nullable=False),
        sa.CheckConstraint("order_item_id IS NULL OR order_id IS NOT NULL", name="chk_ri_oi_needs_order"),
        sa.CheckConstraint("quantity > 0.0000", name="chk_ri_qty"),
        sa.CheckConstraint("base_uom_conversion_factor > 0.000000", name="chk_ri_uom_factor"),
        sa.CheckConstraint("base_uom_quantity > 0.0000", name="chk_ri_base_qty"),
        sa.CheckConstraint("unit_price >= 0.00", name="chk_ri_price"),
        sa.CheckConstraint("line_refund >= 0.00", name="chk_ri_refund"),
        sa.CheckConstraint(
            "return_classification NOT IN ('defective', 'damaged') OR disposition = 'damaged'",
            name="chk_ri_defect_no_restock",
        ),
        sa.CheckConstraint("TRIM(reason) <> ''", name="chk_ri_reason_nonblank"),
        sa.ForeignKeyConstraint(["return_id"], ["returns.id"], name="fk_ri_return", ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["return_id", "order_id"],
            ["returns.id", "returns.order_id"],
            name="fk_ri_ret_order",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["order_id", "order_item_id", "product_id"],
            ["order_items.order_id", "order_items.id", "order_items.product_id"],
            name="fk_ri_oi_order_prod",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(["product_id"], ["products.id"], name="fk_ri_product", ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        mysql_charset="utf8mb4",
        mysql_collate="utf8mb4_unicode_ci",
        mysql_engine="InnoDB",
    )
    op.create_index("idx_ri_order_item", "return_items", ["order_item_id"], unique=False)
    op.create_index("idx_ri_product_class", "return_items", ["product_id", "return_classification"], unique=False)

    # 6. credit_notes
    op.create_table(
        "credit_notes",
        sa.Column("id", mysql.BIGINT(unsigned=True), autoincrement=True, nullable=False),
        sa.Column("credit_note_number", sa.String(length=64), nullable=False),
        sa.Column("idempotency_key", sa.String(length=128), nullable=True),
        sa.Column("invoice_id", mysql.BIGINT(unsigned=True), nullable=False),
        sa.Column("return_id", mysql.BIGINT(unsigned=True), nullable=True),
        sa.Column("currency_code", sa.CHAR(length=3), server_default=sa.text("'INR'"), nullable=False),
        sa.Column("amount", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("selected_workspace", WORKSPACE_ENUM, nullable=True),
        sa.Column("action_source", ACTION_SOURCE_ENUM, server_default=sa.text("'UI'"), nullable=False),
        sa.Column("operator_ref", sa.String(length=64), nullable=True),
        sa.Column("created_at", sa.DateTime(), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.CheckConstraint("amount > 0.00", name="chk_cn_amount"),
        sa.CheckConstraint("TRIM(reason) <> ''", name="chk_cn_reason_nonblank"),
        sa.ForeignKeyConstraint(["invoice_id"], ["invoices.id"], name="fk_cn_invoice", ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["return_id"], ["returns.id"], name="fk_cn_return", ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["return_id", "invoice_id"],
            ["returns.id", "returns.invoice_id"],
            name="fk_cn_ret_inv",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("credit_note_number", name="uq_cn_number"),
        sa.UniqueConstraint("idempotency_key", name="uq_cn_idempotency"),
        sa.UniqueConstraint("id", "invoice_id", name="uq_cn_id_inv"),
        mysql_charset="utf8mb4",
        mysql_collate="utf8mb4_unicode_ci",
        mysql_engine="InnoDB",
    )
    op.create_index("idx_cn_invoice", "credit_notes", ["invoice_id"], unique=False)

    # 7. refunds
    op.create_table(
        "refunds",
        sa.Column("id", mysql.BIGINT(unsigned=True), autoincrement=True, nullable=False),
        sa.Column("refund_number", sa.String(length=64), nullable=False),
        sa.Column("idempotency_key", sa.String(length=128), nullable=False),
        sa.Column("payout_batch_ref", sa.String(length=64), nullable=True),
        sa.Column("invoice_id", mysql.BIGINT(unsigned=True), nullable=False),
        sa.Column("credit_note_id", mysql.BIGINT(unsigned=True), nullable=False),
        sa.Column("currency_code", sa.CHAR(length=3), server_default=sa.text("'INR'"), nullable=False),
        sa.Column("amount", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("refund_method", PAYMENT_METHOD_ENUM, nullable=False),
        sa.Column("refund_reference", sa.String(length=100), nullable=True),
        sa.Column("refund_status", REFUND_STATUS_ENUM, server_default=sa.text("'pending'"), nullable=False),
        sa.Column("notes", sa.String(length=255), nullable=True),
        sa.Column("selected_workspace", WORKSPACE_ENUM, nullable=True),
        sa.Column("action_source", ACTION_SOURCE_ENUM, server_default=sa.text("'UI'"), nullable=False),
        sa.Column("operator_ref", sa.String(length=64), nullable=True),
        sa.Column("refunded_at", sa.DateTime(), nullable=True),
        sa.Column("cancelled_at", sa.DateTime(), nullable=True),
        sa.Column("created_at", sa.DateTime(), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.CheckConstraint("amount > 0.00", name="chk_ref_amount"),
        sa.CheckConstraint(
            "(refund_status IN ('pending', 'reconciliation_required') AND refunded_at IS NULL AND cancelled_at IS NULL) OR "
            "(refund_status = 'completed' AND refunded_at IS NOT NULL AND cancelled_at IS NULL) OR "
            "(refund_status = 'cancelled' AND refunded_at IS NULL AND cancelled_at IS NOT NULL)",
            name="chk_ref_state_timestamps",
        ),
        sa.ForeignKeyConstraint(["invoice_id"], ["invoices.id"], name="fk_ref_invoice", ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["credit_note_id"], ["credit_notes.id"], name="fk_ref_credit_note", ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(
            ["credit_note_id", "invoice_id"],
            ["credit_notes.id", "credit_notes.invoice_id"],
            name="fk_ref_cn_inv",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("refund_number", name="uq_refunds_number"),
        sa.UniqueConstraint("idempotency_key", name="uq_refunds_idempotency"),
        mysql_charset="utf8mb4",
        mysql_collate="utf8mb4_unicode_ci",
        mysql_engine="InnoDB",
    )
    op.create_index("idx_refunds_invoice_status", "refunds", ["invoice_id", "refund_status", "created_at"], unique=False)
    op.create_index("idx_refunds_cn_status", "refunds", ["credit_note_id", "refund_status", "created_at"], unique=False)
    op.create_index("idx_refunds_payout_batch", "refunds", ["payout_batch_ref"], unique=False)

    # 8. demand_adjustments
    op.create_table(
        "demand_adjustments",
        sa.Column("id", mysql.BIGINT(unsigned=True), autoincrement=True, nullable=False),
        sa.Column("adjustment_key", sa.String(length=128), nullable=False),
        sa.Column("order_id", mysql.BIGINT(unsigned=True), nullable=False),
        sa.Column("order_item_id", mysql.BIGINT(unsigned=True), nullable=False),
        sa.Column("return_id", mysql.BIGINT(unsigned=True), nullable=True),
        sa.Column("product_id", mysql.BIGINT(unsigned=True), nullable=False),
        sa.Column("uom_code", sa.String(length=32), server_default=sa.text("'unit'"), nullable=False),
        sa.Column("adjustment_reason", DEMAND_ADJUSTMENT_REASON_ENUM, nullable=False),
        sa.Column("quantity_delta", sa.Numeric(precision=14, scale=4), nullable=False),
        sa.Column("base_uom_conversion_factor", sa.Numeric(precision=12, scale=6), nullable=False),
        sa.Column("base_uom_quantity_delta", sa.Numeric(precision=14, scale=4), nullable=False),
        sa.Column("effective_date", sa.Date(), nullable=False),
        sa.Column("selected_workspace", WORKSPACE_ENUM, nullable=True),
        sa.Column("action_source", ACTION_SOURCE_ENUM, server_default=sa.text("'UI'"), nullable=False),
        sa.Column("operator_ref", sa.String(length=64), nullable=True),
        sa.Column(
            "created_at",
            mysql.DATETIME(fsp=6),
            server_default=sa.text("CURRENT_TIMESTAMP(6)"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "(adjustment_reason = 'excess_stock_return' AND return_id IS NOT NULL) OR "
            "(adjustment_reason <> 'excess_stock_return' AND return_id IS NULL)",
            name="chk_da_reason_return_ref",
        ),
        sa.CheckConstraint("quantity_delta < 0.0000", name="chk_da_qty_neg"),
        sa.CheckConstraint("base_uom_conversion_factor > 0.000000", name="chk_da_factor_pos"),
        sa.CheckConstraint("base_uom_quantity_delta < 0.0000", name="chk_da_base_neg"),
        sa.ForeignKeyConstraint(
            ["order_id", "order_item_id", "product_id"],
            ["order_items.order_id", "order_items.id", "order_items.product_id"],
            name="fk_da_oi_prod",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["return_id", "order_id"],
            ["returns.id", "returns.order_id"],
            name="fk_da_ret_order",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("adjustment_key", name="uq_da_key"),
        sa.UniqueConstraint("return_id", "order_item_id", name="uq_da_return_item"),
        mysql_charset="utf8mb4",
        mysql_collate="utf8mb4_unicode_ci",
        mysql_engine="InnoDB",
    )
    op.create_index("idx_da_product_date", "demand_adjustments", ["product_id", "effective_date"], unique=False)


def downgrade() -> None:
    op.drop_index("idx_da_product_date", table_name="demand_adjustments")
    op.drop_table("demand_adjustments")

    op.drop_index("idx_refunds_payout_batch", table_name="refunds")
    op.drop_index("idx_refunds_cn_status", table_name="refunds")
    op.drop_constraint("fk_ref_invoice", "refunds", type_="foreignkey")
    op.drop_index("idx_refunds_invoice_status", table_name="refunds")
    op.drop_table("refunds")

    op.drop_constraint("fk_cn_invoice", "credit_notes", type_="foreignkey")
    op.drop_index("idx_cn_invoice", table_name="credit_notes")
    op.drop_table("credit_notes")

    op.drop_constraint("fk_ri_product", "return_items", type_="foreignkey")
    op.drop_index("idx_ri_product_class", table_name="return_items")
    op.drop_index("idx_ri_order_item", table_name="return_items")
    op.drop_table("return_items")

    op.drop_index("idx_returns_status", table_name="returns")
    op.drop_constraint("fk_ret_order", "returns", type_="foreignkey")
    op.drop_index("idx_returns_order", table_name="returns")
    op.drop_table("returns")

    op.drop_constraint("fk_pay_invoice", "payments", type_="foreignkey")
    op.drop_index("idx_payments_invoice_date", table_name="payments")
    op.drop_table("payments")

    op.drop_constraint("fk_ii_product", "invoice_items", type_="foreignkey")
    op.drop_index("idx_ii_product", table_name="invoice_items")
    op.drop_table("invoice_items")

    op.drop_index("idx_invoices_status", table_name="invoices")
    op.drop_constraint("fk_inv_customer", "invoices", type_="foreignkey")
    op.drop_index("idx_invoices_customer_date", table_name="invoices")
    op.drop_table("invoices")
