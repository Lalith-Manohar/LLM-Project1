"""Centralized operational_settings ORM model aligned with Schema v2.9."""

from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    JSON,
    CheckConstraint,
    Enum,
    Index,
    Numeric,
    String,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import (
    ACTION_SOURCE_VALUES,
    DATETIME6,
    SETTING_DOMAIN_VALUES,
    SETTING_VALUE_TYPE_VALUES,
    UNSIGNED_BIGINT,
    Base,
    ProvenanceMixin,
)


class OperationalSetting(ProvenanceMixin, Base):
    """Runtime-configurable operational thresholds and bounds (Store Manager governed)."""

    __tablename__ = "operational_settings"
    __table_args__ = (
        UniqueConstraint("setting_key", name="uq_operational_settings_key"),
        CheckConstraint(
            "min_bound IS NULL OR max_bound IS NULL OR min_bound <= max_bound",
            name="chk_op_settings_bounds",
        ),
        Index("idx_op_settings_domain", "domain"),
        {
            "mysql_engine": "InnoDB",
            "mysql_charset": "utf8mb4",
            "mysql_collate": "utf8mb4_unicode_ci",
        },
    )

    id: Mapped[int] = mapped_column(UNSIGNED_BIGINT, primary_key=True, autoincrement=True)
    setting_key: Mapped[str] = mapped_column(String(100), nullable=False)
    setting_value: Mapped[Any] = mapped_column(JSON, nullable=False)
    default_value: Mapped[Any] = mapped_column(JSON, nullable=False)
    min_bound: Mapped[Decimal | None] = mapped_column(Numeric(14, 4, asdecimal=True), nullable=True)
    max_bound: Mapped[Decimal | None] = mapped_column(Numeric(14, 4, asdecimal=True), nullable=True)
    value_type: Mapped[str] = mapped_column(
        Enum(*SETTING_VALUE_TYPE_VALUES, name="setting_value_type_enum", native_enum=True),
        nullable=False,
    )
    domain: Mapped[str] = mapped_column(
        Enum(*SETTING_DOMAIN_VALUES, name="setting_domain_enum", native_enum=True),
        nullable=False,
    )
    description: Mapped[str] = mapped_column(String(255), nullable=False)
    action_source: Mapped[str] = mapped_column(
        Enum(*ACTION_SOURCE_VALUES, name="action_source_enum", native_enum=True),
        nullable=False,
        server_default=text("'SYSTEM'"),
        default="SYSTEM",
    )
    updated_at: Mapped[datetime] = mapped_column(
        DATETIME6,
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP(6) ON UPDATE CURRENT_TIMESTAMP(6)"),
    )
