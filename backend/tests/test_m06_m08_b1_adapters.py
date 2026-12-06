"""Cross-module integration tests for M06 & M08 SQLAlchemy adapters on B1 central DB models."""

from datetime import datetime, timezone
from decimal import Decimal
import pytest
from sqlalchemy import create_engine, event, select, text
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.interfaces import AuditWriteError
from app.core.provenance import RequestProvenance
from app.models.audit import AuditLog
from app.models.category import Category
from app.models.inventory import Inventory
from app.models.lifecycle import ProductLifecycleSnapshot
from app.models.product import Product
from app.models.transaction import Transaction, TransactionItem
from app.repositories.analytics_repository import SqlAlchemyAnalyticsRepository
from app.repositories.lifecycle_repository import SqlAlchemyLifecycleRepository
from app.schemas.lifecycle import LifecycleSettingsUpdateRequest
from app.services.analytics_service import AnalyticsService
from app.services.lifecycle_service import LifecycleService


def _sqlite_b1_session_factory() -> sessionmaker[Session]:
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
        conn.execute(text(
            """
            CREATE TABLE categories (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name VARCHAR(100) NOT NULL UNIQUE,
                description VARCHAR(255),
                is_active BOOLEAN NOT NULL DEFAULT 1,
                selected_workspace VARCHAR(32),
                action_source VARCHAR(16) NOT NULL DEFAULT 'UI',
                operator_ref VARCHAR(64),
                created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
            """
        ))
        conn.execute(text(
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
        ))
        conn.execute(text(
            """
            CREATE TABLE inventory (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                product_id INTEGER NOT NULL UNIQUE,
                current_quantity NUMERIC(14, 4) NOT NULL DEFAULT 0.0000,
                reserved_quantity NUMERIC(14, 4) NOT NULL DEFAULT 0.0000,
                minimum_stock NUMERIC(14, 4) NOT NULL DEFAULT 10.0000,
                safety_factor NUMERIC(5, 2) NOT NULL DEFAULT 1.20,
                last_stock_update DATETIME,
                updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
            """
        ))
        conn.execute(text(
            """
            CREATE TABLE transactions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                invoice_number VARCHAR(64) NOT NULL,
                order_id INTEGER,
                order_fulfillment_id INTEGER,
                customer_id INTEGER,
                uci_customer_ref VARCHAR(64),
                transaction_date DATETIME NOT NULL,
                country VARCHAR(100) NOT NULL DEFAULT 'India',
                transaction_type VARCHAR(20) NOT NULL DEFAULT 'standard',
                source_origin VARCHAR(20) NOT NULL DEFAULT 'operational',
                currency_code CHAR(3) NOT NULL DEFAULT 'INR',
                tax_rate NUMERIC(5, 2) NOT NULL DEFAULT 0.00,
                tax_amount NUMERIC(12, 2) NOT NULL DEFAULT 0.00,
                total_amount NUMERIC(12, 2) NOT NULL,
                status VARCHAR(20) NOT NULL DEFAULT 'completed',
                selected_workspace VARCHAR(32),
                action_source VARCHAR(16) NOT NULL DEFAULT 'UI',
                operator_ref VARCHAR(64),
                created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
            """
        ))
        conn.execute(text(
            """
            CREATE TABLE transaction_items (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                transaction_id INTEGER NOT NULL,
                order_id INTEGER,
                order_item_id INTEGER,
                product_id INTEGER NOT NULL,
                uom_code VARCHAR(32) NOT NULL DEFAULT 'unit',
                quantity NUMERIC(14, 4) NOT NULL,
                base_uom_conversion_factor NUMERIC(12, 6) NOT NULL DEFAULT 1.000000,
                base_uom_quantity NUMERIC(14, 4) NOT NULL,
                unit_price NUMERIC(10, 2) NOT NULL,
                line_total NUMERIC(12, 2) NOT NULL
            )
            """
        ))
        conn.execute(text(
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
        ))
        conn.execute(text(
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
        ))
        conn.execute(text(
            """
            CREATE TABLE operational_settings (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                setting_key VARCHAR(100) NOT NULL UNIQUE,
                setting_value JSON NOT NULL,
                default_value JSON NOT NULL,
                min_bound NUMERIC(14, 4),
                max_bound NUMERIC(14, 4),
                value_type VARCHAR(16) NOT NULL,
                domain VARCHAR(32) NOT NULL,
                description VARCHAR(255) NOT NULL,
                selected_workspace VARCHAR(32),
                action_source VARCHAR(16) NOT NULL DEFAULT 'SYSTEM',
                operator_ref VARCHAR(64),
                updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
            """
        ))
        conn.execute(text(
            """
            CREATE TABLE idempotency_records (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                module VARCHAR(64) NOT NULL,
                operation VARCHAR(64) NOT NULL,
                scope_key BLOB NOT NULL,
                idempotency_key BLOB NOT NULL,
                request_hash CHAR(64) NOT NULL,
                status VARCHAR(16) NOT NULL DEFAULT 'completed',
                http_status INTEGER NOT NULL,
                response_headers JSON,
                response_body JSON,
                result_ref VARCHAR(128),
                response_purged BOOLEAN NOT NULL DEFAULT 0,
                key_expires_at DATETIME,
                response_expires_at DATETIME,
                created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(module, operation, scope_key, idempotency_key)
            )
            """
        ))
        conn.execute(text(
            """
            CREATE TABLE audit_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                module VARCHAR(64) NOT NULL,
                action VARCHAR(64) NOT NULL,
                entity_type VARCHAR(64) NOT NULL,
                entity_id VARCHAR(64) NOT NULL,
                outcome VARCHAR(16) NOT NULL,
                audit_tier VARCHAR(24) NOT NULL,
                idempotency_key VARCHAR(128),
                selected_workspace VARCHAR(32),
                action_source VARCHAR(16) NOT NULL,
                operator_ref VARCHAR(64),
                correlation_id VARCHAR(64),
                before_values JSON,
                after_values JSON,
                error_summary VARCHAR(500),
                timestamp DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
            """
        ))

    return sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)


def test_m06_sqlalchemy_adapter_queries_b1_operational_sales_and_catalog():
    SessionLocal = _sqlite_b1_session_factory()
    with SessionLocal() as s, s.begin():
        cat = Category(name="Electronics")
        s.add(cat)
        s.flush()
        p = Product(
            stock_code="OP-SKU-1",
            description="Operational Widget",
            category_id=cat.id,
            current_unit_price=Decimal("250.00"),
            currency_code="INR",
            is_uci_baseline=False,
            is_active=True,
        )
        s.add(p)
        s.flush()
        s.add(Inventory(product_id=p.id, current_quantity=Decimal("10.0000")))
        tx = Transaction(
            invoice_number="INV-OP-001",
            transaction_date=datetime(2026, 11, 20, 10, 0, 0),
            country="India",
            transaction_type="standard",
            source_origin="operational",
            currency_code="INR",
            total_amount=Decimal("500.00"),
            status="completed",
        )
        s.add(tx)
        s.flush()
        s.add(
            TransactionItem(
                transaction_id=tx.id,
                product_id=p.id,
                quantity=Decimal("2.0000"),
                base_uom_quantity=Decimal("2.0000"),
                unit_price=Decimal("250.00"),
                line_total=Decimal("500.00"),
            )
        )

    with SessionLocal() as s:
        repo = SqlAlchemyAnalyticsRepository(s)
        svc = AnalyticsService(repository=repo)
        prov = RequestProvenance(selected_workspace="store_manager", action_source="UI", operator_ref=None, correlation_id="corr-m06-1")
        summary = svc.get_summary(source_origin="operational", provenance=prov)
        assert summary.operational is not None
        assert summary.operational.currency == "INR"
        assert summary.operational.gross_revenue == Decimal("500.00")
        assert summary.operational.net_units_sold == Decimal("2.0000")
        catalog = repo.get_operational_catalog()
        assert len(catalog) == 1
        assert catalog[0].stock_code == "OP-SKU-1"


def test_m08_sqlalchemy_adapter_settings_discontinue_idempotency_and_tier1_audit():
    SessionLocal = _sqlite_b1_session_factory()
    with SessionLocal() as s, s.begin():
        p = Product(
            stock_code="LC-OP-1",
            description="Lifecycle Operational SKU",
            current_unit_price=Decimal("100.00"),
            currency_code="INR",
            lifecycle_stage="Maturity",
            is_uci_baseline=False,
            is_active=True,
        )
        s.add(p)
        s.flush()
        s.add(Inventory(product_id=p.id, current_quantity=Decimal("5.0000")))
        pid = p.id

    prov = RequestProvenance(
        selected_workspace="store_manager",
        action_source="UI",
        operator_ref="mgr-1",
        correlation_id="corr-m08-1",
    )

    with SessionLocal() as s, s.begin():
        repo = SqlAlchemyLifecycleRepository(s)
        svc = LifecycleService(repository=repo)
        updated = svc.update_settings(
            request=LifecycleSettingsUpdateRequest(lifecycle_hysteresis_windows=3),
            provenance=prov,
        )
        assert any(item.setting_key == "lifecycle_hysteresis_windows" and item.setting_value == 3 for item in updated.settings)

        snap, audit_id = repo.discontinue_product_atomic(
            product_id=pid,
            rolling_velocity=Decimal("0.0000"),
            order_frequency=Decimal("0.0000"),
            sku_age_days=120,
            days_since_last_sale=95,
            is_dormant_stock=True,
            applied_settings_snapshot={"lifecycle_hysteresis_periods": 3},
            reason="End of season",
            provenance=prov,
            operator_ref="mgr-1",
            idempotency_key="idem-disc-1",
        )
        assert snap.lifecycle_stage == "Discontinued"
        assert audit_id > 0

        # Idempotent replay returns identical snapshot & audit_log_id
        snap2, audit_id2 = repo.discontinue_product_atomic(
            product_id=pid,
            rolling_velocity=Decimal("0.0000"),
            order_frequency=Decimal("0.0000"),
            sku_age_days=120,
            days_since_last_sale=95,
            is_dormant_stock=True,
            applied_settings_snapshot={"lifecycle_hysteresis_periods": 3},
            reason="End of season",
            provenance=prov,
            operator_ref="mgr-1",
            idempotency_key="idem-disc-1",
        )
        assert snap2.id == snap.id
        assert audit_id2 == audit_id

    with SessionLocal() as s:
        prod = s.execute(select(Product).where(Product.id == pid)).scalar_one()
        assert prod.lifecycle_stage == "Discontinued"
        audits = s.execute(select(AuditLog)).scalars().all()
        assert len(audits) == 2
        snaps = s.execute(select(ProductLifecycleSnapshot).where(ProductLifecycleSnapshot.product_id == pid)).scalars().all()
        assert len(snaps) == 1


def test_sqlalchemy_lifecycle_uses_first_observed_sales_for_uci_created_in_2026():
    """Verify SqlAlchemyLifecycleRepository does not trap 2009-2011 UCI SKUs in Introduction when created_at is 2026."""
    from datetime import datetime
    from app.models.transaction import Transaction, TransactionItem

    SessionLocal = _sqlite_b1_session_factory()

    with SessionLocal() as s, s.begin():
        uci_mature = Product(
            stock_code="UCI-2010-MATURE",
            description="Historical UCI Mature SKU",
            current_unit_price=Decimal("3.50"),
            currency_code="GBP",
            lifecycle_stage="Introduction",
            is_uci_baseline=True,
            is_active=True,
            created_at=datetime(2026, 12, 6, 10, 0, 0),
        )
        uci_no_sales = Product(
            stock_code="UCI-NO-TX",
            description="Historical UCI SKU Without Transactions",
            current_unit_price=Decimal("2.00"),
            currency_code="GBP",
            lifecycle_stage="Introduction",
            is_uci_baseline=True,
            is_active=True,
            created_at=datetime(2026, 12, 6, 10, 0, 0),
        )
        s.add_all([uci_mature, uci_no_sales])
        s.flush()
        s.add(Inventory(product_id=uci_mature.id, current_quantity=Decimal("0.0000")))
        s.add(Inventory(product_id=uci_no_sales.id, current_quantity=Decimal("0.0000")))

        # Create multi-period historical sales in 2010 and 2011 (up to 2011-12-09)
        tx_dates = [
            datetime(2010, 1, 15, 12, 0, 0),
            datetime(2011, 10, 20, 12, 0, 0),
            datetime(2011, 11, 25, 12, 0, 0),
            datetime(2011, 12, 5, 12, 0, 0),
        ]
        for idx, dt in enumerate(tx_dates):
            tx = Transaction(
                invoice_number=f"UCI-INV-{idx}",
                transaction_type="standard",
                status="completed",
                source_origin="uci_historical",
                transaction_date=dt,
                country="United Kingdom",
                currency_code="GBP",
                total_amount=Decimal("14.00"),
            )
            s.add(tx)
            s.flush()
            s.add(
                TransactionItem(
                    transaction_id=tx.id,
                    product_id=uci_mature.id,
                    quantity=Decimal("4.0000"),
                    unit_price=Decimal("3.50"),
                    line_total=Decimal("14.00"),
                    base_uom_quantity=Decimal("4.0000"),
                )
            )

    prov = RequestProvenance(
        selected_workspace="store_manager",
        action_source="SYSTEM",
        operator_ref="test-m08",
        correlation_id="corr-m08-dates",
    )

    with SessionLocal() as s, s.begin():
        repo = SqlAlchemyLifecycleRepository(s)
        svc = LifecycleService(repository=repo)
        listing = svc.list_lifecycle(provenance=prov, source_origin="uci_historical", page_size=50)
        by_code = {item.stock_code: item for item in listing.items}

        mature_summary = by_code["UCI-2010-MATURE"]
        assert mature_summary.sku_age_anchor_source == "first_observed_sales_date"
        assert mature_summary.first_observed_sales_date == "2010-01-15"
        assert mature_summary.sku_age_days > 600
        assert mature_summary.lifecycle_stage in ("Growth", "Maturity", "Decline")
        assert mature_summary.lifecycle_stage != "Introduction"

        no_tx_summary = by_code["UCI-NO-TX"]
        assert no_tx_summary.sku_age_anchor_source == "cold_start_no_history"
        assert no_tx_summary.first_observed_sales_date is None
        assert no_tx_summary.sku_age_days == 0
        assert no_tx_summary.lifecycle_stage == "Introduction"

        # Evaluate and verify existing snapshot preservation on subsequent evaluation
        from app.schemas.lifecycle import LifecycleEvaluationRequest
        eval1 = svc.evaluate_lifecycle(
            request=LifecycleEvaluationRequest(source_origin="uci_historical", stock_codes=["UCI-2010-MATURE"]),
            provenance=prov,
        )
        assert eval1.evaluated_count == 1
        snap_count_1 = len(s.execute(select(ProductLifecycleSnapshot)).scalars().all())
        assert snap_count_1 == 1

        eval2 = svc.evaluate_lifecycle(
            request=LifecycleEvaluationRequest(source_origin="uci_historical", stock_codes=["UCI-2010-MATURE"]),
            provenance=prov,
        )
        assert eval2.evaluated_count == 1
        snap_count_2 = len(s.execute(select(ProductLifecycleSnapshot)).scalars().all())
        assert snap_count_2 == 2


def test_m06_and_m07_routes_read_operational_sales_from_db():
    """Verify M06 /analytics/* and M07 /intelligence/seasonality/* read operational DB sales without in-memory injection."""
    from fastapi.testclient import TestClient
    from app.api.routes.analytics import _get_optional_db as analytics_db_dep
    from app.api.routes.seasonality import _get_optional_db as seasonality_db_dep
    from app.core.provenance import get_request_provenance
    from app.main import app

    SessionLocal = _sqlite_b1_session_factory()
    with SessionLocal() as s, s.begin():
        cat = Category(name="Stationery")
        s.add(cat)
        s.flush()
        p = Product(
            stock_code="OP-ROUTE-01",
            description="Operational Pen",
            category_id=cat.id,
            current_unit_price=Decimal("100.00"),
            currency_code="INR",
            is_uci_baseline=False,
        )
        s.add(p)
        s.flush()
        tx = Transaction(
            invoice_number="SALE-ROUTE-01",
            transaction_date=datetime(2026, 12, 6, 10, 0, 0),
            country="India",
            transaction_type="standard",
            source_origin="operational",
            currency_code="INR",
            total_amount=Decimal("400.00"),
            status="completed",
        )
        s.add(tx)
        s.flush()
        s.add(
            TransactionItem(
                transaction_id=tx.id,
                product_id=p.id,
                quantity=Decimal("4.0000"),
                base_uom_quantity=Decimal("4.0000"),
                unit_price=Decimal("100.00"),
                line_total=Decimal("400.00"),
            )
        )

    def _override_db():
        with SessionLocal() as db:
            yield db

    app.dependency_overrides[analytics_db_dep] = _override_db
    app.dependency_overrides[seasonality_db_dep] = _override_db
    app.dependency_overrides[get_request_provenance] = lambda: RequestProvenance(
        selected_workspace="store_manager",
        action_source="UI",
        operator_ref="test-m06-m07",
        correlation_id="corr-m06-m07",
    )
    try:
        client = TestClient(app)
        m06 = client.get(
            "/api/v1/analytics/summary?source_origin=operational",
            headers={"X-NEXORA-Workspace": "store_manager"},
        )
        assert m06.status_code == 200
        op_block = m06.json()["operational"]
        assert op_block["data_span"]["has_data"] is True
        assert op_block["data_span"]["record_count"] == 1
        assert op_block["gross_revenue"] == "400.00"

        m07 = client.get(
            "/api/v1/intelligence/seasonality/day-of-week?source_origin=operational",
            headers={"X-NEXORA-Workspace": "store_manager"},
        )
        assert m07.status_code == 200
        m07_src = m07.json()["sources"][0]
        assert m07_src["data_span"]["has_data"] is True
        assert m07_src["total_gross_units"] == "4.0000"
        assert m07_src["total_gross_revenue"] == "400.00"
    finally:
        app.dependency_overrides.clear()
