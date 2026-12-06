"""M12 Demand Forecasting Persistence & Operational SKU Resolution Service.

Bridges pre-trained UCI ML pipelines (PredictionService) with M01 MySQL products
and Schema v2.9 `model_runs` / `forecasts` persistence without ever triggering
ML model training inside HTTP endpoints.
"""

from datetime import date, datetime, timezone
from decimal import Decimal
import logging
from typing import Dict, List, Optional, Tuple

from sqlalchemy import func, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.provenance import RequestProvenance
from app.models.demand import DailyDemandObservation
from app.models.forecasting import Forecast, ModelRun
from app.models.product import Product
from app.schemas.forecast import (
    ForecastRequest,
    HorizonPredictionDetail,
    SUPPORTED_HORIZONS,
)
from app.schemas.m12_forecast import (
    CatalogSkuOption,
    ForecastSourceType,
    PersistedForecastEntry,
    SkuForecastLookupResponse,
)
from app.services.historical_data_service import (
    HistoricalDataNotFoundError,
    InsufficientHistoryError,
    historical_data_service,
)
from app.services.prediction_service import prediction_service

logger = logging.getLogger(__name__)


class SkuNotFoundError(Exception):
    """Raised when SKU is absent from both M01 MySQL catalog and UCI historical data."""


class ForecastPersistenceService:
    """Service for M12 SKU forecast lookup, operational fallback, and MySQL persistence."""

    def ensure_active_model_run(self, db: Session, horizon_days: int) -> ModelRun:
        """Returns the active production ModelRun for `horizon_days`, registering metadata if absent.

        This only records metadata of the already-trained startup `.joblib` artifact;
        it never triggers model training.
        """
        existing = db.execute(
            select(ModelRun)
            .where(
                ModelRun.model_generation == "production",
                ModelRun.horizon_days == horizon_days,
                ModelRun.is_active.is_(True),
            )
            .order_by(ModelRun.id.desc())
        ).scalar_one_or_none()
        if existing is not None:
            return existing

        metadata = prediction_service.metadata if prediction_service.is_loaded else {}
        horizons_meta = metadata.get("horizons", {}) if isinstance(metadata, dict) else {}
        horizon_key = f"D_{horizon_days}"
        h_meta = horizons_meta.get(horizon_key, {}) if isinstance(horizons_meta, dict) else {}

        model_name = str(h_meta.get("model_name") or metadata.get("best_model_family") or f"NEXORA_D_{horizon_days}")[:100]
        model_version = str(metadata.get("version") or "phase1_baseline")[:50]
        eval_metrics = {
            "mae": h_meta.get("mae"),
            "rmse": h_meta.get("rmse"),
            "wape": h_meta.get("wape"),
        }
        artifact_path = f"backend/ml/models/demand_model_{horizon_days}d.joblib"

        run = ModelRun(
            model_name=model_name,
            model_version=model_version,
            model_generation="production",
            horizon_days=horizon_days,
            feature_contract_version="phase1_10col",
            training_start_date=date(2009, 12, 1),
            training_end_date=date(2011, 12, 9),
            evaluation_metrics=eval_metrics,
            drift_status="baseline",
            artifact_path=artifact_path,
            is_active=True,
            action_source="ML_ENGINE",
        )
        db.add(run)
        db.flush()
        return run

    def persist_predictions(
        self,
        db: Session,
        *,
        product_id: int,
        predictions: Dict[int, float],
        status_flag: str = "normal",
        provenance: Optional[RequestProvenance] = None,
        forecast_date: Optional[date] = None,
        commit: bool = True,
    ) -> List[PersistedForecastEntry]:
        """Upserts multi-horizon forecasts for an M01 product into MySQL `forecasts`."""
        target_date = forecast_date or date.today()
        workspace = provenance.selected_workspace if provenance else None
        action_source = provenance.action_source if provenance else "API"
        operator_ref = provenance.operator_ref if provenance else None

        saved_entries: List[PersistedForecastEntry] = []
        for horizon_days, raw_qty in sorted(predictions.items()):
            if horizon_days not in SUPPORTED_HORIZONS:
                continue
            clamped_qty = Decimal(str(round(max(0.0, float(raw_qty)), 4)))
            model_run = self.ensure_active_model_run(db, horizon_days)

            existing = db.execute(
                select(Forecast).where(
                    Forecast.product_id == product_id,
                    Forecast.model_run_id == model_run.id,
                    Forecast.forecast_date == target_date,
                    Forecast.horizon_days == horizon_days,
                )
            ).scalar_one_or_none()

            if existing is not None:
                existing.predicted_quantity = clamped_qty
                existing.status_flag = status_flag
                existing.selected_workspace = workspace
                existing.action_source = action_source
                existing.operator_ref = operator_ref
                row = existing
            else:
                row = Forecast(
                    product_id=product_id,
                    model_run_id=model_run.id,
                    forecast_date=target_date,
                    horizon_days=horizon_days,
                    predicted_quantity=clamped_qty,
                    status_flag=status_flag,
                    selected_workspace=workspace,
                    action_source=action_source,
                    operator_ref=operator_ref,
                )
                db.add(row)
            db.flush()
            saved_entries.append(
                PersistedForecastEntry(
                    id=row.id,
                    product_id=row.product_id,
                    model_run_id=row.model_run_id,
                    forecast_date=row.forecast_date,
                    horizon_days=row.horizon_days,
                    predicted_quantity=float(row.predicted_quantity),
                    status_flag=row.status_flag,
                    selected_workspace=row.selected_workspace,
                    action_source=row.action_source,
                    created_at=row.created_at or datetime.now(timezone.utc),
                )
            )
        if commit:
            db.commit()
        else:
            db.flush()
        return saved_entries

    def get_latest_persisted_forecasts(
        self,
        db: Session,
        product_id: int,
    ) -> List[PersistedForecastEntry]:
        """Returns the most recent persisted MySQL forecasts per horizon for `product_id`."""
        try:
            rows = db.execute(
                select(Forecast)
                .where(Forecast.product_id == product_id)
                .order_by(Forecast.forecast_date.desc(), Forecast.created_at.desc(), Forecast.id.desc())
                .limit(20)
            ).scalars().all()
        except SQLAlchemyError as exc:
            logger.warning("Skipping persisted forecast lookup (DB unavailable): %s", exc)
            return []

        seen_horizons = set()
        latest: List[PersistedForecastEntry] = []
        for row in rows:
            if row.horizon_days in seen_horizons:
                continue
            seen_horizons.add(row.horizon_days)
            latest.append(
                PersistedForecastEntry(
                    id=row.id,
                    product_id=row.product_id,
                    model_run_id=row.model_run_id,
                    forecast_date=row.forecast_date,
                    horizon_days=row.horizon_days,
                    predicted_quantity=float(row.predicted_quantity),
                    status_flag=row.status_flag,
                    selected_workspace=row.selected_workspace,
                    action_source=row.action_source,
                    created_at=row.created_at,
                )
            )
        return sorted(latest, key=lambda item: item.horizon_days)

    def resolve_product(self, db: Optional[Session], sku_identifier: str) -> Optional[Product]:
        """Resolves an M01 Product by numeric ID or exact stock_code."""
        if db is None:
            return None
        cleaned = sku_identifier.strip()
        try:
            if cleaned.isdigit():
                by_id = db.execute(select(Product).where(Product.id == int(cleaned))).scalar_one_or_none()
                if by_id is not None:
                    return by_id
            return db.execute(
                select(Product).where(Product.stock_code == cleaned)
            ).scalar_one_or_none()
        except SQLAlchemyError as exc:
            logger.warning("Skipping M01 product DB lookup (DB unavailable): %s", exc)
            return None

    def _compute_operational_fallback(
        self,
        db: Optional[Session],
        product: Optional[Product],
        horizons: List[int],
    ) -> Tuple[Dict[int, float], str]:
        """Computes non-negative operational forecast from DailyDemandObservation or 0.0 fallback."""
        daily_rate = 0.0
        status_flag = "unseen_sku_fallback"
        if db is not None and product is not None:
            avg_qty = db.execute(
                select(func.avg(DailyDemandObservation.adjusted_net_base_uom_qty)).where(
                    DailyDemandObservation.product_id == product.id
                )
            ).scalar_one_or_none()
            if avg_qty is not None and float(avg_qty) > 0:
                daily_rate = max(0.0, float(avg_qty))
                status_flag = "insufficient_history"

        predictions = {h: round(max(0.0, daily_rate * h), 2) for h in horizons}
        return predictions, status_flag

    def get_or_generate_sku_forecast(
        self,
        db: Optional[Session],
        *,
        sku_identifier: str,
        horizons: Optional[List[int]] = None,
        persist: bool = False,
        provenance: Optional[RequestProvenance] = None,
        commit: bool = True,
    ) -> SkuForecastLookupResponse:
        """Generates or retrieves multi-horizon forecast for either an M01 SKU or UCI stock_code."""
        requested_horizons = sorted(set(horizons or SUPPORTED_HORIZONS))
        product = self.resolve_product(db, sku_identifier)
        stock_code = product.stock_code if product is not None else sku_identifier.strip()

        predictions: Dict[int, float] = {}
        forecast_details: List[HorizonPredictionDetail] = []
        source: ForecastSourceType = "operational_fallback"
        status_flag = "normal"
        model_version = "operational_fallback_v1"
        is_uci_baseline = bool(product.is_uci_baseline) if product is not None else False

        # 1. Try ML inference from UCI historical dataset if ready & SKU present
        ml_ready = prediction_service.is_ready() and historical_data_service.is_ready()
        if ml_ready and historical_data_service.has_sku(stock_code):
            try:
                ml_resp = prediction_service.get_forecast(
                    ForecastRequest(stock_code=stock_code, horizons=requested_horizons)
                )
                predictions = {int(h): round(max(0.0, float(v)), 2) for h, v in ml_resp.predictions.items()}
                forecast_details = getattr(ml_resp, "horizon_details", None) or []
                model_version = ml_resp.model_version
                source = "ml_historical"
                is_uci_baseline = True
            except (HistoricalDataNotFoundError, InsufficientHistoryError):
                predictions = {}

        # 1b. If not in UCI CSV, try operational B2B DailyDemandObservation lags (>= 29 days) into .joblib
        if not predictions and db is not None and product is not None:
            from app.services.m12_b2b_service import m12_b2b_service

            op_ml = m12_b2b_service.predict_from_operational_lags(db, product, requested_horizons)
            if op_ml:
                predictions = op_ml
                source = "ml_historical"
                model_version = "phase1_b2b_lags"

        # 2. If ML historical wasn't available, check persisted MySQL forecasts
        if not predictions and db is not None and product is not None:
            persisted = self.get_latest_persisted_forecasts(db, product.id)
            if persisted:
                by_h = {item.horizon_days: max(0.0, float(item.predicted_quantity)) for item in persisted}
                if all(h in by_h for h in requested_horizons):
                    predictions = {h: round(by_h[h], 2) for h in requested_horizons}
                    source = "persisted_mysql"
                    model_version = "persisted_mysql"

        # 3. If still empty and product exists in M01, use operational fallback (>= 0.0)
        if not predictions:
            if product is None:
                raise SkuNotFoundError(
                    f"SKU '{sku_identifier}' was not found in M01 product catalog or UCI historical dataset."
                )
            predictions, status_flag = self._compute_operational_fallback(db, product, requested_horizons)
            source = "operational_fallback"

        if not forecast_details:
            forecast_details = [
                HorizonPredictionDetail(
                    horizon_days=h,
                    predicted_demand=predictions[h],
                    model_name=model_version,
                )
                for h in requested_horizons
            ]

        persisted_runs: List[PersistedForecastEntry] = []
        persisted_to_db = False
        if persist and db is not None and product is not None:
            persisted_runs = self.persist_predictions(
                db,
                product_id=product.id,
                predictions=predictions,
                status_flag=status_flag,
                provenance=provenance,
                commit=commit,
            )
            persisted_to_db = True
        elif db is not None and product is not None:
            persisted_runs = self.get_latest_persisted_forecasts(db, product.id)

        return SkuForecastLookupResponse(
            sku_id=sku_identifier,
            product_id=product.id if product is not None else None,
            stock_code=stock_code,
            description=product.description if product is not None else None,
            is_uci_baseline=is_uci_baseline,
            horizons=requested_horizons,
            predictions=predictions,
            forecast_details=forecast_details,
            model_version=model_version,
            model_generation="production",
            source=source,
            persisted_to_db=persisted_to_db,
            persisted_runs=persisted_runs,
            generated_at=datetime.now(timezone.utc).isoformat(),
        )

    def list_catalog_skus(
        self,
        db: Optional[Session],
        *,
        search: Optional[str] = None,
        limit: int = 30,
    ) -> List[CatalogSkuOption]:
        """Returns searchable SKU options combining M01 MySQL products and UCI presets."""
        options: List[CatalogSkuOption] = []
        seen_codes: set[str] = set()
        term = (search or "").strip().lower()

        if db is not None:
            try:
                stmt = select(Product).where(Product.is_active.is_(True))
                if term:
                    like_pattern = f"%{term}%"
                    stmt = stmt.where(
                        (func.lower(Product.stock_code).like(like_pattern))
                        | (func.lower(Product.description).like(like_pattern))
                    )
                stmt = stmt.order_by(Product.stock_code.asc()).limit(limit)
                products = db.execute(stmt).scalars().all()
                for p in products:
                    seen_codes.add(p.stock_code)
                    options.append(
                        CatalogSkuOption(
                            stock_code=p.stock_code,
                            product_id=p.id,
                            description=p.description,
                            is_uci_baseline=p.is_uci_baseline,
                            is_active=p.is_active,
                            source="m01_catalog",
                        )
                    )
            except Exception as exc:
                logger.warning("Skipping M01 DB lookup for catalog SKUs: %s", exc)

        # Supplement with UCI preset SKUs when room remains
        if len(options) < limit and historical_data_service.is_ready():
            remaining = limit - len(options)
            uci_skus = sorted(historical_data_service._sku_data.keys())
            for code in uci_skus:
                if code in seen_codes:
                    continue
                if term and term not in code.lower():
                    continue
                options.append(
                    CatalogSkuOption(
                        stock_code=code,
                        product_id=None,
                        description=f"UCI Historical SKU {code}",
                        is_uci_baseline=True,
                        is_active=True,
                        source="uci_preset",
                    )
                )
                seen_codes.add(code)
                remaining -= 1
                if remaining <= 0:
                    break

        return options


forecast_persistence_service = ForecastPersistenceService()
