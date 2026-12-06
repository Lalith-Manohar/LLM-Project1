"""Migration 0005: intelligence, forecasting, demand, lifecycle state, anomalies, and alerts.

Revision ID: 0005_intelligence_and_alerts
Revises: 0004_sales_and_procurement
Create Date: 2026-11-30
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import mysql

revision: str = "0005_intelligence_and_alerts"
down_revision: Union[str, Sequence[str], None] = "0004_sales_and_procurement"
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
LIFECYCLE_STAGE_ENUM = sa.Enum(
    "Introduction",
    "Growth",
    "Maturity",
    "Decline",
    "Discontinued",
    name="lifecycle_stage_enum",
)
LIFECYCLE_CANDIDATE_STAGE_ENUM = sa.Enum(
    "Introduction",
    "Growth",
    "Maturity",
    "Decline",
    name="lifecycle_candidate_stage_enum",
)
LIFECYCLE_TRIGGER_TYPE_ENUM = sa.Enum(
    "scheduled_evaluation",
    "manual_discontinued",
    name="lifecycle_trigger_type_enum",
)
QUARANTINE_SOURCE_TYPE_ENUM = sa.Enum(
    "order", "order_item", "return", "uom_lookup", "csv_import", "other",
    name="quarantine_source_type_enum",
)
QUARANTINE_STATUS_ENUM = sa.Enum(
    "pending_review", "resolved", "rejected", name="quarantine_status_enum"
)
DEMAND_GRANULARITY_ENUM = sa.Enum("daily", "weekly", name="demand_granularity_enum")
SOURCE_ORIGIN_ENUM = sa.Enum("uci_historical", "operational", name="source_origin_enum")
MODEL_GENERATION_ENUM = sa.Enum(
    "production", "experimental", "macro_store_wide", name="model_generation_enum"
)
DRIFT_STATUS_ENUM = sa.Enum(
    "baseline", "healthy", "warning", "drift_detected", "not_evaluated", name="drift_status_enum"
)
FORECAST_STATUS_FLAG_ENUM = sa.Enum(
    "normal", "insufficient_history", "unseen_sku_fallback", name="forecast_status_flag_enum"
)
ANOMALY_TYPE_ENUM = sa.Enum(
    "demand_spike",
    "demand_drop",
    "return_surge",
    "cancellation_surge",
    "rapid_depletion",
    "inventory_integrity",
    "procurement_variance",
    name="anomaly_type_enum",
)
ANOMALY_DETECTION_METHOD_ENUM = sa.Enum(
    "deterministic_rule", "statistical_zscore", "hybrid", name="anomaly_detection_method_enum"
)
ANOMALY_SEVERITY_ENUM = sa.Enum("LOW", "MEDIUM", "HIGH", "CRITICAL", name="anomaly_severity_enum")
ALERT_SOURCE_MODULE_ENUM = sa.Enum(
    "inventory_control",
    "predictive_planner",
    "anomaly_detection",
    "lifecycle_intelligence",
    "procurement",
    "demand_forecasting",
    "system",
    name="alert_source_module_enum",
)
ALERT_SEVERITY_ENUM = sa.Enum("INFO", "WARNING", "ELEVATED", "CRITICAL", name="alert_severity_enum")
ALERT_STATUS_ENUM = sa.Enum("active", "acknowledged", "resolved", name="alert_status_enum")


def upgrade() -> None:
    # 1. model_runs
    op.create_table(
        "model_runs",
        sa.Column("id", mysql.BIGINT(unsigned=True), autoincrement=True, nullable=False),
        sa.Column("model_name", sa.String(length=100), nullable=False),
        sa.Column("model_version", sa.String(length=50), nullable=False),
        sa.Column("model_generation", MODEL_GENERATION_ENUM, nullable=False),
        sa.Column("horizon_days", sa.Integer(), nullable=False),
        sa.Column(
            "feature_contract_version",
            sa.String(length=50),
            server_default=sa.text("'phase1_10col'"),
            nullable=False,
        ),
        sa.Column("training_start_date", sa.Date(), nullable=False),
        sa.Column("training_end_date", sa.Date(), nullable=False),
        sa.Column("evaluation_metrics", sa.JSON(), nullable=False),
        sa.Column("drift_status", DRIFT_STATUS_ENUM, server_default=sa.text("'not_evaluated'"), nullable=False),
        sa.Column("drift_metrics", sa.JSON(), nullable=True),
        sa.Column("artifact_path", sa.String(length=255), nullable=True),
        sa.Column("is_active", sa.Boolean(), server_default=sa.text("0"), nullable=False),
        sa.Column(
            "active_prod_horizon_days",
            sa.Integer(),
            sa.Computed("IF(model_generation = 'production' AND is_active = TRUE, horizon_days, NULL)", persisted=False),
            nullable=True,
        ),
        sa.Column("action_source", ACTION_SOURCE_ENUM, server_default=sa.text("'ML_ENGINE'"), nullable=False),
        sa.Column("created_at", sa.DateTime(), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.CheckConstraint("horizon_days IN (7, 15, 30, 90)", name="chk_mr_horizon"),
        sa.CheckConstraint("training_end_date >= training_start_date", name="chk_mr_dates"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("active_prod_horizon_days", name="uq_mr_one_active_prod_horizon"),
        sa.UniqueConstraint("id", "horizon_days", name="uq_mr_id_horizon"),
        mysql_charset="utf8mb4",
        mysql_collate="utf8mb4_unicode_ci",
        mysql_engine="InnoDB",
    )
    op.create_index(
        "idx_mr_gen_horizon_active",
        "model_runs",
        ["model_generation", "horizon_days", "is_active", "created_at"],
        unique=False,
    )

    # 2. forecasts
    op.create_table(
        "forecasts",
        sa.Column("id", mysql.BIGINT(unsigned=True), autoincrement=True, nullable=False),
        sa.Column("product_id", mysql.BIGINT(unsigned=True), nullable=False),
        sa.Column("model_run_id", mysql.BIGINT(unsigned=True), nullable=False),
        sa.Column("forecast_date", sa.Date(), nullable=False),
        sa.Column("horizon_days", sa.Integer(), nullable=False),
        sa.Column("predicted_quantity", sa.Numeric(precision=14, scale=4), nullable=False),
        sa.Column("status_flag", FORECAST_STATUS_FLAG_ENUM, server_default=sa.text("'normal'"), nullable=False),
        sa.Column("selected_workspace", WORKSPACE_ENUM, nullable=True),
        sa.Column("action_source", ACTION_SOURCE_ENUM, server_default=sa.text("'API'"), nullable=False),
        sa.Column("operator_ref", sa.String(length=64), nullable=True),
        sa.Column("created_at", sa.DateTime(), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.CheckConstraint("horizon_days IN (7, 15, 30, 90)", name="chk_fc_horizon"),
        sa.CheckConstraint("predicted_quantity >= 0.0000", name="chk_fc_pred_nonneg"),
        sa.ForeignKeyConstraint(["product_id"], ["products.id"], name="fk_fc_product", ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["model_run_id"], ["model_runs.id"], name="fk_fc_model_run", ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["model_run_id", "horizon_days"],
            ["model_runs.id", "model_runs.horizon_days"],
            name="fk_fc_run_horizon",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "product_id", "model_run_id", "forecast_date", "horizon_days", name="uq_fc_prod_run_date_horizon"
        ),
        mysql_charset="utf8mb4",
        mysql_collate="utf8mb4_unicode_ci",
        mysql_engine="InnoDB",
    )
    op.create_index(
        "idx_forecast_lookup",
        "forecasts",
        ["product_id", "horizon_days", "forecast_date", "created_at"],
        unique=False,
    )
    op.create_index("idx_forecast_run", "forecasts", ["model_run_id"], unique=False)

    # 3. demand_quarantine
    op.create_table(
        "demand_quarantine",
        sa.Column("id", mysql.BIGINT(unsigned=True), autoincrement=True, nullable=False),
        sa.Column("source_type", QUARANTINE_SOURCE_TYPE_ENUM, nullable=False),
        sa.Column("source_reference", sa.String(length=128), nullable=False),
        sa.Column("product_id", mysql.BIGINT(unsigned=True), nullable=True),
        sa.Column("raw_payload", sa.JSON(), nullable=False),
        sa.Column("failure_code", sa.String(length=64), nullable=False),
        sa.Column("failure_reason", sa.String(length=255), nullable=False),
        sa.Column(
            "quarantine_status", QUARANTINE_STATUS_ENUM, server_default=sa.text("'pending_review'"), nullable=False
        ),
        sa.Column("resolution_notes", sa.String(length=255), nullable=True),
        sa.Column("selected_workspace", WORKSPACE_ENUM, nullable=True),
        sa.Column("action_source", ACTION_SOURCE_ENUM, server_default=sa.text("'SYSTEM'"), nullable=False),
        sa.Column("operator_ref", sa.String(length=64), nullable=True),
        sa.Column(
            "quarantined_at",
            mysql.DATETIME(fsp=6),
            server_default=sa.text("CURRENT_TIMESTAMP(6)"),
            nullable=False,
        ),
        sa.Column("resolved_at", mysql.DATETIME(fsp=6), nullable=True),
        sa.CheckConstraint(
            "(quarantine_status = 'pending_review' AND resolved_at IS NULL) OR "
            "(quarantine_status IN ('resolved', 'rejected') AND resolved_at IS NOT NULL)",
            name="chk_dq_resolved_state",
        ),
        sa.ForeignKeyConstraint(["product_id"], ["products.id"], name="fk_dq_product", ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        mysql_charset="utf8mb4",
        mysql_collate="utf8mb4_unicode_ci",
        mysql_engine="InnoDB",
    )
    op.create_index("idx_dq_status_time", "demand_quarantine", ["quarantine_status", "quarantined_at"], unique=False)
    op.create_index("idx_dq_source", "demand_quarantine", ["source_type", "source_reference"], unique=False)

    # 4. daily_demand_observations
    op.create_table(
        "daily_demand_observations",
        sa.Column("id", mysql.BIGINT(unsigned=True), autoincrement=True, nullable=False),
        sa.Column("product_id", mysql.BIGINT(unsigned=True), nullable=False),
        sa.Column("demand_date", sa.Date(), nullable=False),
        sa.Column("granularity", DEMAND_GRANULARITY_ENUM, server_default=sa.text("'daily'"), nullable=False),
        sa.Column("source_origin", SOURCE_ORIGIN_ENUM, nullable=False),
        sa.Column(
            "recurring_base_uom_qty",
            sa.Numeric(precision=14, scale=4),
            server_default=sa.text("0.0000"),
            nullable=False,
        ),
        sa.Column(
            "non_recurring_bulk_qty",
            sa.Numeric(precision=14, scale=4),
            server_default=sa.text("0.0000"),
            nullable=False,
        ),
        sa.Column(
            "adjusted_net_base_uom_qty",
            sa.Numeric(precision=14, scale=4),
            server_default=sa.text("0.0000"),
            nullable=False,
        ),
        sa.Column("order_count", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("is_censored_demand", sa.Boolean(), server_default=sa.text("0"), nullable=False),
        sa.Column("is_zero_padded", sa.Boolean(), server_default=sa.text("0"), nullable=False),
        sa.Column(
            "aggregated_at",
            mysql.DATETIME(fsp=6),
            server_default=sa.text("CURRENT_TIMESTAMP(6)"),
            nullable=False,
        ),
        sa.CheckConstraint("recurring_base_uom_qty >= 0.0000", name="chk_ddo_rec_nonneg"),
        sa.CheckConstraint("non_recurring_bulk_qty >= 0.0000", name="chk_ddo_bulk_nonneg"),
        sa.CheckConstraint("adjusted_net_base_uom_qty >= 0.0000", name="chk_ddo_net_nonneg"),
        sa.CheckConstraint("order_count >= 0", name="chk_ddo_orders_nonneg"),
        sa.ForeignKeyConstraint(["product_id"], ["products.id"], name="fk_ddo_product", ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "product_id", "demand_date", "granularity", "source_origin", name="uq_ddo_sku_date_gran_src"
        ),
        mysql_charset="utf8mb4",
        mysql_collate="utf8mb4_unicode_ci",
        mysql_engine="InnoDB",
    )
    op.create_index(
        "idx_ddo_lookup",
        "daily_demand_observations",
        ["product_id", "granularity", "source_origin", "demand_date"],
        unique=False,
    )
    op.create_index("idx_ddo_censored", "daily_demand_observations", ["is_censored_demand", "demand_date"], unique=False)

    # 5. product_lifecycle_snapshots
    op.create_table(
        "product_lifecycle_snapshots",
        sa.Column("id", mysql.BIGINT(unsigned=True), autoincrement=True, nullable=False),
        sa.Column("product_id", mysql.BIGINT(unsigned=True), nullable=False),
        sa.Column("lifecycle_stage", LIFECYCLE_STAGE_ENUM, nullable=False),
        sa.Column("previous_stage", LIFECYCLE_STAGE_ENUM, nullable=True),
        sa.Column("rolling_velocity", sa.Numeric(precision=14, scale=4), nullable=False),
        sa.Column("order_frequency", sa.Numeric(precision=10, scale=4), nullable=False),
        sa.Column("sku_age_days", sa.Integer(), nullable=False),
        sa.Column("days_since_last_sale", sa.Integer(), nullable=True),
        sa.Column("is_dormant_stock", sa.Boolean(), server_default=sa.text("0"), nullable=False),
        sa.Column(
            "trigger_type",
            LIFECYCLE_TRIGGER_TYPE_ENUM,
            server_default=sa.text("'scheduled_evaluation'"),
            nullable=False,
        ),
        sa.Column("applied_settings_snapshot", sa.JSON(), nullable=True),
        sa.Column("selected_workspace", WORKSPACE_ENUM, nullable=True),
        sa.Column("action_source", ACTION_SOURCE_ENUM, server_default=sa.text("'SYSTEM'"), nullable=False),
        sa.Column("operator_ref", sa.String(length=64), nullable=True),
        sa.Column(
            "evaluated_at",
            mysql.DATETIME(fsp=6),
            server_default=sa.text("CURRENT_TIMESTAMP(6)"),
            nullable=False,
        ),
        sa.CheckConstraint("rolling_velocity >= 0.0000", name="chk_pls_vel"),
        sa.CheckConstraint("order_frequency >= 0.0000", name="chk_pls_freq"),
        sa.CheckConstraint("sku_age_days >= 0", name="chk_pls_age"),
        sa.CheckConstraint("days_since_last_sale IS NULL OR days_since_last_sale >= 0", name="chk_pls_dormant_days"),
        sa.CheckConstraint(
            "trigger_type <> 'scheduled_evaluation' OR lifecycle_stage <> 'Discontinued'",
            name="chk_pls_no_auto_discontinued",
        ),
        sa.ForeignKeyConstraint(["product_id"], ["products.id"], name="fk_pls_product", ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        mysql_charset="utf8mb4",
        mysql_collate="utf8mb4_unicode_ci",
        mysql_engine="InnoDB",
    )
    op.create_index("idx_pls_product_eval", "product_lifecycle_snapshots", ["product_id", "evaluated_at"], unique=False)
    op.create_index("idx_pls_stage_eval", "product_lifecycle_snapshots", ["lifecycle_stage", "evaluated_at"], unique=False)

    # 6. product_lifecycle_state (v2.10; products.lifecycle_stage remains sole authoritative stage)
    op.create_table(
        "product_lifecycle_state",
        sa.Column("id", mysql.BIGINT(unsigned=True), autoincrement=True, nullable=False),
        sa.Column("product_id", mysql.BIGINT(unsigned=True), nullable=False),
        sa.Column("raw_candidate_stage", LIFECYCLE_CANDIDATE_STAGE_ENUM, nullable=False),
        sa.Column("pending_candidate_stage", LIFECYCLE_CANDIDATE_STAGE_ENUM, nullable=True),
        sa.Column("consecutive_period_count", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("last_evaluated_at", mysql.DATETIME(fsp=6), nullable=True),
        sa.Column("version", mysql.BIGINT(unsigned=True), server_default=sa.text("1"), nullable=False),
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
        sa.CheckConstraint("consecutive_period_count >= 0", name="chk_pls_state_hysteresis_nonneg"),
        sa.CheckConstraint("version >= 1", name="chk_pls_state_version_pos"),
        sa.ForeignKeyConstraint(["product_id"], ["products.id"], name="fk_pls_state_product", ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("product_id", name="uq_pls_state_product"),
        mysql_charset="utf8mb4",
        mysql_collate="utf8mb4_unicode_ci",
        mysql_engine="InnoDB",
    )
    op.create_index(
        "idx_pls_pending_eval",
        "product_lifecycle_state",
        ["pending_candidate_stage", "last_evaluated_at"],
        unique=False,
    )

    # 7. anomaly_events
    op.create_table(
        "anomaly_events",
        sa.Column("id", mysql.BIGINT(unsigned=True), autoincrement=True, nullable=False),
        sa.Column("product_id", mysql.BIGINT(unsigned=True), nullable=True),
        sa.Column("reference_type", sa.String(length=64), nullable=True),
        sa.Column("reference_id", mysql.BIGINT(unsigned=True), nullable=True),
        sa.Column("anomaly_type", ANOMALY_TYPE_ENUM, nullable=False),
        sa.Column("detection_method", ANOMALY_DETECTION_METHOD_ENUM, nullable=False),
        sa.Column("severity", ANOMALY_SEVERITY_ENUM, nullable=False),
        sa.Column("detection_date", sa.Date(), nullable=False),
        sa.Column("observed_value", sa.Numeric(precision=14, scale=4), nullable=False),
        sa.Column("expected_baseline", sa.Numeric(precision=14, scale=4), nullable=True),
        sa.Column("deviation_score", sa.Numeric(precision=8, scale=4), nullable=True),
        sa.Column("is_censored_context", sa.Boolean(), server_default=sa.text("0"), nullable=False),
        sa.Column("details", sa.JSON(), nullable=False),
        sa.Column("applied_thresholds_snapshot", sa.JSON(), nullable=True),
        sa.Column("action_source", ACTION_SOURCE_ENUM, server_default=sa.text("'SYSTEM'"), nullable=False),
        sa.Column(
            "detected_at",
            mysql.DATETIME(fsp=6),
            server_default=sa.text("CURRENT_TIMESTAMP(6)"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["product_id"], ["products.id"], name="fk_ae_product", ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        mysql_charset="utf8mb4",
        mysql_collate="utf8mb4_unicode_ci",
        mysql_engine="InnoDB",
    )
    op.create_index("idx_ae_type_date", "anomaly_events", ["anomaly_type", "detection_date"], unique=False)
    op.create_index(
        "idx_ae_product_date", "anomaly_events", ["product_id", "anomaly_type", "detection_date"], unique=False
    )
    op.create_index("idx_ae_severity", "anomaly_events", ["severity", "detected_at"], unique=False)
    op.create_index("idx_ae_ref", "anomaly_events", ["reference_type", "reference_id"], unique=False)

    # 8. alerts
    op.create_table(
        "alerts",
        sa.Column("id", mysql.BIGINT(unsigned=True), autoincrement=True, nullable=False),
        sa.Column("product_id", mysql.BIGINT(unsigned=True), nullable=True),
        sa.Column("anomaly_event_id", mysql.BIGINT(unsigned=True), nullable=True),
        sa.Column("purchase_order_id", mysql.BIGINT(unsigned=True), nullable=True),
        sa.Column("source_module", ALERT_SOURCE_MODULE_ENUM, nullable=False),
        sa.Column("alert_type", sa.String(length=64), nullable=False),
        sa.Column("severity", ALERT_SEVERITY_ENUM, nullable=False),
        sa.Column("dedup_key", sa.String(length=160), nullable=True),
        sa.Column("title", sa.String(length=150), nullable=False),
        sa.Column("message", sa.Text(), nullable=False),
        sa.Column("alert_status", ALERT_STATUS_ENUM, server_default=sa.text("'active'"), nullable=False),
        sa.Column(
            "active_dedup_key",
            sa.String(length=160),
            sa.Computed("IF(alert_status IN ('active', 'acknowledged'), dedup_key, NULL)", persisted=False),
            nullable=True,
        ),
        sa.Column("created_source", ACTION_SOURCE_ENUM, server_default=sa.text("'SYSTEM'"), nullable=False),
        sa.Column("acknowledged_workspace", WORKSPACE_ENUM, nullable=True),
        sa.Column("acknowledged_operator_ref", sa.String(length=64), nullable=True),
        sa.Column("resolved_workspace", WORKSPACE_ENUM, nullable=True),
        sa.Column("resolved_operator_ref", sa.String(length=64), nullable=True),
        sa.Column("acknowledged_at", mysql.DATETIME(fsp=6), nullable=True),
        sa.Column("resolved_at", mysql.DATETIME(fsp=6), nullable=True),
        sa.Column(
            "created_at",
            mysql.DATETIME(fsp=6),
            server_default=sa.text("CURRENT_TIMESTAMP(6)"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "(alert_status = 'active' AND acknowledged_at IS NULL) OR "
            "(alert_status = 'acknowledged' AND acknowledged_at IS NOT NULL) OR "
            "(alert_status = 'resolved')",
            name="chk_alerts_ack_state",
        ),
        sa.CheckConstraint(
            "(alert_status = 'resolved' AND resolved_at IS NOT NULL) OR "
            "(alert_status <> 'resolved' AND resolved_at IS NULL)",
            name="chk_alerts_resolved_state",
        ),
        sa.ForeignKeyConstraint(["product_id"], ["products.id"], name="fk_al_product", ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["anomaly_event_id"], ["anomaly_events.id"], name="fk_al_anomaly", ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["purchase_order_id"], ["purchase_orders.id"], name="fk_al_po", ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("active_dedup_key", name="uq_alerts_open_dedup"),
        mysql_charset="utf8mb4",
        mysql_collate="utf8mb4_unicode_ci",
        mysql_engine="InnoDB",
    )
    op.create_index("idx_alerts_status_sev", "alerts", ["alert_status", "severity", "created_at"], unique=False)
    op.create_index("idx_alerts_module_prod", "alerts", ["source_module", "product_id", "alert_status"], unique=False)
    op.create_index("idx_alerts_dedup_history", "alerts", ["dedup_key", "created_at"], unique=False)
    op.create_index("idx_alerts_po", "alerts", ["purchase_order_id"], unique=False)


def downgrade() -> None:
    op.drop_constraint("fk_al_po", "alerts", type_="foreignkey")
    op.drop_index("idx_alerts_po", table_name="alerts")
    op.drop_index("idx_alerts_dedup_history", table_name="alerts")
    op.drop_index("idx_alerts_module_prod", table_name="alerts")
    op.drop_index("idx_alerts_status_sev", table_name="alerts")
    op.drop_table("alerts")

    op.drop_index("idx_ae_ref", table_name="anomaly_events")
    op.drop_index("idx_ae_severity", table_name="anomaly_events")
    op.drop_constraint("fk_ae_product", "anomaly_events", type_="foreignkey")
    op.drop_index("idx_ae_product_date", table_name="anomaly_events")
    op.drop_index("idx_ae_type_date", table_name="anomaly_events")
    op.drop_table("anomaly_events")

    op.drop_index("idx_pls_pending_eval", table_name="product_lifecycle_state")
    op.drop_table("product_lifecycle_state")

    op.drop_index("idx_pls_stage_eval", table_name="product_lifecycle_snapshots")
    op.drop_constraint("fk_pls_product", "product_lifecycle_snapshots", type_="foreignkey")
    op.drop_index("idx_pls_product_eval", table_name="product_lifecycle_snapshots")
    op.drop_table("product_lifecycle_snapshots")

    op.drop_index("idx_ddo_censored", table_name="daily_demand_observations")
    op.drop_index("idx_ddo_lookup", table_name="daily_demand_observations")
    op.drop_table("daily_demand_observations")

    op.drop_index("idx_dq_source", table_name="demand_quarantine")
    op.drop_index("idx_dq_status_time", table_name="demand_quarantine")
    op.drop_table("demand_quarantine")

    op.drop_constraint("fk_fc_model_run", "forecasts", type_="foreignkey")
    op.drop_index("idx_forecast_run", table_name="forecasts")
    op.drop_index("idx_forecast_lookup", table_name="forecasts")
    op.drop_table("forecasts")

    op.drop_index("idx_mr_gen_horizon_active", table_name="model_runs")
    op.drop_table("model_runs")
