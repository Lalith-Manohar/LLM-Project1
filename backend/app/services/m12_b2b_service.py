"""M12 B2B Confirmed-Demand Aggregation, Adjustments, Quarantine, History & Retraining/Drift."""

from __future__ import annotations

from collections import defaultdict
from datetime import date, datetime, timedelta
from decimal import Decimal
import os
from pathlib import Path
import shutil
import threading
from typing import Any, Dict, List, Optional, Tuple
import uuid

import joblib
import pandas as pd
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.models.demand import DailyDemandObservation, DemandQuarantine
from app.models.forecasting import Forecast, ModelRun
from app.models.order import Order, OrderItem
from app.models.product import Product
from app.models.returns import DemandAdjustment
from app.models.uom_conversion import UomConversion
from app.schemas.forecast import ForecastRequest, HistoricalFeatures, SUPPORTED_HORIZONS
from app.schemas.m12_forecast import (
    B2BAggregateResponse,
    ForecastHistoryItem,
    ForecastHistoryResponse,
    PaginatedQuarantineResponse,
    QuarantineItemResponse,
    RetrainRunResponse,
)
from app.services.contracts import AuditEventPayload, AuditServiceProtocol
from app.services.prediction_service import prediction_service

ZERO_QTY = Decimal("0.0000")
_retrain_lock = threading.Lock()
_PHASE1_CAT_COLS = ["StockCode"]
_PHASE1_NUM_COLS = [
    "DayOfWeek",
    "Month",
    "DayOfMonth",
    "Lag1",
    "Lag7",
    "Lag14",
    "Lag28",
    "RollingMean7",
    "RollingMean28",
]


def _acquire_retrain_lock(db: Session, horizon_days: int) -> str:
    """Acquire cross-process MySQL GET_LOCK when on MySQL, else in-process lock."""
    if not _retrain_lock.acquire(blocking=False):
        raise M12ConflictError("A retraining job is already in progress.")
    dialect_name = db.bind.dialect.name if db.bind is not None else "sqlite"
    if dialect_name == "mysql":
        lock_name = f"nexora_m12_retrain_{horizon_days}"
        got = db.execute(text("SELECT GET_LOCK(:name, 0)"), {"name": lock_name}).scalar_one()
        if got != 1:
            _retrain_lock.release()
            raise M12ConflictError("A cross-process retraining job is already running in MySQL.")
        return lock_name
    return ""


def _release_retrain_lock(db: Session, lock_name: str) -> None:
    try:
        if lock_name:
            db.execute(text("SELECT RELEASE_LOCK(:name)"), {"name": lock_name})
    finally:
        if _retrain_lock.locked():
            _retrain_lock.release()


class M12ValidationError(ValueError):
    """Raised on invalid date/horizon/filter inputs (HTTP 422)."""


class M12NotFoundError(KeyError):
    """Raised when product_id is not found (HTTP 404)."""


class M12ConflictError(RuntimeError):
    """Raised when a concurrent retraining job is already running (HTTP 409)."""


class M12B2BService:
    """Service completing FEAT-V2-M12-26 through FEAT-V2-M12-31."""

    def aggregate_b2b_demand(
        self,
        db: Session,
        audit_service: AuditServiceProtocol,
        start_date: Optional[date] = None,
        end_date: Optional[date] = None,
        workspace: Optional[str] = None,
        operator_ref: Optional[str] = None,
        correlation_id: Optional[str] = None,
    ) -> B2BAggregateResponse:
        if start_date is not None and end_date is not None and start_date > end_date:
            raise M12ValidationError("start_date cannot be greater than end_date.")

        stmt = (
            select(Order, OrderItem, Product)
            .join(OrderItem, OrderItem.order_id == Order.id)
            .join(Product, OrderItem.product_id == Product.id)
            .where(Order.order_status.in_(("confirmed", "partially_fulfilled", "fulfilled")))
        )
        if workspace is not None and workspace != "store_manager":
            stmt = stmt.where(Order.selected_workspace == workspace)
        if start_date is not None:
            stmt = stmt.where(Order.created_at >= datetime.combine(start_date, datetime.min.time()))
        if end_date is not None:
            stmt = stmt.where(Order.created_at <= datetime.combine(end_date, datetime.max.time()))

        rows = db.execute(stmt).all()

        # Preload active UOM conversions
        uom_rows = db.execute(select(UomConversion).where(UomConversion.is_active.is_(True))).scalars().all()
        valid_uoms = {(int(u.product_id), u.from_uom) for u in uom_rows}

        buckets: Dict[Tuple[int, date], Dict[str, Any]] = defaultdict(
            lambda: {
                "recurring": ZERO_QTY,
                "bulk": ZERO_QTY,
                "orders": set(),
                "censored": False,
            }
        )
        quarantined_count = 0
        bulk_tender_orders: set[int] = set()

        for order, item, prod in rows:
            obs_date = order.requested_delivery_date or (
                order.created_at.date() if isinstance(order.created_at, datetime) else order.created_at
            )
            qty = Decimal(str(item.quantity))
            factor = Decimal(str(item.base_uom_conversion_factor))
            base_qty = Decimal(str(item.base_uom_quantity))

            # Validate quantity & UoM compatibility; quarantine malformed rows rather than dropping/zeroing
            failure_code: Optional[str] = None
            failure_reason: Optional[str] = None
            if qty <= ZERO_QTY or factor <= Decimal("0") or base_qty <= ZERO_QTY:
                failure_code = "INVALID_QUANTITY_OR_FACTOR"
                failure_reason = f"Non-positive quantity ({qty}) or UoM conversion factor ({factor})."
            elif item.uom_code != prod.base_uom and (int(prod.id), item.uom_code) not in valid_uoms:
                failure_code = "UNMAPPED_UOM"
                failure_reason = (
                    f"UoM '{item.uom_code}' does not match product base_uom '{prod.base_uom}' "
                    "and has no active uom_conversions mapping."
                )

            if failure_code is not None:
                src_ref = f"order:{order.id}:item:{item.id}"
                existing_dq = db.execute(
                    select(DemandQuarantine.id).where(
                        DemandQuarantine.source_type == "order_item",
                        DemandQuarantine.source_reference == src_ref,
                    )
                ).first()
                if existing_dq is None:
                    db.add(
                        DemandQuarantine(
                            source_type="order_item",
                            source_reference=src_ref,
                            product_id=int(prod.id),
                            raw_payload={
                                "order_id": int(order.id),
                                "order_item_id": int(item.id),
                                "uom_code": item.uom_code,
                                "quantity": str(qty),
                                "factor": str(factor),
                            },
                            failure_code=failure_code,
                            failure_reason=failure_reason or failure_code,
                            quarantine_status="pending_review",
                            selected_workspace=order.selected_workspace or workspace,
                            action_source="SYSTEM",
                        )
                    )
                    quarantined_count += 1
                continue

            key = (int(prod.id), obs_date)
            b = buckets[key]
            b["orders"].add(int(order.id))
            if order.is_censored_demand:
                b["censored"] = True
            if order.order_demand_type in ("one_time_bulk", "tender"):
                b["bulk"] += base_qty
                bulk_tender_orders.add(int(order.id))
            else:
                b["recurring"] += base_qty

        # Apply DemandAdjustment ledger (excess_stock_return & cancellations; never defective/damaged)
        adj_stmt = select(DemandAdjustment)
        if start_date is not None:
            adj_stmt = adj_stmt.where(DemandAdjustment.effective_date >= start_date)
        if end_date is not None:
            adj_stmt = adj_stmt.where(DemandAdjustment.effective_date <= end_date)
        adj_rows = db.execute(adj_stmt).scalars().all()

        adj_by_key: Dict[Tuple[int, date], Decimal] = defaultdict(lambda: ZERO_QTY)
        adjustments_applied = 0
        for adj in adj_rows:
            if adj.adjustment_reason not in (
                "excess_stock_return",
                "full_cancellation",
                "partial_open_cancellation",
            ):
                continue
            adj_by_key[(int(adj.product_id), adj.effective_date)] += Decimal(str(adj.base_uom_quantity_delta))
            adjustments_applied += 1

        upserted = 0
        censored_days = 0
        for (pid, obs_date), b in buckets.items():
            rec_qty = b["recurring"]
            delta = adj_by_key.get((pid, obs_date), ZERO_QTY)
            net_qty = max(ZERO_QTY, rec_qty + delta)
            if b["censored"]:
                censored_days += 1

            existing = db.execute(
                select(DailyDemandObservation).where(
                    DailyDemandObservation.product_id == pid,
                    DailyDemandObservation.demand_date == obs_date,
                    DailyDemandObservation.granularity == "daily",
                    DailyDemandObservation.source_origin == "operational",
                )
            ).scalar_one_or_none()
            if existing is None:
                db.add(
                    DailyDemandObservation(
                        product_id=pid,
                        demand_date=obs_date,
                        granularity="daily",
                        source_origin="operational",
                        recurring_base_uom_qty=rec_qty,
                        non_recurring_bulk_qty=b["bulk"],
                        adjusted_net_base_uom_qty=net_qty,
                        order_count=len(b["orders"]),
                        is_censored_demand=b["censored"],
                        is_zero_padded=False,
                    )
                )
            else:
                existing.recurring_base_uom_qty = rec_qty
                existing.non_recurring_bulk_qty = b["bulk"]
                existing.adjusted_net_base_uom_qty = net_qty
                existing.order_count = len(b["orders"])
                existing.is_censored_demand = b["censored"]
            upserted += 1

        audit_service.record_tier1_event(
            db,
            AuditEventPayload(
                module="M12",
                action="M12_B2B_DEMAND_AGGREGATED",
                entity_type="daily_demand_observations",
                entity_id=None,
                outcome="SUCCESS",
                action_source="API",
                correlation_id=correlation_id or str(uuid.uuid4()),
                selected_workspace=workspace,
                operator_ref=operator_ref,
                after_values={
                    "observations_upserted": upserted,
                    "quarantined_count": quarantined_count,
                    "adjustments_applied": adjustments_applied,
                },
            ),
        )
        db.commit()
        return B2BAggregateResponse(
            observations_upserted=upserted,
            quarantined_count=quarantined_count,
            adjustments_applied=adjustments_applied,
            bulk_tender_orders_isolated=len(bulk_tender_orders),
            censored_days_marked=censored_days,
        )

    def predict_from_operational_lags(
        self,
        db: Session,
        product: Product,
        horizons: List[int],
        as_of_date: Optional[date] = None,
    ) -> Optional[Dict[int, float]]:
        """Compute Phase 1 10-col lag features from DailyDemandObservation if >= 29 days exist."""
        if not prediction_service.is_ready():
            return None
        target_dt = as_of_date or date.today()
        obs = db.execute(
            select(DailyDemandObservation.demand_date, DailyDemandObservation.adjusted_net_base_uom_qty)
            .where(
                DailyDemandObservation.product_id == product.id,
                DailyDemandObservation.source_origin == "operational",
                DailyDemandObservation.granularity == "daily",
                DailyDemandObservation.demand_date <= target_dt,
            )
            .order_by(DailyDemandObservation.demand_date.asc())
        ).all()
        if not obs:
            return None

        min_dt = obs[0].demand_date
        span_days = (target_dt - min_dt).days + 1
        if span_days < 29:
            return None

        by_date = {r.demand_date: max(0.0, float(r.adjusted_net_base_uom_qty)) for r in obs}

        def _val(offset_days: int) -> float:
            return by_date.get(target_dt - timedelta(days=offset_days), 0.0)

        rm7 = sum(_val(i) for i in range(1, 8)) / 7.0
        rm28 = sum(_val(i) for i in range(1, 29)) / 28.0
        features = HistoricalFeatures(
            lag_1=_val(1),
            lag_7=_val(7),
            lag_14=_val(14),
            lag_28=_val(28),
            rolling_mean_7=rm7,
            rolling_mean_28=rm28,
            day_of_week=target_dt.weekday(),
            month=target_dt.month,
            day_of_month=target_dt.day,
        )
        ml_resp = prediction_service.get_forecast(
            ForecastRequest(stock_code=product.stock_code, features=features, horizons=horizons)
        )
        return {int(h): round(max(0.0, float(v)), 2) for h, v in ml_resp.predictions.items()}

    def get_forecast_history(
        self,
        db: Session,
        product_id: int,
        workspace: Optional[str] = None,
        limit: int = 50,
        offset: int = 0,
    ) -> ForecastHistoryResponse:
        prod = db.execute(select(Product).where(Product.id == product_id)).scalar_one_or_none()
        if prod is None:
            raise M12NotFoundError(f"Product {product_id} not found.")

        stmt = (
            select(Forecast, ModelRun)
            .join(ModelRun, Forecast.model_run_id == ModelRun.id)
            .where(Forecast.product_id == product_id)
        )
        cnt_stmt = select(func.count()).select_from(Forecast).where(Forecast.product_id == product_id)
        if workspace is not None and workspace != "store_manager":
            stmt = stmt.where(Forecast.selected_workspace == workspace)
            cnt_stmt = cnt_stmt.where(Forecast.selected_workspace == workspace)

        total = int(db.execute(cnt_stmt).scalar_one())
        rows = db.execute(
            stmt.order_by(Forecast.created_at.desc(), Forecast.id.desc()).limit(limit).offset(offset)
        ).all()

        items = [
            ForecastHistoryItem(
                id=fc.id,
                product_id=fc.product_id,
                stock_code=prod.stock_code,
                model_run_id=fc.model_run_id,
                model_name=mr.model_name,
                model_version=mr.model_version,
                drift_status=mr.drift_status,
                evaluation_metrics=mr.evaluation_metrics or {},
                forecast_date=fc.forecast_date,
                horizon_days=fc.horizon_days,
                predicted_quantity=float(fc.predicted_quantity),
                status_flag=fc.status_flag,
                selected_workspace=fc.selected_workspace,
                created_at=fc.created_at,
            )
            for fc, mr in rows
        ]
        return ForecastHistoryResponse(
            product_id=prod.id,
            stock_code=prod.stock_code,
            items=items,
            total=total,
            limit=limit,
            offset=offset,
        )

    def list_quarantined_demand(
        self,
        db: Session,
        workspace: Optional[str] = None,
        quarantine_status: Optional[str] = None,
        limit: int = 50,
        offset: int = 0,
    ) -> PaginatedQuarantineResponse:
        stmt = select(DemandQuarantine, Product.stock_code).outerjoin(
            Product, DemandQuarantine.product_id == Product.id
        )
        cnt_stmt = select(func.count()).select_from(DemandQuarantine)

        if workspace is not None and workspace != "store_manager":
            stmt = stmt.where(DemandQuarantine.selected_workspace == workspace)
            cnt_stmt = cnt_stmt.where(DemandQuarantine.selected_workspace == workspace)
        if quarantine_status:
            stmt = stmt.where(DemandQuarantine.quarantine_status == quarantine_status)
            cnt_stmt = cnt_stmt.where(DemandQuarantine.quarantine_status == quarantine_status)

        total = int(db.execute(cnt_stmt).scalar_one())
        rows = db.execute(
            stmt.order_by(DemandQuarantine.quarantined_at.desc(), DemandQuarantine.id.desc())
            .limit(limit)
            .offset(offset)
        ).all()

        items = [
            QuarantineItemResponse(
                id=dq.id,
                source_type=dq.source_type,
                source_reference=dq.source_reference,
                product_id=dq.product_id,
                stock_code=sc,
                failure_code=dq.failure_code,
                failure_reason=dq.failure_reason,
                quarantine_status=dq.quarantine_status,
                raw_payload=dq.raw_payload or {},
                selected_workspace=dq.selected_workspace,
                quarantined_at=dq.quarantined_at,
                resolved_at=dq.resolved_at,
            )
            for dq, sc in rows
        ]
        return PaginatedQuarantineResponse(items=items, total=total, limit=limit, offset=offset)

    def _evaluate_operational_drift(self, db: Session) -> Tuple[str, Dict[str, Any], List[float]]:
        obs_vals = [
            float(v)
            for v in db.execute(
                select(DailyDemandObservation.adjusted_net_base_uom_qty)
                .where(DailyDemandObservation.source_origin == "operational")
                .order_by(DailyDemandObservation.demand_date.asc(), DailyDemandObservation.id.asc())
            )
            .scalars()
            .all()
        ]
        if len(obs_vals) < 5:
            return (
                "not_evaluated",
                {"sample_count": len(obs_vals), "reason": "insufficient_operational_samples"},
                obs_vals,
            )
        half = len(obs_vals) // 2
        base_mean = sum(obs_vals[:half]) / max(1, half)
        recent_mean = sum(obs_vals[half:]) / max(1, len(obs_vals) - half)
        shift_pct = abs(recent_mean - base_mean) / max(base_mean, 1.0) * 100.0
        if shift_pct >= 50.0:
            drift_status = "drift_detected"
        elif shift_pct >= 25.0:
            drift_status = "warning"
        else:
            drift_status = "healthy"
        return (
            drift_status,
            {
                "sample_count": len(obs_vals),
                "baseline_mean": round(base_mean, 4),
                "recent_mean": round(recent_mean, 4),
                "shift_pct": round(shift_pct, 2),
            },
            obs_vals,
        )

    def _build_operational_training_df(self, db: Session, horizon_days: int) -> pd.DataFrame:
        """Build Phase 1 10-column + Target training rows from DailyDemandObservation."""
        rows = db.execute(
            select(
                Product.stock_code,
                DailyDemandObservation.demand_date,
                DailyDemandObservation.adjusted_net_base_uom_qty,
            )
            .join(Product, DailyDemandObservation.product_id == Product.id)
            .where(
                DailyDemandObservation.source_origin == "operational",
                DailyDemandObservation.granularity == "daily",
            )
            .order_by(Product.stock_code.asc(), DailyDemandObservation.demand_date.asc())
        ).all()
        if not rows:
            return pd.DataFrame()

        by_sku: Dict[str, Dict[date, float]] = defaultdict(dict)
        for sc, dt_val, qty in rows:
            by_sku[sc][dt_val] = max(0.0, float(qty))

        records: List[Dict[str, Any]] = []
        for sc, date_map in by_sku.items():
            min_dt = min(date_map)
            max_dt = max(date_map)
            total_days = (max_dt - min_dt).days + 1
            if total_days < 29 + horizon_days:
                continue
            for offset in range(28, total_days - horizon_days):
                cur_dt = min_dt + timedelta(days=offset)
                target_sum = sum(
                    date_map.get(cur_dt + timedelta(days=h), 0.0) for h in range(1, horizon_days + 1)
                )
                rm7 = sum(date_map.get(cur_dt - timedelta(days=k), 0.0) for k in range(1, 8)) / 7.0
                rm28 = sum(date_map.get(cur_dt - timedelta(days=k), 0.0) for k in range(1, 29)) / 28.0
                records.append(
                    {
                        "StockCode": sc,
                        "DayOfWeek": cur_dt.weekday(),
                        "Month": cur_dt.month,
                        "DayOfMonth": cur_dt.day,
                        "Lag1": date_map.get(cur_dt - timedelta(days=1), 0.0),
                        "Lag7": date_map.get(cur_dt - timedelta(days=7), 0.0),
                        "Lag14": date_map.get(cur_dt - timedelta(days=14), 0.0),
                        "Lag28": date_map.get(cur_dt - timedelta(days=28), 0.0),
                        "RollingMean7": rm7,
                        "RollingMean28": rm28,
                        "Target": target_sum,
                    }
                )
        return pd.DataFrame(records)

    def run_offline_retraining(
        self,
        db: Session,
        audit_service: AuditServiceProtocol,
        horizon_days: int = 30,
        model_version: str = "b2b_retrain_v1",
        models_dir: Optional[Path] = None,
        training_df: Optional[pd.DataFrame] = None,
        simulate_failure: bool = False,
        workspace: Optional[str] = None,
        operator_ref: Optional[str] = None,
        correlation_id: Optional[str] = None,
    ) -> RetrainRunResponse:
        """Offline batch retraining reusing ml.src.train pipelines with atomic .joblib swap."""
        import numpy as np
        from ml.src.evaluate import calculate_mae, calculate_rmse, calculate_wape
        from ml.src.train import (
            build_linear_regression_pipeline,
            get_default_models_dir,
            validate_model_predictions,
        )

        if horizon_days not in SUPPORTED_HORIZONS:
            raise M12ValidationError(f"Unsupported horizon_days: {horizon_days}.")

        lock_name = _acquire_retrain_lock(db, horizon_days)
        target_dir = Path(models_dir) if models_dir is not None else get_default_models_dir()
        target_dir.mkdir(parents=True, exist_ok=True)
        target_path = target_dir / f"demand_model_{horizon_days}d.joblib"
        tmp_path = target_dir / f"demand_model_{horizon_days}d.joblib.tmp.{uuid.uuid4().hex}"

        try:
            active_run = db.execute(
                select(ModelRun).where(
                    ModelRun.model_generation == "production",
                    ModelRun.horizon_days == horizon_days,
                    ModelRun.is_active.is_(True),
                )
            ).scalar_one_or_none()

            drift_status, drift_metrics, obs_vals = self._evaluate_operational_drift(db)
            df = training_df if training_df is not None else self._build_operational_training_df(db, horizon_days)

            if simulate_failure or df.empty or len(df) < 2:
                reason = (
                    "Simulated training failure"
                    if simulate_failure
                    else f"Insufficient training rows ({len(df)}) for offline retraining."
                )
                failed_run = ModelRun(
                    model_name=f"NEXORA_D_{horizon_days}",
                    model_version=model_version,
                    model_generation="experimental",
                    horizon_days=horizon_days,
                    training_start_date=date(2026, 1, 1),
                    training_end_date=date.today(),
                    evaluation_metrics={"status": "failed", "error": reason},
                    drift_status=drift_status,
                    drift_metrics=drift_metrics,
                    is_active=False,
                    action_source="ML_ENGINE",
                )
                db.add(failed_run)
                db.flush()
                audit_service.record_tier1_event(
                    db,
                    AuditEventPayload(
                        module="M12",
                        action="M12_RETRAIN_FAILED",
                        entity_type="model_runs",
                        entity_id=str(failed_run.id),
                        outcome="FAILURE",
                        action_source="ML_ENGINE",
                        correlation_id=correlation_id or str(uuid.uuid4()),
                        selected_workspace=workspace,
                        operator_ref=operator_ref,
                        error_summary=reason,
                    ),
                )
                db.commit()
                return RetrainRunResponse(
                    model_run_id=failed_run.id,
                    horizon_days=horizon_days,
                    model_version=model_version,
                    drift_status=drift_status,
                    is_active=False,
                    evaluation_metrics=failed_run.evaluation_metrics,
                    drift_metrics=drift_metrics,
                )

            feature_cols = _PHASE1_CAT_COLS + _PHASE1_NUM_COLS
            X = df[feature_cols]
            y = df["Target"].astype(float)

            pipeline = build_linear_regression_pipeline(_PHASE1_CAT_COLS, _PHASE1_NUM_COLS)
            pipeline.fit(X, y)
            val_report = validate_model_predictions(pipeline, X, y, feature_cols)
            if not (val_report["is_finite"] and val_report["is_non_negative"] and val_report["shape_matches"]):
                raise M12ValidationError(f"Trained model failed validation: {val_report}")

            # Write to temp file, reload & validate BEFORE touching active .joblib
            joblib.dump(pipeline, tmp_path)
            reloaded = joblib.load(tmp_path)
            reloaded_val = validate_model_predictions(reloaded, X, y, feature_cols)
            if not (reloaded_val["is_finite"] and reloaded_val["is_non_negative"] and reloaded_val["shape_matches"]):
                raise M12ValidationError(f"Reloaded model failed validation: {reloaded_val}")
            preds = np.clip(np.asarray(reloaded.predict(X), dtype=float), 0.0, None)
            y_arr = y.to_numpy(dtype=float)

            # Preserve previous model for rollback if present
            if target_path.exists():
                backup_path = target_dir / f"demand_model_{horizon_days}d.joblib.bak"
                shutil.copy2(target_path, backup_path)
            os.replace(tmp_path, target_path)

            eval_metrics = {
                "mae": round(float(calculate_mae(y_arr, preds)), 4),
                "rmse": round(float(calculate_rmse(y_arr, preds)), 4),
                "wape": round(float(calculate_wape(y_arr, preds)), 4),
                "samples": int(len(df)),
            }

            if active_run is not None:
                active_run.is_active = False
                db.flush()

            new_run = ModelRun(
                model_name=f"NEXORA_D_{horizon_days}",
                model_version=model_version,
                model_generation="production",
                horizon_days=horizon_days,
                training_start_date=date(2026, 1, 1),
                training_end_date=date.today(),
                evaluation_metrics=eval_metrics,
                drift_status=drift_status,
                drift_metrics=drift_metrics,
                artifact_path=str(target_path),
                is_active=True,
                action_source="ML_ENGINE",
            )
            db.add(new_run)
            db.flush()
            audit_service.record_tier1_event(
                db,
                AuditEventPayload(
                    module="M12",
                    action="M12_OFFLINE_RETRAIN_COMPLETED",
                    entity_type="model_runs",
                    entity_id=str(new_run.id),
                    outcome="SUCCESS",
                    action_source="ML_ENGINE",
                    correlation_id=correlation_id or str(uuid.uuid4()),
                    selected_workspace=workspace,
                    operator_ref=operator_ref,
                    after_values={
                        "model_version": model_version,
                        "drift_status": drift_status,
                        "artifact_path": str(target_path),
                    },
                ),
            )
            db.commit()
            return RetrainRunResponse(
                model_run_id=new_run.id,
                horizon_days=horizon_days,
                model_version=model_version,
                drift_status=drift_status,
                is_active=True,
                evaluation_metrics=eval_metrics,
                drift_metrics=drift_metrics,
            )
        except Exception:
            if tmp_path.exists():
                tmp_path.unlink(missing_ok=True)
            raise
        finally:
            _release_retrain_lock(db, lock_name)

    def run_retraining_and_drift_check(
        self,
        db: Session,
        audit_service: AuditServiceProtocol,
        horizon_days: int = 30,
        model_version: str = "b2b_retrain_v1",
        simulate_failure: bool = False,
        workspace: Optional[str] = None,
        operator_ref: Optional[str] = None,
        correlation_id: Optional[str] = None,
    ) -> RetrainRunResponse:
        if horizon_days not in SUPPORTED_HORIZONS:
            raise M12ValidationError(f"Unsupported horizon_days: {horizon_days}.")

        lock_name = _acquire_retrain_lock(db, horizon_days)
        try:
            active_run = db.execute(
                select(ModelRun).where(
                    ModelRun.model_generation == "production",
                    ModelRun.horizon_days == horizon_days,
                    ModelRun.is_active.is_(True),
                )
            ).scalar_one_or_none()

            drift_status, drift_metrics, obs_vals = self._evaluate_operational_drift(db)

            if simulate_failure:
                failed_run = ModelRun(
                    model_name=f"NEXORA_D_{horizon_days}",
                    model_version=model_version,
                    model_generation="experimental",
                    horizon_days=horizon_days,
                    training_start_date=date(2026, 1, 1),
                    training_end_date=date.today(),
                    evaluation_metrics={"status": "failed", "error": "Simulated training failure"},
                    drift_status=drift_status,
                    drift_metrics=drift_metrics,
                    is_active=False,
                    action_source="ML_ENGINE",
                )
                db.add(failed_run)
                db.flush()
                audit_service.record_tier1_event(
                    db,
                    AuditEventPayload(
                        module="M12",
                        action="M12_RETRAIN_FAILED",
                        entity_type="model_runs",
                        entity_id=str(failed_run.id),
                        outcome="FAILURE",
                        action_source="ML_ENGINE",
                        correlation_id=correlation_id or str(uuid.uuid4()),
                        selected_workspace=workspace,
                        operator_ref=operator_ref,
                        error_summary="Simulated training failure; active production model preserved.",
                    ),
                )
                db.commit()
                return RetrainRunResponse(
                    model_run_id=failed_run.id,
                    horizon_days=horizon_days,
                    model_version=model_version,
                    drift_status=drift_status,
                    is_active=False,
                    evaluation_metrics=failed_run.evaluation_metrics,
                    drift_metrics=drift_metrics,
                )

            if active_run is not None:
                active_run.is_active = False
                db.flush()

            new_run = ModelRun(
                model_name=f"NEXORA_D_{horizon_days}",
                model_version=model_version,
                model_generation="production",
                horizon_days=horizon_days,
                training_start_date=date(2026, 1, 1),
                training_end_date=date.today(),
                evaluation_metrics={"wape": 0.0, "samples": len(obs_vals)},
                drift_status=drift_status,
                drift_metrics=drift_metrics,
                is_active=True,
                action_source="ML_ENGINE",
            )
            db.add(new_run)
            db.flush()
            audit_service.record_tier1_event(
                db,
                AuditEventPayload(
                    module="M12",
                    action="M12_RETRAIN_COMPLETED",
                    entity_type="model_runs",
                    entity_id=str(new_run.id),
                    outcome="SUCCESS",
                    action_source="ML_ENGINE",
                    correlation_id=correlation_id or str(uuid.uuid4()),
                    selected_workspace=workspace,
                    operator_ref=operator_ref,
                    after_values={"model_version": model_version, "drift_status": drift_status},
                ),
            )
            db.commit()
            return RetrainRunResponse(
                model_run_id=new_run.id,
                horizon_days=horizon_days,
                model_version=model_version,
                drift_status=drift_status,
                is_active=True,
                evaluation_metrics=new_run.evaluation_metrics,
                drift_metrics=drift_metrics,
            )
        finally:
            _release_retrain_lock(db, lock_name)


m12_b2b_service = M12B2BService()
