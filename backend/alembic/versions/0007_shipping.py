"""Migration 0007: shipments, shipment_items, packing_slips, shipment_events.

Revision ID: 0007_shipping
Revises: 0006_finance_and_returns
Create Date: 2026-11-30
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import mysql

revision: str = "0007_shipping"
down_revision: Union[str, Sequence[str], None] = "0006_finance_and_returns"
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
SHIPPING_STATUS_ENUM = sa.Enum(
    "pending", "packed", "dispatched", "delivered", "cancelled", name="shipping_status_enum"
)


def upgrade() -> None:
    # 1. shipments
    op.create_table(
        "shipments",
        sa.Column("id", mysql.BIGINT(unsigned=True), autoincrement=True, nullable=False),
        sa.Column("shipment_number", sa.String(length=64), nullable=False),
        sa.Column("order_id", mysql.BIGINT(unsigned=True), nullable=False),
        sa.Column("order_fulfillment_id", mysql.BIGINT(unsigned=True), nullable=True),
        sa.Column("invoice_id", mysql.BIGINT(unsigned=True), nullable=True),
        sa.Column("shipping_address", sa.Text(), nullable=False),
        sa.Column(
            "delivery_method",
            sa.String(length=50),
            server_default=sa.text("'Standard Delivery'"),
            nullable=False,
        ),
        sa.Column("shipping_status", SHIPPING_STATUS_ENUM, server_default=sa.text("'pending'"), nullable=False),
        sa.Column("internal_tracking_ref", sa.String(length=100), nullable=True),
        sa.Column("selected_workspace", WORKSPACE_ENUM, nullable=True),
        sa.Column("action_source", ACTION_SOURCE_ENUM, server_default=sa.text("'UI'"), nullable=False),
        sa.Column("operator_ref", sa.String(length=64), nullable=True),
        sa.Column("created_at", sa.DateTime(), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column(
            "updated_at",
            sa.DateTime(),
            server_default=sa.text("CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["order_id"], ["orders.id"], name="fk_ship_order", ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["order_id", "order_fulfillment_id"],
            ["order_fulfillments.order_id", "order_fulfillments.id"],
            name="fk_ship_fulfill_order",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["invoice_id", "order_id"],
            ["invoices.id", "invoices.order_id"],
            name="fk_ship_inv_order",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("shipment_number", name="uq_shipments_number"),
        sa.UniqueConstraint("order_id", "id", name="uq_ship_order_id"),
        mysql_charset="utf8mb4",
        mysql_collate="utf8mb4_unicode_ci",
        mysql_engine="InnoDB",
    )
    op.create_index("idx_shipments_order_status", "shipments", ["order_id", "shipping_status"], unique=False)
    op.create_index("idx_shipments_fulfillment", "shipments", ["order_fulfillment_id"], unique=False)

    # 2. shipment_items
    op.create_table(
        "shipment_items",
        sa.Column("id", mysql.BIGINT(unsigned=True), autoincrement=True, nullable=False),
        sa.Column("order_id", mysql.BIGINT(unsigned=True), nullable=False),
        sa.Column("shipment_id", mysql.BIGINT(unsigned=True), nullable=False),
        sa.Column("order_item_id", mysql.BIGINT(unsigned=True), nullable=False),
        sa.Column("order_fulfillment_id", mysql.BIGINT(unsigned=True), nullable=True),
        sa.Column("order_fulfillment_item_id", mysql.BIGINT(unsigned=True), nullable=True),
        sa.Column("quantity", sa.Numeric(precision=14, scale=4), nullable=False),
        sa.Column("base_uom_quantity", sa.Numeric(precision=14, scale=4), nullable=False),
        sa.CheckConstraint(
            "(order_fulfillment_item_id IS NULL) = (order_fulfillment_id IS NULL)",
            name="chk_si_ofi_pair",
        ),
        sa.CheckConstraint("quantity > 0.0000", name="chk_si_qty"),
        sa.CheckConstraint("base_uom_quantity > 0.0000", name="chk_si_base_qty"),
        sa.ForeignKeyConstraint(["order_id"], ["orders.id"], name="fk_si_order", ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["order_id", "shipment_id"],
            ["shipments.order_id", "shipments.id"],
            name="fk_si_ship_order",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["order_id", "order_item_id"],
            ["order_items.order_id", "order_items.id"],
            name="fk_si_oi",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["order_id", "order_fulfillment_id", "order_item_id", "order_fulfillment_item_id"],
            [
                "order_fulfillment_items.order_id",
                "order_fulfillment_items.order_fulfillment_id",
                "order_fulfillment_items.order_item_id",
                "order_fulfillment_items.id",
            ],
            name="fk_si_ofi",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("shipment_id", "order_item_id", name="uq_ship_item_line"),
        mysql_charset="utf8mb4",
        mysql_collate="utf8mb4_unicode_ci",
        mysql_engine="InnoDB",
    )
    op.create_index("idx_si_order_item", "shipment_items", ["order_item_id"], unique=False)
    op.create_index("idx_si_ofi", "shipment_items", ["order_fulfillment_item_id"], unique=False)

    # 3. packing_slips
    op.create_table(
        "packing_slips",
        sa.Column("id", mysql.BIGINT(unsigned=True), autoincrement=True, nullable=False),
        sa.Column("shipment_id", mysql.BIGINT(unsigned=True), nullable=False),
        sa.Column("slip_number", sa.String(length=64), nullable=False),
        sa.Column("revision_no", sa.Integer(), server_default=sa.text("1"), nullable=False),
        sa.Column("selected_workspace", WORKSPACE_ENUM, nullable=True),
        sa.Column("action_source", ACTION_SOURCE_ENUM, server_default=sa.text("'UI'"), nullable=False),
        sa.Column("operator_ref", sa.String(length=64), nullable=True),
        sa.Column("generated_at", sa.DateTime(), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.CheckConstraint("revision_no >= 1", name="chk_ps_rev"),
        sa.ForeignKeyConstraint(["shipment_id"], ["shipments.id"], name="fk_ps_shipment", ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("slip_number", name="uq_ps_number"),
        sa.UniqueConstraint("shipment_id", "revision_no", name="uq_ps_ship_rev"),
        mysql_charset="utf8mb4",
        mysql_collate="utf8mb4_unicode_ci",
        mysql_engine="InnoDB",
    )

    # 4. shipment_events
    op.create_table(
        "shipment_events",
        sa.Column("id", mysql.BIGINT(unsigned=True), autoincrement=True, nullable=False),
        sa.Column("shipment_id", mysql.BIGINT(unsigned=True), nullable=False),
        sa.Column("status", SHIPPING_STATUS_ENUM, nullable=False),
        sa.Column("notes", sa.String(length=255), nullable=True),
        sa.Column("selected_workspace", WORKSPACE_ENUM, nullable=True),
        sa.Column("action_source", ACTION_SOURCE_ENUM, server_default=sa.text("'UI'"), nullable=False),
        sa.Column("operator_ref", sa.String(length=64), nullable=True),
        sa.Column(
            "event_at",
            mysql.DATETIME(fsp=6),
            server_default=sa.text("CURRENT_TIMESTAMP(6)"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["shipment_id"], ["shipments.id"], name="fk_se_shipment", ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        mysql_charset="utf8mb4",
        mysql_collate="utf8mb4_unicode_ci",
        mysql_engine="InnoDB",
    )
    op.create_index("idx_se_shipment_time", "shipment_events", ["shipment_id", "event_at"], unique=False)


def downgrade() -> None:
    op.drop_constraint("fk_se_shipment", "shipment_events", type_="foreignkey")
    op.drop_index("idx_se_shipment_time", table_name="shipment_events")
    op.drop_table("shipment_events")

    op.drop_table("packing_slips")

    op.drop_index("idx_si_ofi", table_name="shipment_items")
    op.drop_index("idx_si_order_item", table_name="shipment_items")
    op.drop_table("shipment_items")

    op.drop_index("idx_shipments_fulfillment", table_name="shipments")
    op.drop_index("idx_shipments_order_status", table_name="shipments")
    op.drop_table("shipments")
