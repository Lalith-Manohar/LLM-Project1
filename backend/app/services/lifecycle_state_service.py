"""M08 Product Lifecycle hysteresis state & evaluation service (Stage B1.3 / B1A.13)."""

from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any, Optional

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.db.base import LIFECYCLE_CANDIDATE_STAGE_VALUES
from app.models.lifecycle import ProductLifecycleSnapshot, ProductLifecycleState
from app.models.product import Product


class LifecycleAuthorizationError(PermissionError):
    """Raised when reactivation is attempted without genuine server-side authorization."""


class LifecycleProductNotFoundError(LookupError):
    """Raised when the target product does not exist."""


@dataclass(frozen=True)
class LifecycleEvaluationResult:
    """Outcome of a single caller-owned lifecycle evaluation."""

    product_id: int
    authoritative_stage: str
    promoted: bool
    skipped_discontinued: bool
    consecutive_period_count: int
    pending_candidate_stage: Optional[str]


def _utcnow_naive() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


class LifecycleStateService:
    """Caller-owned lifecycle evaluation using products.lifecycle_stage as sole authority."""

    def evaluate_product_lifecycle(
        self,
        session: Session,
        *,
        product_id: int,
        raw_candidate_stage: str,
        rolling_velocity: Decimal,
        order_frequency: Decimal,
        sku_age_days: int,
        days_since_last_sale: Optional[int] = None,
        is_dormant_stock: bool = False,
        hysteresis_threshold: int = 2,
        applied_settings_snapshot: Optional[dict[str, Any]] = None,
        evaluated_at: Optional[datetime] = None,
    ) -> LifecycleEvaluationResult:
        """Lock Product + ProductLifecycleState, apply hysteresis, and promote atomically."""
        if not session.in_transaction():
            raise RuntimeError("LifecycleStateService requires an active caller-owned transaction.")
        if raw_candidate_stage not in LIFECYCLE_CANDIDATE_STAGE_VALUES:
            raise ValueError(
                f"Invalid candidate stage '{raw_candidate_stage}'; scheduled evaluation cannot assign Discontinued."
            )
        if hysteresis_threshold < 1:
            raise ValueError("hysteresis_threshold must be >= 1.")

        now = evaluated_at or _utcnow_naive()

        # Lock authoritative Product row first
        product = session.execute(
            select(Product).where(Product.id == product_id).with_for_update()
        ).scalar_one_or_none()
        if product is None:
            raise LifecycleProductNotFoundError(f"Product {product_id} not found.")

        state = session.execute(
            select(ProductLifecycleState)
            .where(ProductLifecycleState.product_id == product_id)
            .with_for_update()
        ).scalar_one_or_none()

        # Discontinued SKUs are skipped by scheduled evaluations (DDR-08)
        if product.lifecycle_stage == "Discontinued":
            if state is not None:
                state.pending_candidate_stage = None
                state.consecutive_period_count = 0
                state.last_evaluated_at = now
            return LifecycleEvaluationResult(
                product_id=product_id,
                authoritative_stage="Discontinued",
                promoted=False,
                skipped_discontinued=True,
                consecutive_period_count=0,
                pending_candidate_stage=None,
            )

        if state is None:
            state = ProductLifecycleState(
                product_id=product_id,
                raw_candidate_stage=raw_candidate_stage,
                pending_candidate_stage=None,
                consecutive_period_count=0,
                last_evaluated_at=None,
                version=1,
            )
            session.add(state)
            session.flush()

        previous_stage = product.lifecycle_stage
        promoted = False

        if raw_candidate_stage == previous_stage:
            pending_stage: Optional[str] = None
            new_count = 0
        elif raw_candidate_stage == state.pending_candidate_stage:
            pending_stage = raw_candidate_stage
            new_count = state.consecutive_period_count + 1
        else:
            pending_stage = raw_candidate_stage
            new_count = 1

        if pending_stage is not None and new_count >= hysteresis_threshold:
            product.lifecycle_stage = pending_stage
            promoted = True
            pending_stage = None
            new_count = 0

        # CAS update on ProductLifecycleState version
        expected_version = state.version
        res = session.execute(
            update(ProductLifecycleState)
            .where(
                ProductLifecycleState.id == state.id,
                ProductLifecycleState.version == expected_version,
            )
            .values(
                raw_candidate_stage=raw_candidate_stage,
                pending_candidate_stage=pending_stage,
                consecutive_period_count=new_count,
                last_evaluated_at=now,
                version=expected_version + 1,
            )
        )
        if res.rowcount != 1:
            raise RuntimeError("Concurrent lifecycle state modification detected (version CAS mismatch).")

        snapshot = ProductLifecycleSnapshot(
            product_id=product_id,
            lifecycle_stage=product.lifecycle_stage,
            previous_stage=previous_stage,
            rolling_velocity=rolling_velocity,
            order_frequency=order_frequency,
            sku_age_days=sku_age_days,
            days_since_last_sale=days_since_last_sale,
            is_dormant_stock=is_dormant_stock,
            trigger_type="scheduled_evaluation",
            applied_settings_snapshot=applied_settings_snapshot,
            action_source="SYSTEM",
            evaluated_at=now,
        )
        session.add(snapshot)
        session.flush()

        return LifecycleEvaluationResult(
            product_id=product_id,
            authoritative_stage=product.lifecycle_stage,
            promoted=promoted,
            skipped_discontinued=False,
            consecutive_period_count=new_count,
            pending_candidate_stage=pending_stage,
        )

    def reactivate_discontinued_product(self, *_args: Any, **_kwargs: Any) -> None:
        """Disabled until genuine server-side authentication and authorization are implemented."""
        raise LifecycleAuthorizationError(
            "Product lifecycle reactivation is disabled until genuine server-side authentication "
            "and authorization are implemented."
        )


lifecycle_state_service = LifecycleStateService()
