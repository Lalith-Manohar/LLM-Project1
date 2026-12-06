"""Focused backend tests for NEXORA M12 Stage 2A (B2B Aggregation, Quarantine, History, Retraining & Drift)."""

from __future__ import annotations

from collections.abc import Generator
from datetime import date, datetime, timedelta
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, text
from sqlalchemy.orm import Session, sessionmaker

from app.db.session import get_db
from app.main import app
from app.models.customer import Customer
from app.models.demand import DailyDemandObservation, DemandQuarantine
from app.models.forecasting import Forecast, ModelRun
from app.models.order import Order, OrderItem
from app.models.product import Product
from app.models.returns import DemandAdjustment
from app.services.m12_b2b_service import _retrain_lock
from tests.demo_user_helpers import LegacyAuthorizedTestClient
from tests.test_sys04_reports import sys04_session_factory  # noqa: F401
from tests.test_m15_anomalies import m15_session_factory  # noqa: F401
from tests.test_m13_price_revenue import m13_session_factory  # noqa: F401
from tests.test_m17_finance import m17_session_factory  # noqa: F401
from tests.test_m09_inventory_read import m09_session_factory  # noqa: F401
from tests.test_stage2b_product_management import sqlite_session_factory  # noqa: F401


@pytest.fixture
def m12_session_factory(sys04_session_factory: sessionmaker) -> sessionmaker:  # noqa: F811
    with sys04_session_factory() as db:
        db.execute(text("DROP TABLE IF EXISTS model_runs"))
        db.execute(
            text(
                """
                CREATE TABLE model_runs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    model_name VARCHAR(100) NOT NULL,
                    model_version VARCHAR(50) NOT NULL,
                    model_generation VARCHAR(24) NOT NULL,
                    horizon_days INTEGER NOT NULL,
                    feature_contract_version VARCHAR(50) NOT NULL DEFAULT 'phase1_10col',
                    training_start_date DATE NOT NULL,
                    training_end_date DATE NOT NULL,
                    evaluation_metrics JSON NOT NULL,
                    drift_status VARCHAR(24) NOT NULL DEFAULT 'not_evaluated',
                    drift_metrics JSON,
                    artifact_path VARCHAR(255),
                    is_active BOOLEAN NOT NULL DEFAULT 0,
                    active_prod_horizon_days INTEGER,
                    action_source VARCHAR(16) NOT NULL DEFAULT 'ML_ENGINE',
                    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
                )
                """
            )
        )
        db.execute(text("DROP TABLE IF EXISTS forecasts"))
        db.execute(
            text(
                """
                CREATE TABLE forecasts (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    product_id INTEGER NOT NULL,
                    model_run_id INTEGER NOT NULL,
                    forecast_date DATE NOT NULL,
                    horizon_days INTEGER NOT NULL,
                    predicted_quantity NUMERIC(14,4) NOT NULL,
                    status_flag VARCHAR(32) NOT NULL DEFAULT 'normal',
                    selected_workspace VARCHAR(32),
                    action_source VARCHAR(16) NOT NULL DEFAULT 'API',
                    operator_ref VARCHAR(64),
                    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
                )
                """
            )
        )
        db.execute(
            text(
                """
                CREATE TABLE IF NOT EXISTS daily_demand_observations (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    product_id INTEGER NOT NULL,
                    demand_date DATE NOT NULL,
                    granularity VARCHAR(16) NOT NULL DEFAULT 'daily',
                    source_origin VARCHAR(16) NOT NULL,
                    recurring_base_uom_qty NUMERIC(14,4) NOT NULL DEFAULT 0.0000,
                    non_recurring_bulk_qty NUMERIC(14,4) NOT NULL DEFAULT 0.0000,
                    adjusted_net_base_uom_qty NUMERIC(14,4) NOT NULL DEFAULT 0.0000,
                    order_count INTEGER NOT NULL DEFAULT 0,
                    is_censored_demand BOOLEAN NOT NULL DEFAULT 0,
                    is_zero_padded BOOLEAN NOT NULL DEFAULT 0,
                    aggregated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
                )
                """
            )
        )
        db.execute(
            text(
                """
                CREATE TABLE IF NOT EXISTS demand_quarantine (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    source_type VARCHAR(24) NOT NULL,
                    source_reference VARCHAR(128) NOT NULL,
                    product_id INTEGER,
                    raw_payload JSON NOT NULL,
                    failure_code VARCHAR(64) NOT NULL,
                    failure_reason VARCHAR(255) NOT NULL,
                    quarantine_status VARCHAR(24) NOT NULL DEFAULT 'pending_review',
                    resolution_notes VARCHAR(255),
                    selected_workspace VARCHAR(32),
                    action_source VARCHAR(16) NOT NULL DEFAULT 'SYSTEM',
                    operator_ref VARCHAR(64),
                    quarantined_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    resolved_at DATETIME
                )
                """
            )
        )
        db.execute(
            text(
                """
                CREATE TABLE IF NOT EXISTS demand_adjustments (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    adjustment_key VARCHAR(128) NOT NULL UNIQUE,
                    order_id INTEGER NOT NULL,
                    order_item_id INTEGER NOT NULL,
                    return_id INTEGER,
                    product_id INTEGER NOT NULL,
                    uom_code VARCHAR(32) NOT NULL DEFAULT 'unit',
                    adjustment_reason VARCHAR(32) NOT NULL,
                    quantity_delta NUMERIC(14,4) NOT NULL,
                    base_uom_conversion_factor NUMERIC(12,6) NOT NULL,
                    base_uom_quantity_delta NUMERIC(14,4) NOT NULL,
                    effective_date DATE NOT NULL,
                    selected_workspace VARCHAR(32),
                    action_source VARCHAR(16) NOT NULL DEFAULT 'UI',
                    operator_ref VARCHAR(64),
                    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
                )
                """
            )
        )
        db.execute(
            text(
                """
                CREATE TABLE IF NOT EXISTS uom_conversions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    product_id INTEGER NOT NULL,
                    from_uom VARCHAR(32) NOT NULL,
                    to_base_factor NUMERIC(12,6) NOT NULL,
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
        db.commit()
    return sys04_session_factory


@pytest.fixture
def client(m12_session_factory: sessionmaker) -> Generator[TestClient, None, None]:
    def _override_get_db() -> Generator[Session, None, None]:
        db = m12_session_factory()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = _override_get_db
    try:
        with LegacyAuthorizedTestClient(app) as test_client:
            yield test_client
    finally:
        app.dependency_overrides.clear()


def test_b2b_aggregation_bulk_isolation_censored_adjustments_and_quarantine(
    client: TestClient, m12_session_factory: sessionmaker
) -> None:
    target_day = date(2026, 6, 1)
    with m12_session_factory() as db:
        cust = Customer(
            customer_name="B2B Buyer",
            billing_address="10 Trade St",
            city="Mumbai",
            postal_code="400001",
            country="India",
            action_source="UI",
        )
        prod = Product(
            stock_code="B2B-100",
            description="B2B Widget",
            base_uom="unit",
            current_unit_price=Decimal("50.00"),
            is_active=True,
            action_source="UI",
        )
        db.add_all([cust, prod])
        db.flush()

        # 1. Recurring censored order (10 units)
        o_rec = Order(
            order_number="ORD-REC-1",
            customer_id=cust.id,
            order_status="confirmed",
            order_demand_type="recurring_replenishment",
            requested_delivery_date=target_day,
            is_censored_demand=True,
            selected_workspace="purchase_manager",
            action_source="UI",
        )
        # 2. One-time bulk order (50 units -> isolated, NOT in recurring)
        o_bulk = Order(
            order_number="ORD-BLK-1",
            customer_id=cust.id,
            order_status="confirmed",
            order_demand_type="one_time_bulk",
            requested_delivery_date=target_day,
            selected_workspace="purchase_manager",
            action_source="UI",
        )
        # 3. Order with unmapped UoM -> routed to DemandQuarantine
        o_bad = Order(
            order_number="ORD-BAD-1",
            customer_id=cust.id,
            order_status="confirmed",
            order_demand_type="recurring_replenishment",
            requested_delivery_date=target_day,
            selected_workspace="purchase_manager",
            action_source="UI",
        )
        db.add_all([o_rec, o_bulk, o_bad])
        db.flush()

        oi_rec = OrderItem(
            order_id=o_rec.id,
            product_id=prod.id,
            uom_code="unit",
            quantity=Decimal("10.0000"),
            base_uom_quantity=Decimal("10.0000"),
            unit_price=Decimal("50.00"),
            line_total=Decimal("500.00"),
        )
        oi_bulk = OrderItem(
            order_id=o_bulk.id,
            product_id=prod.id,
            uom_code="unit",
            quantity=Decimal("50.0000"),
            base_uom_quantity=Decimal("50.0000"),
            unit_price=Decimal("50.00"),
            line_total=Decimal("2500.00"),
        )
        oi_bad = OrderItem(
            order_id=o_bad.id,
            product_id=prod.id,
            uom_code="pallet",  # Unmapped UoM!
            quantity=Decimal("2.0000"),
            base_uom_quantity=Decimal("2.0000"),
            unit_price=Decimal("50.00"),
            line_total=Decimal("100.00"),
        )
        db.add_all([oi_rec, oi_bulk, oi_bad])
        db.flush()

        # Excess-stock return adjustment (-3 units) reduces net demand 10 -> 7
        db.add(
            DemandAdjustment(
                adjustment_key="adj-1",
                order_id=o_rec.id,
                order_item_id=oi_rec.id,
                return_id=1,
                product_id=prod.id,
                uom_code="unit",
                adjustment_reason="excess_stock_return",
                quantity_delta=Decimal("-3.0000"),
                base_uom_conversion_factor=Decimal("1.000000"),
                base_uom_quantity_delta=Decimal("-3.0000"),
                effective_date=target_day,
                action_source="UI",
            )
        )
        db.commit()
        pid = prod.id

    agg = client.post(
        "/api/v1/forecast/b2b-aggregate",
        headers={"X-NEXORA-Workspace": "Purchase Manager"},
    )
    assert agg.status_code == 200
    body = agg.json()
    assert body["observations_upserted"] == 1
    assert body["quarantined_count"] == 1
    assert body["adjustments_applied"] == 1
    assert body["bulk_tender_orders_isolated"] == 1
    assert body["censored_days_marked"] == 1

    with m12_session_factory() as db:
        obs = db.execute(
            select(DailyDemandObservation).where(DailyDemandObservation.product_id == pid)
        ).scalar_one()
        assert obs.recurring_base_uom_qty == Decimal("10.0000")
        assert obs.non_recurring_bulk_qty == Decimal("50.0000")
        assert obs.adjusted_net_base_uom_qty == Decimal("7.0000")
        assert obs.is_censored_demand is True

    # Quarantine API retrieval & workspace isolation
    dq_pm = client.get(
        "/api/v1/intelligence/demand-quarantine",
        headers={"X-NEXORA-Workspace": "Purchase Manager"},
    )
    assert dq_pm.status_code == 200
    assert dq_pm.json()["total"] == 1
    assert dq_pm.json()["items"][0]["failure_code"] == "UNMAPPED_UOM"

    dq_fin = client.get(
        "/api/v1/intelligence/demand-quarantine",
        headers={"X-NEXORA-Workspace": "Finance Staff"},
    )
    assert dq_fin.status_code == 200
    assert dq_fin.json()["total"] == 0


def test_forecast_history_retraining_drift_failure_and_concurrency_lock(
    client: TestClient, m12_session_factory: sessionmaker
) -> None:
    with m12_session_factory() as db:
        prod = Product(
            stock_code="HIS-100",
            description="History SKU",
            current_unit_price=Decimal("100.00"),
            is_active=True,
            action_source="UI",
        )
        db.add(prod)
        db.flush()
        pid = prod.id
        # Seed 6 operational observations for drift evaluation
        for i in range(6):
            db.add(
                DailyDemandObservation(
                    product_id=pid,
                    demand_date=date(2026, 5, 1) + timedelta(days=i),
                    granularity="daily",
                    source_origin="operational",
                    recurring_base_uom_qty=Decimal("10.0000"),
                    adjusted_net_base_uom_qty=Decimal("10.0000" if i < 3 else "20.0000"),
                )
            )
        db.commit()

    # 1. Persist operational forecast
    pred = client.post(
        "/api/v1/forecast/operational/predict",
        json={"sku_id": "HIS-100", "horizons": [7, 30], "persist": True},
        headers={"X-NEXORA-Workspace": "Inventory Staff"},
    )
    assert pred.status_code == 200
    assert pred.json()["persisted_to_db"] is True

    # 2. Retrieve paginated forecast history (workspace-scoped)
    hist_inv = client.get(
        f"/api/v1/forecast/history/{pid}",
        headers={"X-NEXORA-Workspace": "Inventory Staff"},
    )
    assert hist_inv.status_code == 200
    assert hist_inv.json()["total"] == 2

    hist_fin = client.get(
        f"/api/v1/forecast/history/{pid}",
        headers={"X-NEXORA-Workspace": "Finance Staff"},
    )
    assert hist_fin.status_code == 200
    assert hist_fin.json()["total"] == 0

    # 3. Retrain & drift check (10 -> 20 = 100% shift -> drift_detected)
    ret = client.post(
        "/api/v1/forecast/retrain",
        json={"horizon_days": 30, "model_version": "b2b_v2"},
        headers={"X-NEXORA-Workspace": "Store Manager (Admin)"},
    )
    assert ret.status_code == 200
    assert ret.json()["drift_status"] == "drift_detected"
    assert ret.json()["is_active"] is True

    # 4. Simulated failure must NOT deactivate active production model
    fail_ret = client.post(
        "/api/v1/forecast/retrain",
        json={"horizon_days": 30, "model_version": "b2b_bad", "simulate_failure": True},
        headers={"X-NEXORA-Workspace": "Store Manager (Admin)"},
    )
    assert fail_ret.status_code == 200
    assert fail_ret.json()["is_active"] is False

    with m12_session_factory() as db:
        active_prod = db.execute(
            select(ModelRun).where(
                ModelRun.horizon_days == 30,
                ModelRun.model_generation == "production",
                ModelRun.is_active.is_(True),
            )
        ).scalar_one()
        assert active_prod.model_version == "b2b_v2"

    # 5. Concurrent retraining lock returns 409 Conflict
    _retrain_lock.acquire()
    try:
        conc = client.post("/api/v1/forecast/retrain", json={"horizon_days": 30})
        assert conc.status_code == 409
    finally:
        _retrain_lock.release()


def test_offline_retraining_artifact_validation_backup_and_failure_preservation(
    tmp_path, m12_session_factory: sessionmaker
) -> None:
    import pandas as pd
    from app.services.audit_service import audit_service
    from app.services.m12_b2b_service import m12_b2b_service

    models_dir = tmp_path / "models"
    df = pd.DataFrame(
        [
            {
                "StockCode": "SKU-A",
                "DayOfWeek": i % 7,
                "Month": 5,
                "DayOfMonth": (i % 28) + 1,
                "Lag1": float(10 + i),
                "Lag7": float(10 + i),
                "Lag14": float(10 + i),
                "Lag28": float(10 + i),
                "RollingMean7": float(10 + i),
                "RollingMean28": float(10 + i),
                "Target": float(100 + i * 5),
            }
            for i in range(10)
        ]
    )

    with m12_session_factory() as db:
        # 1. First offline retraining fits & saves .joblib
        r1 = m12_b2b_service.run_offline_retraining(
            db=db,
            audit_service=audit_service,
            horizon_days=30,
            model_version="offline_v1",
            models_dir=models_dir,
            training_df=df,
            workspace="store_manager",
        )
        assert r1.is_active is True
        assert r1.drift_status == "not_evaluated"  # 0 operational DailyDemandObservation rows
        artifact = models_dir / "demand_model_30d.joblib"
        assert artifact.is_file()
        first_bytes = artifact.read_bytes()

        # 2. Second retraining preserves .bak rollback artifact
        r2 = m12_b2b_service.run_offline_retraining(
            db=db,
            audit_service=audit_service,
            horizon_days=30,
            model_version="offline_v2",
            models_dir=models_dir,
            training_df=df,
            workspace="store_manager",
        )
        assert r2.is_active is True
        assert (models_dir / "demand_model_30d.joblib.bak").is_file()
        assert (models_dir / "demand_model_30d.joblib.bak").read_bytes() == first_bytes

        # 3. Failed retraining preserves active ModelRun (offline_v2) and .joblib artifact
        saved_bytes = artifact.read_bytes()
        r_fail = m12_b2b_service.run_offline_retraining(
            db=db,
            audit_service=audit_service,
            horizon_days=30,
            model_version="offline_bad",
            models_dir=models_dir,
            training_df=df,
            simulate_failure=True,
            workspace="store_manager",
        )
        assert r_fail.is_active is False
        assert artifact.read_bytes() == saved_bytes
        active = db.execute(
            select(ModelRun).where(
                ModelRun.horizon_days == 30,
                ModelRun.model_generation == "production",
                ModelRun.is_active.is_(True),
            )
        ).scalar_one()
        assert active.model_version == "offline_v2"
