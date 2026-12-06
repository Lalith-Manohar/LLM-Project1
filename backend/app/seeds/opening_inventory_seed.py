"""Stage B1 — M09/M10 Safe Opening Inventory Seed.

Establishes varied opening balances (out-of-stock, critical, low, healthy, overstock,
slow-moving high stock, dead stock) using M09InventoryControlService.seed_opening_balance()
with reference_type='onboarding'. Never overwrites existing stock or duplicates movements.

Run independently:
    python -m app.seeds.opening_inventory_seed [--dry-run]
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import Tuple
import uuid

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.inventory import Inventory
from app.models.inventory_movement import InventoryMovement
from app.models.product import Product
from app.seeds.common import SEED_OPERATOR_REF, SeedResult, run_seed_cli
from app.services.audit_service import audit_service
from app.services.inventory_control_service import m09_inventory_control_service


@dataclass(frozen=True)
class OpeningStockSpec:
    stock_code: str
    scenario: str
    opening_quantity: Decimal
    minimum_stock: Decimal
    safety_factor: Decimal = Decimal("1.20")


OPENING_STOCK_SCENARIOS: Tuple[OpeningStockSpec, ...] = (
    OpeningStockSpec("84077", "out_of_stock_fast_mover", Decimal("0.0000"), Decimal("50.0000")),
    OpeningStockSpec("85099B", "critical_fast_mover_low", Decimal("15.0000"), Decimal("100.0000")),
    OpeningStockSpec("85123A", "low_stock", Decimal("40.0000"), Decimal("60.0000")),
    OpeningStockSpec("21212", "low_stock_fast_mover", Decimal("55.0000"), Decimal("80.0000")),
    OpeningStockSpec("22197", "healthy_stock", Decimal("450.0000"), Decimal("60.0000")),
    OpeningStockSpec("15044C", "healthy_stock_medium", Decimal("220.0000"), Decimal("30.0000")),
    OpeningStockSpec("15044D", "overstock", Decimal("1200.0000"), Decimal("40.0000")),
    OpeningStockSpec("16225", "overstock_medium", Decimal("950.0000"), Decimal("35.0000")),
    OpeningStockSpec("10124A", "slow_mover_high_stock", Decimal("500.0000"), Decimal("10.0000")),
    OpeningStockSpec("20697", "slow_mover_high_stock", Decimal("320.0000"), Decimal("10.0000")),
    OpeningStockSpec("10123G", "dead_stock", Decimal("150.0000"), Decimal("0.0000")),
    OpeningStockSpec("10134", "dead_stock_unmapped", Decimal("90.0000"), Decimal("0.0000")),
)


def seed_opening_inventory(session: Session, *, dry_run: bool = False) -> SeedResult:
    """Idempotently seed intentionally varied opening inventory via M09 onboarding path."""
    result = SeedResult(unit_name="opening_inventory_seed", dry_run=dry_run)
    corr_id = f"seed-inv-{uuid.uuid4().hex[:10]}"

    tx = session.begin_nested() if session.in_transaction() else session.begin()
    try:
        for spec in OPENING_STOCK_SCENARIOS:
            product = session.execute(
                select(Product).where(Product.stock_code == spec.stock_code)
            ).scalar_one_or_none()
            if product is None:
                result.conflicts.append(
                    f"StockCode '{spec.stock_code}' not found in products; skipping opening stock."
                )
                continue

            _, applied = m09_inventory_control_service.seed_opening_balance(
                session,
                product.id,
                spec.opening_quantity,
                minimum_stock=spec.minimum_stock,
                safety_factor=spec.safety_factor,
                audit_service=audit_service,
                correlation_id=corr_id,
                workspace_header="inventory_staff",
                operator_ref=SEED_OPERATOR_REF,
                reason=f"Opening balance seed ({spec.scenario})",
                commit=False,
            )
            if applied:
                result.created += 1
            else:
                result.skipped += 1

        # Reconciliation checks
        inv_violations = int(
            session.execute(
                select(func.count(Inventory.id)).where(
                    Inventory.reserved_quantity > Inventory.current_quantity
                )
            ).scalar_one()
        )
        onboarding_movements = int(
            session.execute(
                select(func.count(InventoryMovement.id)).where(
                    InventoryMovement.reference_type == "onboarding"
                )
            ).scalar_one()
        )
        total_physical = session.execute(select(func.sum(Inventory.current_quantity))).scalar_one() or Decimal("0")
        result.reconciliation = {
            "onboarding_movements": onboarding_movements,
            "total_physical_stock": str(total_physical),
            "reserved_gt_physical_violations": inv_violations,
        }
        if inv_violations > 0:
            result.conflicts.append(
                f"Inventory invariant violation: {inv_violations} row(s) have reserved > physical."
            )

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
            "opening_inventory_seed",
            "Seed varied M09/M10 opening inventory balances via onboarding movements.",
            seed_opening_inventory,
        )
    )
