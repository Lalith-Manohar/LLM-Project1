"""Isolated SQLite tests for Stage B1 modular seed foundation (M01, M02, M03, M09, M10, SYS-02)."""

from __future__ import annotations

import csv
from decimal import Decimal
from pathlib import Path

import pytest
from sqlalchemy import func, select, text

from app.models.audit import AuditLog, AuditOutbox
from app.models.category import Category
from app.models.customer import Customer
from app.models.inventory import Inventory
from app.models.inventory_movement import InventoryMovement
from app.models.product import Product
from app.models.supplier import Supplier
from app.models.supplier_product import SupplierProduct
from app.models.uom_conversion import UomConversion
from app.schemas.inventory import InventoryAdjustmentCreate
from app.schemas.product import ProductCreate
from app.seeds.catalog_seed import SHOWCASE_PRODUCTS, seed_catalog
from app.seeds.common import SEED_OPERATOR_REF
from app.seeds.opening_inventory_seed import seed_opening_inventory
from app.seeds.parties_seed import DEMO_CUSTOMERS, DEMO_SOURCING, DEMO_SUPPLIERS, seed_parties
from app.services.audit_service import audit_service
from app.services.customer_service import WALK_IN_GUEST_REF
from app.services.inventory_control_service import m09_inventory_control_service
from app.services.inventory_foundation import m09_inventory_initializer
from app.services.product_service import ProductService
from tests.test_m03_and_workflows import _sqlite_unified_session_factory


@pytest.fixture()
def b1_session_factory():
    factory = _sqlite_unified_session_factory()
    engine = factory.kw["bind"]
    with engine.begin() as conn:
        conn.execute(text("DROP TABLE IF EXISTS inventory_movements"))
        conn.execute(text("DROP TABLE IF EXISTS uom_conversions"))
        for ddl in (
            """
            CREATE TABLE uom_conversions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                product_id INTEGER NOT NULL,
                uom_code VARCHAR(32) NOT NULL,
                conversion_to_base NUMERIC(12, 6) NOT NULL,
                effective_from DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                effective_to DATETIME,
                is_active BOOLEAN NOT NULL DEFAULT 1,
                active_product_id INTEGER,
                active_uom_code VARCHAR(32),
                selected_workspace VARCHAR(32),
                action_source VARCHAR(16) NOT NULL DEFAULT 'UI',
                operator_ref VARCHAR(64),
                created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
            """,
            """
            CREATE TABLE IF NOT EXISTS purchase_orders (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                po_number VARCHAR(64) NOT NULL UNIQUE,
                supplier_id INTEGER NOT NULL,
                order_status VARCHAR(24) NOT NULL DEFAULT 'draft'
            )
            """,
            """
            CREATE TABLE IF NOT EXISTS purchase_order_items (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                purchase_order_id INTEGER NOT NULL,
                product_id INTEGER NOT NULL,
                base_uom_ordered_quantity NUMERIC(14, 4) NOT NULL DEFAULT 0.0000,
                base_uom_received_quantity NUMERIC(14, 4) NOT NULL DEFAULT 0.0000
            )
            """,
            """
            CREATE TABLE inventory_movements (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                product_id INTEGER NOT NULL,
                movement_type VARCHAR(32) NOT NULL,
                quantity_delta NUMERIC(14, 4) NOT NULL,
                previous_quantity NUMERIC(14, 4) NOT NULL,
                resulting_quantity NUMERIC(14, 4) NOT NULL,
                reference_type VARCHAR(32) NOT NULL,
                reference_id INTEGER,
                reason VARCHAR(255),
                selected_workspace VARCHAR(32),
                action_source VARCHAR(16) NOT NULL DEFAULT 'UI',
                operator_ref VARCHAR(64),
                created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
            """,
        ):
            conn.execute(text(ddl))
    return factory


def _write_mini_uci_csv(tmp_path: Path) -> Path:
    csv_path = tmp_path / "mini_uci.csv"
    rows = [
        ("536365", spec.stock_code, f"UCI ITEM {spec.stock_code}", "6", "2010-12-01 08:26:00", "2.55", "17850", "United Kingdom")
        for spec in SHOWCASE_PRODUCTS
    ]
    rows.append(("536366", "POST", "POSTAGE", "1", "2010-12-01 08:30:00", "15.00", "17850", "United Kingdom"))
    with csv_path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh)
        writer.writerow(["Invoice", "StockCode", "Description", "Quantity", "InvoiceDate", "Price", "Customer ID", "Country"])
        writer.writerows(rows)
    return csv_path


def test_b1_catalog_parties_and_opening_inventory_end_to_end_and_idempotent(b1_session_factory, tmp_path: Path):
    SessionLocal = b1_session_factory
    mini_csv = _write_mini_uci_csv(tmp_path)

    # 1. Dry-run leaves DB completely empty
    with SessionLocal() as session:
        dry_res = seed_catalog(session, dry_run=True, uci_csv_path=mini_csv)
        assert dry_res.dry_run is True
        assert dry_res.created > 0
    with SessionLocal() as session:
        assert session.execute(select(func.count(Product.id))).scalar_one() == 0
        assert session.execute(select(func.count(Category.id))).scalar_one() == 0

    # 2. Run B1 seeds in order
    with SessionLocal() as session:
        cat_res = seed_catalog(session, uci_csv_path=mini_csv)
        assert not cat_res.conflicts
        assert cat_res.reconciliation["total_products"] == len(SHOWCASE_PRODUCTS)
        assert cat_res.reconciliation["total_categories"] == 4
        assert cat_res.reconciliation["priced_products_inr"] == len(SHOWCASE_PRODUCTS)

    with SessionLocal() as session:
        party_res = seed_parties(session)
        assert not party_res.conflicts
        assert party_res.reconciliation["total_suppliers"] == len(DEMO_SUPPLIERS)
        assert party_res.reconciliation["active_supplier_products"] == len(DEMO_SOURCING)
        # 5 demo customers + 1 Walk-In Guest
        assert party_res.reconciliation["total_customers"] == len(DEMO_CUSTOMERS) + 1
        guest = session.execute(
            select(Customer).where(Customer.uci_customer_ref == WALK_IN_GUEST_REF)
        ).scalar_one_or_none()
        assert guest is not None

    with SessionLocal() as session:
        inv_res = seed_opening_inventory(session)
        assert not inv_res.conflicts
        assert inv_res.reconciliation["reserved_gt_physical_violations"] == 0
        # 11 non-zero opening stock items + 1 zero-qty with minimum_stock=50 -> 11 movements
        assert inv_res.reconciliation["onboarding_movements"] == 11

        # Verify onboarding movement provenance & Tier 1 audit
        movements = session.execute(select(InventoryMovement)).scalars().all()
        assert len(movements) == 11
        assert all(m.reference_type == "onboarding" for m in movements)
        assert all(m.operator_ref == SEED_OPERATOR_REF for m in movements)
        assert all(m.action_source == "SYSTEM" for m in movements)

        # Out-of-stock 84077 has 0 physical, 50 minimum_stock, and 0 movements
        p_84077 = session.execute(select(Product).where(Product.stock_code == "84077")).scalar_one()
        inv_84077 = session.execute(select(Inventory).where(Inventory.product_id == p_84077.id)).scalar_one()
        assert Decimal(str(inv_84077.current_quantity)) == Decimal("0.0000")
        assert Decimal(str(inv_84077.minimum_stock)) == Decimal("50.0000")

        # Audit records exist
        assert session.execute(select(func.count(AuditLog.id))).scalar_one() >= 12
        assert session.execute(select(func.count(AuditOutbox.id))).scalar_one() >= 10

    # 3. Rerunning every B1 unit is a clean no-op with zero duplicates
    with SessionLocal() as session:
        cat_rerun = seed_catalog(session, uci_csv_path=mini_csv)
        assert cat_rerun.created == 0 and cat_rerun.updated == 0 and not cat_rerun.conflicts

        party_rerun = seed_parties(session)
        assert party_rerun.created == 0 and not party_rerun.conflicts

        inv_rerun = seed_opening_inventory(session)
        assert inv_rerun.created == 0 and not inv_rerun.conflicts
        assert session.execute(select(func.count(InventoryMovement.id))).scalar_one() == 11
        assert session.execute(select(func.count(UomConversion.id))).scalar_one() == 5


def test_b1_preserves_existing_non_seed_data_and_reports_conflicts(b1_session_factory):
    SessionLocal = b1_session_factory
    prod_service = ProductService()

    # Pre-create user-owned product (84077) with custom INR price, plus user-owned supplier
    with SessionLocal() as session:
        with session.begin():
            user_prod = prod_service.create_product(
                session,
                ProductCreate(
                    stock_code="84077",
                    description="Custom User Product",
                    current_unit_price=Decimal("999.00"),
                    operator_ref="USER_ADMIN",
                ),
                inventory_initializer=m09_inventory_initializer,
                audit_service=audit_service,
                commit=False,
            )
            m09_inventory_control_service.adjust_stock(
                session,
                InventoryAdjustmentCreate(
                    product_id=user_prod.id,
                    quantity_delta=Decimal("25.0000"),
                    movement_type="adjustment",
                    reason="User live stock",
                    operator_ref="USER_ADMIN",
                ),
                audit_service=audit_service,
                commit=False,
            )
            session.add(
                Supplier(
                    supplier_name="Demo Northstar Wholesale Ltd",
                    lead_time_days=9,
                    operator_ref="USER_ADMIN",
                    action_source="UI",
                )
            )

    with SessionLocal() as session:
        cat_res = seed_catalog(session, ensure_uci_if_empty=False)
        assert any("84077" in c for c in cat_res.conflicts)

        p = session.execute(select(Product).where(Product.stock_code == "84077")).scalar_one()
        assert Decimal(str(p.current_unit_price)) == Decimal("999.00")

        party_res = seed_parties(session)
        assert any("Demo Northstar Wholesale Ltd" in c for c in party_res.conflicts)
        sup = session.execute(
            select(Supplier).where(Supplier.supplier_name == "Demo Northstar Wholesale Ltd")
        ).scalar_one()
        assert sup.lead_time_days == 9

        # Opening inventory must never overwrite live user stock (25) or add onboarding movement
        inv_res = seed_opening_inventory(session)
        inv = session.execute(select(Inventory).where(Inventory.product_id == p.id)).scalar_one()
        assert Decimal(str(inv.current_quantity)) == Decimal("25.0000")
        assert session.execute(
            select(func.count(InventoryMovement.id)).where(
                InventoryMovement.product_id == p.id,
                InventoryMovement.reference_type == "onboarding",
            )
        ).scalar_one() == 0
