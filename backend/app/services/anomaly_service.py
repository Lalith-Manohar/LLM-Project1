"""Business Logic Service for M15 — Anomaly Detection (DDR-08, DDR-09, DDR-10).

Implements hybrid deterministic-rule + statistical z-score anomaly detection across:
- Demand spikes & drops (DDR-06 one_time_bulk/tender & is_censored_demand aware)
- Return surges (excess_stock vs defective/damaged separated; 'C' cancellations isolated)
- Cancellation surges (store-wide Orders + 'C'-prefix Transactions)
- Inventory integrity & rapid depletion (Inventory + InventoryMovement)
- Procurement variance (supplier-specific purchase_price & DDR-09 PO split signals)
- Bounded operational_settings config + reset-to-default with Tier 1 AuditService
- Immutable AnomalyEvent persistence & unresolved Alert duplicate suppression (SYS-03)
"""

from __future__ import annotations

from collections import defaultdict
from datetime import date, datetime, timedelta
from decimal import Decimal, ROUND_HALF_UP
import math
from typing import Any, Dict, List, Optional, Tuple
import uuid

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.inventory import Inventory
from app.models.inventory_movement import InventoryMovement
from app.models.monitoring import Alert, AnomalyEvent
from app.models.operational_setting import OperationalSetting
from app.models.order import Order, OrderItem
from app.models.product import Product
from app.models.purchase_order import (
    PurchaseOrder,
    PurchaseOrderItem,
    PurchaseOrderReceipt,
    PurchaseOrderReceiptItem,
)
from app.models.returns import Return, ReturnItem
from app.models.supplier_product import SupplierProduct
from app.models.transaction import Transaction, TransactionItem
from app.schemas.anomaly import (
    AnomalyConfigResponse,
    AnomalyConfigUpdate,
    AnomalyEventResponse,
    AnomalyScanResponse,
    AnomalySeverityLiteral,
    PaginatedAnomalyResponse,
)
from app.services.contracts import AuditEventPayload, AuditServiceProtocol

ZERO = Decimal("0.0000")

# Approved DDR-08 default configuration and min/max bounds
M15_SETTING_SPECS: Dict[str, Dict[str, Any]] = {
    "anomaly_rolling_window_days": {"default": 30, "min": Decimal("7"), "max": Decimal("90"), "type": "int"},
    "anomaly_min_sample_days": {"default": 5, "min": Decimal("3"), "max": Decimal("30"), "type": "int"},
    "anomaly_z_threshold": {"default": Decimal("2.50"), "min": Decimal("1.50"), "max": Decimal("5.00"), "type": "decimal"},
    "anomaly_price_variance_pct": {"default": Decimal("20.00"), "min": Decimal("5.00"), "max": Decimal("100.00"), "type": "decimal"},
    "anomaly_return_surge_ratio": {"default": Decimal("2.00"), "min": Decimal("1.20"), "max": Decimal("10.00"), "type": "decimal"},
    "anomaly_cancel_surge_ratio": {"default": Decimal("2.00"), "min": Decimal("1.20"), "max": Decimal("10.00"), "type": "decimal"},
    "anomaly_depletion_ratio": {"default": Decimal("0.75"), "min": Decimal("0.25"), "max": Decimal("1.00"), "type": "decimal"},
}


class AnomalyValidationError(ValueError):
    """Raised on invalid filters or out-of-bounds anomaly configuration (HTTP 422)."""


def _q4(val: Decimal) -> Decimal:
    return val.quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)


def _classify_severity(score: Decimal) -> AnomalySeverityLiteral:
    if score >= Decimal("4.0000"):
        return "CRITICAL"
    if score >= Decimal("3.0000"):
        return "HIGH"
    if score >= Decimal("2.0000"):
        return "MEDIUM"
    return "LOW"


def _zscore_stats(values: List[Decimal]) -> Tuple[Decimal, Decimal]:
    if not values:
        return ZERO, ZERO
    floats = [float(v) for v in values]
    mean_v = sum(floats) / len(floats)
    variance = sum((x - mean_v) ** 2 for x in floats) / len(floats)
    std_v = math.sqrt(variance)
    return _q4(Decimal(str(mean_v))), _q4(Decimal(str(std_v)))


def _event_to_response(
    ev: AnomalyEvent,
    stock_code: Optional[str] = None,
    description: Optional[str] = None,
) -> AnomalyEventResponse:
    return AnomalyEventResponse(
        id=ev.id,
        product_id=ev.product_id,
        stock_code=stock_code,
        description=description,
        reference_type=ev.reference_type,
        reference_id=ev.reference_id,
        anomaly_type=ev.anomaly_type,  # type: ignore[arg-type]
        detection_method=ev.detection_method,  # type: ignore[arg-type]
        severity=ev.severity,  # type: ignore[arg-type]
        detection_date=ev.detection_date,
        observed_value=Decimal(str(ev.observed_value)),
        expected_baseline=Decimal(str(ev.expected_baseline)) if ev.expected_baseline is not None else None,
        deviation_score=Decimal(str(ev.deviation_score)) if ev.deviation_score is not None else None,
        is_censored_context=bool(ev.is_censored_context),
        details=ev.details or {},
        applied_thresholds_snapshot=ev.applied_thresholds_snapshot,
        action_source=ev.action_source,
        detected_at=ev.detected_at,
    )


class AnomalyService:
    """Service implementing M15 — Anomaly Detection."""

    def get_config(self, db: Session) -> AnomalyConfigResponse:
        rows = (
            db.execute(
                select(OperationalSetting).where(
                    OperationalSetting.setting_key.in_(M15_SETTING_SPECS.keys())
                )
            )
            .scalars()
            .all()
        )
        by_key = {r.setting_key: r.setting_value for r in rows}
        resolved: Dict[str, Any] = {}
        for key, spec in M15_SETTING_SPECS.items():
            raw = by_key.get(key, spec["default"])
            resolved[key] = int(raw) if spec["type"] == "int" else Decimal(str(raw))
        return AnomalyConfigResponse(**resolved)

    def _upsert_setting(
        self,
        db: Session,
        key: str,
        value: Any,
        workspace: Optional[str],
        operator_ref: Optional[str],
    ) -> None:
        spec = M15_SETTING_SPECS[key]
        serialized = int(value) if spec["type"] == "int" else str(value)
        default_serialized = int(spec["default"]) if spec["type"] == "int" else str(spec["default"])
        existing = db.execute(
            select(OperationalSetting).where(OperationalSetting.setting_key == key)
        ).scalar_one_or_none()
        if existing is None:
            db.add(
                OperationalSetting(
                    setting_key=key,
                    setting_value=serialized,
                    default_value=default_serialized,
                    min_bound=spec["min"],
                    max_bound=spec["max"],
                    value_type="INTEGER" if spec["type"] == "int" else "DECIMAL",
                    domain="anomaly",
                    description=f"M15 anomaly detection setting: {key}",
                    selected_workspace=workspace,
                    action_source="API",
                    operator_ref=operator_ref,
                )
            )
        else:
            existing.setting_value = serialized
            existing.selected_workspace = workspace
            existing.action_source = "API"
            existing.operator_ref = operator_ref

    def update_config(
        self,
        db: Session,
        payload: AnomalyConfigUpdate,
        audit_service: AuditServiceProtocol,
        workspace: Optional[str] = None,
        operator_ref: Optional[str] = None,
        correlation_id: Optional[str] = None,
    ) -> AnomalyConfigResponse:
        before = self.get_config(db)
        updates = payload.model_dump(exclude_none=True)
        if not updates:
            raise AnomalyValidationError("At least one anomaly configuration field must be provided.")

        for key, val in updates.items():
            spec = M15_SETTING_SPECS[key]
            num_val = Decimal(str(val))
            if num_val < spec["min"] or num_val > spec["max"]:
                raise AnomalyValidationError(
                    f"Setting '{key}' value {val} is outside allowed bounds [{spec['min']}, {spec['max']}]."
                )
            self._upsert_setting(db, key, val, workspace, operator_ref)

        db.flush()
        after = self.get_config(db)
        audit_service.record_tier1_event(
            db,
            AuditEventPayload(
                module="M15",
                action="M15_CONFIG_UPDATED",
                entity_type="operational_settings",
                entity_id=None,
                outcome="success",
                action_source="API",
                correlation_id=correlation_id or str(uuid.uuid4()),
                selected_workspace=workspace,
                operator_ref=operator_ref,
                before_values=before.model_dump(mode="json"),
                after_values=after.model_dump(mode="json"),
            ),
        )
        db.commit()
        return after

    def reset_config(
        self,
        db: Session,
        audit_service: AuditServiceProtocol,
        workspace: Optional[str] = None,
        operator_ref: Optional[str] = None,
        correlation_id: Optional[str] = None,
    ) -> AnomalyConfigResponse:
        before = self.get_config(db)
        for key, spec in M15_SETTING_SPECS.items():
            self._upsert_setting(db, key, spec["default"], workspace, operator_ref)

        db.flush()
        after = self.get_config(db)
        audit_service.record_tier1_event(
            db,
            AuditEventPayload(
                module="M15",
                action="M15_CONFIG_RESET",
                entity_type="operational_settings",
                entity_id=None,
                outcome="success",
                action_source="API",
                correlation_id=correlation_id or str(uuid.uuid4()),
                selected_workspace=workspace,
                operator_ref=operator_ref,
                before_values=before.model_dump(mode="json"),
                after_values=after.model_dump(mode="json"),
            ),
        )
        db.commit()
        return after

    def list_anomalies(
        self,
        db: Session,
        anomaly_type: Optional[str] = None,
        detection_method: Optional[str] = None,
        severity: Optional[str] = None,
        product_id: Optional[int] = None,
        start_date: Optional[date] = None,
        end_date: Optional[date] = None,
        limit: int = 50,
        offset: int = 0,
    ) -> PaginatedAnomalyResponse:
        if start_date is not None and end_date is not None and start_date > end_date:
            raise AnomalyValidationError("start_date cannot be greater than end_date.")

        stmt = select(AnomalyEvent, Product.stock_code, Product.description).outerjoin(
            Product, AnomalyEvent.product_id == Product.id
        )
        count_stmt = select(func.count()).select_from(AnomalyEvent)

        filters = []
        if anomaly_type:
            filters.append(AnomalyEvent.anomaly_type == anomaly_type)
        if detection_method:
            filters.append(AnomalyEvent.detection_method == detection_method)
        if severity:
            filters.append(AnomalyEvent.severity == severity)
        if product_id is not None:
            filters.append(AnomalyEvent.product_id == product_id)
        if start_date is not None:
            filters.append(AnomalyEvent.detection_date >= start_date)
        if end_date is not None:
            filters.append(AnomalyEvent.detection_date <= end_date)

        for cond in filters:
            stmt = stmt.where(cond)
            count_stmt = count_stmt.where(cond)

        total = int(db.execute(count_stmt).scalar_one())
        rows = db.execute(
            stmt.order_by(AnomalyEvent.detection_date.desc(), AnomalyEvent.id.desc())
            .limit(limit)
            .offset(offset)
        ).all()

        # Aggregate counts over filtered set
        sev_stmt = select(AnomalyEvent.severity, func.count()).group_by(AnomalyEvent.severity)
        type_stmt = select(AnomalyEvent.anomaly_type, func.count()).group_by(AnomalyEvent.anomaly_type)
        for cond in filters:
            sev_stmt = sev_stmt.where(cond)
            type_stmt = type_stmt.where(cond)

        sev_counts = {sev: int(cnt) for sev, cnt in db.execute(sev_stmt).all()}
        type_counts = {atype: int(cnt) for atype, cnt in db.execute(type_stmt).all()}

        items = [_event_to_response(ev, sc, desc) for ev, sc, desc in rows]
        return PaginatedAnomalyResponse(
            items=items,
            total=total,
            limit=limit,
            offset=offset,
            severity_counts=sev_counts,
            type_counts=type_counts,
        )

    def _find_existing_event(
        self,
        db: Session,
        product_id: Optional[int],
        reference_type: Optional[str],
        reference_id: Optional[int],
        anomaly_type: str,
        detection_date: date,
    ) -> Optional[AnomalyEvent]:
        stmt = select(AnomalyEvent).where(
            AnomalyEvent.anomaly_type == anomaly_type,
            AnomalyEvent.detection_date == detection_date,
        )
        stmt = stmt.where(
            AnomalyEvent.product_id.is_(None) if product_id is None else AnomalyEvent.product_id == product_id
        )
        stmt = stmt.where(
            AnomalyEvent.reference_type.is_(None)
            if reference_type is None
            else AnomalyEvent.reference_type == reference_type
        )
        stmt = stmt.where(
            AnomalyEvent.reference_id.is_(None)
            if reference_id is None
            else AnomalyEvent.reference_id == reference_id
        )
        return db.execute(stmt).scalars().first()

    def _dispatch_alert_if_needed(
        self,
        db: Session,
        ev: AnomalyEvent,
        stock_code: Optional[str],
    ) -> bool:
        """Create an Alert for SYS-03 if no unresolved alert exists for this dedup_key.

        Returns True if a new Alert was created, False if suppressed as duplicate.
        """
        dedup_key = (
            f"m15:{ev.anomaly_type}:{ev.product_id or 'store'}:"
            f"{ev.reference_type or 'none'}:{ev.reference_id or 'none'}"
        )[:160]
        existing_open = db.execute(
            select(Alert.id).where(
                Alert.dedup_key == dedup_key,
                Alert.alert_status.in_(("active", "acknowledged")),
            )
        ).first()
        if existing_open is not None:
            return False

        sev_map = {"LOW": "INFO", "MEDIUM": "WARNING", "HIGH": "ELEVATED", "CRITICAL": "CRITICAL"}
        target_label = stock_code or "Store-Wide"
        alert = Alert(
            product_id=ev.product_id,
            anomaly_event_id=ev.id,
            purchase_order_id=ev.reference_id if ev.reference_type == "purchase_order" else None,
            source_module="anomaly_detection",
            alert_type=ev.anomaly_type,
            severity=sev_map.get(ev.severity, "WARNING"),
            dedup_key=dedup_key,
            title=f"{ev.anomaly_type.replace('_', ' ').title()} ({target_label})"[:150],
            message=(
                f"Detected {ev.anomaly_type} on {ev.detection_date} "
                f"(observed={ev.observed_value}, baseline={ev.expected_baseline})."
            ),
            alert_status="active",
            created_source="SYSTEM",
        )
        try:
            with db.begin_nested():
                db.add(alert)
                db.flush()
            return True
        except IntegrityError:
            return False

    def run_scan(
        self,
        db: Session,
        audit_service: AuditServiceProtocol,
        scan_date: Optional[date] = None,
        emit_alerts: bool = True,
        workspace: Optional[str] = None,
        operator_ref: Optional[str] = None,
        correlation_id: Optional[str] = None,
    ) -> AnomalyScanResponse:
        target_date = scan_date or date.today()
        cfg = self.get_config(db)
        snapshot = cfg.model_dump(mode="json")
        window_start = target_date - timedelta(days=cfg.anomaly_rolling_window_days)

        products = {
            p.id: p for p in db.execute(select(Product).where(Product.is_active.is_(True))).scalars().all()
        }
        candidates: List[Dict[str, Any]] = []

        # 1. Demand Spike & Demand Drop (M15-01, M15-02)
        self._detect_demand_anomalies(db, cfg, target_date, window_start, products, candidates)
        # 2. Return Surge (M15-03)
        self._detect_return_surges(db, cfg, target_date, window_start, candidates)
        # 3. Cancellation Surge (M15-04)
        self._detect_cancellation_surge(db, cfg, target_date, window_start, candidates)
        # 4. Inventory Integrity & Rapid Depletion (M15-05)
        self._detect_inventory_anomalies(db, cfg, target_date, candidates)
        # 5. Procurement Variance & PO Split Signals (M15-12)
        self._detect_procurement_variance(db, cfg, target_date, candidates)

        created_events: List[AnomalyEvent] = []
        deduplicated_count = 0
        alerts_created = 0
        alerts_suppressed = 0

        for cand in candidates:
            existing = self._find_existing_event(
                db,
                product_id=cand.get("product_id"),
                reference_type=cand.get("reference_type"),
                reference_id=cand.get("reference_id"),
                anomaly_type=cand["anomaly_type"],
                detection_date=target_date,
            )
            if existing is not None:
                deduplicated_count += 1
                if emit_alerts:
                    sc = products[existing.product_id].stock_code if existing.product_id in products else None
                    if self._dispatch_alert_if_needed(db, existing, sc):
                        alerts_created += 1
                    else:
                        alerts_suppressed += 1
                continue

            ev = AnomalyEvent(
                product_id=cand.get("product_id"),
                reference_type=cand.get("reference_type"),
                reference_id=cand.get("reference_id"),
                anomaly_type=cand["anomaly_type"],
                detection_method=cand["detection_method"],
                severity=cand["severity"],
                detection_date=target_date,
                observed_value=_q4(cand["observed_value"]),
                expected_baseline=_q4(cand["expected_baseline"])
                if cand.get("expected_baseline") is not None
                else None,
                deviation_score=_q4(cand["deviation_score"])
                if cand.get("deviation_score") is not None
                else None,
                is_censored_context=bool(cand.get("is_censored_context", False)),
                details=cand["details"],
                applied_thresholds_snapshot=snapshot,
                action_source="API",
            )
            db.add(ev)
            db.flush()
            created_events.append(ev)

            if emit_alerts:
                sc = products[ev.product_id].stock_code if ev.product_id in products else None
                if self._dispatch_alert_if_needed(db, ev, sc):
                    alerts_created += 1
                else:
                    alerts_suppressed += 1

        audit_service.record_tier1_event(
            db,
            AuditEventPayload(
                module="M15",
                action="M15_ANOMALY_SCAN_COMPLETED",
                entity_type="anomaly_events",
                entity_id=None,
                outcome="success",
                action_source="API",
                correlation_id=correlation_id or str(uuid.uuid4()),
                selected_workspace=workspace,
                operator_ref=operator_ref,
                after_values={
                    "scan_date": target_date.isoformat(),
                    "detected_count": len(candidates),
                    "created_count": len(created_events),
                    "deduplicated_count": deduplicated_count,
                    "alerts_created_count": alerts_created,
                    "alerts_suppressed_count": alerts_suppressed,
                },
            ),
        )
        db.commit()

        responses = [
            _event_to_response(
                ev,
                products[ev.product_id].stock_code if ev.product_id in products else None,
                products[ev.product_id].description if ev.product_id in products else None,
            )
            for ev in created_events
        ]
        return AnomalyScanResponse(
            scan_date=target_date,
            detected_count=len(candidates),
            created_count=len(created_events),
            deduplicated_count=deduplicated_count,
            alerts_created_count=alerts_created,
            alerts_suppressed_count=alerts_suppressed,
            applied_config=cfg,
            events=responses,
        )

    def _detect_demand_anomalies(
        self,
        db: Session,
        cfg: AnomalyConfigResponse,
        target_date: date,
        window_start: date,
        products: Dict[int, Product],
        candidates: List[Dict[str, Any]],
    ) -> None:
        # Daily recurring demand per SKU from standard TransactionItems + non-bulk Orders
        daily_qty: Dict[int, Dict[date, Decimal]] = defaultdict(lambda: defaultdict(lambda: ZERO))
        bulk_excluded_qty: Dict[int, Decimal] = defaultdict(lambda: ZERO)
        censored_skus: set[int] = set()

        tx_stmt = (
            select(Transaction.transaction_date, TransactionItem.product_id, TransactionItem.base_uom_quantity)
            .join(TransactionItem, TransactionItem.transaction_id == Transaction.id)
            .where(
                Transaction.source_origin == "operational",
                Transaction.transaction_type == "standard",
                TransactionItem.quantity > 0,
                Transaction.transaction_date >= datetime.combine(window_start, datetime.min.time()),
                Transaction.transaction_date <= datetime.combine(target_date, datetime.max.time()),
            )
        )
        for tx_dt, pid, qty in db.execute(tx_stmt).all():
            d = tx_dt.date() if isinstance(tx_dt, datetime) else tx_dt
            daily_qty[int(pid)][d] += Decimal(str(qty))

        # Check DDR-06 one_time_bulk/tender & is_censored_demand on Orders
        ord_stmt = (
            select(
                Order.created_at,
                Order.requested_delivery_date,
                Order.order_demand_type,
                Order.is_censored_demand,
                OrderItem.product_id,
                OrderItem.base_uom_quantity,
            )
            .join(OrderItem, OrderItem.order_id == Order.id)
            .where(
                Order.order_status.in_(("confirmed", "partially_fulfilled", "fulfilled")),
                Order.created_at >= datetime.combine(window_start, datetime.min.time()),
                Order.created_at <= datetime.combine(target_date, datetime.max.time()),
            )
        )
        for created_at, req_dt, demand_type, is_censored, pid, qty in db.execute(ord_stmt).all():
            d = req_dt or (created_at.date() if isinstance(created_at, datetime) else created_at)
            pid_int = int(pid)
            q_val = Decimal(str(qty))
            if is_censored and d == target_date:
                censored_skus.add(pid_int)
            if demand_type in ("one_time_bulk", "tender") and d == target_date:
                bulk_excluded_qty[pid_int] += q_val
            elif demand_type not in ("one_time_bulk", "tender"):
                # Avoid double counting if transaction already recorded; use max of tx vs order on day
                if q_val > daily_qty[pid_int][d]:
                    daily_qty[pid_int][d] = q_val

        for pid, by_day in daily_qty.items():
            prod = products.get(pid)
            if prod is None:
                continue
            baseline_vals = [qty for d, qty in by_day.items() if d < target_date]
            if len(baseline_vals) < cfg.anomaly_min_sample_days:
                continue

            mean_v, std_v = _zscore_stats(baseline_vals)
            observed = by_day.get(target_date, ZERO)
            is_censored = pid in censored_skus

            # Demand Spike (M15-01)
            if observed > ZERO and mean_v > ZERO:
                if std_v > ZERO:
                    z_score = (observed - mean_v) / std_v
                    method = "hybrid"
                    is_spike = z_score >= cfg.anomaly_z_threshold
                    score = z_score
                else:
                    # std == 0 guard: deterministic ratio fallback
                    ratio = observed / mean_v
                    method = "deterministic_rule"
                    is_spike = ratio >= Decimal("2.0000")
                    score = ratio

                if is_spike:
                    candidates.append(
                        {
                            "product_id": pid,
                            "anomaly_type": "demand_spike",
                            "detection_method": method,
                            "severity": _classify_severity(score),
                            "observed_value": observed,
                            "expected_baseline": mean_v,
                            "deviation_score": score,
                            "is_censored_context": is_censored,
                            "details": {
                                "baseline_days": len(baseline_vals),
                                "std_dev": str(std_v),
                                "excluded_bulk_tender_qty": str(bulk_excluded_qty.get(pid, ZERO)),
                            },
                        }
                    )

            # Demand Drop (M15-02): skip Introduction cold-start & censored demand
            if prod.lifecycle_stage == "Introduction" or is_censored:
                continue
            if mean_v > ZERO and observed < mean_v * Decimal("0.25"):
                if std_v > ZERO:
                    z_drop = (mean_v - observed) / std_v
                    if z_drop >= cfg.anomaly_z_threshold:
                        candidates.append(
                            {
                                "product_id": pid,
                                "anomaly_type": "demand_drop",
                                "detection_method": "hybrid",
                                "severity": _classify_severity(z_drop),
                                "observed_value": observed,
                                "expected_baseline": mean_v,
                                "deviation_score": z_drop,
                                "is_censored_context": False,
                                "details": {"baseline_days": len(baseline_vals), "std_dev": str(std_v)},
                            }
                        )
                else:
                    ratio_drop = mean_v / max(observed, Decimal("1.0000"))
                    candidates.append(
                        {
                            "product_id": pid,
                            "anomaly_type": "demand_drop",
                            "detection_method": "deterministic_rule",
                            "severity": _classify_severity(ratio_drop),
                            "observed_value": observed,
                            "expected_baseline": mean_v,
                            "deviation_score": ratio_drop,
                            "is_censored_context": False,
                            "details": {"baseline_days": len(baseline_vals), "std_dev": "0.0000"},
                        }
                    )

    def _detect_return_surges(
        self,
        db: Session,
        cfg: AnomalyConfigResponse,
        target_date: date,
        window_start: date,
        candidates: List[Dict[str, Any]],
    ) -> None:
        stmt = (
            select(
                Return.created_at,
                ReturnItem.product_id,
                ReturnItem.base_uom_quantity,
                ReturnItem.return_classification,
            )
            .join(ReturnItem, ReturnItem.return_id == Return.id)
            .where(
                Return.created_at >= datetime.combine(window_start, datetime.min.time()),
                Return.created_at <= datetime.combine(target_date, datetime.max.time()),
            )
        )
        daily_ret: Dict[int, Dict[date, Decimal]] = defaultdict(lambda: defaultdict(lambda: ZERO))
        class_breakdown: Dict[int, Dict[str, Decimal]] = defaultdict(lambda: defaultdict(lambda: ZERO))

        for created_at, pid, qty, r_class in db.execute(stmt).all():
            d = created_at.date() if isinstance(created_at, datetime) else created_at
            pid_int = int(pid)
            q_val = Decimal(str(qty))
            daily_ret[pid_int][d] += q_val
            if d == target_date:
                class_breakdown[pid_int][r_class] += q_val

        for pid, by_day in daily_ret.items():
            observed = by_day.get(target_date, ZERO)
            if observed <= ZERO:
                continue
            baseline_vals = [q for d, q in by_day.items() if d < target_date]
            mean_v, std_v = _zscore_stats(baseline_vals)
            threshold_qty = max(Decimal("2.0000"), mean_v * cfg.anomaly_return_surge_ratio)
            if observed >= threshold_qty:
                score = (observed / mean_v) if mean_v > ZERO else observed
                candidates.append(
                    {
                        "product_id": pid,
                        "anomaly_type": "return_surge",
                        "detection_method": "hybrid" if std_v > ZERO else "deterministic_rule",
                        "severity": _classify_severity(score),
                        "observed_value": observed,
                        "expected_baseline": mean_v,
                        "deviation_score": score,
                        "details": {
                            "excess_stock_qty": str(class_breakdown[pid].get("excess_stock", ZERO)),
                            "defective_damaged_qty": str(
                                class_breakdown[pid].get("defective", ZERO)
                                + class_breakdown[pid].get("damaged", ZERO)
                            ),
                            "c_cancellations_isolated": True,
                        },
                    }
                )

    def _detect_cancellation_surge(
        self,
        db: Session,
        cfg: AnomalyConfigResponse,
        target_date: date,
        window_start: date,
        candidates: List[Dict[str, Any]],
    ) -> None:
        daily_cancels: Dict[date, Decimal] = defaultdict(lambda: ZERO)
        ord_stmt = select(Order.created_at).where(
            Order.order_status == "cancelled",
            Order.created_at >= datetime.combine(window_start, datetime.min.time()),
            Order.created_at <= datetime.combine(target_date, datetime.max.time()),
        )
        for (created_at,) in db.execute(ord_stmt).all():
            d = created_at.date() if isinstance(created_at, datetime) else created_at
            daily_cancels[d] += Decimal("1.0000")

        tx_stmt = select(Transaction.transaction_date).where(
            Transaction.source_origin == "operational",
            Transaction.transaction_type == "cancellation",
            Transaction.transaction_date >= datetime.combine(window_start, datetime.min.time()),
            Transaction.transaction_date <= datetime.combine(target_date, datetime.max.time()),
        )
        for (tx_dt,) in db.execute(tx_stmt).all():
            d = tx_dt.date() if isinstance(tx_dt, datetime) else tx_dt
            daily_cancels[d] += Decimal("1.0000")

        observed = daily_cancels.get(target_date, ZERO)
        if observed <= ZERO:
            return
        baseline_vals = [c for d, c in daily_cancels.items() if d < target_date]
        mean_v, _ = _zscore_stats(baseline_vals)
        threshold = max(Decimal("3.0000"), mean_v * cfg.anomaly_cancel_surge_ratio)
        if observed >= threshold:
            score = (observed / mean_v) if mean_v > ZERO else observed
            candidates.append(
                {
                    "product_id": None,
                    "reference_type": "store_cancellations",
                    "reference_id": None,
                    "anomaly_type": "cancellation_surge",
                    "detection_method": "deterministic_rule",
                    "severity": _classify_severity(score),
                    "observed_value": observed,
                    "expected_baseline": mean_v,
                    "deviation_score": score,
                    "details": {"scope": "store_wide", "includes_orders_and_c_transactions": True},
                }
            )

    def _detect_inventory_anomalies(
        self,
        db: Session,
        cfg: AnomalyConfigResponse,
        target_date: date,
        candidates: List[Dict[str, Any]],
    ) -> None:
        inv_rows = db.execute(select(Inventory)).scalars().all()
        inv_by_pid = {int(r.product_id): r for r in inv_rows}

        for pid, inv in inv_by_pid.items():
            phys = Decimal(str(inv.current_quantity))
            res = Decimal(str(inv.reserved_quantity))
            if phys < ZERO or res < ZERO or res > phys:
                candidates.append(
                    {
                        "product_id": pid,
                        "reference_type": "inventory",
                        "reference_id": inv.id,
                        "anomaly_type": "inventory_integrity",
                        "detection_method": "deterministic_rule",
                        "severity": "CRITICAL",
                        "observed_value": res,
                        "expected_baseline": phys,
                        "deviation_score": abs(res - phys),
                        "details": {"current_quantity": str(phys), "reserved_quantity": str(res)},
                    }
                )

        mov_stmt = select(
            InventoryMovement.product_id,
            func.sum(func.abs(InventoryMovement.quantity_delta)),
        ).where(
            InventoryMovement.movement_type.in_(("sale_fulfillment", "damaged")),
            InventoryMovement.created_at >= datetime.combine(target_date, datetime.min.time()),
            InventoryMovement.created_at <= datetime.combine(target_date, datetime.max.time()),
        ).group_by(InventoryMovement.product_id)

        for pid, outflow_raw in db.execute(mov_stmt).all():
            pid_int = int(pid)
            outflow = Decimal(str(outflow_raw or "0"))
            inv = inv_by_pid.get(pid_int)
            phys = Decimal(str(inv.current_quantity)) if inv else ZERO
            if outflow <= ZERO:
                continue
            if (phys > ZERO and outflow >= phys * cfg.anomaly_depletion_ratio) or (
                phys == ZERO and outflow >= Decimal("10.0000")
            ):
                ratio = (outflow / phys) if phys > ZERO else outflow
                candidates.append(
                    {
                        "product_id": pid_int,
                        "anomaly_type": "rapid_depletion",
                        "detection_method": "deterministic_rule",
                        "severity": _classify_severity(ratio * Decimal("2.0000")),
                        "observed_value": outflow,
                        "expected_baseline": phys,
                        "deviation_score": ratio,
                        "details": {"depletion_ratio_threshold": str(cfg.anomaly_depletion_ratio)},
                    }
                )

    def _detect_procurement_variance(
        self,
        db: Session,
        cfg: AnomalyConfigResponse,
        target_date: date,
        candidates: List[Dict[str, Any]],
    ) -> None:
        po_stmt = (
            select(PurchaseOrder, PurchaseOrderItem)
            .join(PurchaseOrderItem, PurchaseOrderItem.purchase_order_id == PurchaseOrder.id)
            .where(
                PurchaseOrder.order_date == target_date,
                PurchaseOrder.order_status.notin_(("cancelled", "rejected")),
            )
        )
        for po, item in db.execute(po_stmt).all():
            sp = db.execute(
                select(SupplierProduct).where(
                    SupplierProduct.supplier_id == item.supplier_id,
                    SupplierProduct.product_id == item.product_id,
                    SupplierProduct.is_active.is_(True),
                )
            ).scalars().first()
            if sp is not None and Decimal(str(sp.purchase_price)) > ZERO:
                baseline_price = Decimal(str(sp.purchase_price))
                unit_cost = Decimal(str(item.unit_cost))
                var_pct = (abs(unit_cost - baseline_price) / baseline_price) * Decimal("100")
                if var_pct >= cfg.anomaly_price_variance_pct:
                    score = var_pct / Decimal("10.0000")
                    candidates.append(
                        {
                            "product_id": int(item.product_id),
                            "reference_type": "purchase_order",
                            "reference_id": int(po.id),
                            "anomaly_type": "procurement_variance",
                            "detection_method": "deterministic_rule",
                            "severity": _classify_severity(score),
                            "observed_value": unit_cost,
                            "expected_baseline": baseline_price,
                            "deviation_score": _q4(var_pct),
                            "details": {
                                "po_number": po.po_number,
                                "supplier_id": int(po.supplier_id),
                                "variance_pct": str(_q4(var_pct)),
                                "split_review_flagged": bool(po.split_review_flagged),
                            },
                        }
                    )
            if po.split_review_flagged:
                candidates.append(
                    {
                        "product_id": int(item.product_id),
                        "reference_type": "purchase_order_split",
                        "reference_id": int(po.id),
                        "anomaly_type": "procurement_variance",
                        "detection_method": "deterministic_rule",
                        "severity": "HIGH",
                        "observed_value": Decimal(str(po.total_cost)),
                        "expected_baseline": None,
                        "deviation_score": Decimal("3.0000"),
                        "details": {
                            "po_number": po.po_number,
                            "supplier_id": int(po.supplier_id),
                            "split_review_flagged": True,
                        },
                    }
                )

            # Unapproved supplier substitution: active preferred SupplierProduct exists for a different supplier
            preferred_sp = db.execute(
                select(SupplierProduct).where(
                    SupplierProduct.product_id == item.product_id,
                    SupplierProduct.is_active.is_(True),
                    SupplierProduct.is_preferred.is_(True),
                )
            ).scalars().first()
            if preferred_sp is not None and int(preferred_sp.supplier_id) != int(item.supplier_id):
                candidates.append(
                    {
                        "product_id": int(item.product_id),
                        "reference_type": "purchase_order_supplier_substitution",
                        "reference_id": int(po.id),
                        "anomaly_type": "procurement_variance",
                        "detection_method": "deterministic_rule",
                        "severity": "MEDIUM",
                        "observed_value": Decimal(str(item.supplier_id)),
                        "expected_baseline": Decimal(str(preferred_sp.supplier_id)),
                        "deviation_score": Decimal("2.0000"),
                        "details": {
                            "po_number": po.po_number,
                            "actual_supplier_id": int(item.supplier_id),
                            "preferred_supplier_id": int(preferred_sp.supplier_id),
                            "reason": "unapproved_supplier_substitution",
                        },
                    }
                )

        # Lead-time slippage: compare PurchaseOrder.expected_delivery_date vs PurchaseOrderReceipt.received_at
        rec_stmt = (
            select(PurchaseOrderReceipt, PurchaseOrder, PurchaseOrderItem)
            .join(PurchaseOrder, PurchaseOrderReceipt.purchase_order_id == PurchaseOrder.id)
            .join(
                PurchaseOrderReceiptItem,
                PurchaseOrderReceiptItem.receipt_id == PurchaseOrderReceipt.id,
            )
            .join(
                PurchaseOrderItem,
                PurchaseOrderReceiptItem.purchase_order_item_id == PurchaseOrderItem.id,
            )
            .where(
                PurchaseOrderReceipt.received_at >= datetime.combine(target_date, datetime.min.time()),
                PurchaseOrderReceipt.received_at <= datetime.combine(target_date, datetime.max.time()),
                PurchaseOrder.expected_delivery_date.is_not(None),
                PurchaseOrder.order_status.notin_(("cancelled", "rejected")),
            )
        )
        for receipt, po, po_item in db.execute(rec_stmt).all():
            rec_date = (
                receipt.received_at.date()
                if isinstance(receipt.received_at, datetime)
                else receipt.received_at
            )
            if po.expected_delivery_date is None:
                continue
            slippage_days = (rec_date - po.expected_delivery_date).days
            if slippage_days > 0:
                expected_lead_days = max(1, (po.expected_delivery_date - po.order_date).days)
                actual_lead_days = (rec_date - po.order_date).days
                score = Decimal(str(slippage_days))
                candidates.append(
                    {
                        "product_id": int(po_item.product_id),
                        "reference_type": "purchase_order_receipt_slippage",
                        "reference_id": int(receipt.id),
                        "anomaly_type": "procurement_variance",
                        "detection_method": "deterministic_rule",
                        "severity": _classify_severity(score),
                        "observed_value": Decimal(str(actual_lead_days)),
                        "expected_baseline": Decimal(str(expected_lead_days)),
                        "deviation_score": score,
                        "details": {
                            "po_number": po.po_number,
                            "receipt_number": receipt.receipt_number,
                            "expected_delivery_date": po.expected_delivery_date.isoformat(),
                            "actual_receipt_date": rec_date.isoformat(),
                            "slippage_days": slippage_days,
                            "reason": "lead_time_slippage",
                        },
                    }
                )


anomaly_service = AnomalyService()
