"""Minimal shared helpers for NEXORA modular seed units."""

from __future__ import annotations

import argparse
from dataclasses import dataclass, field
import time
from typing import Callable, List, Optional

from sqlalchemy.orm import Session

from app.db.session import get_session_factory

SEED_OPERATOR_REF = "NEXORA_SEED"


@dataclass
class SeedResult:
    """Standardized progress & reconciliation summary returned by every seed unit."""

    unit_name: str
    created: int = 0
    updated: int = 0
    skipped: int = 0
    conflicts: List[str] = field(default_factory=list)
    reconciliation: dict[str, object] = field(default_factory=dict)
    dry_run: bool = False
    elapsed_seconds: float = 0.0

    def print_summary(self) -> None:
        mode = " [DRY-RUN]" if self.dry_run else ""
        print(
            f"[{self.unit_name}]{mode} created={self.created} updated={self.updated} "
            f"skipped={self.skipped} conflicts={len(self.conflicts)} elapsed={self.elapsed_seconds:.2f}s"
        )
        if self.reconciliation:
            print(f"[{self.unit_name}] reconciliation: {self.reconciliation}")
        for msg in self.conflicts:
            print(f"[{self.unit_name}] CONFLICT: {msg}")


def run_seed_cli(
    unit_name: str,
    description: str,
    runner: Callable[..., SeedResult],
    argv: Optional[List[str]] = None,
) -> int:
    """Run a seed unit from the command line with --dry-run support."""
    parser = argparse.ArgumentParser(description=description)
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Execute inside a transaction and roll back without persisting changes.",
    )
    args = parser.parse_args(argv)

    start = time.monotonic()
    session_factory = get_session_factory()
    with session_factory() as session:
        result = runner(session, dry_run=args.dry_run)
    result.elapsed_seconds = time.monotonic() - start
    result.print_summary()
    return 0 if not result.conflicts else 1
