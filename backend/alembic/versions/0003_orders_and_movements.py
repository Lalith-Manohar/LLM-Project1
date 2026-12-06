"""Migration 0003: orders, order_items, order_fulfillments, order_fulfillment_items, inventory_movements.

Revision ID: 0003_orders_and_movements
Revises: 0002_shared_config_and_parties
Create Date: 2026-11-30
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import mysql

revision: str = "0003_orders_and_movements"
down_revision: Union[str, Sequence[str], None] = "0002_shared_config_and_parties"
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
ORDER_STATUS_ENUM = sa.Enum(
    "draft",
    "pending",
    "confirmed",
    "partially_fulfilled",
    "fulfilled",
    "cancelled",
    name="order_status_enum",
)
ORDER_DEMAND_TYPE_ENUM = sa.Enum(
    "recurring_replenishment",
    "one_time_bulk",
    "contract",
    "tender",
    name="order_demand_type_enum",
)
FULFILLMENT_STATUS_ENUM = sa.Enum("completed", "reversed", name="fulfillment_status_enum")
MOVEMENT_TYPE_ENUM = sa.Enum(
    "adjustment",
    "purchase_receipt",
    "sale_fulfillment",
    "fulfillment_reversal",
    "return_restock",
    "damaged",
    name="movement_type_enum",
)
MOVEMENT_REF_TYPE_ENUM = sa.Enum(
    "onboarding",
    "manual",
    "order",
    "order_fulfillment",
    "purchase_order",
    "return",
    name="movement_ref_type_enum",
)


def upgrade() -> None:
    # 1. orders
    op.create_table(
        "orders",
        sa.Column("id", mysql.BIGINT(unsigned=True), autoincrement=True, nullable=False),
        sa.Column("order_number", sa.String(length=64), nullable=False),
        sa.Column("customer_id", mysql.BIGINT(unsigned=True), nullable=False),
        sa.Column("order_status", ORDER_STATUS_ENUM, server_default=sa.text("'draft'"), nullable=False),
        sa.Column(
            "order_demand_type",
            ORDER_DEMAND_TYPE_ENUM,
            server_default=sa.text("'recurring_replenishment'"),
            nullable=False,
        ),
        sa.Column("requested_delivery_date", sa.Date(), nullable=True),
        sa.Column("is_censored_demand", sa.Boolean(), server_default=sa.text("0"), nullable=False),
        sa.Column("inventory_deducted", sa.Boolean(), server_default=sa.text("0"), nullable=False),
        sa.Column("currency_code", sa.CHAR(length=3), server_default=sa.text("'INR'"), nullable=False),
        sa.Column("subtotal", sa.Numeric(precision=12, scale=2), server_default=sa.text("0.00"), nullable=False),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("selected_workspace", WORKSPACE_ENUM, nullable=True),
        sa.Column("action_source", ACTION_SOURCE_ENUM, server_default=sa.text("'UI'"), nullable=False),
        sa.Column("operator_ref", sa.String(length=64), nullable=True),
        sa.Column("confirmed_at", sa.DateTime(), nullable=True),
        sa.Column("cancelled_at", sa.DateTime(), nullable=True),
        sa.Column("created_at", sa.DateTime(), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column(
            "updated_at",
            sa.DateTime(),
            server_default=sa.text("CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.CheckConstraint("subtotal >= 0.00", name="chk_orders_subtotal"),
        sa.CheckConstraint(
            "(order_status IN ('draft', 'pending') AND confirmed_at IS NULL "
            "AND cancelled_at IS NULL AND inventory_deducted = FALSE) OR "
            "(order_status = 'confirmed' AND confirmed_at IS NOT NULL "
            "AND cancelled_at IS NULL AND inventory_deducted = FALSE) OR "
            "(order_status IN ('partially_fulfilled', 'fulfilled') AND confirmed_at IS NOT NULL "
            "AND cancelled_at IS NULL AND inventory_deducted = TRUE) OR "
            "(order_status = 'cancelled' AND cancelled_at IS NOT NULL)",
            name="chk_orders_lifecycle_dates",
        ),
        sa.ForeignKeyConstraint(["customer_id"], ["customers.id"], name="fk_orders_customer", ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("order_number", name="uq_orders_number"),
        sa.UniqueConstraint("id", "customer_id", name="uq_orders_id_cust"),
        mysql_charset="utf8mb4",
        mysql_collate="utf8mb4_unicode_ci",
        mysql_engine="InnoDB",
    )
    op.create_index("idx_orders_status_date", "orders", ["order_status", "created_at"], unique=False)
    op.create_index(
        "idx_orders_demand_timing",
        "orders",
        ["order_status", "order_demand_type", "requested_delivery_date", "created_at"],
        unique=False,
    )
    op.create_index("idx_orders_customer", "orders", ["customer_id"], unique=False)

    # 2. order_items
    op.create_table(
        "order_items",
        sa.Column("id", mysql.BIGINT(unsigned=True), autoincrement=True, nullable=False),
        sa.Column("order_id", mysql.BIGINT(unsigned=True), nullable=False),
        sa.Column("product_id", mysql.BIGINT(unsigned=True), nullable=False),
        sa.Column("uom_code", sa.String(length=32), server_default=sa.text("'unit'"), nullable=False),
        sa.Column("quantity", sa.Numeric(precision=14, scale=4), nullable=False),
        sa.Column(
            "fulfilled_quantity",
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
        sa.Column("base_uom_quantity", sa.Numeric(precision=14, scale=4), nullable=False),
        sa.Column(
            "base_uom_fulfilled_quantity",
            sa.Numeric(precision=14, scale=4),
            server_default=sa.text("0.0000"),
            nullable=False,
        ),
        sa.Column("unit_price", sa.Numeric(precision=10, scale=2), nullable=False),
        sa.Column("line_total", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.CheckConstraint("quantity > 0.0000", name="chk_oi_qty"),
        sa.CheckConstraint("fulfilled_quantity >= 0.0000 AND fulfilled_quantity <= quantity", name="chk_oi_fulfilled"),
        sa.CheckConstraint("base_uom_conversion_factor > 0.000000", name="chk_oi_uom_factor"),
        sa.CheckConstraint("base_uom_quantity > 0.0000", name="chk_oi_base_qty"),
        sa.CheckConstraint(
            "base_uom_fulfilled_quantity >= 0.0000 AND base_uom_fulfilled_quantity <= base_uom_quantity",
            name="chk_oi_base_fulfilled",
        ),
        sa.CheckConstraint(
            "(fulfilled_quantity = 0.0000) = (base_uom_fulfilled_quantity = 0.0000)",
            name="chk_oi_zero_fulfill_sync",
        ),
        sa.CheckConstraint(
            "(fulfilled_quantity = quantity) = (base_uom_fulfilled_quantity = base_uom_quantity)",
            name="chk_oi_full_fulfill_sync",
        ),
        sa.CheckConstraint("unit_price >= 0.00", name="chk_oi_price"),
        sa.CheckConstraint("line_total >= 0.00", name="chk_oi_total"),
        sa.ForeignKeyConstraint(["order_id"], ["orders.id"], name="fk_order_items_order", ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["product_id"], ["products.id"], name="fk_order_items_product", ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("order_id", "id", name="uq_oi_order_item"),
        sa.UniqueConstraint("order_id", "id", "product_id", name="uq_oi_order_item_prod"),
        mysql_charset="utf8mb4",
        mysql_collate="utf8mb4_unicode_ci",
        mysql_engine="InnoDB",
    )
    op.create_index("idx_oi_product", "order_items", ["product_id"], unique=False)

    # 3. order_fulfillments
    op.create_table(
        "order_fulfillments",
        sa.Column("id", mysql.BIGINT(unsigned=True), autoincrement=True, nullable=False),
        sa.Column("order_id", mysql.BIGINT(unsigned=True), nullable=False),
        sa.Column("fulfillment_number", sa.String(length=64), nullable=False),
        sa.Column("idempotency_key", sa.String(length=128), nullable=False),
        sa.Column(
            "fulfillment_status",
            FULFILLMENT_STATUS_ENUM,
            server_default=sa.text("'completed'"),
            nullable=False,
        ),
        sa.Column("selected_workspace", WORKSPACE_ENUM, nullable=True),
        sa.Column("action_source", ACTION_SOURCE_ENUM, server_default=sa.text("'UI'"), nullable=False),
        sa.Column("operator_ref", sa.String(length=64), nullable=True),
        sa.Column("notes", sa.String(length=255), nullable=True),
        sa.Column(
            "fulfilled_at",
            mysql.DATETIME(fsp=6),
            server_default=sa.text("CURRENT_TIMESTAMP(6)"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["order_id"], ["orders.id"], name="fk_fulfillments_order", ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("fulfillment_number", name="uq_fulfillments_number"),
        sa.UniqueConstraint("idempotency_key", name="uq_fulfillments_idempotency"),
        sa.UniqueConstraint("order_id", "id", name="uq_of_order_id"),
        mysql_charset="utf8mb4",
        mysql_collate="utf8mb4_unicode_ci",
        mysql_engine="InnoDB",
    )
    op.create_index("idx_fulfillments_order_time", "order_fulfillments", ["order_id", "fulfilled_at"], unique=False)

    # 4. order_fulfillment_items
    op.create_table(
        "order_fulfillment_items",
        sa.Column("id", mysql.BIGINT(unsigned=True), autoincrement=True, nullable=False),
        sa.Column("order_id", mysql.BIGINT(unsigned=True), nullable=False),
        sa.Column("order_fulfillment_id", mysql.BIGINT(unsigned=True), nullable=False),
        sa.Column("order_item_id", mysql.BIGINT(unsigned=True), nullable=False),
        sa.Column("quantity_fulfilled", sa.Numeric(precision=14, scale=4), nullable=False),
        sa.Column("base_uom_quantity_fulfilled", sa.Numeric(precision=14, scale=4), nullable=False),
        sa.CheckConstraint("quantity_fulfilled > 0.0000", name="chk_ofi_qty"),
        sa.CheckConstraint("base_uom_quantity_fulfilled > 0.0000", name="chk_ofi_base_qty"),
        sa.ForeignKeyConstraint(["order_id"], ["orders.id"], name="fk_ofi_order", ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["order_id", "order_fulfillment_id"],
            ["order_fulfillments.order_id", "order_fulfillments.id"],
            name="fk_ofi_fulfill_order",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["order_id", "order_item_id"],
            ["order_items.order_id", "order_items.id"],
            name="fk_ofi_item_order",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("order_fulfillment_id", "order_item_id", name="uq_ofi_batch_item"),
        sa.UniqueConstraint(
            "order_id", "order_fulfillment_id", "order_item_id", "id", name="uq_ofi_ship_link"
        ),
        mysql_charset="utf8mb4",
        mysql_collate="utf8mb4_unicode_ci",
        mysql_engine="InnoDB",
    )
    op.create_index("idx_ofi_order_item", "order_fulfillment_items", ["order_item_id"], unique=False)

    # 5. inventory_movements
    op.create_table(
        "inventory_movements",
        sa.Column("id", mysql.BIGINT(unsigned=True), autoincrement=True, nullable=False),
        sa.Column("product_id", mysql.BIGINT(unsigned=True), nullable=False),
        sa.Column("movement_type", MOVEMENT_TYPE_ENUM, nullable=False),
        sa.Column("quantity_delta", sa.Numeric(precision=14, scale=4), nullable=False),
        sa.Column("previous_quantity", sa.Numeric(precision=14, scale=4), nullable=False),
        sa.Column("resulting_quantity", sa.Numeric(precision=14, scale=4), nullable=False),
        sa.Column("reference_type", MOVEMENT_REF_TYPE_ENUM, nullable=False),
        sa.Column("reference_id", mysql.BIGINT(unsigned=True), nullable=True),
        sa.Column("reason", sa.String(length=255), nullable=True),
        sa.Column("selected_workspace", WORKSPACE_ENUM, nullable=True),
        sa.Column("action_source", ACTION_SOURCE_ENUM, server_default=sa.text("'UI'"), nullable=False),
        sa.Column("operator_ref", sa.String(length=64), nullable=True),
        sa.Column(
            "created_at",
            mysql.DATETIME(fsp=6),
            server_default=sa.text("CURRENT_TIMESTAMP(6)"),
            nullable=False,
        ),
        sa.CheckConstraint("quantity_delta <> 0.0000", name="chk_im_delta_nonzero"),
        sa.CheckConstraint("previous_quantity >= 0.0000", name="chk_im_prev_nonneg"),
        sa.CheckConstraint("resulting_quantity >= 0.0000", name="chk_im_res_nonneg"),
        sa.CheckConstraint("resulting_quantity = previous_quantity + quantity_delta", name="chk_im_math"),
        sa.CheckConstraint(
            "(movement_type NOT IN ('purchase_receipt', 'return_restock', 'fulfillment_reversal') "
            "OR quantity_delta > 0.0000) AND "
            "(movement_type NOT IN ('sale_fulfillment', 'damaged') OR quantity_delta < 0.0000)",
            name="chk_im_sign",
        ),
        sa.ForeignKeyConstraint(["product_id"], ["products.id"], name="fk_im_product", ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        mysql_charset="utf8mb4",
        mysql_collate="utf8mb4_unicode_ci",
        mysql_engine="InnoDB",
    )
    op.create_index("idx_im_product_time", "inventory_movements", ["product_id", "created_at"], unique=False)
    op.create_index("idx_im_type_time", "inventory_movements", ["movement_type", "created_at"], unique=False)
    op.create_index("idx_im_ref", "inventory_movements", ["reference_type", "reference_id"], unique=False)


def downgrade() -> None:
    op.drop_index("idx_im_ref", table_name="inventory_movements")
    op.drop_index("idx_im_type_time", table_name="inventory_movements")
    op.drop_constraint("fk_im_product", "inventory_movements", type_="foreignkey")
    op.drop_index("idx_im_product_time", table_name="inventory_movements")
    op.drop_table("inventory_movements")

    op.drop_index("idx_ofi_order_item", table_name="order_fulfillment_items")
    op.drop_table("order_fulfillment_items")

    op.drop_constraint("fk_fulfillments_order", "order_fulfillments", type_="foreignkey")
    op.drop_index("idx_fulfillments_order_time", table_name="order_fulfillments")
    op.drop_table("order_fulfillments")

    op.drop_constraint("fk_order_items_product", "order_items", type_="foreignkey")
    op.drop_index("idx_oi_product", table_name="order_items")
    op.drop_table("order_items")

    op.drop_constraint("fk_orders_customer", "orders", type_="foreignkey")
    op.drop_index("idx_orders_customer", table_name="orders")
    op.drop_index("idx_orders_demand_timing", table_name="orders")
    op.drop_index("idx_orders_status_date", table_name="orders")
    op.drop_table("orders")
