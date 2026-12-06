"""Demo User ORM Model for Phase B Demonstration Workspace Authorization.

NOTE: Demonstration-level workspace authorization only — NOT real authentication,
passwords, JWT sessions, or security boundaries.
"""

from datetime import datetime
from sqlalchemy import BigInteger, Boolean, DateTime, Enum, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base

DEMO_WORKSPACE_VALUES = (
    "store_manager",
    "inventory_staff",
    "purchase_manager",
    "finance_staff",
)


class DemoUser(Base):
    """Persistent demo user mapped to a NEXORA workspace & access level."""

    __tablename__ = "demo_users"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    user_key: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    display_name: Mapped[str] = mapped_column(String(120), nullable=False)
    access_level: Mapped[str] = mapped_column(
        Enum(*DEMO_WORKSPACE_VALUES, name="demo_user_access_enum", native_enum=True),
        nullable=False,
    )
    assigned_workspace: Mapped[str] = mapped_column(
        Enum(*DEMO_WORKSPACE_VALUES, name="demo_user_workspace_enum", native_enum=True),
        nullable=False,
    )
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="1")
    created_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.current_timestamp()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime,
        nullable=False,
        server_default=func.current_timestamp(),
        onupdate=func.current_timestamp(),
    )
