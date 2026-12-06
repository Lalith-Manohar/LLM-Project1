"""Create demo_users table and seed initial 4 demonstration workspace users.

Revision ID: 0008_demo_users
Revises: 0007_shipping
Create Date: 2026-12-06
"""

from alembic import op
import sqlalchemy as sa

revision = "0008_demo_users"
down_revision = "0007_shipping"
branch_labels = None
depends_on = None

ACCESS_ENUM = sa.Enum(
    "store_manager",
    "inventory_staff",
    "purchase_manager",
    "finance_staff",
    name="demo_user_access_enum",
)
WORKSPACE_ENUM = sa.Enum(
    "store_manager",
    "inventory_staff",
    "purchase_manager",
    "finance_staff",
    name="demo_user_workspace_enum",
)


def upgrade() -> None:
    op.create_table(
        "demo_users",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("user_key", sa.String(length=64), nullable=False),
        sa.Column("display_name", sa.String(length=120), nullable=False),
        sa.Column("access_level", ACCESS_ENUM, nullable=False),
        sa.Column("assigned_workspace", WORKSPACE_ENUM, nullable=False),
        sa.Column("is_active", sa.Boolean(), server_default=sa.text("1"), nullable=False),
        sa.Column("created_at", sa.DateTime(), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("updated_at", sa.DateTime(), server_default=sa.text("CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP"), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("user_key", name="uq_demo_users_user_key"),
    )

    demo_users_table = sa.table(
        "demo_users",
        sa.column("user_key", sa.String),
        sa.column("display_name", sa.String),
        sa.column("access_level", sa.String),
        sa.column("assigned_workspace", sa.String),
        sa.column("is_active", sa.Boolean),
    )
    op.bulk_insert(
        demo_users_table,
        [
            {
                "user_key": "demo_store_manager",
                "display_name": "Store Manager (Admin)",
                "access_level": "store_manager",
                "assigned_workspace": "store_manager",
                "is_active": True,
            },
            {
                "user_key": "demo_inventory_staff",
                "display_name": "Inventory Staff",
                "access_level": "inventory_staff",
                "assigned_workspace": "inventory_staff",
                "is_active": True,
            },
            {
                "user_key": "demo_purchase_manager",
                "display_name": "Purchase Manager",
                "access_level": "purchase_manager",
                "assigned_workspace": "purchase_manager",
                "is_active": True,
            },
            {
                "user_key": "demo_finance_staff",
                "display_name": "Finance Staff",
                "access_level": "finance_staff",
                "assigned_workspace": "finance_staff",
                "is_active": True,
            },
        ],
    )


def downgrade() -> None:
    op.drop_table("demo_users")
