"""Stage 2F.1 tests for idempotent historical UCI SKU baseline mapping (FEAT-V2-M01-11)."""

from decimal import Decimal
from pathlib import Path

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Inventory, Product
from app.services.contracts import AuditEventPayload
from app.services.uci_sku_seed import UciSeedResult, seed_uci_baseline_skus
from tests.test_stage2b_product_management import sqlite_session_factory  # noqa: F401


class _StubInventoryInitializer:
    def __init__(self, *, fail_on_call: int | None = None):
        self.calls: list[int] = []
        self.fail_on_call = fail_on_call

    def initialize_product_inventory(self, session: Session, *, product_id: int) -> Inventory:
        self.calls.append(product_id)
        if self.fail_on_call is not None and len(self.calls) == self.fail_on_call:
            raise RuntimeError("Simulated M09 inventory initialization failure")
        row = Inventory(product_id=product_id)
        session.add(row)
        session.flush()
        return row


class _StubAuditService:
    def __init__(self, *, fail_on_call: int | None = None):
        self.events: list[AuditEventPayload] = []
        self.fail_on_call = fail_on_call

    def record_tier1_event(self, session: Session, event: AuditEventPayload):
        raise AssertionError("Tier 1 audit should not be called for product creation")

    def record_tier2_event(self, session: Session, event: AuditEventPayload) -> None:
        self.events.append(event)
        if self.fail_on_call is not None and len(self.events) == self.fail_on_call:
            raise RuntimeError("Simulated SYS-02 audit outbox failure")
        return None


def _write_csv(tmp_path: Path, rows: list[tuple[str, str]]) -> Path:
    csv_file = tmp_path / "uci_sample.csv"
    lines = ["StockCode,Description"]
    for code, desc in rows:
        lines.append(f'"{code}","{desc}"')
    csv_file.write_text("\n".join(lines), encoding="utf-8")
    return csv_file


def test_uci_seed_normalization_dedup_fallback_and_idempotency(sqlite_session_factory, tmp_path):
    csv_file = _write_csv(
        tmp_path,
        [
            ("  sku-001 ", ""),
            ("SKU-001", "First Valid Description"),
            ("sku-001", "Second Description Ignored"),
            ("  ", "Blank StockCode Must Be Skipped"),
            ("post", "   "),
            ("dot", ""),
        ],
    )
    inv = _StubInventoryInitializer()
    audit = _StubAuditService()

    with sqlite_session_factory() as db:
        with db.begin():
            res1 = seed_uci_baseline_skus(
                db,
                inventory_initializer=inv,
                audit_service=audit,
                csv_path=csv_file,
                correlation_id="seed-run-1",
                workspace_header="store_manager",
            )
        assert res1 == UciSeedResult(created=3, skipped=0, total_unique=3)

        products = {
            p.stock_code: p
            for p in db.execute(select(Product)).scalars().all()
        }
        assert set(products.keys()) == {"SKU-001", "POST", "DOT"}
        assert products["SKU-001"].description == "First Valid Description"
        assert products["POST"].description == "POST"
        assert products["DOT"].description == "DOT"
        assert all(p.is_uci_baseline is True for p in products.values())
        assert len(inv.calls) == 3
        assert len(audit.events) == 3

    # Idempotent rerun in a new session skips all existing SKUs
    with sqlite_session_factory() as db2:
        with db2.begin():
            res2 = seed_uci_baseline_skus(
                db2,
                inventory_initializer=inv,
                audit_service=audit,
                csv_path=csv_file,
            )
        assert res2 == UciSeedResult(created=0, skipped=3, total_unique=3)
        assert len(inv.calls) == 3
        assert len(audit.events) == 3


def test_uci_seed_preserves_existing_operational_products(sqlite_session_factory, tmp_path):
    csv_file = _write_csv(tmp_path, [("op-100", "UCI Description"), ("uci-200", "New UCI Item")])
    inv = _StubInventoryInitializer()
    audit = _StubAuditService()

    with sqlite_session_factory() as db:
        with db.begin():
            existing = Product(
                stock_code="OP-100",
                description="Operational Custom Name",
                current_unit_price=Decimal("499.50"),
                base_uom="box",
                allow_fractional_qty=True,
                is_uci_baseline=False,
                is_active=False,
            )
            db.add(existing)

        with db.begin():
            res = seed_uci_baseline_skus(
                db,
                inventory_initializer=inv,
                audit_service=audit,
                csv_path=csv_file,
            )
        assert res == UciSeedResult(created=1, skipped=1, total_unique=2)

        preserved = db.execute(select(Product).where(Product.stock_code == "OP-100")).scalar_one()
        assert preserved.description == "Operational Custom Name"
        assert preserved.current_unit_price == Decimal("499.50")
        assert preserved.base_uom == "box"
        assert preserved.allow_fractional_qty is True
        assert preserved.is_uci_baseline is False
        assert preserved.is_active is False


def test_uci_seed_rejects_overlong_description_without_truncation(sqlite_session_factory, tmp_path):
    csv_file = _write_csv(tmp_path, [("LONG-1", "X" * 256)])
    inv = _StubInventoryInitializer()
    audit = _StubAuditService()

    with sqlite_session_factory() as db:
        with pytest.raises(ValueError, match="exceeds 255 characters"):
            seed_uci_baseline_skus(
                db,
                inventory_initializer=inv,
                audit_service=audit,
                csv_path=csv_file,
            )
        assert db.execute(select(Product)).scalars().all() == []


def test_uci_seed_atomic_rollback_on_m09_or_sys02_failure(sqlite_session_factory, tmp_path):
    csv_file = _write_csv(tmp_path, [("SKU-A", "Item A"), ("SKU-B", "Item B")])

    # M09 failure on second product rolls back first product too
    with sqlite_session_factory() as db:
        with pytest.raises(RuntimeError, match="Simulated M09"):
            with db.begin():
                seed_uci_baseline_skus(
                    db,
                    inventory_initializer=_StubInventoryInitializer(fail_on_call=2),
                    audit_service=_StubAuditService(),
                    csv_path=csv_file,
                )
        assert db.execute(select(Product)).scalars().all() == []
        assert db.execute(select(Inventory)).scalars().all() == []

    # SYS-02 failure on second product rolls back entire batch
    with sqlite_session_factory() as db:
        with pytest.raises(RuntimeError, match="Simulated SYS-02"):
            with db.begin():
                seed_uci_baseline_skus(
                    db,
                    inventory_initializer=_StubInventoryInitializer(),
                    audit_service=_StubAuditService(fail_on_call=2),
                    csv_path=csv_file,
                )
        assert db.execute(select(Product)).scalars().all() == []
        assert db.execute(select(Inventory)).scalars().all() == []
