"""Stage B4 — M04 UCI Historical Transaction Importer (source_origin='uci_historical', GBP).

Independently imports genuine UCI Online Retail II rows into `transactions` and
`transaction_items` without touching operational inventory, movements, orders, or INR sales.

Run independently:
    python -m app.seeds.uci_historical_sales_seed [--dry-run] [--batch-size 500] [--max-invoices N]
"""

from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from pathlib import Path
import threading
import time
from typing import Dict, Iterator, List, Optional, Tuple
import uuid

import pandas as pd
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.db.session import get_session_factory
from app.models.product import Product
from app.models.transaction import Transaction, TransactionItem
from app.seeds.common import SeedResult
from app.services.audit_service import AuditEventPayload, audit_service
from app.services.uci_sku_seed import DEFAULT_UCI_CSV_PATH, _classify_excluded_stock_code
from ml.src.preprocessing import classify_transactions

UCI_IMPORT_OPERATOR_REF = "UCI_HISTORICAL_IMPORT"
_MYSQL_LOCK_NAME = "nexora_uci_historical_import"
_LOCAL_IMPORT_LOCK = threading.Lock()

_STREAM_TO_TYPE = {
    "gross_sales": "standard",
    "cancellation": "cancellation",
    "return_credit": "return",
    "exceptional": "exceptional",
}


class UciImportLockError(RuntimeError):
    """Raised when another UCI historical import holds the execution lock."""


@dataclass(frozen=True)
class ParsedSourceLine:
    row_index: int
    product_id: int
    quantity: Decimal
    unit_price: Decimal
    line_total: Decimal


@dataclass
class InvoiceGroup:
    invoice_number: str
    transaction_type: str
    status: str
    transaction_date: datetime
    country: str
    uci_customer_ref: Optional[str]
    lines: List[ParsedSourceLine] = field(default_factory=list)


def _q2(val: Decimal) -> Decimal:
    return val.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def _q4(val: Decimal) -> Decimal:
    return val.quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)


def _clean_customer_ref(raw: object) -> Optional[str]:
    if raw is None or pd.isna(raw):
        return None
    s = str(raw).strip()
    if not s or s.lower() == "nan":
        return None
    if s.endswith(".0") and s[:-2].isdigit():
        s = s[:-2]
    return s[:64]


@contextmanager
def _acquire_import_lock(session: Session) -> Iterator[None]:
    """Acquire non-blocking MySQL advisory lock (or local threading lock on SQLite)."""
    bind = session.get_bind()
    dialect = bind.dialect.name if bind is not None else ""
    if dialect == "mysql":
        lock_conn = bind.connect()
        acquired = False
        try:
            locked = lock_conn.execute(text(f"SELECT GET_LOCK('{_MYSQL_LOCK_NAME}', 0)")).scalar()
            if locked != 1:
                raise UciImportLockError("Another UCI historical import is already running (MySQL advisory lock busy).")
            acquired = True
            yield
        finally:
            if acquired:
                try:
                    if lock_conn.execute(text(f"SELECT RELEASE_LOCK('{_MYSQL_LOCK_NAME}')")).scalar() != 1:
                        lock_conn.invalidate()
                except Exception:
                    lock_conn.invalidate()
            lock_conn.close()
        return

    if not _LOCAL_IMPORT_LOCK.acquire(blocking=False):
        raise UciImportLockError("Another UCI historical import is already running in this process.")
    try:
        yield
    finally:
        _LOCAL_IMPORT_LOCK.release()


def _line_multiset(lines: List[Tuple[int, Decimal, Decimal, Decimal]]) -> Counter:
    return Counter((pid, _q4(qty), _q2(price), _q2(total)) for pid, qty, price, total in lines)


def import_uci_historical_sales(
    session: Session,
    *,
    csv_path: Optional[Path] = None,
    batch_size: int = 500,
    max_invoices: Optional[int] = None,
    dry_run: bool = False,
    inject_fail_batch_index: Optional[int] = None,
) -> SeedResult:
    """Import genuine UCI Online Retail II transactions into M04 in bounded atomic batches."""
    if batch_size < 1:
        raise ValueError("batch_size must be >= 1.")

    result = SeedResult(unit_name="uci_historical_sales_seed", dry_run=dry_run)
    target_csv = Path(csv_path) if csv_path is not None else DEFAULT_UCI_CSV_PATH

    with _acquire_import_lock(session):
        raw_df = pd.read_csv(
            target_csv,
            encoding="latin-1",
            dtype={"Invoice": str, "StockCode": str, "Description": str, "Customer ID": str, "Country": str},
            low_memory=False,
        )
        classified = classify_transactions(raw_df).rename(columns={"Customer ID": "CustomerID"})
        source_rows_examined = len(classified)

        # Load M01 Product lookup (StockCode normalized uppercase -> product_id)
        product_map: Dict[str, int] = {
            code.strip().upper(): int(pid)
            for pid, code in session.execute(select(Product.id, Product.stock_code)).all()
        }
        # End any read-only autobegun transaction so each batch owns a real top-level commit/rollback
        if session.in_transaction():
            session.rollback()

        groups_dict: Dict[Tuple[str, str], InvoiceGroup] = {}
        excluded_non_product_rows = 0
        explicitly_rejected_rows = 0
        excluded_samples: List[Dict[str, object]] = []

        for idx, row in enumerate(classified.itertuples(index=False), start=1):
            invoice_no = str(getattr(row, "Invoice", "") or "").strip()
            raw_code = "" if pd.isna(getattr(row, "StockCode", None)) else str(getattr(row, "StockCode")).strip()
            norm_code = raw_code.upper()
            stream = str(getattr(row, "transaction_stream", "exceptional"))
            tx_type = _STREAM_TO_TYPE.get(stream, "exceptional")

            excl_reason = _classify_excluded_stock_code(norm_code)
            if excl_reason is not None:
                excluded_non_product_rows += 1
                if len(excluded_samples) < 25:
                    excluded_samples.append(
                        {"row": idx, "invoice": invoice_no, "stock_code": raw_code, "stream": stream, "reason": excl_reason}
                    )
                continue

            product_id = product_map.get(norm_code)
            if product_id is None or not invoice_no:
                explicitly_rejected_rows += 1
                result.conflicts.append(
                    f"Row {idx} (Invoice={invoice_no}, StockCode={raw_code}): missing M01 product or invoice."
                )
                continue

            try:
                qty_dec = _q4(Decimal(str(getattr(row, "Quantity"))))
                price_dec = _q2(Decimal(str(getattr(row, "Price"))))
                if qty_dec == Decimal("0.0000"):
                    raise InvalidOperation("Zero quantity violates chk_ti_qty_nonzero")
                tx_dt = pd.to_datetime(getattr(row, "InvoiceDate")).to_pydatetime().replace(tzinfo=None)
            except Exception as exc:
                explicitly_rejected_rows += 1
                result.conflicts.append(f"Row {idx} (Invoice={invoice_no}): invalid numeric/date ({exc}).")
                continue

            line_total = _q2(qty_dec * price_dec)
            country = str(getattr(row, "Country", "") or "").strip() or "Unknown"
            cust_ref = _clean_customer_ref(getattr(row, "CustomerID", None))

            key = (invoice_no[:64], tx_type)
            if key not in groups_dict:
                groups_dict[key] = InvoiceGroup(
                    invoice_number=key[0],
                    transaction_type=tx_type,
                    status="cancelled" if tx_type == "cancellation" else "completed",
                    transaction_date=tx_dt,
                    country=country[:100],
                    uci_customer_ref=cust_ref,
                )
            groups_dict[key].lines.append(
                ParsedSourceLine(idx, product_id, qty_dec, price_dec, line_total)
            )

        all_groups = [groups_dict[k] for k in sorted(groups_dict.keys())]
        if max_invoices is not None:
            all_groups = all_groups[:max_invoices]

        # Track source rows covered by selected groups
        groups_examined = len(all_groups)
        rows_inserted = 0
        rows_verified_existing = 0
        rows_unresolved = 0
        headers_inserted = 0
        batches_committed = 0
        batches_rolled_back = 0

        for batch_idx in range(0, groups_examined, batch_size):
            batch = all_groups[batch_idx : batch_idx + batch_size]
            batch_no = (batch_idx // batch_size) + 1
            batch_rows_count = sum(len(g.lines) for g in batch)
            batch_headers_added = 0
            batch_items_added = 0

            tx = session.begin_nested() if session.in_transaction() else session.begin()
            try:
                if inject_fail_batch_index is not None and batch_no == inject_fail_batch_index:
                    raise RuntimeError(f"Injected failure in batch {batch_no}.")

                inv_numbers = list({g.invoice_number for g in batch})
                existing_headers: Dict[Tuple[str, str], Transaction] = {
                    (t.invoice_number, t.transaction_type): t
                    for t in session.execute(
                        select(Transaction).where(
                            Transaction.source_origin == "uci_historical",
                            Transaction.invoice_number.in_(inv_numbers),
                        )
                    )
                    .scalars()
                    .all()
                }

                existing_items_by_tx: Dict[int, List[Tuple[int, Decimal, Decimal, Decimal]]] = defaultdict(list)
                if existing_headers:
                    tx_ids = [t.id for t in existing_headers.values()]
                    for item in session.execute(
                        select(TransactionItem).where(TransactionItem.transaction_id.in_(tx_ids))
                    ).scalars().all():
                        existing_items_by_tx[item.transaction_id].append(
                            (item.product_id, item.quantity, item.unit_price, item.line_total)
                        )

                for grp in batch:
                    expected_lines = [(ln.product_id, ln.quantity, ln.unit_price, ln.line_total) for ln in grp.lines]
                    expected_total = _q2(sum((ln.line_total for ln in grp.lines), Decimal("0.00")))
                    existing = existing_headers.get((grp.invoice_number, grp.transaction_type))

                    if existing is not None:
                        actual_lines = existing_items_by_tx.get(existing.id, [])
                        header_ok = (
                            existing.currency_code == "GBP"
                            and existing.country == grp.country
                            and _q2(Decimal(str(existing.total_amount))) == expected_total
                        )
                        if header_ok and _line_multiset(actual_lines) == _line_multiset(expected_lines):
                            rows_verified_existing += len(grp.lines)
                            result.skipped += 1
                            continue
                        rows_unresolved += len(grp.lines)
                        result.conflicts.append(
                            f"Inconsistent existing UCI header ({grp.invoice_number}, {grp.transaction_type}): "
                            f"expected {len(expected_lines)} items total={expected_total}, "
                            f"found {len(actual_lines)} items total={existing.total_amount}."
                        )
                        continue

                    new_tx = Transaction(
                        invoice_number=grp.invoice_number,
                        customer_id=None,
                        uci_customer_ref=grp.uci_customer_ref,
                        transaction_date=grp.transaction_date,
                        country=grp.country,
                        transaction_type=grp.transaction_type,
                        source_origin="uci_historical",
                        currency_code="GBP",
                        tax_rate=Decimal("0.00"),
                        tax_amount=Decimal("0.00"),
                        total_amount=expected_total,
                        status=grp.status,
                        selected_workspace=None,
                        action_source="SYSTEM",
                        operator_ref=UCI_IMPORT_OPERATOR_REF,
                    )
                    session.add(new_tx)
                    session.flush()

                    session.add_all(
                        [
                            TransactionItem(
                                transaction_id=new_tx.id,
                                product_id=ln.product_id,
                                uom_code="unit",
                                quantity=ln.quantity,
                                base_uom_conversion_factor=Decimal("1.000000"),
                                base_uom_quantity=ln.quantity,
                                unit_price=ln.unit_price,
                                line_total=ln.line_total,
                            )
                            for ln in grp.lines
                        ]
                    )
                    batch_headers_added += 1
                    batch_items_added += len(grp.lines)

                if batch_headers_added > 0:
                    audit_service.record_tier2_event(
                        session,
                        AuditEventPayload(
                            module="M04_SALES",
                            action="UCI_HISTORICAL_BATCH_IMPORTED",
                            entity_type="transactions",
                            entity_id=f"batch-{batch_no}",
                            outcome="SUCCESS",
                            action_source="SYSTEM",
                            selected_workspace=None,
                            operator_ref=UCI_IMPORT_OPERATOR_REF,
                            correlation_id=str(uuid.uuid4()),
                            after_values={
                                "batch": batch_no,
                                "headers_inserted": batch_headers_added,
                                "items_inserted": batch_items_added,
                                "currency_code": "GBP",
                            },
                        ),
                    )

                if dry_run:
                    tx.rollback()
                    batches_rolled_back += 1
                else:
                    tx.commit()
                    batches_committed += 1
                headers_inserted += batch_headers_added
                rows_inserted += batch_items_added
                result.created += batch_headers_added
            except Exception as exc:
                tx.rollback()
                batches_rolled_back += 1
                rows_unresolved += batch_rows_count
                result.conflicts.append(f"Batch {batch_no} rolled back: {exc}")

        scoped_rows = source_rows_examined if max_invoices is None else (
            rows_inserted + rows_verified_existing + rows_unresolved
        )
        unaccounted = (
            source_rows_examined
            - (rows_inserted + rows_verified_existing + excluded_non_product_rows + explicitly_rejected_rows + rows_unresolved)
            if max_invoices is None
            else 0
        )
        result.reconciliation = {
            "source_rows_examined": source_rows_examined,
            "invoice_type_groups_examined": groups_examined,
            "rows_inserted": rows_inserted,
            "rows_verified_existing": rows_verified_existing,
            "excluded_non_product_rows": excluded_non_product_rows,
            "explicitly_rejected_rows": explicitly_rejected_rows,
            "rows_unresolved": rows_unresolved,
            "unaccounted_rows": unaccounted,
            "headers_inserted": headers_inserted,
            "items_inserted": rows_inserted,
            "batches_committed": batches_committed,
            "batches_rolled_back": batches_rolled_back,
            "excluded_samples": excluded_samples[:5],
        }
    return result


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Import genuine UCI Online Retail II historical transactions into M04.")
    parser.add_argument("--dry-run", action="store_true", help="Validate and simulate batches without persisting.")
    parser.add_argument("--batch-size", type=int, default=500, help="Invoice/type groups per atomic batch.")
    parser.add_argument("--max-invoices", type=int, default=None, help="Optional limit on invoice/type groups.")
    args = parser.parse_args(argv)

    start = time.monotonic()
    session_factory = get_session_factory()
    with session_factory() as session:
        res = import_uci_historical_sales(
            session,
            batch_size=args.batch_size,
            max_invoices=args.max_invoices,
            dry_run=args.dry_run,
        )
    res.elapsed_seconds = time.monotonic() - start
    res.print_summary()
    return 0 if not res.conflicts else 1


if __name__ == "__main__":
    raise SystemExit(main())
