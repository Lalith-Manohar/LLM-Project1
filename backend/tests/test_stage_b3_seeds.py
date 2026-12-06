"""Isolated SQLite tests for Stage B3 intelligence seeds (M12, M08, SYS-03 in-memory, M14)."""

from __future__ import annotations

from decimal import Decimal
import math
from pathlib import Path

import pytest
from sqlalchemy import func, select, text

from app.core.interfaces import InMemoryAlertPublisher, alert_publisher
from app.core.provenance import RequestProvenance
from app.models.forecasting import Forecast, ModelRun
from app.models.inventory import Inventory
from app.models.lifecycle import ProductLifecycleSnapshot
from app.models.product import Product
from app.models.purchase_order import PurchaseOrder
from app.repositories.lifecycle_repository import SqlAlchemyLifecycleRepository
from app.schemas.forecast import SUPPORTED_HORIZONS
from app.schemas.lifecycle import LifecycleEvaluationRequest
from app.schemas.planner import EvaluateSkuRequest
from app.schemas.product import ProductCreate
from app.seeds.catalog_seed import SHOWCASE_PRODUCTS, seed_catalog
from app.seeds.common import SEED_OPERATOR_REF
from app.seeds.forecast_seed import seed_forecasts
from app.seeds.lifecycle_seed import seed_lifecycle
from app.seeds.opening_inventory_seed import seed_opening_inventory
from app.seeds.operations_seed import seed_operations
from app.seeds.orders_sales_seed import seed_orders_sales
from app.seeds.parties_seed import seed_parties
from app.seeds.planner_validation_seed import validate_planner
from app.seeds.procurement_seed import seed_procurement
from app.services.audit_service import audit_service
from app.services.forecast_persistence_service import forecast_persistence_service
from app.services.inventory_foundation import m09_inventory_initializer
from app.services.lifecycle_service import LifecycleService
from app.services.planner_service import planner_service
from app.services.product_service import ProductService
from tests.test_stage_b1_seeds import _write_mini_uci_csv, b1_session_factory  # noqa: F401
from tests.test_stage_b2_seeds import b2_session_factory  # noqa: F401


@pytest.fixture()
def b3_session_factory(b2_session_factory):  # noqa: F811
    engine = b2_session_factory.kw["bind"]
    with engine.begin() as conn:
        for stmt in (
            """
            CREATE TABLE IF NOT EXISTS model_runs (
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
            """,
            """
            CREATE TABLE IF NOT EXISTS forecasts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                product_id INTEGER NOT NULL,
                model_run_id INTEGER NOT NULL,
                forecast_date DATE NOT NULL,
                horizon_days INTEGER NOT NULL,
                predicted_quantity NUMERIC(14, 4) NOT NULL,
                status_flag VARCHAR(32) NOT NULL DEFAULT 'normal',
                selected_workspace VARCHAR(32),
                action_source VARCHAR(16) NOT NULL DEFAULT 'API',
                operator_ref VARCHAR(64),
                created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(product_id, model_run_id, forecast_date, horizon_days)
            )
            """,
            """
            CREATE TABLE IF NOT EXISTS daily_demand_observations (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                product_id INTEGER NOT NULL,
                demand_date DATE NOT NULL,
                granularity VARCHAR(16) NOT NULL DEFAULT 'daily',
                source_origin VARCHAR(24) NOT NULL DEFAULT 'operational',
                recurring_base_uom_qty NUMERIC(14, 4) NOT NULL DEFAULT 0.0000,
                non_recurring_bulk_qty NUMERIC(14, 4) NOT NULL DEFAULT 0.0000,
                adjusted_net_base_uom_qty NUMERIC(14, 4) NOT NULL DEFAULT 0.0000,
                order_count INTEGER NOT NULL DEFAULT 0,
                is_censored_demand BOOLEAN NOT NULL DEFAULT 0,
                UNIQUE(product_id, demand_date, granularity, source_origin)
            )
            """,
            """
            CREATE TABLE IF NOT EXISTS product_lifecycle_state (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                product_id INTEGER NOT NULL UNIQUE,
                raw_candidate_stage VARCHAR(24),
                pending_candidate_stage VARCHAR(24),
                consecutive_period_count INTEGER NOT NULL DEFAULT 0,
                last_evaluated_at DATETIME,
                version INTEGER NOT NULL DEFAULT 1,
                created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
            """,
            """
            CREATE TABLE IF NOT EXISTS product_lifecycle_snapshots (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                product_id INTEGER NOT NULL,
                lifecycle_stage VARCHAR(24) NOT NULL,
                previous_stage VARCHAR(24),
                rolling_velocity NUMERIC(14, 4) NOT NULL,
                order_frequency NUMERIC(14, 4) NOT NULL,
                sku_age_days INTEGER NOT NULL,
                days_since_last_sale INTEGER,
                is_dormant_stock BOOLEAN NOT NULL DEFAULT 0,
                trigger_type VARCHAR(32) NOT NULL,
                applied_settings_snapshot JSON NOT NULL,
                selected_workspace VARCHAR(32),
                action_source VARCHAR(16) NOT NULL DEFAULT 'SYSTEM',
                operator_ref VARCHAR(64),
                evaluated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
            """,
        ):
            conn.execute(text(stmt))
    return b2_session_factory


def _seed_b1_and_b2(SessionLocal, tmp_path: Path) -> None:
    mini_csv = _write_mini_uci_csv(tmp_path)
    with SessionLocal() as s:
        assert not seed_catalog(s, uci_csv_path=mini_csv).conflicts
        assert not seed_parties(s).conflicts
        assert not seed_opening_inventory(s).conflicts
        assert not seed_procurement(s).conflicts
        assert not seed_orders_sales(s).conflicts
        assert not seed_operations(s).conflicts


def test_b3_forecast_lifecycle_alerts_and_planner_end_to_end(b3_session_factory, tmp_path: Path):
    SessionLocal = b3_session_factory
    _seed_b1_and_b2(SessionLocal, tmp_path)

    # Ensure process-wide alert singleton starts clean and stays isolated
    alert_publisher.reset_for_tests()
    isolated_alerts = InMemoryAlertPublisher()

    # 1. Dry-run rollback for M12 forecast_seed and M08 lifecycle_seed
    with SessionLocal() as s:
        dry_fc = seed_forecasts(s, dry_run=True)
        assert dry_fc.dry_run is True and dry_fc.created == len(SHOWCASE_PRODUCTS) * len(SUPPORTED_HORIZONS)
    with SessionLocal() as s:
        assert s.execute(select(func.count(Forecast.id))).scalar_one() == 0
        assert s.execute(select(func.count(ModelRun.id))).scalar_one() == 0

    with SessionLocal() as s:
        dry_lc = seed_lifecycle(s, dry_run=True)
        assert dry_lc.dry_run is True and dry_lc.created == len(SHOWCASE_PRODUCTS)
    with SessionLocal() as s:
        assert s.execute(select(func.count(ProductLifecycleSnapshot.id))).scalar_one() == 0
        assert len(alert_publisher.list_alerts()) == 0  # Dry-run never leaked into singleton

    # 2. Run M12 forecast_seed
    with SessionLocal() as s:
        fc_res = seed_forecasts(s)
        assert not fc_res.conflicts
        assert fc_res.created == len(SHOWCASE_PRODUCTS) * len(SUPPORTED_HORIZONS)
        assert fc_res.reconciliation["active_model_runs"] == len(SUPPORTED_HORIZONS)
        assert fc_res.reconciliation["persisted_forecasts"] == len(SHOWCASE_PRODUCTS) * len(SUPPORTED_HORIZONS)
        for row in s.execute(select(Forecast)).scalars().all():
            assert math.isfinite(float(row.predicted_quantity))
            assert Decimal(str(row.predicted_quantity)) >= Decimal("0.0000")
            assert row.horizon_days in SUPPORTED_HORIZONS

        # Rerun is a clean no-op
        fc_rerun = seed_forecasts(s)
        assert fc_rerun.created == 0 and fc_rerun.skipped == len(SHOWCASE_PRODUCTS) and not fc_rerun.conflicts

        # Partial recovery: delete 1 horizon for 84077 and verify rerun restores only that 1 row
        p_84077 = s.execute(select(Product).where(Product.stock_code == "84077")).scalar_one()
        fc_90 = s.execute(
            select(Forecast).where(Forecast.product_id == p_84077.id, Forecast.horizon_days == 90)
        ).scalar_one()
        s.delete(fc_90)
        s.commit()

    with SessionLocal() as s:
        fc_recover = seed_forecasts(s)
        assert fc_recover.created == len(SUPPORTED_HORIZONS) and fc_recover.skipped == len(SHOWCASE_PRODUCTS) - 1
        assert s.execute(select(func.count(Forecast.id))).scalar_one() == len(SHOWCASE_PRODUCTS) * len(SUPPORTED_HORIZONS)

        # Verify unseen non-UCI SKU fallback without currency mixing
        custom_prod = ProductService().create_product(
            s,
            ProductCreate(stock_code="CUSTOM-NON-UCI-1", description="Custom Operational SKU", current_unit_price=Decimal("50.00")),
            inventory_initializer=m09_inventory_initializer,
            audit_service=audit_service,
            commit=False,
        )
        s.commit()
        unseen_resp = forecast_persistence_service.get_or_generate_sku_forecast(
            s, sku_identifier=custom_prod.stock_code, persist=False
        )
        assert unseen_resp.source == "operational_fallback"
        assert all(v == 0.0 for v in unseen_resp.predictions.values())

    # 3. Run M08 lifecycle_seed + SYS-03 in-memory alert verification
    with SessionLocal() as s:
        lc_res = seed_lifecycle(s, alerts_publisher=isolated_alerts)
        assert not lc_res.conflicts
        assert lc_res.created == len(SHOWCASE_PRODUCTS)
        assert lc_res.reconciliation["total_snapshots"] == len(SHOWCASE_PRODUCTS)
        assert lc_res.reconciliation["sys03_storage_mode"] == "in_memory_only"

        # Verify canonical stages & zero auto-Discontinued
        showcase_prods = s.execute(
            select(Product).where(Product.stock_code.in_([p.stock_code for p in SHOWCASE_PRODUCTS]))
        ).scalars().all()
        assert all(p.lifecycle_stage != "Discontinued" for p in showcase_prods)
        assert all(
            p.lifecycle_stage in ("Introduction", "Growth", "Maturity", "Decline")
            for p in showcase_prods
        )

        # Idempotent rerun creates 0 duplicate snapshots and 0 duplicate alerts
        alert_count_before = len(isolated_alerts.list_alerts())
        lc_rerun = seed_lifecycle(s, alerts_publisher=isolated_alerts)
        assert lc_rerun.created == 0 and lc_rerun.skipped == len(SHOWCASE_PRODUCTS)
        assert s.execute(select(func.count(ProductLifecycleSnapshot.id))).scalar_one() == len(SHOWCASE_PRODUCTS)
        assert len(isolated_alerts.list_alerts()) == alert_count_before

        # Direct LifecycleService re-evaluation also respects SYS-03 open-alert deduplication
        repo = SqlAlchemyLifecycleRepository(s)
        svc = LifecycleService(repository=repo, alerts=isolated_alerts)
        with s.begin_nested():
            svc.evaluate_lifecycle(
                request=LifecycleEvaluationRequest(
                    source_origin="all",
                    stock_codes=["10123G", "10134"],
                    operator_ref=SEED_OPERATOR_REF,
                ),
                provenance=RequestProvenance(
                    selected_workspace="store_manager",
                    action_source="SYSTEM",
                    operator_ref=SEED_OPERATOR_REF,
                    correlation_id="test-b3-lc",
                ),
            )
        assert len(isolated_alerts.list_alerts()) == alert_count_before

    # 4. Run M14 planner_validation_seed (non-mutating dynamic evaluation)
    with SessionLocal() as s:
        inv_before = {
            p.stock_code: (
                Decimal(str(i.current_quantity)),
                Decimal(str(i.reserved_quantity)),
            )
            for p, i in s.execute(select(Product, Inventory).join(Inventory, Inventory.product_id == Product.id)).all()
        }
        po_count_before = s.execute(select(func.count(PurchaseOrder.id))).scalar_one()

        m14_res = validate_planner(s, horizon_days=30)
        assert not m14_res.conflicts
        assert m14_res.created == 0 and m14_res.skipped == len(SHOWCASE_PRODUCTS)
        outcomes = m14_res.reconciliation["sku_outcomes"]
        # Unscheduled / unmapped SKUs must evaluate as UNAVAILABLE
        assert outcomes["10123G"] == "UNAVAILABLE"
        assert outcomes["10134"] == "UNAVAILABLE"

        # Verify M14 reads live M09 + M11 incoming + M09 reserved accurately
        p_84077 = s.execute(select(Product).where(Product.stock_code == "84077")).scalar_one()
        ev_84077 = planner_service.evaluate_sku(
            s, request=EvaluateSkuRequest(product_id=p_84077.id, horizon_days=30, persist_forecast=False)
        ).evaluation
        assert ev_84077.stock_metrics.available_stock == 0.0
        assert ev_84077.stock_metrics.incoming_stock == 120.0
        assert ev_84077.stock_metrics.projected_available_stock == 120.0

        p_85099b = s.execute(select(Product).where(Product.stock_code == "85099B")).scalar_one()
        ev_85099b = planner_service.evaluate_sku(
            s, request=EvaluateSkuRequest(product_id=p_85099b.id, horizon_days=30, persist_forecast=False)
        ).evaluation
        assert ev_85099b.stock_metrics.physical_stock == 55.0
        assert ev_85099b.stock_metrics.incoming_stock == 60.0

        p_22197 = s.execute(select(Product).where(Product.stock_code == "22197")).scalar_one()
        ev_22197 = planner_service.evaluate_sku(
            s, request=EvaluateSkuRequest(product_id=p_22197.id, horizon_days=30, persist_forecast=False)
        ).evaluation
        assert ev_22197.stock_metrics.reserved_stock == 40.0
        assert ev_22197.stock_metrics.available_stock == ev_22197.stock_metrics.physical_stock - 40.0

        # Repeated M14 validation never mutates inventory or POs
        validate_planner(s, horizon_days=30)
        inv_after = {
            p.stock_code: (
                Decimal(str(i.current_quantity)),
                Decimal(str(i.reserved_quantity)),
            )
            for p, i in s.execute(select(Product, Inventory).join(Inventory, Inventory.product_id == Product.id)).all()
        }
        assert inv_after == inv_before
        assert s.execute(select(func.count(PurchaseOrder.id))).scalar_one() == po_count_before
        assert len(alert_publisher.list_alerts()) == 0
