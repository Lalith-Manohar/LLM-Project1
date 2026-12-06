"""Stage B3 — M08 Product Lifecycle & SYS-03 Supported In-Memory Alert Seed.

Evaluates the curated 12 Stage B1 showcase SKUs through LifecycleService +
SqlAlchemyLifecycleRepository, preserving DDR-08 hysteresis and never auto-assigning
Discontinued. Supported SYS-03 alerts are dispatched via InMemoryAlertPublisher
(in-memory only; no DB alerts persistence exists yet).

Run independently:
    python -m app.seeds.lifecycle_seed [--dry-run]
"""

from __future__ import annotations

from typing import Dict, List, Optional
import uuid

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.interfaces import AlertPublisherProtocol, InMemoryAlertPublisher, alert_publisher
from app.core.provenance import RequestProvenance
from app.models.lifecycle import ProductLifecycleSnapshot
from app.models.product import Product
from app.repositories.lifecycle_repository import SqlAlchemyLifecycleRepository
from app.schemas.lifecycle import LifecycleEvaluationRequest
from app.seeds.catalog_seed import SHOWCASE_PRODUCTS
from app.seeds.common import SEED_OPERATOR_REF, SeedResult, run_seed_cli
from app.services.lifecycle_service import LifecycleService


def seed_lifecycle(
    session: Session,
    *,
    dry_run: bool = False,
    alerts_publisher: Optional[AlertPublisherProtocol] = None,
    as_of_date: Optional[str] = None,
) -> SeedResult:
    """Idempotently evaluate M08 lifecycle stages for showcase SKUs and dispatch SYS-03 alerts."""
    result = SeedResult(unit_name="lifecycle_seed", dry_run=dry_run)
    # Use an isolated publisher on dry_run so process-wide singleton never leaks dry-run alerts
    effective_alerts: AlertPublisherProtocol = (
        InMemoryAlertPublisher() if dry_run and alerts_publisher is None else (alerts_publisher or alert_publisher)
    )
    provenance = RequestProvenance(
        selected_workspace="store_manager",
        action_source="SYSTEM",
        operator_ref=SEED_OPERATOR_REF,
        correlation_id=f"seed-lc-{uuid.uuid4().hex[:10]}",
    )

    tx = session.begin_nested() if session.in_transaction() else session.begin()
    try:
        showcase_codes = [s.stock_code for s in SHOWCASE_PRODUCTS]
        products = {
            p.stock_code: p
            for p in session.execute(
                select(Product).where(Product.stock_code.in_(showcase_codes))
            )
            .scalars()
            .all()
        }

        pending_codes: List[str] = []
        for code in showcase_codes:
            prod = products.get(code)
            if prod is None:
                result.conflicts.append(f"Showcase StockCode '{code}' not found; run catalog_seed first.")
                continue
            already_seeded = session.execute(
                select(ProductLifecycleSnapshot.id)
                .where(
                    ProductLifecycleSnapshot.product_id == prod.id,
                    ProductLifecycleSnapshot.operator_ref == SEED_OPERATOR_REF,
                    ProductLifecycleSnapshot.trigger_type == "scheduled_evaluation",
                )
                .limit(1)
            ).scalar_one_or_none()
            if already_seeded is not None:
                result.skipped += 1
            else:
                pending_codes.append(code)

        alerts_emitted = 0
        if pending_codes:
            repo = SqlAlchemyLifecycleRepository(session)
            svc = LifecycleService(repository=repo, alerts=effective_alerts)
            eval_resp = svc.evaluate_lifecycle(
                request=LifecycleEvaluationRequest(
                    source_origin="all",
                    stock_codes=pending_codes,
                    as_of_date=as_of_date,
                    operator_ref=SEED_OPERATOR_REF,
                ),
                provenance=provenance,
            )
            result.created += eval_resp.evaluated_count
            alerts_emitted = eval_resp.alerts_emitted

        stage_counts: Dict[str, int] = {}
        for prod in products.values():
            stage_counts[prod.lifecycle_stage] = stage_counts.get(prod.lifecycle_stage, 0) + 1

        total_snapshots = int(
            session.execute(select(func.count(ProductLifecycleSnapshot.id))).scalar_one()
        )
        result.reconciliation = {
            "total_snapshots": total_snapshots,
            "showcase_stage_distribution": stage_counts,
            "sys03_alerts_emitted_in_memory": alerts_emitted,
            "sys03_storage_mode": "in_memory_only",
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
            "lifecycle_seed",
            "Evaluate M08 lifecycle stages for showcase SKUs and dispatch supported SYS-03 alerts.",
            seed_lifecycle,
        )
    )
