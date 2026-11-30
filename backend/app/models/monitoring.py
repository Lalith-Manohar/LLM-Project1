"""Anomaly event (M15) and smart alert (SYS-03, DDR-08) ORM models aligned with Schema v2.9."""

from datetime import date, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    Computed,
    Date,
    Enum,
    ForeignKey,
    Index,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import (
    ACTION_SOURCE_VALUES,
    ALERT_SEVERITY_VALUES,
    ALERT_SOURCE_MODULE_VALUES,
    ALERT_STATUS_VALUES,
    ANOMALY_DETECTION_METHOD_VALUES,
    ANOMALY_SEVERITY_VALUES,
    ANOMALY_TYPE_VALUES,
    DATETIME6,
    UNSIGNED_BIGINT,
    WORKSPACE_VALUES,
    Base,
)


class AnomalyEvent(Base):
    """Statistical & rule-based anomaly events (M15)."""

    __tablename__ = "anomaly_events"
    __table_args__ = (
        Index("idx_ae_type_date", "anomaly_type", "detection_date"),
        Index("idx_ae_product_date", "product_id", "anomaly_type", "detection_date"),
        Index("idx_ae_severity", "severity", "detected_at"),
        Index("idx_ae_ref", "reference_type", "reference_id"),
        {"mysql_engine": "InnoDB", "mysql_charset": "utf8mb4", "mysql_collate": "utf8mb4_unicode_ci"},
    )

    id: Mapped[int] = mapped_column(UNSIGNED_BIGINT, primary_key=True, autoincrement=True)
    product_id: Mapped[int | None] = mapped_column(
        UNSIGNED_BIGINT,
        ForeignKey("products.id", name="fk_ae_product", ondelete="RESTRICT"),
        nullable=True,
    )
    reference_type: Mapped[str | None] = mapped_column(String(64), nullable=True)
    reference_id: Mapped[int | None] = mapped_column(UNSIGNED_BIGINT, nullable=True)
    anomaly_type: Mapped[str] = mapped_column(
        Enum(*ANOMALY_TYPE_VALUES, name="anomaly_type_enum", native_enum=True), nullable=False
    )
    detection_method: Mapped[str] = mapped_column(
        Enum(*ANOMALY_DETECTION_METHOD_VALUES, name="anomaly_detection_method_enum", native_enum=True),
        nullable=False,
    )
    severity: Mapped[str] = mapped_column(
        Enum(*ANOMALY_SEVERITY_VALUES, name="anomaly_severity_enum", native_enum=True), nullable=False
    )
    detection_date: Mapped[date] = mapped_column(Date, nullable=False)
    observed_value: Mapped[Decimal] = mapped_column(Numeric(14, 4, asdecimal=True), nullable=False)
    expected_baseline: Mapped[Decimal | None] = mapped_column(
        Numeric(14, 4, asdecimal=True), nullable=True
    )
    deviation_score: Mapped[Decimal | None] = mapped_column(Numeric(8, 4, asdecimal=True), nullable=True)
    is_censored_context: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=text("0"), default=False
    )
    details: Mapped[Any] = mapped_column(JSON, nullable=False)
    applied_thresholds_snapshot: Mapped[Any | None] = mapped_column(JSON, nullable=True)
    action_source: Mapped[str] = mapped_column(
        Enum(*ACTION_SOURCE_VALUES, name="action_source_enum", native_enum=True),
        nullable=False,
        server_default=text("'SYSTEM'"),
        default="SYSTEM",
    )
    detected_at: Mapped[datetime] = mapped_column(
        DATETIME6, nullable=False, server_default=text("CURRENT_TIMESTAMP(6)")
    )


class Alert(Base):
    """Unified smart alert hub with unresolved duplicate suppression (SYS-03, DDR-08)."""

    __tablename__ = "alerts"
    __table_args__ = (
        UniqueConstraint("active_dedup_key", name="uq_alerts_open_dedup"),
        CheckConstraint(
            "(alert_status = 'active' AND acknowledged_at IS NULL) OR "
            "(alert_status = 'acknowledged' AND acknowledged_at IS NOT NULL) OR "
            "(alert_status = 'resolved')",
            name="chk_alerts_ack_state",
        ),
        CheckConstraint(
            "(alert_status = 'resolved' AND resolved_at IS NOT NULL) OR "
            "(alert_status <> 'resolved' AND resolved_at IS NULL)",
            name="chk_alerts_resolved_state",
        ),
        Index("idx_alerts_status_sev", "alert_status", "severity", "created_at"),
        Index("idx_alerts_module_prod", "source_module", "product_id", "alert_status"),
        Index("idx_alerts_dedup_history", "dedup_key", "created_at"),
        Index("idx_alerts_po", "purchase_order_id"),
        {"mysql_engine": "InnoDB", "mysql_charset": "utf8mb4", "mysql_collate": "utf8mb4_unicode_ci"},
    )

    id: Mapped[int] = mapped_column(UNSIGNED_BIGINT, primary_key=True, autoincrement=True)
    product_id: Mapped[int | None] = mapped_column(
        UNSIGNED_BIGINT,
        ForeignKey("products.id", name="fk_al_product", ondelete="RESTRICT"),
        nullable=True,
    )
    anomaly_event_id: Mapped[int | None] = mapped_column(
        UNSIGNED_BIGINT,
        ForeignKey("anomaly_events.id", name="fk_al_anomaly", ondelete="RESTRICT"),
        nullable=True,
    )
    purchase_order_id: Mapped[int | None] = mapped_column(
        UNSIGNED_BIGINT,
        ForeignKey("purchase_orders.id", name="fk_al_po", ondelete="RESTRICT"),
        nullable=True,
    )
    source_module: Mapped[str] = mapped_column(
        Enum(*ALERT_SOURCE_MODULE_VALUES, name="alert_source_module_enum", native_enum=True),
        nullable=False,
    )
    alert_type: Mapped[str] = mapped_column(String(64), nullable=False)
    severity: Mapped[str] = mapped_column(
        Enum(*ALERT_SEVERITY_VALUES, name="alert_severity_enum", native_enum=True), nullable=False
    )
    dedup_key: Mapped[str | None] = mapped_column(String(160), nullable=True)
    title: Mapped[str] = mapped_column(String(150), nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    alert_status: Mapped[str] = mapped_column(
        Enum(*ALERT_STATUS_VALUES, name="alert_status_enum", native_enum=True),
        nullable=False,
        server_default=text("'active'"),
        default="active",
    )
    active_dedup_key: Mapped[str | None] = mapped_column(
        String(160),
        Computed("IF(alert_status IN ('active', 'acknowledged'), dedup_key, NULL)", persisted=False),
        nullable=True,
    )
    created_source: Mapped[str] = mapped_column(
        Enum(*ACTION_SOURCE_VALUES, name="action_source_enum", native_enum=True),
        nullable=False,
        server_default=text("'SYSTEM'"),
        default="SYSTEM",
    )
    acknowledged_workspace: Mapped[str | None] = mapped_column(
        Enum(*WORKSPACE_VALUES, name="selected_workspace_enum", native_enum=True), nullable=True
    )
    acknowledged_operator_ref: Mapped[str | None] = mapped_column(String(64), nullable=True)
    resolved_workspace: Mapped[str | None] = mapped_column(
        Enum(*WORKSPACE_VALUES, name="selected_workspace_enum", native_enum=True), nullable=True
    )
    resolved_operator_ref: Mapped[str | None] = mapped_column(String(64), nullable=True)
    acknowledged_at: Mapped[datetime | None] = mapped_column(DATETIME6, nullable=True)
    resolved_at: Mapped[datetime | None] = mapped_column(DATETIME6, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DATETIME6, nullable=False, server_default=text("CURRENT_TIMESTAMP(6)")
    )
