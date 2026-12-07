"""Focused backend tests for NEXORA SYS-03 — Smart Alerts."""

from __future__ import annotations

from collections.abc import Generator
from datetime import date, datetime, timedelta
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.db.session import get_db
from app.main import app
from app.models.audit import AuditLog
from app.models.inventory import Inventory
from app.models.monitoring import Alert
from app.models.product import Product
from tests.demo_user_helpers import LegacyAuthorizedTestClient
from tests.test_m15_anomalies import m15_session_factory  # noqa: F401
from tests.test_m13_price_revenue import m13_session_factory  # noqa: F401
from tests.test_m17_finance import m17_session_factory  # noqa: F401
from tests.test_m09_inventory_read import m09_session_factory  # noqa: F401
from tests.test_stage2b_product_management import sqlite_session_factory  # noqa: F401


@pytest.fixture
def client(m15_session_factory: sessionmaker) -> Generator[TestClient, None, None]:
    def _override_get_db() -> Generator[Session, None, None]:
        db = m15_session_factory()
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


def _seed_alerts(db: Session) -> dict:
    p1 = Product(
        stock_code="ALR-1",
        description="Alert SKU 1",
        lifecycle_stage="Maturity",
        current_unit_price=Decimal("100.00"),
        is_active=True,
        action_source="UI",
    )
    db.add(p1)
    db.flush()

    base_ts = datetime(2026, 5, 10, 10, 0, 0)
    a_info = Alert(
        product_id=p1.id,
        source_module="system",
        alert_type="system_notice",
        severity="INFO",
        dedup_key="sys:1",
        title="System Info",
        message="System check.",
        alert_status="active",
        created_at=base_ts,
    )
    a_warn = Alert(
        product_id=p1.id,
        source_module="procurement",
        alert_type="po_overdue",
        severity="WARNING",
        dedup_key="po:1",
        title="PO Reminder",
        message="PO pending.",
        alert_status="active",
        created_at=base_ts + timedelta(minutes=1),
    )
    a_elev = Alert(
        product_id=p1.id,
        source_module="inventory_control",
        alert_type="low_stock",
        severity="ELEVATED",
        dedup_key="inv:1",
        title="Low Stock",
        message="Stock low.",
        alert_status="acknowledged",
        acknowledged_at=base_ts + timedelta(minutes=2),
        created_at=base_ts + timedelta(minutes=2),
    )
    a_crit = Alert(
        product_id=p1.id,
        source_module="anomaly_detection",
        alert_type="demand_spike",
        severity="CRITICAL",
        dedup_key="m15:demand_spike:1",
        title="Critical Spike",
        message="Spike detected.",
        alert_status="active",
        created_at=base_ts + timedelta(minutes=3),
    )
    db.add_all([a_info, a_warn, a_elev, a_crit])
    db.commit()
    return {"p1": p1, "info": a_info, "warn": a_warn, "elev": a_elev, "crit": a_crit}


def test_workspace_scoped_listing_severity_ordering_filters_and_pagination(
    client: TestClient, m15_session_factory: sessionmaker
) -> None:
    with m15_session_factory() as db:
        seeded = _seed_alerts(db)
        p1_id = seeded["p1"].id

    # Store Manager sees all 4 ordered CRITICAL -> ELEVATED -> WARNING -> INFO
    res_sm = client.get("/api/v1/alerts", headers={"X-NEXORA-Workspace": "Store Manager (Admin)"})
    assert res_sm.status_code == 200
    body_sm = res_sm.json()
    assert body_sm["total"] == 4
    assert body_sm["active_count"] == 3
    assert [item["severity"] for item in body_sm["items"]] == [
        "CRITICAL",
        "ELEVATED",
        "WARNING",
        "INFO",
    ]
    assert body_sm["severity_counts"] == {"CRITICAL": 1, "ELEVATED": 1, "WARNING": 1, "INFO": 1}

    # Finance Staff sees only anomaly_detection + system (2 alerts)
    res_fin = client.get("/api/v1/alerts", headers={"X-NEXORA-Workspace": "Finance Staff"})
    assert res_fin.status_code == 200
    assert res_fin.json()["total"] == 2
    assert {i["source_module"] for i in res_fin.json()["items"]} == {
        "anomaly_detection",
        "system",
    }

    # Purchase Manager requesting inventory_control gets empty list
    res_pm_inv = client.get(
        "/api/v1/alerts?source_module=inventory_control",
        headers={"X-NEXORA-Workspace": "Purchase Manager"},
    )
    assert res_pm_inv.status_code == 200
    assert res_pm_inv.json()["total"] == 0

    # Pagination & product_id filter
    res_page = client.get(
        f"/api/v1/alerts?product_id={p1_id}&limit=2&offset=1",
        headers={"X-NEXORA-Workspace": "Store Manager (Admin)"},
    )
    assert res_page.status_code == 200
    assert res_page.json()["total"] == 4
    assert [i["severity"] for i in res_page.json()["items"]] == ["ELEVATED", "WARNING"]


def test_acknowledge_resolve_transitions_403_404_409_and_tier1_audit(
    client: TestClient, m15_session_factory: sessionmaker
) -> None:
    with m15_session_factory() as db:
        seeded = _seed_alerts(db)
        crit_id = seeded["crit"].id
        warn_id = seeded["warn"].id

    # 404 for missing ID
    r404 = client.patch(
        "/api/v1/alerts/99999/acknowledge",
        headers={"X-NEXORA-Workspace": "Store Manager (Admin)"},
    )
    assert r404.status_code == 404

    # 403 when Finance Staff tries to acknowledge procurement alert
    r403 = client.patch(
        f"/api/v1/alerts/{warn_id}/acknowledge",
        headers={"X-NEXORA-Workspace": "Finance Staff"},
    )
    assert r403.status_code == 403

    # Valid active -> acknowledged
    ack = client.patch(
        f"/api/v1/alerts/{crit_id}/acknowledge",
        headers={
            "X-NEXORA-Workspace": "Inventory Staff",
            "X-NEXORA-Operator-Ref": "inv-op-1",
            "X-Correlation-ID": "corr-ack-1",
        },
    )
    assert ack.status_code == 200
    assert ack.json()["alert_status"] == "acknowledged"
    assert ack.json()["acknowledged_workspace"] == "inventory_staff"
    assert ack.json()["acknowledged_operator_ref"] == "inv-op-1"

    # Concurrent / duplicate acknowledge returns 409 Conflict
    ack_dup = client.patch(
        f"/api/v1/alerts/{crit_id}/acknowledge",
        headers={"X-NEXORA-Workspace": "Inventory Staff"},
    )
    assert ack_dup.status_code == 409

    # Valid acknowledged -> resolved
    res = client.patch(
        f"/api/v1/alerts/{crit_id}/resolve",
        headers={
            "X-NEXORA-Workspace": "Store Manager (Admin)",
            "X-Operator-Ref": "mgr-1",
            "X-Correlation-ID": "corr-res-1",
        },
    )
    assert res.status_code == 200
    assert res.json()["alert_status"] == "resolved"
    assert res.json()["resolved_workspace"] == "store_manager"

    # Re-resolving returns 409
    res_dup = client.patch(
        f"/api/v1/alerts/{crit_id}/resolve",
        headers={"X-NEXORA-Workspace": "Store Manager (Admin)"},
    )
    assert res_dup.status_code == 409

    with m15_session_factory() as db:
        logs = db.execute(
            select(AuditLog).where(AuditLog.entity_id == str(crit_id)).order_by(AuditLog.id)
        ).scalars().all()
        assert [l.action for l in logs] == ["SYS03_ALERT_ACKNOWLEDGED", "SYS03_ALERT_RESOLVED"]
        assert logs[0].correlation_id == "corr-ack-1"
        assert logs[1].correlation_id == "corr-res-1"


def test_resolved_alert_allows_recreation_while_active_suppresses_duplicates(
    client: TestClient, m15_session_factory: sessionmaker
) -> None:
    scan_day = date(2026, 5, 18)
    with m15_session_factory() as db:
        prod = Product(
            stock_code="REC-1",
            description="Recreate SKU",
            lifecycle_stage="Maturity",
            current_unit_price=Decimal("50.00"),
            is_active=True,
            action_source="UI",
        )
        db.add(prod)
        db.flush()
        db.add(
            Inventory(
                product_id=prod.id,
                current_quantity=Decimal("2.0000"),
                reserved_quantity=Decimal("5.0000"),
            )
        )
        db.commit()

    # 1st scan creates alert
    s1 = client.post("/api/v1/intelligence/anomalies/scan", json={"scan_date": scan_day.isoformat()})
    assert s1.status_code == 200
    assert s1.json()["alerts_created_count"] == 1

    # 2nd scan suppresses duplicate active alert
    s2 = client.post("/api/v1/intelligence/anomalies/scan", json={"scan_date": scan_day.isoformat()})
    assert s2.status_code == 200
    assert s2.json()["alerts_created_count"] == 0
    assert s2.json()["alerts_suppressed_count"] == 1

    # Resolve the alert via SYS-03
    alerts = client.get(
        "/api/v1/alerts?source_module=anomaly_detection",
        headers={"X-NEXORA-Workspace": "Store Manager (Admin)"},
    ).json()["items"]
    alert_id = alerts[0]["id"]
    r_res = client.patch(
        f"/api/v1/alerts/{alert_id}/resolve",
        headers={"X-NEXORA-Workspace": "Store Manager (Admin)"},
    )
    assert r_res.status_code == 200

    # 3rd scan after resolution recreates a fresh active alert
    s3 = client.post("/api/v1/intelligence/anomalies/scan", json={"scan_date": scan_day.isoformat()})
    assert s3.status_code == 200
    assert s3.json()["alerts_created_count"] == 1


def test_background_monitoring_cycle_m09_m11_dedup_recreation_and_isolation(
    client: TestClient, m15_session_factory: sessionmaker
) -> None:
    from unittest.mock import patch
    from app.models.purchase_order import PurchaseOrder
    from app.models.supplier import Supplier
    from app.services.alert_service import alert_service

    with m15_session_factory() as db:
        p_out = Product(stock_code="SYS03-OUT", description="Out Of Stock Item", is_active=True)
        p_low = Product(stock_code="SYS03-LOW", description="Low Stock Item", is_active=True)
        sup = Supplier(supplier_name="Alert Vendor", lead_time_days=5, is_active=True)
        db.add_all([p_out, p_low, sup])
        db.flush()
        db.add_all([
            Inventory(
                product_id=p_out.id,
                current_quantity=Decimal("0.0000"),
                reserved_quantity=Decimal("0.0000"),
                minimum_stock=Decimal("5.0000"),
            ),
            Inventory(
                product_id=p_low.id,
                current_quantity=Decimal("3.0000"),
                reserved_quantity=Decimal("0.0000"),
                minimum_stock=Decimal("5.0000"),
            ),
            PurchaseOrder(
                po_number="PO-OVERDUE-1",
                supplier_id=sup.id,
                order_status="approved",
                order_date=date(2026, 1, 1),
                expected_delivery_date=date(2026, 1, 5),
                total_cost=Decimal("100.00"),
            ),
            PurchaseOrder(
                po_number="PO-ESC-1",
                supplier_id=sup.id,
                order_status="submitted",
                order_date=date(2026, 1, 10),
                escalation_required=True,
                escalation_reason="Above Tier 1 limit",
                total_cost=Decimal("50000.00"),
            ),
        ])
        db.commit()

    # 1. Background monitoring cycle creates M09 (2) and M11 (2) alerts
    with m15_session_factory() as db:
        c1 = alert_service.run_monitoring_cycle(db)
        assert c1 == {"inventory_created": 2, "procurement_created": 2}

        # 2. Repeated cycle suppresses duplicates
        c2 = alert_service.run_monitoring_cycle(db)
        assert c2 == {"inventory_created": 0, "procurement_created": 0}

    # 3. GET /api/v1/alerts returns persisted alerts WITHOUT calling evaluate_inventory_alerts
    with patch.object(alert_service, "evaluate_inventory_alerts", wraps=alert_service.evaluate_inventory_alerts) as spy_inv:
        r_inv = client.get("/api/v1/alerts", headers={"X-NEXORA-Workspace": "Inventory Staff"})
        assert r_inv.status_code == 200
        assert spy_inv.call_count == 0
        assert r_inv.json()["total"] == 2  # inventory_staff sees M09 only, not M11 procurement

    r_pm = client.get("/api/v1/alerts", headers={"X-NEXORA-Workspace": "Purchase Manager"})
    assert r_pm.status_code == 200
    assert r_pm.json()["total"] == 2  # purchase_manager sees M11 procurement alerts

    r_fin = client.get("/api/v1/alerts", headers={"X-NEXORA-Workspace": "Finance Staff"})
    assert r_fin.status_code == 200
    assert r_fin.json()["total"] == 0  # finance_staff sees neither M09 nor M11

    r_sm = client.get("/api/v1/alerts", headers={"X-NEXORA-Workspace": "Store Manager (Admin)"})
    assert r_sm.status_code == 200
    assert r_sm.json()["total"] == 4
    by_type = {item["alert_type"]: item for item in r_sm.json()["items"]}
    assert by_type["out_of_stock"]["severity"] == "CRITICAL"
    assert by_type["low_stock"]["severity"] == "WARNING"
    assert by_type["overdue_po"]["severity"] == "ELEVATED"
    assert by_type["po_escalation_required"]["severity"] == "WARNING"

    # 4. Resolving an alert allows the next monitoring cycle to recreate it if condition persists
    out_id = by_type["out_of_stock"]["id"]
    assert (
        client.patch(
            f"/api/v1/alerts/{out_id}/resolve",
            headers={"X-NEXORA-Workspace": "Store Manager (Admin)"},
        ).status_code
        == 200
    )
    with m15_session_factory() as db:
        c3 = alert_service.run_monitoring_cycle(db)
        assert c3 == {"inventory_created": 1, "procurement_created": 0}


def test_background_alert_monitor_lifespan_and_cycle_failure_resilience() -> None:
    import asyncio
    from unittest.mock import patch
    import app.main as main_mod

    # 1. Lifespan starts and stops _alert_monitor_task cleanly
    with patch.object(main_mod, "_execute_alert_monitoring_cycle", return_value={"inventory_created": 0, "procurement_created": 0}):
        with TestClient(app) as c:
            assert main_mod._alert_monitor_task is not None
            assert not main_mod._alert_monitor_task.done()
            assert c.get("/health").status_code == 200
        assert main_mod._alert_monitor_task is None

    # 2. A failed cycle logs a warning and continues running subsequent cycles
    calls = 0

    def flaky_cycle():
        nonlocal calls
        calls += 1
        if calls == 1:
            raise RuntimeError("transient db error")
        return {"inventory_created": 1, "procurement_created": 0}

    async def _run_two_cycles():
        stop_ev = asyncio.Event()
        with patch.object(main_mod, "_execute_alert_monitoring_cycle", side_effect=flaky_cycle):
            task = asyncio.create_task(
                main_mod._run_alert_monitor_loop(stop_ev, interval_seconds=1, initial_delay_seconds=0)
            )
            await asyncio.sleep(1.3)
            stop_ev.set()
            await asyncio.wait_for(task, timeout=3.0)

    asyncio.run(_run_two_cycles())
    assert calls >= 2
