"""Stage B3 — Optional Intelligence Seed Orchestrator.

Invokes the three independent Stage B3 units in dependency order:
  1. forecast_seed (M12)
  2. lifecycle_seed (M08 + in-memory SYS-03)
  3. planner_validation_seed (M14 dynamic evaluation)

Each unit manages its own independent transaction boundary.
Run:
    python -m app.seeds.intelligence_seed [--dry-run]
"""

from __future__ import annotations

import argparse
import sys
from typing import List, Optional

from app.db.session import get_session_factory
from app.seeds.common import SeedResult
from app.seeds.forecast_seed import seed_forecasts
from app.seeds.lifecycle_seed import seed_lifecycle
from app.seeds.planner_validation_seed import validate_planner


def run_intelligence_seeds(*, dry_run: bool = False) -> List[SeedResult]:
    """Execute B3 units sequentially with independent sessions/transactions per unit."""
    session_factory = get_session_factory()
    results: List[SeedResult] = []
    for fn in (seed_forecasts, seed_lifecycle, validate_planner):
        with session_factory() as session:
            res = fn(session, dry_run=dry_run)
            res.print_summary()
            results.append(res)
    return results


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Run all Stage B3 intelligence seed units in order.")
    parser.add_argument("--dry-run", action="store_true", help="Roll back each unit without persisting.")
    args = parser.parse_args(argv)
    results = run_intelligence_seeds(dry_run=args.dry_run)
    return 1 if any(r.conflicts for r in results) else 0


if __name__ == "__main__":
    sys.exit(main())
