"""SQLAlchemy Declarative Base and shared MySQL 8.x schema constants/enums."""

from sqlalchemy import BigInteger, DateTime, Enum, String, text
from sqlalchemy.dialects.mysql import BIGINT, DATETIME
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

# Unsigned BIGINT & microsecond DATETIME(6) variants matching DATABASE_SCHEMA.md v2.9
UNSIGNED_BIGINT = BigInteger().with_variant(BIGINT(unsigned=True), "mysql")
DATETIME6 = DateTime(timezone=False).with_variant(DATETIME(fsp=6), "mysql")

WORKSPACE_VALUES = ("store_manager", "inventory_staff", "purchase_manager", "finance_staff")
ACTION_SOURCE_VALUES = ("UI", "API", "SYSTEM", "ML_ENGINE")
LIFECYCLE_STAGE_VALUES = ("Introduction", "Growth", "Maturity", "Decline", "Discontinued")
AUDIT_OUTCOME_VALUES = ("SUCCESS", "FAILURE", "REJECTED")
AUDIT_TIER_VALUES = ("TIER_1_FAIL_CLOSED", "TIER_2_OUTBOX_RESILIENT")
OUTBOX_STATUS_VALUES = ("pending", "retrying", "delivered", "dead_letter")
SETTING_VALUE_TYPE_VALUES = ("DECIMAL", "INTEGER", "STRING", "BOOLEAN", "JSON")
SETTING_DOMAIN_VALUES = ("finance", "lifecycle", "anomaly", "procurement", "inventory")
IDEMPOTENCY_STATUS_VALUES = ("completed",)
ORDER_STATUS_VALUES = ("draft", "pending", "confirmed", "partially_fulfilled", "fulfilled", "cancelled")
ORDER_DEMAND_TYPE_VALUES = ("recurring_replenishment", "one_time_bulk", "contract", "tender")
FULFILLMENT_STATUS_VALUES = ("completed", "reversed")
MOVEMENT_TYPE_VALUES = (
    "adjustment",
    "purchase_receipt",
    "sale_fulfillment",
    "fulfillment_reversal",
    "return_restock",
    "damaged",
)
MOVEMENT_REF_TYPE_VALUES = ("onboarding", "manual", "order", "order_fulfillment", "purchase_order", "return")
TRANSACTION_TYPE_VALUES = ("standard", "cancellation", "return", "exceptional")
SOURCE_ORIGIN_VALUES = ("uci_historical", "operational")
TRANSACTION_STATUS_VALUES = ("completed", "cancelled", "reversed")
PO_STATUS_VALUES = ("draft", "submitted", "approved", "rejected", "partially_received", "received", "cancelled")
PO_APPROVAL_TIER_VALUES = ("tier1_routine", "tier2_store_manager")
PO_DECISION_EVENT_VALUES = ("submitted", "escalated", "approved", "rejected", "invalidated", "cancelled")
QUARANTINE_SOURCE_TYPE_VALUES = ("order", "order_item", "return", "uom_lookup", "csv_import", "other")
QUARANTINE_STATUS_VALUES = ("pending_review", "resolved", "rejected")
DEMAND_GRANULARITY_VALUES = ("daily", "weekly")
MODEL_GENERATION_VALUES = ("production", "experimental", "macro_store_wide")
DRIFT_STATUS_VALUES = ("baseline", "healthy", "warning", "drift_detected", "not_evaluated")
FORECAST_STATUS_FLAG_VALUES = ("normal", "insufficient_history", "unseen_sku_fallback")
LIFECYCLE_TRIGGER_TYPE_VALUES = ("scheduled_evaluation", "manual_discontinued")
LIFECYCLE_CANDIDATE_STAGE_VALUES = ("Introduction", "Growth", "Maturity", "Decline")
ANOMALY_TYPE_VALUES = (
    "demand_spike",
    "demand_drop",
    "return_surge",
    "cancellation_surge",
    "rapid_depletion",
    "inventory_integrity",
    "procurement_variance",
)
ANOMALY_DETECTION_METHOD_VALUES = ("deterministic_rule", "statistical_zscore", "hybrid")
ANOMALY_SEVERITY_VALUES = ("LOW", "MEDIUM", "HIGH", "CRITICAL")
ALERT_SOURCE_MODULE_VALUES = (
    "inventory_control",
    "predictive_planner",
    "anomaly_detection",
    "lifecycle_intelligence",
    "procurement",
    "demand_forecasting",
    "system",
)
ALERT_SEVERITY_VALUES = ("INFO", "WARNING", "ELEVATED", "CRITICAL")
ALERT_STATUS_VALUES = ("active", "acknowledged", "resolved")
INVOICE_PAYMENT_STATUS_VALUES = (
    "unpaid",
    "partially_paid",
    "paid",
    "partially_credited",
    "fully_credited",
    "refunded",
)
PAYMENT_METHOD_VALUES = ("cash", "card_manual", "bank_transfer", "cheque", "other")
RETURN_STATUS_VALUES = ("requested", "approved", "completed", "rejected")
RETURN_CLASSIFICATION_VALUES = ("excess_stock", "defective", "damaged", "other")
RETURN_DISPOSITION_VALUES = ("restock", "damaged")
REFUND_STATUS_VALUES = ("pending", "reconciliation_required", "completed", "cancelled")
DEMAND_ADJUSTMENT_REASON_VALUES = (
    "excess_stock_return",
    "full_cancellation",
    "partial_open_cancellation",
)
SHIPPING_STATUS_VALUES = ("pending", "packed", "dispatched", "delivered", "cancelled")

WorkspaceEnum = Enum(*WORKSPACE_VALUES, name="selected_workspace_enum", native_enum=True)
ActionSourceEnum = Enum(*ACTION_SOURCE_VALUES, name="action_source_enum", native_enum=True)
LifecycleStageEnum = Enum(*LIFECYCLE_STAGE_VALUES, name="lifecycle_stage_enum", native_enum=True)
AuditOutcomeEnum = Enum(*AUDIT_OUTCOME_VALUES, name="audit_outcome_enum", native_enum=True)
AuditTierEnum = Enum(*AUDIT_TIER_VALUES, name="audit_tier_enum", native_enum=True)
OutboxStatusEnum = Enum(*OUTBOX_STATUS_VALUES, name="outbox_status_enum", native_enum=True)
SettingValueTypeEnum = Enum(*SETTING_VALUE_TYPE_VALUES, name="setting_value_type_enum", native_enum=True)
SettingDomainEnum = Enum(*SETTING_DOMAIN_VALUES, name="setting_domain_enum", native_enum=True)
IdempotencyStatusEnum = Enum(*IDEMPOTENCY_STATUS_VALUES, name="idempotency_status_enum", native_enum=True)


class Base(DeclarativeBase):
    """Root Declarative Base for NEXORA Phase 2+ relational models."""


class ProvenanceMixin:
    """Shared non-authenticated UI/API provenance columns (SYS-01 / DDR-10)."""

    selected_workspace: Mapped[str | None] = mapped_column(
        Enum(*WORKSPACE_VALUES, name="selected_workspace_enum", native_enum=True),
        nullable=True,
    )
    action_source: Mapped[str] = mapped_column(
        Enum(*ACTION_SOURCE_VALUES, name="action_source_enum", native_enum=True),
        nullable=False,
        server_default=text("'UI'"),
        default="UI",
    )
    operator_ref: Mapped[str | None] = mapped_column(String(64), nullable=True)
