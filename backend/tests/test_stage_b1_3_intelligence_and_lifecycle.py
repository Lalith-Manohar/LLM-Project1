"""Stage B1.3 unit, DDL compilation, Alembic 0005 accounting, and lifecycle hysteresis tests."""

from decimal import Decimal
import io
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy import create_engine, event, select, text
from sqlalchemy.dialects import mysql
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool
from sqlalchemy.schema import CreateTable

from app.models import (
    Alert,
    AnomalyEvent,
    Base,
    DailyDemandObservation,
    DemandQuarantine,
    Forecast,
    ModelRun,
    Product,
    ProductLifecycleSnapshot,
    ProductLifecycleState,
)
from app.services.lifecycle_state_service import (
    LifecycleAuthorizationError,
    lifecycle_state_service,
)

BACKEND_DIR = Path(__file__).resolve().parent.parent

MIG_0005_TABLES = (
    "model_runs",
    "forecasts",
    "demand_quarantine",
    "daily_demand_observations",
    "product_lifecycle_snapshots",
    "product_lifecycle_state",
    "anomaly_events",
    "alerts",
)


def _alembic_config(db_url: str = "mysql+pymysql://u:p@localhost:3306/nexora_test") -> Config:
    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
    cfg.set_main_option("sqlalchemy.url", db_url)
    return cfg


def _sqlite_lifecycle_session_factory() -> sessionmaker[Session]:
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
        future=True,
    )

    @event.listens_for(engine, "connect")
    def _do_connect(dbapi_connection, _connection_record):
        dbapi_connection.isolation_level = None

    @event.listens_for(engine, "begin")
    def _do_begin(conn):
        conn.exec_driver_sql("BEGIN")

    with engine.begin() as conn:
        conn.execute(
            text(
                """
                CREATE TABLE products (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    stock_code VARCHAR(50) NOT NULL UNIQUE,
                    description VARCHAR(255) NOT NULL,
                    category_id INTEGER,
                    base_uom VARCHAR(32) NOT NULL DEFAULT 'unit',
                    allow_fractional_qty BOOLEAN NOT NULL DEFAULT 0,
                    current_unit_price NUMERIC(10, 2) NOT NULL DEFAULT 0.00,
                    currency_code CHAR(3) NOT NULL DEFAULT 'INR',
                    lifecycle_stage VARCHAR(32) NOT NULL DEFAULT 'Introduction',
                    is_uci_baseline BOOLEAN NOT NULL DEFAULT 0,
                    is_active BOOLEAN NOT NULL DEFAULT 1,
                    selected_workspace VARCHAR(32),
                    action_source VARCHAR(16) NOT NULL DEFAULT 'UI',
                    operator_ref VARCHAR(64),
                    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
                )
                """
            )
        )
        conn.execute(
            text(
                """
                CREATE TABLE product_lifecycle_state (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    product_id INTEGER NOT NULL UNIQUE,
                    raw_candidate_stage VARCHAR(32) NOT NULL,
                    pending_candidate_stage VARCHAR(32),
                    consecutive_period_count INTEGER NOT NULL DEFAULT 0,
                    last_evaluated_at DATETIME,
                    version INTEGER NOT NULL DEFAULT 1,
                    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
                )
                """
            )
        )
        conn.execute(
            text(
                """
                CREATE TABLE product_lifecycle_snapshots (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    product_id INTEGER NOT NULL,
                    lifecycle_stage VARCHAR(32) NOT NULL,
                    previous_stage VARCHAR(32),
                    rolling_velocity NUMERIC(14, 4) NOT NULL,
                    order_frequency NUMERIC(10, 4) NOT NULL,
                    sku_age_days INTEGER NOT NULL,
                    days_since_last_sale INTEGER,
                    is_dormant_stock BOOLEAN NOT NULL DEFAULT 0,
                    trigger_type VARCHAR(32) NOT NULL DEFAULT 'scheduled_evaluation',
                    applied_settings_snapshot JSON,
                    selected_workspace VARCHAR(32),
                    action_source VARCHAR(16) NOT NULL DEFAULT 'SYSTEM',
                    operator_ref VARCHAR(64),
                    evaluated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
                )
                """
            )
        )
    return sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)


def test_alembic_0005_linear_chain_and_offline_upgrade_downgrade():
    cfg = _alembic_config()
    script = ScriptDirectory.from_config(cfg)
    assert script.get_revision("0005_intelligence_and_alerts") is not None

    walk = [(r.revision, r.down_revision) for r in script.walk_revisions()]
    for pair in (
        ("0005_intelligence_and_alerts", "0004_sales_and_procurement"),
        ("0004_sales_and_procurement", "0003_orders_and_movements"),
        ("0003_orders_and_movements", "0002_shared_config_and_parties"),
        ("0002_shared_config_and_parties", "0001_stage1_foundation"),
        ("0001_stage1_foundation", None),
    ):
        assert pair in walk

    buf_up = io.StringIO()
    cfg_up = _alembic_config()
    cfg_up.output_buffer = buf_up
    command.upgrade(cfg_up, "0004_sales_and_procurement:0005_intelligence_and_alerts", sql=True)
    sql_up = buf_up.getvalue()
    for tbl in MIG_0005_TABLES:
        assert f"CREATE TABLE {tbl}" in sql_up

    buf_dn = io.StringIO()
    cfg_dn = _alembic_config()
    cfg_dn.output_buffer = buf_dn
    command.downgrade(cfg_dn, "0005_intelligence_and_alerts:0004_sales_and_procurement", sql=True)
    sql_dn = buf_dn.getvalue()
    assert (
        sql_dn.index("DROP TABLE alerts")
        < sql_dn.index("DROP TABLE anomaly_events")
        < sql_dn.index("DROP TABLE product_lifecycle_state")
        < sql_dn.index("DROP TABLE product_lifecycle_snapshots")
        < sql_dn.index("DROP TABLE daily_demand_observations")
        < sql_dn.index("DROP TABLE demand_quarantine")
        < sql_dn.index("DROP TABLE forecasts")
        < sql_dn.index("DROP TABLE model_runs")
    )


def test_b1_3_exact_tables_fks_uniques_checks_indexes_and_mysql_ddl():
    assert set(MIG_0005_TABLES).issubset(Base.metadata.tables.keys())

    # No redundant current_stage on product_lifecycle_state
    assert "current_stage" not in ProductLifecycleState.__table__.columns

    # Exact 11 FKs (all ON DELETE RESTRICT)
    fks = [
        fk
        for tbl in MIG_0005_TABLES
        for fk in Base.metadata.tables[tbl].foreign_key_constraints
    ]
    assert len(fks) == 11
    assert {fk.name for fk in fks} == {
        "fk_fc_product",
        "fk_fc_model_run",
        "fk_fc_run_horizon",
        "fk_dq_product",
        "fk_ddo_product",
        "fk_pls_product",
        "fk_pls_state_product",
        "fk_ae_product",
        "fk_al_product",
        "fk_al_anomaly",
        "fk_al_po",
    }
    assert all(fk.ondelete == "RESTRICT" for fk in fks)

    # Exact 6 UniqueConstraints
    uqs = {
        c.name
        for tbl in MIG_0005_TABLES
        for c in Base.metadata.tables[tbl].constraints
        if c.__class__.__name__ == "UniqueConstraint"
    }
    assert uqs == {
        "uq_ddo_sku_date_gran_src",
        "uq_mr_one_active_prod_horizon",
        "uq_mr_id_horizon",
        "uq_fc_prod_run_date_horizon",
        "uq_pls_state_product",
        "uq_alerts_open_dedup",
    }

    # Exact 18 CheckConstraints
    chks = {
        c.name
        for tbl in MIG_0005_TABLES
        for c in Base.metadata.tables[tbl].constraints
        if c.__class__.__name__ == "CheckConstraint"
    }
    assert chks == {
        "chk_dq_resolved_state",
        "chk_ddo_rec_nonneg",
        "chk_ddo_bulk_nonneg",
        "chk_ddo_net_nonneg",
        "chk_ddo_orders_nonneg",
        "chk_mr_horizon",
        "chk_mr_dates",
        "chk_fc_horizon",
        "chk_fc_pred_nonneg",
        "chk_pls_vel",
        "chk_pls_freq",
        "chk_pls_age",
        "chk_pls_dormant_days",
        "chk_pls_no_auto_discontinued",
        "chk_pls_state_hysteresis_nonneg",
        "chk_pls_state_version_pos",
        "chk_alerts_ack_state",
        "chk_alerts_resolved_state",
    }

    # Exact 19 Explicit Indexes
    idxs = {
        ix.name
        for tbl in MIG_0005_TABLES
        for ix in Base.metadata.tables[tbl].indexes
    }
    assert idxs == {
        "idx_mr_gen_horizon_active",
        "idx_forecast_lookup",
        "idx_forecast_run",
        "idx_dq_status_time",
        "idx_dq_source",
        "idx_ddo_lookup",
        "idx_ddo_censored",
        "idx_pls_product_eval",
        "idx_pls_stage_eval",
        "idx_pls_pending_eval",
        "idx_ae_type_date",
        "idx_ae_product_date",
        "idx_ae_severity",
        "idx_ae_ref",
        "idx_alerts_status_sev",
        "idx_alerts_module_prod",
        "idx_alerts_dedup_history",
        "idx_alerts_po",
    }

    # Compile MySQL 8.x DDL for all 8 models
    for model_cls in (
        ModelRun,
        Forecast,
        DemandQuarantine,
        DailyDemandObservation,
        ProductLifecycleSnapshot,
        ProductLifecycleState,
        AnomalyEvent,
        Alert,
    ):
        ddl = str(CreateTable(model_cls.__table__).compile(dialect=mysql.dialect()))
        assert "ENGINE=InnoDB" in ddl
        assert "utf8mb4_unicode_ci" in ddl

    mr_ddl = str(CreateTable(ModelRun.__table__).compile(dialect=mysql.dialect()))
    assert "GENERATED ALWAYS AS (IF(model_generation = 'production' AND is_active = TRUE, horizon_days, NULL)) VIRTUAL" in mr_ddl
    al_ddl = str(CreateTable(Alert.__table__).compile(dialect=mysql.dialect()))
    assert "GENERATED ALWAYS AS (IF(alert_status IN ('active', 'acknowledged'), dedup_key, NULL)) VIRTUAL" in al_ddl


def test_lifecycle_hysteresis_discontinued_skip_rollback_and_reactivation_disabled():
    SessionLocal = _sqlite_lifecycle_session_factory()

    with SessionLocal() as s, s.begin():
        p = Product(stock_code="LC-01", description="Lifecycle Test", lifecycle_stage="Introduction")
        s.add(p)
        s.flush()
        pid = p.id

    # 1. Candidate differs from current ('Growth'): count = 1, not yet promoted (threshold=2)
    with SessionLocal() as s, s.begin():
        r1 = lifecycle_state_service.evaluate_product_lifecycle(
            s,
            product_id=pid,
            raw_candidate_stage="Growth",
            rolling_velocity=Decimal("3.5000"),
            order_frequency=Decimal("1.2000"),
            sku_age_days=20,
            hysteresis_threshold=2,
        )
        assert r1.authoritative_stage == "Introduction"
        assert not r1.promoted
        assert r1.consecutive_period_count == 1
        assert r1.pending_candidate_stage == "Growth"

    # 2. Candidate changes to 'Maturity': count resets to 1 for 'Maturity'
    with SessionLocal() as s, s.begin():
        r2 = lifecycle_state_service.evaluate_product_lifecycle(
            s,
            product_id=pid,
            raw_candidate_stage="Maturity",
            rolling_velocity=Decimal("4.0000"),
            order_frequency=Decimal("1.5000"),
            sku_age_days=27,
            hysteresis_threshold=2,
        )
        assert r2.authoritative_stage == "Introduction"
        assert not r2.promoted
        assert r2.consecutive_period_count == 1
        assert r2.pending_candidate_stage == "Maturity"

    # 3. Candidate matches current ('Introduction'): resets pending & count to 0
    with SessionLocal() as s, s.begin():
        r3 = lifecycle_state_service.evaluate_product_lifecycle(
            s,
            product_id=pid,
            raw_candidate_stage="Introduction",
            rolling_velocity=Decimal("1.0000"),
            order_frequency=Decimal("0.5000"),
            sku_age_days=34,
            hysteresis_threshold=2,
        )
        assert r3.authoritative_stage == "Introduction"
        assert r3.consecutive_period_count == 0
        assert r3.pending_candidate_stage is None

    # 4. Sustained 2 periods of 'Growth' -> promotes products.lifecycle_stage & inserts snapshot
    with SessionLocal() as s, s.begin():
        lifecycle_state_service.evaluate_product_lifecycle(
            s, product_id=pid, raw_candidate_stage="Growth",
            rolling_velocity=Decimal("5.0000"), order_frequency=Decimal("2.0000"),
            sku_age_days=41, hysteresis_threshold=2,
        )
    with SessionLocal() as s, s.begin():
        r5 = lifecycle_state_service.evaluate_product_lifecycle(
            s, product_id=pid, raw_candidate_stage="Growth",
            rolling_velocity=Decimal("5.5000"), order_frequency=Decimal("2.1000"),
            sku_age_days=48, hysteresis_threshold=2,
        )
        assert r5.promoted
        assert r5.authoritative_stage == "Growth"
        assert r5.consecutive_period_count == 0

    with SessionLocal() as s:
        prod = s.execute(select(Product).where(Product.id == pid)).scalar_one()
        assert prod.lifecycle_stage == "Growth"
        snaps = s.execute(select(ProductLifecycleSnapshot)).scalars().all()
        assert len(snaps) == 5

    # 5. Discontinued product is skipped; reactivation raises LifecycleAuthorizationError
    with SessionLocal() as s, s.begin():
        prod = s.execute(select(Product).where(Product.id == pid)).scalar_one()
        prod.lifecycle_stage = "Discontinued"

    with SessionLocal() as s, s.begin():
        r_disc = lifecycle_state_service.evaluate_product_lifecycle(
            s, product_id=pid, raw_candidate_stage="Growth",
            rolling_velocity=Decimal("9.0000"), order_frequency=Decimal("3.0000"),
            sku_age_days=60, hysteresis_threshold=2,
        )
        assert r_disc.skipped_discontinued
        assert r_disc.authoritative_stage == "Discontinued"

    with pytest.raises(LifecycleAuthorizationError):
        lifecycle_state_service.reactivate_discontinued_product(product_id=pid)


def test_b1_3_exact_check_expressions_and_ordered_indexes():
    expected_checks = {
        ("model_runs", "chk_mr_horizon"): "horizon_days IN (7, 15, 30, 90)",
        ("model_runs", "chk_mr_dates"): "training_end_date >= training_start_date",
        ("forecasts", "chk_fc_horizon"): "horizon_days IN (7, 15, 30, 90)",
        ("forecasts", "chk_fc_pred_nonneg"): "predicted_quantity >= 0.0000",
        ("demand_quarantine", "chk_dq_resolved_state"): (
            "(quarantine_status = 'pending_review' AND resolved_at IS NULL) "
            "OR (quarantine_status IN ('resolved', 'rejected') AND resolved_at IS NOT NULL)"
        ),
        ("daily_demand_observations", "chk_ddo_rec_nonneg"): "recurring_base_uom_qty >= 0.0000",
        ("daily_demand_observations", "chk_ddo_bulk_nonneg"): "non_recurring_bulk_qty >= 0.0000",
        ("daily_demand_observations", "chk_ddo_net_nonneg"): "adjusted_net_base_uom_qty >= 0.0000",
        ("daily_demand_observations", "chk_ddo_orders_nonneg"): "order_count >= 0",
        ("product_lifecycle_snapshots", "chk_pls_vel"): "rolling_velocity >= 0.0000",
        ("product_lifecycle_snapshots", "chk_pls_freq"): "order_frequency >= 0.0000",
        ("product_lifecycle_snapshots", "chk_pls_age"): "sku_age_days >= 0",
        ("product_lifecycle_snapshots", "chk_pls_dormant_days"): "days_since_last_sale IS NULL OR days_since_last_sale >= 0",
        ("product_lifecycle_snapshots", "chk_pls_no_auto_discontinued"): "trigger_type <> 'scheduled_evaluation' OR lifecycle_stage <> 'Discontinued'",
        ("product_lifecycle_state", "chk_pls_state_hysteresis_nonneg"): "consecutive_period_count >= 0",
        ("product_lifecycle_state", "chk_pls_state_version_pos"): "version >= 1",
        ("alerts", "chk_alerts_ack_state"): (
            "(alert_status = 'active' AND acknowledged_at IS NULL) "
            "OR (alert_status = 'acknowledged' AND acknowledged_at IS NOT NULL) "
            "OR (alert_status = 'resolved')"
        ),
        ("alerts", "chk_alerts_resolved_state"): (
            "(alert_status = 'resolved' AND resolved_at IS NOT NULL) "
            "OR (alert_status <> 'resolved' AND resolved_at IS NULL)"
        ),
    }

    actual_checks = {
        (tbl, c.name): str(c.sqltext)
        for tbl in MIG_0005_TABLES
        for c in Base.metadata.tables[tbl].constraints
        if c.__class__.__name__ == "CheckConstraint"
    }
    assert len(actual_checks) == 18
    assert set(actual_checks.keys()) == set(expected_checks.keys())
    for key, expected_expr in expected_checks.items():
        assert actual_checks[key] == expected_expr, f"CHECK mismatch for {key}"

    expected_indexes = {
        ("model_runs", "idx_mr_gen_horizon_active"): ("model_generation", "horizon_days", "is_active", "created_at"),
        ("forecasts", "idx_forecast_lookup"): ("product_id", "horizon_days", "forecast_date", "created_at"),
        ("forecasts", "idx_forecast_run"): ("model_run_id",),
        ("demand_quarantine", "idx_dq_status_time"): ("quarantine_status", "quarantined_at"),
        ("demand_quarantine", "idx_dq_source"): ("source_type", "source_reference"),
        ("daily_demand_observations", "idx_ddo_lookup"): ("product_id", "granularity", "source_origin", "demand_date"),
        ("daily_demand_observations", "idx_ddo_censored"): ("is_censored_demand", "demand_date"),
        ("product_lifecycle_snapshots", "idx_pls_product_eval"): ("product_id", "evaluated_at"),
        ("product_lifecycle_snapshots", "idx_pls_stage_eval"): ("lifecycle_stage", "evaluated_at"),
        ("product_lifecycle_state", "idx_pls_pending_eval"): ("pending_candidate_stage", "last_evaluated_at"),
        ("anomaly_events", "idx_ae_type_date"): ("anomaly_type", "detection_date"),
        ("anomaly_events", "idx_ae_product_date"): ("product_id", "anomaly_type", "detection_date"),
        ("anomaly_events", "idx_ae_severity"): ("severity", "detected_at"),
        ("anomaly_events", "idx_ae_ref"): ("reference_type", "reference_id"),
        ("alerts", "idx_alerts_status_sev"): ("alert_status", "severity", "created_at"),
        ("alerts", "idx_alerts_module_prod"): ("source_module", "product_id", "alert_status"),
        ("alerts", "idx_alerts_dedup_history"): ("dedup_key", "created_at"),
        ("alerts", "idx_alerts_po"): ("purchase_order_id",),
    }

    actual_indexes = {
        (tbl, ix.name): tuple(col.name for col in ix.columns)
        for tbl in MIG_0005_TABLES
        for ix in Base.metadata.tables[tbl].indexes
    }
    assert len(actual_indexes) == 18
    assert set(actual_indexes.keys()) == set(expected_indexes.keys())
    for key, expected_cols in expected_indexes.items():
        assert actual_indexes[key] == expected_cols, f"Index column-order mismatch for {key}"


def test_lifecycle_outer_transaction_rollback():
    SessionLocal = _sqlite_lifecycle_session_factory()

    with SessionLocal() as s, s.begin():
        p = Product(stock_code="LC-RB-01", description="Rollback Test", lifecycle_stage="Introduction")
        s.add(p)
        s.flush()
        pid = p.id

    with pytest.raises(RuntimeError, match="forced outer failure"):
        with SessionLocal() as s, s.begin():
            res = lifecycle_state_service.evaluate_product_lifecycle(
                s,
                product_id=pid,
                raw_candidate_stage="Growth",
                rolling_velocity=Decimal("4.2500"),
                order_frequency=Decimal("1.5000"),
                sku_age_days=15,
                hysteresis_threshold=1,
            )
            assert res.promoted
            raise RuntimeError("forced outer failure")

    with SessionLocal() as s:
        prod = s.execute(select(Product).where(Product.id == pid)).scalar_one()
        assert prod.lifecycle_stage == "Introduction"
        state = s.execute(select(ProductLifecycleState).where(ProductLifecycleState.product_id == pid)).scalar_one_or_none()
        assert state is None
        snaps = s.execute(select(ProductLifecycleSnapshot).where(ProductLifecycleSnapshot.product_id == pid)).scalars().all()
        assert snaps == []


def test_lifecycle_simulated_cas_mismatch_rowcount_zero():
    SessionLocal = _sqlite_lifecycle_session_factory()

    with SessionLocal() as s, s.begin():
        p = Product(stock_code="LC-CAS-01", description="CAS Test", lifecycle_stage="Introduction")
        s.add(p)
        s.flush()
        pid = p.id

    class _ZeroRowcountResult:
        rowcount = 0

    with pytest.raises(RuntimeError, match="version CAS mismatch"):
        with SessionLocal() as s, s.begin():
            orig_execute = s.execute

            def _wrapped_execute(stmt, *args, **kwargs):
                if getattr(stmt, "is_update", False):
                    return _ZeroRowcountResult()
                return orig_execute(stmt, *args, **kwargs)

            s.execute = _wrapped_execute  # type: ignore[method-assign]
            lifecycle_state_service.evaluate_product_lifecycle(
                s,
                product_id=pid,
                raw_candidate_stage="Growth",
                rolling_velocity=Decimal("3.0000"),
                order_frequency=Decimal("1.0000"),
                sku_age_days=12,
                hysteresis_threshold=2,
            )

    with SessionLocal() as s:
        prod = s.execute(select(Product).where(Product.id == pid)).scalar_one()
        assert prod.lifecycle_stage == "Introduction"
        state = s.execute(select(ProductLifecycleState).where(ProductLifecycleState.product_id == pid)).scalar_one_or_none()
        assert state is None
        snaps = s.execute(select(ProductLifecycleSnapshot).where(ProductLifecycleSnapshot.product_id == pid)).scalars().all()
        assert snaps == []
