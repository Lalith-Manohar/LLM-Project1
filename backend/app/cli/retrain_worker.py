"""Offline scheduled CLI worker for M12-31 batch retraining & drift evaluation."""

import argparse
from pathlib import Path
import sys
from typing import Optional, Sequence

from app.db.session import get_session_factory, reset_engine
from app.services.audit_service import audit_service
from app.services.m12_b2b_service import M12ConflictError, m12_b2b_service


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="nexora-retrain-worker",
        description="Dedicated M12-31 offline scheduled retraining & drift CLI worker.",
    )
    parser.add_argument("--horizon", type=int, default=30, choices=[7, 15, 30, 90])
    parser.add_argument("--model-version", type=str, default="b2b_scheduled_v1")
    parser.add_argument("--models-dir", type=str, default=None)
    return parser


def run_retrain_cli(argv: Optional[Sequence[str]] = None) -> int:
    args = build_parser().parse_args(argv)
    session_factory = get_session_factory()
    try:
        with session_factory() as db:
            res = m12_b2b_service.run_offline_retraining(
                db=db,
                audit_service=audit_service,
                horizon_days=args.horizon,
                model_version=args.model_version,
                models_dir=Path(args.models_dir) if args.models_dir else None,
                workspace="store_manager",
            )
            print(
                f"[NEXORA M12 Retrain] run_id={res.model_run_id} horizon={res.horizon_days} "
                f"active={res.is_active} drift={res.drift_status}"
            )
            return 0 if res.is_active else 1
    except M12ConflictError as exc:
        print(f"[NEXORA M12 Retrain] Skipped (concurrent lock held): {exc}", file=sys.stderr)
        return 2
    finally:
        reset_engine()


if __name__ == "__main__":
    raise SystemExit(run_retrain_cli())
