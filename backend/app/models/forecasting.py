"""ML model run registry and forecast ORM models (M12, M14) aligned with Schema v2.9."""

from datetime import date, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    Computed,
    Date,
    DateTime,
    Enum,
    ForeignKey,
    ForeignKeyConstraint,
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
    DRIFT_STATUS_VALUES,
    FORECAST_STATUS_FLAG_VALUES,
    MODEL_GENERATION_VALUES,
    UNSIGNED_BIGINT,
    Base,
    ProvenanceMixin,
)


class ModelRun(Base):
    """ML training run & active production horizon registry (M12)."""

    __tablename__ = "model_runs"
    __table_args__ = (
        UniqueConstraint("active_prod_horizon_days", name="uq_mr_one_active_prod_horizon"),
        UniqueConstraint("id", "horizon_days", name="uq_mr_id_horizon"),
        CheckConstraint("horizon_days IN (7, 15, 30, 90)", name="chk_mr_horizon"),
        CheckConstraint("training_end_date >= training_start_date", name="chk_mr_dates"),
        Index("idx_mr_gen_horizon_active", "model_generation", "horizon_days", "is_active", "created_at"),
        {"mysql_engine": "InnoDB", "mysql_charset": "utf8mb4", "mysql_collate": "utf8mb4_unicode_ci"},
    )

    id: Mapped[int] = mapped_column(UNSIGNED_BIGINT, primary_key=True, autoincrement=True)
    model_name: Mapped[str] = mapped_column(String(100), nullable=False)
    model_version: Mapped[str] = mapped_column(String(50), nullable=False)
    model_generation: Mapped[str] = mapped_column(
        Enum(*MODEL_GENERATION_VALUES, name="model_generation_enum", native_enum=True), nullable=False
    )
    horizon_days: Mapped[int] = mapped_column(Integer, nullable=False)
    feature_contract_version: Mapped[str] = mapped_column(
        String(50), nullable=False, server_default=text("'phase1_10col'"), default="phase1_10col"
    )
    training_start_date: Mapped[date] = mapped_column(Date, nullable=False)
    training_end_date: Mapped[date] = mapped_column(Date, nullable=False)
    evaluation_metrics: Mapped[Any] = mapped_column(JSON, nullable=False)
    drift_status: Mapped[str] = mapped_column(
        Enum(*DRIFT_STATUS_VALUES, name="drift_status_enum", native_enum=True),
        nullable=False,
        server_default=text("'not_evaluated'"),
        default="not_evaluated",
    )
    drift_metrics: Mapped[Any | None] = mapped_column(JSON, nullable=True)
    artifact_path: Mapped[str | None] = mapped_column(String(255), nullable=True)
    is_active: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=text("0"), default=False
    )
    active_prod_horizon_days: Mapped[int | None] = mapped_column(
        Integer,
        Computed("IF(model_generation = 'production' AND is_active = TRUE, horizon_days, NULL)", persisted=False),
        nullable=True,
    )
    action_source: Mapped[str] = mapped_column(
        Enum(*ACTION_SOURCE_VALUES, name="action_source_enum", native_enum=True),
        nullable=False,
        server_default=text("'ML_ENGINE'"),
        default="ML_ENGINE",
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=False), nullable=False, server_default=text("CURRENT_TIMESTAMP")
    )


class Forecast(ProvenanceMixin, Base):
    """Persisted SKU demand forecast bound to (model_run_id, horizon_days)."""

    __tablename__ = "forecasts"
    __table_args__ = (
        UniqueConstraint(
            "product_id",
            "model_run_id",
            "forecast_date",
            "horizon_days",
            name="uq_fc_prod_run_date_horizon",
        ),
        ForeignKeyConstraint(
            ["model_run_id", "horizon_days"],
            ["model_runs.id", "model_runs.horizon_days"],
            name="fk_fc_run_horizon",
            ondelete="RESTRICT",
        ),
        CheckConstraint("horizon_days IN (7, 15, 30, 90)", name="chk_fc_horizon"),
        CheckConstraint("predicted_quantity >= 0.0000", name="chk_fc_pred_nonneg"),
        Index("idx_forecast_lookup", "product_id", "horizon_days", "forecast_date", "created_at"),
        Index("idx_forecast_run", "model_run_id"),
        {"mysql_engine": "InnoDB", "mysql_charset": "utf8mb4", "mysql_collate": "utf8mb4_unicode_ci"},
    )

    id: Mapped[int] = mapped_column(UNSIGNED_BIGINT, primary_key=True, autoincrement=True)
    product_id: Mapped[int] = mapped_column(
        UNSIGNED_BIGINT,
        ForeignKey("products.id", name="fk_fc_product", ondelete="RESTRICT"),
        nullable=False,
    )
    model_run_id: Mapped[int] = mapped_column(
        UNSIGNED_BIGINT,
        ForeignKey("model_runs.id", name="fk_fc_model_run", ondelete="RESTRICT"),
        nullable=False,
    )
    forecast_date: Mapped[date] = mapped_column(Date, nullable=False)
    horizon_days: Mapped[int] = mapped_column(Integer, nullable=False)
    predicted_quantity: Mapped[Decimal] = mapped_column(Numeric(14, 4, asdecimal=True), nullable=False)
    status_flag: Mapped[str] = mapped_column(
        Enum(*FORECAST_STATUS_FLAG_VALUES, name="forecast_status_flag_enum", native_enum=True),
        nullable=False,
        server_default=text("'normal'"),
        default="normal",
    )
    action_source: Mapped[str] = mapped_column(
        Enum(*ACTION_SOURCE_VALUES, name="action_source_enum", native_enum=True),
        nullable=False,
        server_default=text("'API'"),
        default="API",
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=False), nullable=False, server_default=text("CURRENT_TIMESTAMP")
    )
