"""Product lifecycle snapshot (v2.9) and hysteresis state (v2.10) ORM models (M08, DDR-08)."""

from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    Enum,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import (
    ACTION_SOURCE_VALUES,
    DATETIME6,
    LIFECYCLE_CANDIDATE_STAGE_VALUES,
    LIFECYCLE_STAGE_VALUES,
    LIFECYCLE_TRIGGER_TYPE_VALUES,
    UNSIGNED_BIGINT,
    Base,
    ProvenanceMixin,
)


class ProductLifecycleSnapshot(ProvenanceMixin, Base):
    """Append-only SKU lifecycle evaluation history (M08)."""

    __tablename__ = "product_lifecycle_snapshots"
    __table_args__ = (
        CheckConstraint("rolling_velocity >= 0.0000", name="chk_pls_vel"),
        CheckConstraint("order_frequency >= 0.0000", name="chk_pls_freq"),
        CheckConstraint("sku_age_days >= 0", name="chk_pls_age"),
        CheckConstraint("days_since_last_sale IS NULL OR days_since_last_sale >= 0", name="chk_pls_dormant_days"),
        CheckConstraint(
            "trigger_type <> 'scheduled_evaluation' OR lifecycle_stage <> 'Discontinued'",
            name="chk_pls_no_auto_discontinued",
        ),
        Index("idx_pls_product_eval", "product_id", "evaluated_at"),
        Index("idx_pls_stage_eval", "lifecycle_stage", "evaluated_at"),
        {"mysql_engine": "InnoDB", "mysql_charset": "utf8mb4", "mysql_collate": "utf8mb4_unicode_ci"},
    )

    id: Mapped[int] = mapped_column(UNSIGNED_BIGINT, primary_key=True, autoincrement=True)
    product_id: Mapped[int] = mapped_column(
        UNSIGNED_BIGINT,
        ForeignKey("products.id", name="fk_pls_product", ondelete="RESTRICT"),
        nullable=False,
    )
    lifecycle_stage: Mapped[str] = mapped_column(
        Enum(*LIFECYCLE_STAGE_VALUES, name="lifecycle_stage_enum", native_enum=True), nullable=False
    )
    previous_stage: Mapped[str | None] = mapped_column(
        Enum(*LIFECYCLE_STAGE_VALUES, name="lifecycle_stage_enum", native_enum=True), nullable=True
    )
    rolling_velocity: Mapped[Decimal] = mapped_column(Numeric(14, 4, asdecimal=True), nullable=False)
    order_frequency: Mapped[Decimal] = mapped_column(Numeric(10, 4, asdecimal=True), nullable=False)
    sku_age_days: Mapped[int] = mapped_column(Integer, nullable=False)
    days_since_last_sale: Mapped[int | None] = mapped_column(Integer, nullable=True)
    is_dormant_stock: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=text("0"), default=False
    )
    trigger_type: Mapped[str] = mapped_column(
        Enum(*LIFECYCLE_TRIGGER_TYPE_VALUES, name="lifecycle_trigger_type_enum", native_enum=True),
        nullable=False,
        server_default=text("'scheduled_evaluation'"),
        default="scheduled_evaluation",
    )
    applied_settings_snapshot: Mapped[Any | None] = mapped_column(JSON, nullable=True)
    action_source: Mapped[str] = mapped_column(
        Enum(*ACTION_SOURCE_VALUES, name="action_source_enum", native_enum=True),
        nullable=False,
        server_default=text("'SYSTEM'"),
        default="SYSTEM",
    )
    evaluated_at: Mapped[datetime] = mapped_column(
        DATETIME6, nullable=False, server_default=text("CURRENT_TIMESTAMP(6)")
    )


class ProductLifecycleState(Base):
    """Per-product lifecycle hysteresis state (v2.10; products.lifecycle_stage remains authoritative)."""

    __tablename__ = "product_lifecycle_state"
    __table_args__ = (
        UniqueConstraint("product_id", name="uq_pls_state_product"),
        CheckConstraint("consecutive_period_count >= 0", name="chk_pls_state_hysteresis_nonneg"),
        CheckConstraint("version >= 1", name="chk_pls_state_version_pos"),
        Index("idx_pls_pending_eval", "pending_candidate_stage", "last_evaluated_at"),
        {"mysql_engine": "InnoDB", "mysql_charset": "utf8mb4", "mysql_collate": "utf8mb4_unicode_ci"},
    )

    id: Mapped[int] = mapped_column(UNSIGNED_BIGINT, primary_key=True, autoincrement=True)
    product_id: Mapped[int] = mapped_column(
        UNSIGNED_BIGINT,
        ForeignKey("products.id", name="fk_pls_state_product", ondelete="RESTRICT"),
        nullable=False,
    )
    raw_candidate_stage: Mapped[str] = mapped_column(
        Enum(*LIFECYCLE_CANDIDATE_STAGE_VALUES, name="lifecycle_candidate_stage_enum", native_enum=True),
        nullable=False,
    )
    pending_candidate_stage: Mapped[str | None] = mapped_column(
        Enum(*LIFECYCLE_CANDIDATE_STAGE_VALUES, name="lifecycle_candidate_stage_enum", native_enum=True),
        nullable=True,
    )
    consecutive_period_count: Mapped[int] = mapped_column(
        Integer, nullable=False, server_default=text("0"), default=0
    )
    last_evaluated_at: Mapped[datetime | None] = mapped_column(DATETIME6, nullable=True)
    version: Mapped[int] = mapped_column(
        UNSIGNED_BIGINT, nullable=False, server_default=text("1"), default=1
    )
    created_at: Mapped[datetime] = mapped_column(
        DATETIME6, nullable=False, server_default=text("CURRENT_TIMESTAMP(6)")
    )
    updated_at: Mapped[datetime] = mapped_column(
        DATETIME6,
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP(6) ON UPDATE CURRENT_TIMESTAMP(6)"),
    )
