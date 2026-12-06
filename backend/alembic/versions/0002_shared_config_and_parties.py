"""Migration 0002: shared configuration, parties, and idempotency_records.

Revision ID: 0002_shared_config_and_parties
Revises: 0001_stage1_foundation
Create Date: 2026-11-30
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import mysql

revision: str = "0002_shared_config_and_parties"
down_revision: Union[str, Sequence[str], None] = "0001_stage1_foundation"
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
SETTING_VALUE_TYPE_ENUM = sa.Enum(
    "DECIMAL",
    "INTEGER",
    "STRING",
    "BOOLEAN",
    "JSON",
    name="setting_value_type_enum",
)
SETTING_DOMAIN_ENUM = sa.Enum(
    "finance",
    "lifecycle",
    "anomaly",
    "procurement",
    "inventory",
    name="setting_domain_enum",
)
IDEMPOTENCY_STATUS_ENUM = sa.Enum("completed", name="idempotency_status_enum")


def upgrade() -> None:
    # 1. operational_settings
    op.create_table(
        "operational_settings",
        sa.Column("id", mysql.BIGINT(unsigned=True), autoincrement=True, nullable=False),
        sa.Column("setting_key", sa.String(length=100), nullable=False),
        sa.Column("setting_value", sa.JSON(), nullable=False),
        sa.Column("default_value", sa.JSON(), nullable=False),
        sa.Column("min_bound", sa.Numeric(precision=14, scale=4), nullable=True),
        sa.Column("max_bound", sa.Numeric(precision=14, scale=4), nullable=True),
        sa.Column("value_type", SETTING_VALUE_TYPE_ENUM, nullable=False),
        sa.Column("domain", SETTING_DOMAIN_ENUM, nullable=False),
        sa.Column("description", sa.String(length=255), nullable=False),
        sa.Column("selected_workspace", WORKSPACE_ENUM, nullable=True),
        sa.Column("action_source", ACTION_SOURCE_ENUM, server_default=sa.text("'SYSTEM'"), nullable=False),
        sa.Column("operator_ref", sa.String(length=64), nullable=True),
        sa.Column(
            "updated_at",
            mysql.DATETIME(fsp=6),
            server_default=sa.text("CURRENT_TIMESTAMP(6) ON UPDATE CURRENT_TIMESTAMP(6)"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "min_bound IS NULL OR max_bound IS NULL OR min_bound <= max_bound",
            name="chk_op_settings_bounds",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("setting_key", name="uq_operational_settings_key"),
        mysql_charset="utf8mb4",
        mysql_collate="utf8mb4_unicode_ci",
        mysql_engine="InnoDB",
    )
    op.create_index("idx_op_settings_domain", "operational_settings", ["domain"], unique=False)

    # 2. suppliers
    op.create_table(
        "suppliers",
        sa.Column("id", mysql.BIGINT(unsigned=True), autoincrement=True, nullable=False),
        sa.Column("supplier_name", sa.String(length=150), nullable=False),
        sa.Column("contact_person", sa.String(length=100), nullable=True),
        sa.Column("email", sa.String(length=255), nullable=True),
        sa.Column("phone", sa.String(length=50), nullable=True),
        sa.Column("address", sa.Text(), nullable=True),
        sa.Column("lead_time_days", sa.Integer(), nullable=True),
        sa.Column("is_active", sa.Boolean(), server_default=sa.text("1"), nullable=False),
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
        sa.CheckConstraint(
            "lead_time_days IS NULL OR (lead_time_days BETWEEN 1 AND 365)",
            name="chk_suppliers_lt",
        ),
        sa.PrimaryKeyConstraint("id"),
        mysql_charset="utf8mb4",
        mysql_collate="utf8mb4_unicode_ci",
        mysql_engine="InnoDB",
    )
    op.create_index(
        "idx_suppliers_name_active",
        "suppliers",
        ["supplier_name", "is_active"],
        unique=False,
    )

    # 3. supplier_products (depends on suppliers, products)
    op.create_table(
        "supplier_products",
        sa.Column("id", mysql.BIGINT(unsigned=True), autoincrement=True, nullable=False),
        sa.Column("supplier_id", mysql.BIGINT(unsigned=True), nullable=False),
        sa.Column("product_id", mysql.BIGINT(unsigned=True), nullable=False),
        sa.Column("supplier_product_code", sa.String(length=64), nullable=True),
        sa.Column("purchase_price", sa.Numeric(precision=10, scale=2), nullable=False),
        sa.Column("currency_code", sa.CHAR(length=3), server_default=sa.text("'INR'"), nullable=False),
        sa.Column("lead_time_days", sa.Integer(), nullable=True),
        sa.Column(
            "minimum_order_quantity",
            sa.Numeric(precision=14, scale=4),
            server_default=sa.text("1.0000"),
            nullable=False,
        ),
        sa.Column("uom_code", sa.String(length=32), server_default=sa.text("'unit'"), nullable=False),
        sa.Column("is_preferred", sa.Boolean(), server_default=sa.text("0"), nullable=False),
        sa.Column("is_active", sa.Boolean(), server_default=sa.text("1"), nullable=False),
        sa.Column(
            "effective_from",
            mysql.DATETIME(fsp=6),
            server_default=sa.text("CURRENT_TIMESTAMP(6)"),
            nullable=False,
        ),
        sa.Column("effective_to", mysql.DATETIME(fsp=6), nullable=True),
        sa.Column(
            "active_supplier_id",
            mysql.BIGINT(unsigned=True),
            sa.Computed("IF(is_active = TRUE, supplier_id, NULL)", persisted=False),
            nullable=True,
        ),
        sa.Column(
            "active_product_id",
            mysql.BIGINT(unsigned=True),
            sa.Computed("IF(is_active = TRUE, product_id, NULL)", persisted=False),
            nullable=True,
        ),
        sa.Column(
            "active_preferred_product_id",
            mysql.BIGINT(unsigned=True),
            sa.Computed("IF(is_active = TRUE AND is_preferred = TRUE, product_id, NULL)", persisted=False),
            nullable=True,
        ),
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
        sa.CheckConstraint("purchase_price >= 0.00", name="chk_sp_price"),
        sa.CheckConstraint(
            "lead_time_days IS NULL OR (lead_time_days BETWEEN 1 AND 365)",
            name="chk_sp_lt",
        ),
        sa.CheckConstraint("minimum_order_quantity > 0.0000", name="chk_sp_moq"),
        sa.CheckConstraint("is_preferred = FALSE OR is_active = TRUE", name="chk_sp_pref_requires_active"),
        sa.CheckConstraint(
            "effective_to IS NULL OR effective_to >= effective_from",
            name="chk_sp_effective_window",
        ),
        sa.CheckConstraint(
            "is_active = TRUE OR effective_to IS NOT NULL",
            name="chk_sp_inactive_closed",
        ),
        sa.ForeignKeyConstraint(["supplier_id"], ["suppliers.id"], name="fk_sp_supplier", ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["product_id"], ["products.id"], name="fk_sp_product", ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("active_supplier_id", "active_product_id", name="uq_sp_one_active_pair"),
        sa.UniqueConstraint("active_preferred_product_id", name="uq_sp_one_active_preferred"),
        sa.UniqueConstraint("id", "supplier_id", "product_id", name="uq_sp_id_sup_prod"),
        mysql_charset="utf8mb4",
        mysql_collate="utf8mb4_unicode_ci",
        mysql_engine="InnoDB",
    )
    op.create_index(
        "idx_sp_product_history",
        "supplier_products",
        ["product_id", "supplier_id", "effective_from"],
        unique=False,
    )
    op.create_index(
        "idx_sp_supplier_active",
        "supplier_products",
        ["supplier_id", "is_active"],
        unique=False,
    )

    # 4. customers
    op.create_table(
        "customers",
        sa.Column("id", mysql.BIGINT(unsigned=True), autoincrement=True, nullable=False),
        sa.Column("uci_customer_ref", sa.String(length=64), nullable=True),
        sa.Column("customer_name", sa.String(length=150), nullable=False),
        sa.Column("phone", sa.String(length=50), nullable=True),
        sa.Column("email", sa.String(length=255), nullable=True),
        sa.Column("billing_address", sa.Text(), nullable=False),
        sa.Column("shipping_address", sa.Text(), nullable=True),
        sa.Column("city", sa.String(length=100), nullable=False),
        sa.Column("state", sa.String(length=100), nullable=True),
        sa.Column("postal_code", sa.String(length=20), nullable=False),
        sa.Column("country", sa.String(length=100), server_default=sa.text("'India'"), nullable=False),
        sa.Column("is_active", sa.Boolean(), server_default=sa.text("1"), nullable=False),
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
        sa.PrimaryKeyConstraint("id"),
        mysql_charset="utf8mb4",
        mysql_collate="utf8mb4_unicode_ci",
        mysql_engine="InnoDB",
    )
    op.create_index(
        "idx_customers_name_active",
        "customers",
        ["customer_name", "is_active"],
        unique=False,
    )
    op.create_index("idx_customers_uci_ref", "customers", ["uci_customer_ref"], unique=False)
    op.create_index("idx_customers_country", "customers", ["country"], unique=False)

    # 5. idempotency_records (v2.10)
    op.create_table(
        "idempotency_records",
        sa.Column("id", mysql.BIGINT(unsigned=True), autoincrement=True, nullable=False),
        sa.Column("module", sa.String(length=64), nullable=False),
        sa.Column("operation", sa.String(length=64), nullable=False),
        sa.Column("scope_key", sa.VARBINARY(length=128), nullable=False),
        sa.Column("idempotency_key", sa.VARBINARY(length=128), nullable=False),
        sa.Column("request_hash", sa.CHAR(length=64), nullable=False),
        sa.Column("status", IDEMPOTENCY_STATUS_ENUM, server_default=sa.text("'completed'"), nullable=False),
        sa.Column("http_status", mysql.SMALLINT(unsigned=True), nullable=False),
        sa.Column("response_headers", sa.JSON(), nullable=True),
        sa.Column("response_body", sa.JSON(), nullable=True),
        sa.Column("result_ref", sa.String(length=128), nullable=True),
        sa.Column("response_purged", sa.Boolean(), server_default=sa.text("0"), nullable=False),
        sa.Column("key_expires_at", mysql.DATETIME(fsp=6), nullable=True),
        sa.Column("response_expires_at", mysql.DATETIME(fsp=6), nullable=True),
        sa.Column(
            "created_at",
            mysql.DATETIME(fsp=6),
            server_default=sa.text("CURRENT_TIMESTAMP(6)"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            mysql.DATETIME(fsp=6),
            server_default=sa.text("CURRENT_TIMESTAMP(6) ON UPDATE CURRENT_TIMESTAMP(6)"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "LENGTH(scope_key) >= 1 AND LENGTH(idempotency_key) >= 1",
            name="chk_idem_nonempty_keys",
        ),
        sa.CheckConstraint(
            "(response_purged = FALSE) OR "
            "(response_purged = TRUE AND response_headers IS NULL "
            "AND response_body IS NULL AND result_ref IS NULL)",
            name="chk_idem_purge_state",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "module",
            "operation",
            "scope_key",
            "idempotency_key",
            name="uq_idem_scope_key",
        ),
        mysql_charset="utf8mb4",
        mysql_collate="utf8mb4_unicode_ci",
        mysql_engine="InnoDB",
    )
    op.create_index("idx_idem_key_expires", "idempotency_records", ["key_expires_at"], unique=False)
    op.create_index(
        "idx_idem_resp_purge",
        "idempotency_records",
        ["response_purged", "response_expires_at"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("idx_idem_resp_purge", table_name="idempotency_records")
    op.drop_index("idx_idem_key_expires", table_name="idempotency_records")
    op.drop_table("idempotency_records")

    op.drop_index("idx_customers_country", table_name="customers")
    op.drop_index("idx_customers_uci_ref", table_name="customers")
    op.drop_index("idx_customers_name_active", table_name="customers")
    op.drop_table("customers")

    op.drop_constraint("fk_sp_supplier", "supplier_products", type_="foreignkey")
    op.drop_index("idx_sp_supplier_active", table_name="supplier_products")
    op.drop_constraint("fk_sp_product", "supplier_products", type_="foreignkey")
    op.drop_index("idx_sp_product_history", table_name="supplier_products")
    op.drop_table("supplier_products")

    op.drop_index("idx_suppliers_name_active", table_name="suppliers")
    op.drop_table("suppliers")

    op.drop_index("idx_op_settings_domain", table_name="operational_settings")
    op.drop_table("operational_settings")
