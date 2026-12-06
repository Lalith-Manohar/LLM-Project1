"""Isolated SQLite tests for Stage B4 M04 UCI Historical Transaction Importer."""

from __future__ import annotations

import csv
from decimal import Decimal
from pathlib import Path

import pytest
from sqlalchemy import func, select

from app.models.audit import AuditOutbox
from app.models.customer import Customer
from app.models.inventory import Inventory
from app.models.inventory_movement import InventoryMovement
from app.models.order import Order
from app.models.product import Product
from app.models.transaction import Transaction, TransactionItem
from app.repositories.analytics_repository import SqlAlchemyAnalyticsRepository
from app.seeds.catalog_seed import seed_catalog
from app.seeds.opening_inventory_seed import seed_opening_inventory
from app.seeds.orders_sales_seed import seed_orders_sales
from app.seeds.parties_seed import seed_parties
from app.seeds.procurement_seed import seed_procurement
from app.seeds.uci_historical_sales_seed import (
    UCI_IMPORT_OPERATOR_REF,
    UciImportLockError,
    _LOCAL_IMPORT_LOCK,
    import_uci_historical_sales,
)
from app.services import sales_service
from tests.test_stage_b1_seeds import _write_mini_uci_csv, b1_session_factory  # noqa: F401
from tests.test_stage_b2_seeds import b2_session_factory  # noqa: F401


def _write_fixture_uci_csv(tmp_path: Path) -> Path:
    """Create a deterministic multi-stream UCI CSV fixture including duplicate lines and exclusions."""
    csv_path = tmp_path / "fixture_uci.csv"
    rows = [
        # Invoice 536365: 2 IDENTICAL lines (must both be kept!) + 1 exceptional line (Price=0) on same invoice
        ("536365", "84077", "WORLD WAR 2 GLIDERS", "6", "2010-12-01 08:26:00", "2.55", "17850", "United Kingdom"),
        ("536365", "84077", "WORLD WAR 2 GLIDERS", "6", "2010-12-01 08:26:00", "2.55", "17850", "United Kingdom"),
        ("536365", "85123A", "FREE SAMPLE", "2", "2010-12-01 08:26:00", "0.00", "17850", "United Kingdom"),
        # Invoice 536366: gross_sales with missing Customer ID + 1 excluded non-product StockCode (POST)
        ("536366", "22197", "POPCORN HOLDER", "12", "2010-12-02 09:15:00", "0.85", "", "France"),
        ("536366", "POST", "POSTAGE", "1", "2010-12-02 09:15:00", "18.00", "", "France"),
        # Invoice C536367: cancellation (negative qty, 'C' prefix)
        ("C536367", "84077", "WORLD WAR 2 GLIDERS", "-3", "2010-12-03 10:00:00", "2.55", "17850", "United Kingdom"),
        # Invoice 536368: return_credit (negative qty, no 'C' prefix)
        ("536368", "22197", "POPCORN HOLDER", "-4", "2011-01-15 11:30:00", "0.85", "13047", "Germany"),
        # Invoice 536369: negative price exceptional row
        ("536369", "15044C", "BAD DEBT ADJ", "1", "2011-02-20 14:00:00", "-10.50", "", "United Kingdom"),
    ]
    with csv_path.open("w", newline="", encoding="latin-1") as fh:
        writer = csv.writer(fh)
        writer.writerow(["Invoice", "StockCode", "Description", "Quantity", "InvoiceDate", "Price", "Customer ID", "Country"])
        writer.writerows(rows)
    return csv_path


def _seed_operational_baseline(SessionLocal, tmp_path: Path) -> None:
    mini_csv = _write_mini_uci_csv(tmp_path)
    with SessionLocal() as s:
        assert not seed_catalog(s, uci_csv_path=mini_csv).conflicts
        assert not seed_parties(s).conflicts
        assert not seed_opening_inventory(s).conflicts
        assert not seed_procurement(s).conflicts
        assert not seed_orders_sales(s).conflicts


def test_b4_uci_historical_import_streams_duplicates_isolation_and_reconciliation(b2_session_factory, tmp_path: Path):
    SessionLocal = b2_session_factory
    csv_path = _write_fixture_uci_csv(tmp_path)
    _seed_operational_baseline(SessionLocal, tmp_path)

    # Snapshot operational state BEFORE import
    with SessionLocal() as s:
        inv_before = {
            p.stock_code: (Decimal(str(i.current_quantity)), Decimal(str(i.reserved_quantity)))
            for p, i in s.execute(select(Product, Inventory).join(Inventory, Inventory.product_id == Product.id)).all()
        }
        mvt_before = s.execute(select(func.count(InventoryMovement.id))).scalar_one()
        ord_before = s.execute(select(func.count(Order.id))).scalar_one()
        cust_before = s.execute(select(func.count(Customer.id))).scalar_one()
        op_tx_before = s.execute(
            select(func.count(Transaction.id)).where(Transaction.source_origin == "operational")
        ).scalar_one()
        outbox_before = s.execute(select(func.count(AuditOutbox.id))).scalar_one()

    # 1. Multi-batch dry-run leaves zero historical transactions, items, or audit events
    with SessionLocal() as s:
        dry_res = import_uci_historical_sales(s, csv_path=csv_path, batch_size=2, dry_run=True)
        assert dry_res.dry_run is True
        assert not dry_res.conflicts
        assert dry_res.reconciliation["source_rows_examined"] == 8
        assert dry_res.reconciliation["excluded_non_product_rows"] == 1
        assert dry_res.reconciliation["unaccounted_rows"] == 0
    with SessionLocal() as s:
        assert s.execute(select(func.count(Transaction.id)).where(Transaction.source_origin == "uci_historical")).scalar_one() == 0
        assert s.execute(select(func.count(AuditOutbox.id))).scalar_one() == outbox_before

    # 2. Run actual bounded import (batch_size=2 across 6 header groups -> 3 batches)
    with SessionLocal() as s:
        res = import_uci_historical_sales(s, csv_path=csv_path, batch_size=2)
        assert not res.conflicts
        assert res.reconciliation["source_rows_examined"] == 8
        assert res.reconciliation["invoice_type_groups_examined"] == 6
        assert res.reconciliation["rows_inserted"] == 7
        assert res.reconciliation["excluded_non_product_rows"] == 1
        assert res.reconciliation["explicitly_rejected_rows"] == 0
        assert res.reconciliation["rows_unresolved"] == 0
        assert res.reconciliation["unaccounted_rows"] == 0
        assert res.reconciliation["headers_inserted"] == 6
        assert res.reconciliation["batches_committed"] == 3
        assert res.reconciliation["batches_rolled_back"] == 0

    # Verify duplicate lines, stream types, GBP currency, missing Customer ID, and operational isolation
    with SessionLocal() as s:
        uci_txs = s.execute(
            select(Transaction).where(Transaction.source_origin == "uci_historical")
        ).scalars().all()
        assert len(uci_txs) == 6
        assert all(t.currency_code == "GBP" and t.customer_id is None for t in uci_txs)
        assert all(t.operator_ref == UCI_IMPORT_OPERATOR_REF and t.action_source == "SYSTEM" for t in uci_txs)

        # Invoice 536365 has BOTH 'standard' (2 identical lines) and 'exceptional' (1 line)
        tx_std = s.execute(
            select(Transaction).where(
                Transaction.invoice_number == "536365",
                Transaction.transaction_type == "standard",
                Transaction.source_origin == "uci_historical",
            )
        ).scalar_one()
        assert tx_std.status == "completed"
        assert Decimal(str(tx_std.total_amount)) == Decimal("30.60")
        assert tx_std.uci_customer_ref == "17850"
        std_items = s.execute(select(TransactionItem).where(TransactionItem.transaction_id == tx_std.id)).scalars().all()
        assert len(std_items) == 2  # Duplicate identical source lines preserved!

        # Missing Customer ID preserved as None
        tx_536366 = s.execute(
            select(Transaction).where(Transaction.invoice_number == "536366", Transaction.source_origin == "uci_historical")
        ).scalar_one()
        assert tx_536366.uci_customer_ref is None
        assert tx_536366.country == "France"

        # Cancellation & return semantics
        tx_canc = s.execute(
            select(Transaction).where(Transaction.invoice_number == "C536367", Transaction.source_origin == "uci_historical")
        ).scalar_one()
        assert tx_canc.transaction_type == "cancellation" and tx_canc.status == "cancelled"
        assert Decimal(str(tx_canc.total_amount)) == Decimal("-7.65")

        tx_ret = s.execute(
            select(Transaction).where(Transaction.invoice_number == "536368", Transaction.source_origin == "uci_historical")
        ).scalar_one()
        assert tx_ret.transaction_type == "return" and tx_ret.status == "completed"

        # Operational state completely untouched
        inv_after = {
            p.stock_code: (Decimal(str(i.current_quantity)), Decimal(str(i.reserved_quantity)))
            for p, i in s.execute(select(Product, Inventory).join(Inventory, Inventory.product_id == Product.id)).all()
        }
        assert inv_after == inv_before
        assert s.execute(select(func.count(InventoryMovement.id))).scalar_one() == mvt_before
        assert s.execute(select(func.count(Order.id))).scalar_one() == ord_before
        assert s.execute(select(func.count(Customer.id))).scalar_one() == cust_before
        assert s.execute(select(func.count(Transaction.id)).where(Transaction.source_origin == "operational")).scalar_one() == op_tx_before
        assert s.execute(select(func.count(AuditOutbox.id))).scalar_one() == outbox_before + 3

        # M04 summaries & M06/M07 operational reader isolation
        uci_sum = sales_service.get_sales_summary(s, source_origin="uci_historical")
        assert uci_sum.currency_code == "GBP"
        assert uci_sum.gross_units == Decimal("24.0000")
        assert uci_sum.cancellation_units == Decimal("3.0000")
        assert uci_sum.return_units == Decimal("4.0000")

        op_sum = sales_service.get_sales_summary(s, source_origin="operational")
        assert op_sum.currency_code == "INR" and op_sum.transaction_count == op_tx_before

        op_df = SqlAlchemyAnalyticsRepository(lambda: s).get_operational_dataframe()
        assert all(op_df["currency_code"] == "INR")
        assert "536365" not in set(op_df["invoice_number"])

    # 3. Rerun is a clean no-op with complete multiset verification
    with SessionLocal() as s:
        rerun_res = import_uci_historical_sales(s, csv_path=csv_path, batch_size=2)
        assert not rerun_res.conflicts
        assert rerun_res.reconciliation["rows_inserted"] == 0
        assert rerun_res.reconciliation["rows_verified_existing"] == 7
        assert rerun_res.reconciliation["excluded_non_product_rows"] == 1
        assert rerun_res.reconciliation["unaccounted_rows"] == 0


def test_b4_batch_failure_recovery_inconsistency_detection_and_lock(b2_session_factory, tmp_path: Path):
    SessionLocal = b2_session_factory
    csv_path = _write_fixture_uci_csv(tmp_path)
    mini_csv = _write_mini_uci_csv(tmp_path)
    with SessionLocal() as s:
        assert not seed_catalog(s, uci_csv_path=mini_csv).conflicts

    # 1. Inject failure on batch 2 (batch_size=2): batch 1 commits (2 headers), batch 2 rolls back, batch 3 commits
    with SessionLocal() as s:
        fail_res = import_uci_historical_sales(s, csv_path=csv_path, batch_size=2, inject_fail_batch_index=2)
        assert len(fail_res.conflicts) == 1
        assert fail_res.reconciliation["batches_committed"] == 2
        assert fail_res.reconciliation["batches_rolled_back"] == 1
        assert fail_res.reconciliation["rows_unresolved"] > 0

    # Rerun resumes and imports only the missing batch-2 headers
    with SessionLocal() as s:
        rec_res = import_uci_historical_sales(s, csv_path=csv_path, batch_size=2)
        assert not rec_res.conflicts
        assert rec_res.reconciliation["rows_inserted"] + rec_res.reconciliation["rows_verified_existing"] == 7
        assert rec_res.reconciliation["unaccounted_rows"] == 0

    # 2. Detect partial/inconsistent existing invoice safely (delete 1 item from 536365)
    with SessionLocal() as s:
        tx_std = s.execute(
            select(Transaction).where(
                Transaction.invoice_number == "536365",
                Transaction.transaction_type == "standard",
                Transaction.source_origin == "uci_historical",
            )
        ).scalar_one()
        one_item = s.execute(select(TransactionItem).where(TransactionItem.transaction_id == tx_std.id)).scalars().first()
        s.delete(one_item)
        s.commit()

    with SessionLocal() as s:
        inc_res = import_uci_historical_sales(s, csv_path=csv_path, batch_size=10)
        assert any("Inconsistent existing UCI header (536365, standard)" in c for c in inc_res.conflicts)
        assert inc_res.reconciliation["rows_unresolved"] == 2
        # Must not append missing item blindly
        assert s.execute(select(func.count(TransactionItem.id)).where(TransactionItem.transaction_id == tx_std.id)).scalar_one() == 1

    # 3. Concurrent execution lock blocks second invocation and releases cleanly
    assert _LOCAL_IMPORT_LOCK.acquire(blocking=False)
    try:
        with SessionLocal() as s:
            with pytest.raises(UciImportLockError):
                import_uci_historical_sales(s, csv_path=csv_path)
    finally:
        _LOCAL_IMPORT_LOCK.release()
