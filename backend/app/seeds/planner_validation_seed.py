"""Stage B3 — M14 Predictive Planner Dynamic Recommendation Validation Seed.

Non-mutating diagnostic/reconciliation unit: evaluates the curated 12 showcase SKUs
using PlannerService against live B1/B2 stock, M11 incoming POs, M02 lead times, and
M12 forecasts. Never fabricates or persists hardcoded recommendations.

Run independently:
    python -m app.seeds.planner_validation_seed [--dry-run]
"""

from __future__ import annotations

from typing import Dict
import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.provenance import RequestProvenance
from app.models.product import Product
from app.schemas.planner import EvaluateSkuRequest
from app.seeds.catalog_seed import SHOWCASE_PRODUCTS
from app.seeds.common import SEED_OPERATOR_REF, SeedResult, run_seed_cli
from app.services.planner_service import planner_service


def validate_planner(
    session: Session,
    *,
    dry_run: bool = False,
    horizon_days: int = 30,
) -> SeedResult:
    """Evaluate M14 dynamic recommendations for showcase SKUs without mutating DB state."""
    result = SeedResult(unit_name="planner_validation_seed", dry_run=dry_run)
    provenance = RequestProvenance(
        selected_workspace="purchase_manager",
        action_source="SYSTEM",
        operator_ref=SEED_OPERATOR_REF,
        correlation_id=f"seed-m14-{uuid.uuid4().hex[:10]}",
    )

    risk_counts: Dict[str, int] = {"CRITICAL": 0, "ELEVATED": 0, "SAFE": 0, "UNAVAILABLE": 0}
    sku_outcomes: Dict[str, str] = {}

    for spec in SHOWCASE_PRODUCTS:
        product = session.execute(
            select(Product).where(Product.stock_code == spec.stock_code)
        ).scalar_one_or_none()
        if product is None:
            result.conflicts.append(
                f"Showcase StockCode '{spec.stock_code}' not found; run catalog_seed first."
            )
            continue

        resp = planner_service.evaluate_sku(
            session,
            request=EvaluateSkuRequest(
                product_id=product.id,
                horizon_days=horizon_days,
                persist_forecast=False,
            ),
            provenance=provenance,
        )
        ev = resp.evaluation
        risk_counts[ev.risk_status] = risk_counts.get(ev.risk_status, 0) + 1
        sku_outcomes[ev.stock_code] = ev.risk_status
        result.skipped += 1  # Read-only validation; no rows created

    result.reconciliation = {
        "horizon_days": horizon_days,
        "risk_counts": risk_counts,
        "sku_outcomes": sku_outcomes,
    }
    return result


if __name__ == "__main__":
    raise SystemExit(
        run_seed_cli(
            "planner_validation_seed",
            "Validate M14 dynamic replenishment recommendations over seeded B1/B2/M12 data.",
            validate_planner,
        )
    )
