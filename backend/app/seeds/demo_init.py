"""Unified, idempotent, dependency-aware fresh-clone demo data initializer.

Executes NEXORA initialization in strict dependency order without modifying
ML datasets/models or running the full UCI historical transaction import:
  0. System bootstrap: default demo users (0008) & NEXORA_WALK_IN_GUEST
  1. Stage B1: catalog_seed -> parties_seed -> opening_inventory_seed
  2. Stage B2: procurement_seed -> orders_sales_seed -> operations_seed
  3. Stage B3 (opt-in via --with-intelligence): forecast_seed -> lifecycle_seed -> planner_validation_seed

Usage:
    python -m app.seeds.demo_init [--dry-run] [--with-intelligence]
"""

from __future__ import annotations

import argparse
import os
from pathlib import Path
import sys
import time
from typing import Callable, List, Optional

from sqlalchemy import func, select, text
from sqlalchemy.orm import Session, sessionmaker

from app.db.session import get_session_factory
from app.models.customer import Customer
from app.seeds.catalog_seed import seed_catalog
from app.seeds.common import SeedResult
from app.seeds.forecast_seed import seed_forecasts
from app.seeds.lifecycle_seed import seed_lifecycle
from app.seeds.opening_inventory_seed import seed_opening_inventory
from app.seeds.operations_seed import seed_operations
from app.seeds.orders_sales_seed import seed_orders_sales
from app.seeds.parties_seed import seed_parties
from app.seeds.planner_validation_seed import validate_planner
from app.seeds.procurement_seed import seed_procurement
from app.services.customer_service import WALK_IN_GUEST_REF, ensure_guest_customer_initialized
from app.services.demo_user_service import demo_user_service


ALLOW_PROTECTED_DEMO_INIT_ENV_VAR = "NEXORA_ALLOW_PROTECTED_DEMO_INIT"
PROTECTED_DEMO_INIT_DATABASES = frozenset({"nexora_db"})


def verify_target_database(
    session: Session,
    *,
    allow_protected: Optional[bool] = None,
) -> str:
    """Verify and return the active database name, refusing protected DBs by default."""
    dialect = session.bind.dialect.name if session.bind is not None else "unknown"
    if dialect == "sqlite":
        return "sqlite"
    db_name = session.execute(text("SELECT DATABASE()")).scalar_one_or_none()
    if not db_name or not str(db_name).strip():
        raise RuntimeError("Refusing to run demo_init: SELECT DATABASE() returned no active database.")
    cleaned = str(db_name).strip()
    if cleaned.lower() in PROTECTED_DEMO_INIT_DATABASES:
        opted_in = (
            os.getenv(ALLOW_PROTECTED_DEMO_INIT_ENV_VAR) == "1"
            if allow_protected is None
            else allow_protected
        )
        if not opted_in:
            raise RuntimeError(
                f"Refusing to run demo_init against protected database '{cleaned}'. "
                f"Set {ALLOW_PROTECTED_DEMO_INIT_ENV_VAR}=1 (or pass allow_protected=True) "
                "to explicitly permit demo initialization against it."
            )
    return cleaned


def _seed_system_bootstrap(session: Session, *, dry_run: bool = False) -> SeedResult:
    """Idempotently ensure default demo users and NEXORA_WALK_IN_GUEST exist."""
    result = SeedResult(unit_name="system_bootstrap", dry_run=dry_run)

    # Check/initialize guest customer outside caller transaction (required by MySQL GET_LOCK contract)
    guest_exists = (
        session.execute(
            select(func.count(Customer.id)).where(Customer.uci_customer_ref == WALK_IN_GUEST_REF)
        ).scalar_one()
        > 0
    )
    if session.in_transaction():
        session.commit()
    if dry_run:
        guest_created = 0 if guest_exists else 1
        guest_skipped = 1 if guest_exists else 0
    else:
        ensure_guest_customer_initialized(session=session)
        guest_created = 0 if guest_exists else 1
        guest_skipped = 1 if guest_exists else 0

    tx = session.begin_nested() if session.in_transaction() else session.begin()
    try:
        created_users, skipped_users = demo_user_service.ensure_default_demo_users(
            session, commit=False
        )
        result.created = created_users + guest_created
        result.skipped = skipped_users + guest_skipped
        result.reconciliation = {
            "demo_users_created": created_users,
            "demo_users_skipped": skipped_users,
            "guest_customer_created": guest_created,
        }
        if dry_run:
            tx.rollback()
        else:
            tx.commit()
    except Exception:
        tx.rollback()
        raise
    return result


def run_demo_init(
    session_factory: Optional[sessionmaker[Session]] = None,
    *,
    dry_run: bool = False,
    with_intelligence: bool = False,
    uci_csv_path: Optional[Path] = None,
    allow_protected: Optional[bool] = None,
) -> List[SeedResult]:
    """Run standard NEXORA demo initialization in dependency order."""
    factory = session_factory or get_session_factory()
    with factory() as probe:
        target_db = verify_target_database(probe, allow_protected=allow_protected)
    print(f"[demo_init] Target database: {target_db} (dry_run={dry_run}, with_intelligence={with_intelligence})")

    steps: List[Callable[[Session], SeedResult]] = [
        lambda s: _seed_system_bootstrap(s, dry_run=dry_run),
        lambda s: seed_catalog(s, dry_run=dry_run, uci_csv_path=uci_csv_path),
        lambda s: seed_parties(s, dry_run=dry_run),
        lambda s: seed_opening_inventory(s, dry_run=dry_run),
        lambda s: seed_procurement(s, dry_run=dry_run),
        lambda s: seed_orders_sales(s, dry_run=dry_run),
        lambda s: seed_operations(s, dry_run=dry_run),
    ]
    if with_intelligence:
        steps.extend(
            [
                lambda s: seed_forecasts(s, dry_run=dry_run),
                lambda s: seed_lifecycle(s, dry_run=dry_run),
                lambda s: validate_planner(s, dry_run=dry_run),
            ]
        )

    results: List[SeedResult] = []
    for step in steps:
        start = time.monotonic()
        with factory() as session:
            res = step(session)
        res.elapsed_seconds = time.monotonic() - start
        res.print_summary()
        results.append(res)
        if res.conflicts:
            break
    return results


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Initialize NEXORA demo data idempotently.")
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Roll back each unit without persisting changes.",
    )
    parser.add_argument(
        "--with-intelligence",
        action="store_true",
        help="Also run optional Stage B3 intelligence seeds (M12, M08, M14).",
    )
    parser.add_argument(
        "--allow-protected-db",
        action="store_true",
        default=None,
        help=f"Explicitly allow running against a protected DB (or set {ALLOW_PROTECTED_DEMO_INIT_ENV_VAR}=1).",
    )
    args = parser.parse_args(argv)
    results = run_demo_init(
        dry_run=args.dry_run,
        with_intelligence=args.with_intelligence,
        allow_protected=True if args.allow_protected_db else None,
    )
    return 1 if any(r.conflicts for r in results) else 0


if __name__ == "__main__":
    sys.exit(main())
