"""Stage B3 — M12 Demand Forecasting Seed.

Generates and persists multi-horizon (7/15/30/90d) forecasts for the 12 curated
Stage B1 showcase SKUs using ForecastPersistenceService (never retraining in-process
and never fabricating historical GBP observations).

Run independently:
    python -m app.seeds.forecast_seed [--dry-run]
"""

from __future__ import annotations

from datetime import date
import math
from typing import Dict
import uuid

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.provenance import RequestProvenance
from app.models.forecasting import Forecast, ModelRun
from app.models.product import Product
from app.schemas.forecast import SUPPORTED_HORIZONS
from app.seeds.catalog_seed import SHOWCASE_PRODUCTS
from app.seeds.common import SEED_OPERATOR_REF, SeedResult, run_seed_cli
from app.services.forecast_persistence_service import forecast_persistence_service


def seed_forecasts(
    session: Session,
    *,
    dry_run: bool = False,
    forecast_date: date | None = None,
) -> SeedResult:
    """Idempotently generate and persist M12 multi-horizon forecasts for showcase SKUs."""
    result = SeedResult(unit_name="forecast_seed", dry_run=dry_run)
    target_date = forecast_date or date.today()
    provenance = RequestProvenance(
        selected_workspace="store_manager",
        action_source="SYSTEM",
        operator_ref=SEED_OPERATOR_REF,
        correlation_id=f"seed-fc-{uuid.uuid4().hex[:10]}",
    )

    source_counts: Dict[str, int] = {}
    tx = session.begin_nested() if session.in_transaction() else session.begin()
    try:
        for spec in SHOWCASE_PRODUCTS:
            product = session.execute(
                select(Product).where(Product.stock_code == spec.stock_code)
            ).scalar_one_or_none()
            if product is None:
                result.conflicts.append(
                    f"Showcase StockCode '{spec.stock_code}' not found; run catalog_seed first."
                )
                continue

            existing_horizons = set(
                session.execute(
                    select(Forecast.horizon_days).where(
                        Forecast.product_id == product.id,
                        Forecast.forecast_date == target_date,
                    )
                )
                .scalars()
                .all()
            )
            if all(h in existing_horizons for h in SUPPORTED_HORIZONS):
                result.skipped += 1
                continue

            resp = forecast_persistence_service.get_or_generate_sku_forecast(
                session,
                sku_identifier=product.stock_code,
                horizons=list(SUPPORTED_HORIZONS),
                persist=True,
                provenance=provenance,
                commit=False,
            )
            for h, val in resp.predictions.items():
                if not math.isfinite(val) or val < 0.0:
                    raise ValueError(
                        f"Invalid forecast value for {product.stock_code} ({h}d): {val}"
                    )
            source_counts[resp.source] = source_counts.get(resp.source, 0) + 1
            result.created += len(resp.persisted_runs)

        result.reconciliation = {
            "active_model_runs": int(
                session.execute(
                    select(func.count(ModelRun.id)).where(ModelRun.is_active.is_(True))
                ).scalar_one()
            ),
            "persisted_forecasts": int(session.execute(select(func.count(Forecast.id))).scalar_one()),
            "horizons": list(SUPPORTED_HORIZONS),
            "sources": source_counts,
        }

        if dry_run:
            tx.rollback()
        else:
            tx.commit()
    except Exception:
        tx.rollback()
        raise

    return result


if __name__ == "__main__":
    raise SystemExit(
        run_seed_cli(
            "forecast_seed",
            "Seed M12 multi-horizon demand forecasts for curated showcase SKUs.",
            seed_forecasts,
        )
    )
