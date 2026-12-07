"""Business Logic Service for SYS-03 — Smart Alerts (DDR-08, DDR-10)."""

from __future__ import annotations

from decimal import Decimal
from datetime import date, datetime, timezone
from typing import Dict, Optional, Tuple
import uuid

from sqlalchemy import case, func, select, update
from sqlalchemy.orm import Session

from app.models.inventory import Inventory
from app.models.monitoring import Alert
from app.models.product import Product
from app.models.purchase_order import PurchaseOrder
from app.schemas.alert import AlertResponse, PaginatedAlertResponse
from app.services.contracts import AuditEventPayload, AuditServiceProtocol

WORKSPACE_ALLOWED_MODULES: Dict[str, Tuple[str, ...]] = {
    "store_manager": (
        "inventory_control",
        "predictive_planner",
        "anomaly_detection",
        "lifecycle_intelligence",
        "procurement",
        "demand_forecasting",
        "system",
    ),
    "inventory_staff": (
        "inventory_control",
        "predictive_planner",
        "anomaly_detection",
        "lifecycle_intelligence",
    ),
    "purchase_manager": (
        "predictive_planner",
        "procurement",
        "demand_forecasting",
        "anomaly_detection",
    ),
    "finance_staff": (
        "anomaly_detection",
        "system",
    ),
}


class AlertNotFoundError(KeyError):
    """Raised when target alert_id does not exist (HTTP 404)."""


class AlertForbiddenError(PermissionError):
    """Raised when workspace is not permitted to access/mutate the alert (HTTP 403)."""


class AlertConflictError(RuntimeError):
    """Raised on invalid alert status transition or concurrent state change (HTTP 409)."""


def _allowed_modules_for_workspace(workspace: Optional[str]) -> Optional[Tuple[str, ...]]:
    if workspace is None or workspace == "store_manager":
        return None
    return WORKSPACE_ALLOWED_MODULES.get(workspace, ())


def _to_response(
    alert: Alert,
    stock_code: Optional[str] = None,
    description: Optional[str] = None,
) -> AlertResponse:
    return AlertResponse(
        id=alert.id,
        product_id=alert.product_id,
        stock_code=stock_code,
        description=description,
        anomaly_event_id=alert.anomaly_event_id,
        purchase_order_id=alert.purchase_order_id,
        source_module=alert.source_module,  # type: ignore[arg-type]
        alert_type=alert.alert_type,
        severity=alert.severity,  # type: ignore[arg-type]
        dedup_key=alert.dedup_key,
        title=alert.title,
        message=alert.message,
        alert_status=alert.alert_status,  # type: ignore[arg-type]
        created_source=alert.created_source,
        acknowledged_workspace=alert.acknowledged_workspace,
        acknowledged_operator_ref=alert.acknowledged_operator_ref,
        resolved_workspace=alert.resolved_workspace,
        resolved_operator_ref=alert.resolved_operator_ref,
        acknowledged_at=alert.acknowledged_at,
        resolved_at=alert.resolved_at,
        created_at=alert.created_at,
    )


class AlertService:
    """Service implementing SYS-03 Smart Alerts listing, acknowledgement, and resolution."""

    def evaluate_inventory_alerts(self, db: Session) -> int:
        """Evaluate active M09 inventory thresholds and emit deduplicated SYS-03 alerts."""
        rows = db.execute(
            select(
                Product.id,
                Product.stock_code,
                Product.description,
                Inventory.current_quantity,
                Inventory.reserved_quantity,
                Inventory.minimum_stock,
            )
            .join(Inventory, Inventory.product_id == Product.id)
            .where(
                Product.is_active.is_(True),
                (Inventory.current_quantity - Inventory.reserved_quantity) <= Inventory.minimum_stock,
            )
        ).all()
        if not rows:
            return 0

        existing_keys = set(
            db.execute(
                select(Alert.dedup_key).where(
                    Alert.source_module == "inventory_control",
                    Alert.alert_status.in_(("active", "acknowledged")),
                )
            )
            .scalars()
            .all()
        )

        created = 0
        for row in rows:
            available = Decimal(row.current_quantity) - Decimal(row.reserved_quantity)
            min_stock = Decimal(row.minimum_stock)
            if available <= Decimal("0"):
                alert_type = "out_of_stock"
                severity = "CRITICAL"
                dedup_key = f"inventory_control:stockout:{row.id}"
                title = f"Out of stock: {row.stock_code}"
                message = (
                    f"{row.description} ({row.stock_code}) has {available} available "
                    f"(minimum threshold: {min_stock})."
                )
            else:
                alert_type = "low_stock"
                severity = "WARNING"
                dedup_key = f"inventory_control:low_stock:{row.id}"
                title = f"Low stock: {row.stock_code}"
                message = (
                    f"{row.description} ({row.stock_code}) has {available} available "
                    f"at or below minimum threshold ({min_stock})."
                )

            if dedup_key in existing_keys:
                continue

            db.add(
                Alert(
                    product_id=row.id,
                    source_module="inventory_control",
                    alert_type=alert_type,
                    severity=severity,
                    dedup_key=dedup_key,
                    title=title[:200],
                    message=message,
                    alert_status="active",
                    created_source="SYSTEM",
                )
            )
            existing_keys.add(dedup_key)
            created += 1

        if created > 0:
            db.commit()
        return created

    def evaluate_procurement_alerts(self, db: Session, *, today: Optional[date] = None) -> int:
        """Evaluate M11 overdue approved/partial POs and escalation-required submitted POs."""
        ref_date = today or date.today()
        overdue_pos = db.execute(
            select(PurchaseOrder).where(
                PurchaseOrder.order_status.in_(("approved", "partially_received")),
                PurchaseOrder.expected_delivery_date.is_not(None),
                PurchaseOrder.expected_delivery_date < ref_date,
            )
        ).scalars().all()
        escalation_pos = db.execute(
            select(PurchaseOrder).where(
                PurchaseOrder.order_status == "submitted",
                PurchaseOrder.escalation_required.is_(True),
            )
        ).scalars().all()

        if not overdue_pos and not escalation_pos:
            return 0

        existing_keys = set(
            db.execute(
                select(Alert.dedup_key).where(
                    Alert.source_module == "procurement",
                    Alert.alert_status.in_(("active", "acknowledged")),
                )
            )
            .scalars()
            .all()
        )

        created = 0
        for po in overdue_pos:
            dedup_key = f"procurement:overdue_po:{po.id}"
            if dedup_key in existing_keys:
                continue
            db.add(
                Alert(
                    purchase_order_id=po.id,
                    source_module="procurement",
                    alert_type="overdue_po",
                    severity="ELEVATED",
                    dedup_key=dedup_key,
                    title=f"Overdue PO: {po.po_number}"[:200],
                    message=(
                        f"Purchase order {po.po_number} ({po.order_status}) passed expected delivery "
                        f"date {po.expected_delivery_date}."
                    ),
                    alert_status="active",
                    created_source="SYSTEM",
                )
            )
            existing_keys.add(dedup_key)
            created += 1

        for po in escalation_pos:
            dedup_key = f"procurement:escalation:{po.id}"
            if dedup_key in existing_keys:
                continue
            reason = po.escalation_reason or "Store Manager escalation approval required."
            db.add(
                Alert(
                    purchase_order_id=po.id,
                    source_module="procurement",
                    alert_type="po_escalation_required",
                    severity="WARNING",
                    dedup_key=dedup_key,
                    title=f"PO escalation required: {po.po_number}"[:200],
                    message=f"Submitted PO {po.po_number} requires Store Manager review: {reason}",
                    alert_status="active",
                    created_source="SYSTEM",
                )
            )
            existing_keys.add(dedup_key)
            created += 1

        if created > 0:
            db.commit()
        return created

    def run_monitoring_cycle(self, db: Session) -> Dict[str, int]:
        """Run one periodic SYS-03 monitoring cycle across M09 and M11."""
        inv_created = self.evaluate_inventory_alerts(db)
        po_created = self.evaluate_procurement_alerts(db)
        return {"inventory_created": inv_created, "procurement_created": po_created}

    def list_alerts(
        self,
        db: Session,
        workspace: Optional[str] = None,
        alert_status: Optional[str] = None,
        severity: Optional[str] = None,
        source_module: Optional[str] = None,
        product_id: Optional[int] = None,
        limit: int = 50,
        offset: int = 0,
    ) -> PaginatedAlertResponse:
        allowed_modules = _allowed_modules_for_workspace(workspace)
        if allowed_modules is not None and source_module is not None and source_module not in allowed_modules:
            return PaginatedAlertResponse(
                items=[],
                total=0,
                active_count=0,
                limit=limit,
                offset=offset,
                severity_counts={},
            )

        base_filters = []
        if allowed_modules is not None:
            base_filters.append(Alert.source_module.in_(allowed_modules))
        if severity:
            base_filters.append(Alert.severity == severity)
        if source_module:
            base_filters.append(Alert.source_module == source_module)
        if product_id is not None:
            base_filters.append(Alert.product_id == product_id)

        full_filters = list(base_filters)
        if alert_status:
            full_filters.append(Alert.alert_status == alert_status)

        severity_rank = case(
            (Alert.severity == "CRITICAL", 0),
            (Alert.severity == "ELEVATED", 1),
            (Alert.severity == "WARNING", 2),
            (Alert.severity == "INFO", 3),
            else_=4,
        )

        stmt = select(Alert, Product.stock_code, Product.description).outerjoin(
            Product, Alert.product_id == Product.id
        )
        count_stmt = select(func.count()).select_from(Alert)
        sev_stmt = select(Alert.severity, func.count()).group_by(Alert.severity)
        active_stmt = select(func.count()).select_from(Alert).where(Alert.alert_status == "active")

        for cond in full_filters:
            stmt = stmt.where(cond)
            count_stmt = count_stmt.where(cond)
            sev_stmt = sev_stmt.where(cond)
        for cond in base_filters:
            active_stmt = active_stmt.where(cond)

        total = int(db.execute(count_stmt).scalar_one())
        active_count = int(db.execute(active_stmt).scalar_one())
        sev_counts = {sev: int(cnt) for sev, cnt in db.execute(sev_stmt).all()}

        rows = db.execute(
            stmt.order_by(severity_rank, Alert.created_at.desc(), Alert.id.desc())
            .limit(limit)
            .offset(offset)
        ).all()

        return PaginatedAlertResponse(
            items=[_to_response(a, sc, desc) for a, sc, desc in rows],
            total=total,
            active_count=active_count,
            limit=limit,
            offset=offset,
            severity_counts=sev_counts,
        )

    def _check_workspace_access(self, alert: Alert, workspace: Optional[str]) -> None:
        allowed = _allowed_modules_for_workspace(workspace)
        if allowed is not None and alert.source_module not in allowed:
            raise AlertForbiddenError(
                f"Workspace '{workspace}' is not permitted to manage '{alert.source_module}' alerts."
            )

    def acknowledge_alert(
        self,
        db: Session,
        alert_id: int,
        audit_service: AuditServiceProtocol,
        workspace: Optional[str] = None,
        operator_ref: Optional[str] = None,
        correlation_id: Optional[str] = None,
    ) -> AlertResponse:
        alert = db.execute(
            select(Alert).where(Alert.id == alert_id).with_for_update()
        ).scalar_one_or_none()
        if alert is None:
            raise AlertNotFoundError(f"Alert {alert_id} not found.")
        self._check_workspace_access(alert, workspace)

        if alert.alert_status != "active":
            raise AlertConflictError(
                f"Only 'active' alerts can be acknowledged (current status: '{alert.alert_status}')."
            )

        now = datetime.now(timezone.utc).replace(tzinfo=None)
        before_state = {"alert_status": alert.alert_status, "acknowledged_at": None}

        # Atomic conditional UPDATE prevents concurrent overwrite
        result = db.execute(
            update(Alert)
            .where(Alert.id == alert_id, Alert.alert_status == "active")
            .values(
                alert_status="acknowledged",
                acknowledged_at=now,
                acknowledged_workspace=workspace,
                acknowledged_operator_ref=operator_ref,
            )
        )
        if result.rowcount != 1:
            db.rollback()
            raise AlertConflictError("Alert was concurrently modified by another operation.")

        db.expire(alert)
        updated = db.execute(
            select(Alert, Product.stock_code, Product.description)
            .outerjoin(Product, Alert.product_id == Product.id)
            .where(Alert.id == alert_id)
        ).first()
        assert updated is not None
        alert_obj, sc, desc = updated

        audit_service.record_tier1_event(
            db,
            AuditEventPayload(
                module="SYS-03",
                action="SYS03_ALERT_ACKNOWLEDGED",
                entity_type="alerts",
                entity_id=str(alert_id),
                outcome="SUCCESS",
                action_source="API",
                correlation_id=correlation_id or str(uuid.uuid4()),
                selected_workspace=workspace,
                operator_ref=operator_ref,
                before_values=before_state,
                after_values={
                    "alert_status": "acknowledged",
                    "acknowledged_at": now.isoformat(),
                    "acknowledged_workspace": workspace,
                },
            ),
        )
        db.commit()
        return _to_response(alert_obj, sc, desc)

    def resolve_alert(
        self,
        db: Session,
        alert_id: int,
        audit_service: AuditServiceProtocol,
        workspace: Optional[str] = None,
        operator_ref: Optional[str] = None,
        correlation_id: Optional[str] = None,
    ) -> AlertResponse:
        alert = db.execute(
            select(Alert).where(Alert.id == alert_id).with_for_update()
        ).scalar_one_or_none()
        if alert is None:
            raise AlertNotFoundError(f"Alert {alert_id} not found.")
        self._check_workspace_access(alert, workspace)

        if alert.alert_status == "resolved":
            raise AlertConflictError("Alert is already resolved.")

        now = datetime.now(timezone.utc).replace(tzinfo=None)
        before_state = {
            "alert_status": alert.alert_status,
            "resolved_at": None,
        }

        result = db.execute(
            update(Alert)
            .where(Alert.id == alert_id, Alert.alert_status.in_(("active", "acknowledged")))
            .values(
                alert_status="resolved",
                resolved_at=now,
                resolved_workspace=workspace,
                resolved_operator_ref=operator_ref,
            )
        )
        if result.rowcount != 1:
            db.rollback()
            raise AlertConflictError("Alert was concurrently resolved by another operation.")

        db.expire(alert)
        updated = db.execute(
            select(Alert, Product.stock_code, Product.description)
            .outerjoin(Product, Alert.product_id == Product.id)
            .where(Alert.id == alert_id)
        ).first()
        assert updated is not None
        alert_obj, sc, desc = updated

        audit_service.record_tier1_event(
            db,
            AuditEventPayload(
                module="SYS-03",
                action="SYS03_ALERT_RESOLVED",
                entity_type="alerts",
                entity_id=str(alert_id),
                outcome="SUCCESS",
                action_source="API",
                correlation_id=correlation_id or str(uuid.uuid4()),
                selected_workspace=workspace,
                operator_ref=operator_ref,
                before_values=before_state,
                after_values={
                    "alert_status": "resolved",
                    "resolved_at": now.isoformat(),
                    "resolved_workspace": workspace,
                },
            ),
        )
        db.commit()
        return _to_response(alert_obj, sc, desc)


alert_service = AlertService()
