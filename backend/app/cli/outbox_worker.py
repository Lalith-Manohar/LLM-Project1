"""Dedicated production CLI entry point for SYS-02 Outbox Worker (Stage B1.6)."""

import argparse
import signal
import sys
import threading
from typing import Optional, Sequence

from app.db.session import get_session_factory, reset_engine
from app.services.audit_service import OutboxBatchResult, outbox_worker


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="nexora-outbox-worker",
        description="Dedicated SYS-02 audit_outbox delivery worker CLI.",
    )
    parser.add_argument(
        "--once",
        action="store_true",
        help="Process a single batch and exit.",
    )
    parser.add_argument(
        "--batch-size",
        type=int,
        default=50,
        help="Maximum outbox items to process per batch (default: 50).",
    )
    parser.add_argument(
        "--poll-interval",
        type=float,
        default=2.0,
        help="Seconds to wait between empty polls in continuous mode (default: 2.0).",
    )
    return parser


def run_worker_cli(
    argv: Optional[Sequence[str]] = None,
    *,
    stop_event: Optional[threading.Event] = None,
) -> int:
    """Execute the SYS-02 outbox worker CLI loop with graceful shutdown and engine cleanup."""
    args = build_parser().parse_args(argv)
    if args.batch_size < 1:
        print("batch-size must be >= 1", file=sys.stderr)
        return 2
    if args.poll_interval < 0:
        print("poll-interval must be >= 0", file=sys.stderr)
        return 2

    stopper = stop_event or threading.Event()
    if stop_event is None:
        for sig in (signal.SIGINT, signal.SIGTERM):
            try:
                signal.signal(sig, lambda *_a: stopper.set())
            except (ValueError, OSError):
                pass

    session_factory = get_session_factory()
    try:
        while not stopper.is_set():
            result: OutboxBatchResult = outbox_worker.process_batch(
                session_factory,
                batch_size=args.batch_size,
                stop_event=stopper,
            )
            if args.once:
                break
            if result.claimed == 0:
                stopper.wait(timeout=args.poll_interval)
        return 0
    finally:
        reset_engine()


if __name__ == "__main__":
    raise SystemExit(run_worker_cli())
