"""Isolated SQLite API tests for SYS-02 Centralized History & Audit endpoints."""

from __future__ import annotations

from fastapi.testclient import TestClient

from app.db.session import get_db
from app.main import app
from app.services.audit_service import AuditService, OutboxWorker
from app.services.contracts import AuditEventPayload
from tests.demo_user_helpers import LegacyAuthorizedTestClient, ensure_demo_users
from tests.test_stage_b1_6_sys02_audit_and_worker import _sqlite_audit_session_factory


def test_sys02_history_and_outbox_endpoints_auth_filtering_pagination_and_redaction():
    SessionLocal = _sqlite_audit_session_factory()
    ensure_demo_users(SessionLocal)
    svc = AuditService()
    worker = OutboxWorker()

    with SessionLocal() as s, s.begin():
        svc.record_tier1_event(
            s,
            AuditEventPayload(
                module="M09",
                action="STOCK_ADJUSTED",
                entity_type="inventory",
                entity_id="42",
                outcome="SUCCESS",
                action_source="UI",
                selected_workspace="inventory_staff",
                operator_ref="inv-op-1",
                correlation_id="corr-sys02-1",
                before_values={"current_quantity": "10.0000", "api_key": "secret-123"},
                after_values={"current_quantity": "15.0000", "token": "tok-xyz"},
            ),
        )
        svc.record_tier2_event(
            s,
            AuditEventPayload(
                module="M01",
                action="PRODUCT_CREATED",
                entity_type="product",
                entity_id="101",
                outcome="SUCCESS",
                action_source="UI",
                selected_workspace="store_manager",
                operator_ref="mgr-1",
                correlation_id="corr-sys02-2",
                after_values={"stock_code": "SKU-101", "password": "raw-password"},
            ),
        )
        # Second Tier 2 entry left pending in outbox
        svc.record_tier2_event(
            s,
            AuditEventPayload(
                module="M03",
                action="CUSTOMER_CREATED",
                entity_type="customer",
                entity_id="77",
                outcome="SUCCESS",
                action_source="UI",
                selected_workspace="store_manager",
                operator_ref="mgr-1",
                correlation_id="corr-sys02-3",
                after_values={"customer_name": "Acme Retail", "secret": "s3cr3t"},
            ),
        )

    # Deliver only the first outbox row so we have both delivered and pending rows
    worker.claim_and_deliver_one(SessionLocal)

    def _override_db():
        db = SessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = _override_db
    try:
        raw_client = TestClient(app)
        # 1. Omitted demo-user/workspace header is rejected with 403
        assert raw_client.get("/api/v1/history").status_code == 403
        assert raw_client.get("/api/v1/history/outbox").status_code == 403

        client = LegacyAuthorizedTestClient(app)
        if True:
            forbidden = client.get("/api/v1/history", headers={"X-NEXORA-Workspace": "inventory_staff"})
            assert forbidden.status_code == 403
            forbidden_outbox = client.get("/api/v1/history/outbox", headers={"X-NEXORA-Workspace": "finance_staff"})
            assert forbidden_outbox.status_code == 403

            # 2. Immutability: no write/delete methods allowed
            assert client.post("/api/v1/history", headers={"X-NEXORA-Workspace": "store_manager"}).status_code == 405
            assert client.delete("/api/v1/history", headers={"X-NEXORA-Workspace": "store_manager"}).status_code == 405

            # 3. Store Manager query returns real records with redacted sensitive fields
            resp = client.get("/api/v1/history?limit=1&offset=0", headers={"X-NEXORA-Workspace": "store_manager"})
            assert resp.status_code == 200
            body = resp.json()
            assert body["total"] == 2
            assert len(body["items"]) == 1
            assert "Uninstrumented actions" in body["coverage_notice"]

            # Filter by module=M09 and check redaction
            m09_resp = client.get("/api/v1/history?module=M09", headers={"X-NEXORA-Workspace": "store_manager"})
            assert m09_resp.status_code == 200
            m09_items = m09_resp.json()["items"]
            assert len(m09_items) == 1
            assert m09_items[0]["before_values"]["api_key"] == "[REDACTED]"
            assert m09_items[0]["after_values"]["token"] == "[REDACTED]"
            assert m09_items[0]["operator_ref"] == "inv-op-1"

            # 4. Outbox endpoint returns status_counts, redacted payload, and manual_replay_enabled=False
            outbox_resp = client.get("/api/v1/history/outbox", headers={"X-NEXORA-Workspace": "store_manager"})
            assert outbox_resp.status_code == 200
            outbox_body = outbox_resp.json()
            assert outbox_body["manual_replay_enabled"] is False
            assert outbox_body["status_counts"]["delivered"] == 1
            assert outbox_body["status_counts"]["pending"] == 1
            pending_only = client.get(
                "/api/v1/history/outbox?status=pending",
                headers={"X-NEXORA-Workspace": "store_manager"},
            )
            assert pending_only.status_code == 200
            assert pending_only.json()["total"] == 1
            assert pending_only.json()["items"][0]["payload"]["after_values"]["secret"] == "[REDACTED]"
    finally:
        app.dependency_overrides.pop(get_db, None)
