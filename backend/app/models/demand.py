"""Demand quarantine and daily demand observation ORM models (M12, DDR-06) aligned with Schema v2.9."""

from datetime import date, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    Date,
    Enum,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import (
    ACTION_SOURCE_VALUES,
    DATETIME6,
    DEMAND_GRANULARITY_VALUES,
    QUARANTINE_SOURCE_TYPE_VALUES,
    QUARANTINE_STATUS_VALUES,
    SOURCE_ORIGIN_VALUES,
    UNSIGNED_BIGINT,
    Base,
    ProvenanceMixin,
)


class DemandQuarantine(ProvenanceMixin, Base):
    """Isolated malformed/unmapped demand records awaiting manual review."""

    __tablename__ = "demand_quarantine"
    __table_args__ = (
        CheckConstraint(
            "(quarantine_status = 'pending_review' AND resolved_at IS NULL) OR "
            "(quarantine_status IN ('resolved', 'rejected') AND resolved_at IS NOT NULL)",
            name="chk_dq_resolved_state",
        ),
        Index("idx_dq_status_time", "quarantine_status", "quarantined_at"),
        Index("idx_dq_source", "source_type", "source_reference"),
        {"mysql_engine": "InnoDB", "mysql_charset": "utf8mb4", "mysql_collate": "utf8mb4_unicode_ci"},
    )

    id: Mapped[int] = mapped_column(UNSIGNED_BIGINT, primary_key=True, autoincrement=True)
    source_type: Mapped[str] = mapped_column(
        Enum(*QUARANTINE_SOURCE_TYPE_VALUES, name="quarantine_source_type_enum", native_enum=True),
        nullable=False,
    )
    source_reference: Mapped[str] = mapped_column(String(128), nullable=False)
    product_id: Mapped[int | None] = mapped_column(
        UNSIGNED_BIGINT,
        ForeignKey("products.id", name="fk_dq_product", ondelete="RESTRICT"),
        nullable=True,
    )
    raw_payload: Mapped[Any] = mapped_column(JSON, nullable=False)
    failure_code: Mapped[str] = mapped_column(String(64), nullable=False)
    failure_reason: Mapped[str] = mapped_column(String(255), nullable=False)
    quarantine_status: Mapped[str] = mapped_column(
        Enum(*QUARANTINE_STATUS_VALUES, name="quarantine_status_enum", native_enum=True),
        nullable=False,
        server_default=text("'pending_review'"),
        default="pending_review",
    )
    resolution_notes: Mapped[str | None] = mapped_column(String(255), nullable=True)
    action_source: Mapped[str] = mapped_column(
        Enum(*ACTION_SOURCE_VALUES, name="action_source_enum", native_enum=True),
        nullable=False,
        server_default=text("'SYSTEM'"),
        default="SYSTEM",
    )
    quarantined_at: Mapped[datetime] = mapped_column(
        DATETIME6, nullable=False, server_default=text("CURRENT_TIMESTAMP(6)")
    )
    resolved_at: Mapped[datetime | None] = mapped_column(DATETIME6, nullable=True)


class DailyDemandObservation(Base):
    """Validated base-UoM daily/weekly demand observations (UCI vs operational)."""

    __tablename__ = "daily_demand_observations"
    __table_args__ = (
        UniqueConstraint(
            "product_id",
            "demand_date",
            "granularity",
            "source_origin",
            name="uq_ddo_sku_date_gran_src",
        ),
        CheckConstraint("recurring_base_uom_qty >= 0.0000", name="chk_ddo_rec_nonneg"),
        CheckConstraint("non_recurring_bulk_qty >= 0.0000", name="chk_ddo_bulk_nonneg"),
        CheckConstraint("adjusted_net_base_uom_qty >= 0.0000", name="chk_ddo_net_nonneg"),
        CheckConstraint("order_count >= 0", name="chk_ddo_orders_nonneg"),
        Index("idx_ddo_lookup", "product_id", "granularity", "source_origin", "demand_date"),
        Index("idx_ddo_censored", "is_censored_demand", "demand_date"),
        {"mysql_engine": "InnoDB", "mysql_charset": "utf8mb4", "mysql_collate": "utf8mb4_unicode_ci"},
    )

    id: Mapped[int] = mapped_column(UNSIGNED_BIGINT, primary_key=True, autoincrement=True)
    product_id: Mapped[int] = mapped_column(
        UNSIGNED_BIGINT,
        ForeignKey("products.id", name="fk_ddo_product", ondelete="RESTRICT"),
        nullable=False,
    )
    demand_date: Mapped[date] = mapped_column(Date, nullable=False)
    granularity: Mapped[str] = mapped_column(
        Enum(*DEMAND_GRANULARITY_VALUES, name="demand_granularity_enum", native_enum=True),
        nullable=False,
        server_default=text("'daily'"),
        default="daily",
    )
    source_origin: Mapped[str] = mapped_column(
        Enum(*SOURCE_ORIGIN_VALUES, name="source_origin_enum", native_enum=True), nullable=False
    )
    recurring_base_uom_qty: Mapped[Decimal] = mapped_column(
        Numeric(14, 4, asdecimal=True), nullable=False, server_default=text("0.0000"), default=Decimal("0.0000")
    )
    non_recurring_bulk_qty: Mapped[Decimal] = mapped_column(
        Numeric(14, 4, asdecimal=True), nullable=False, server_default=text("0.0000"), default=Decimal("0.0000")
    )
    adjusted_net_base_uom_qty: Mapped[Decimal] = mapped_column(
        Numeric(14, 4, asdecimal=True), nullable=False, server_default=text("0.0000"), default=Decimal("0.0000")
    )
    order_count: Mapped[int] = mapped_column(
        Integer, nullable=False, server_default=text("0"), default=0
    )
    is_censored_demand: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=text("0"), default=False
    )
    is_zero_padded: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=text("0"), default=False
    )
    aggregated_at: Mapped[datetime] = mapped_column(
        DATETIME6, nullable=False, server_default=text("CURRENT_TIMESTAMP(6)")
    )
