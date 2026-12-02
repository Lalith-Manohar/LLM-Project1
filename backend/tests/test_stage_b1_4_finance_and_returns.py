"""Stage B1.4 unit, DDL compilation, Alembic 0006 accounting, and financial atomicity tests."""

from datetime import date
from decimal import Decimal
import io
from pathlib import Path

from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy import create_engine, event, select, text
from sqlalchemy.dialects import mysql
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool
from sqlalchemy.schema import CreateTable

from app.models import (
    Base,
    CreditNote,
    Customer,
    DemandAdjustment,
    Invoice,
    InvoiceItem,
    Payment,
    Product,
    Refund,
    Return,
    ReturnItem,
)

BACKEND_DIR = Path(__file__).resolve().parent.parent

MIG_0006_TABLES = (
    "invoices",
    "invoice_items",
    "payments",
    "returns",
    "return_items",
    "credit_notes",
    "refunds",
    "demand_adjustments",
)


def _alembic_config(db_url: str = "mysql+pymysql://u:p@localhost:3306/nexora_test") -> Config:
    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
    cfg.set_main_option("sqlalchemy.url", db_url)
    return cfg


def test_alembic_0006_linear_chain_and_offline_upgrade_downgrade():
    cfg = _alembic_config()
    script = ScriptDirectory.from_config(cfg)
    assert script.get_revision("0006_finance_and_returns") is not None

    walk = [(r.revision, r.down_revision) for r in script.walk_revisions()]
    for pair in (
        ("0006_finance_and_returns", "0005_intelligence_and_alerts"),
        ("0005_intelligence_and_alerts", "0004_sales_and_procurement"),
        ("0004_sales_and_procurement", "0003_orders_and_movements"),
        ("0003_orders_and_movements", "0002_shared_config_and_parties"),
        ("0002_shared_config_and_parties", "0001_stage1_foundation"),
        ("0001_stage1_foundation", None),
    ):
        assert pair in walk

    buf_up = io.StringIO()
    cfg_up = _alembic_config()
    cfg_up.output_buffer = buf_up
    command.upgrade(cfg_up, "0005_intelligence_and_alerts:0006_finance_and_returns", sql=True)
    sql_up = buf_up.getvalue()
    for tbl in MIG_0006_TABLES:
        assert f"CREATE TABLE {tbl}" in sql_up

    buf_dn = io.StringIO()
    cfg_dn = _alembic_config()
    cfg_dn.output_buffer = buf_dn
    command.downgrade(cfg_dn, "0006_finance_and_returns:0005_intelligence_and_alerts", sql=True)
    sql_dn = buf_dn.getvalue()
    assert (
        sql_dn.index("DROP TABLE demand_adjustments")
        < sql_dn.index("DROP TABLE refunds")
        < sql_dn.index("DROP TABLE credit_notes")
        < sql_dn.index("DROP TABLE return_items")
        < sql_dn.index("DROP TABLE returns")
        < sql_dn.index("DROP TABLE payments")
        < sql_dn.index("DROP TABLE invoice_items")
        < sql_dn.index("DROP TABLE invoices")
    )


def test_b1_4_exact_tables_fks_uniques_checks_indexes_and_mysql_ddl():
    assert set(MIG_0006_TABLES).issubset(Base.metadata.tables.keys())

    # Exact 26 FKs (all ON DELETE RESTRICT)
    fks = [
        fk
        for tbl in MIG_0006_TABLES
        for fk in Base.metadata.tables[tbl].foreign_key_constraints
    ]
    assert len(fks) == 26
    assert {fk.name for fk in fks} == {
        "fk_inv_order",
        "fk_inv_fulfill_order",
        "fk_inv_customer",
        "fk_inv_order_cust",
        "fk_ii_invoice",
        "fk_ii_inv_order",
        "fk_ii_oi_order_prod",
        "fk_ii_product",
        "fk_pay_invoice",
        "fk_ret_order",
        "fk_ret_sale",
        "fk_ret_sale_order",
        "fk_ret_invoice",
        "fk_ret_inv_order",
        "fk_ri_return",
        "fk_ri_ret_order",
        "fk_ri_oi_order_prod",
        "fk_ri_product",
        "fk_cn_invoice",
        "fk_cn_return",
        "fk_cn_ret_inv",
        "fk_ref_invoice",
        "fk_ref_credit_note",
        "fk_ref_cn_inv",
        "fk_da_oi_prod",
        "fk_da_ret_order",
    }
    assert all(fk.ondelete == "RESTRICT" for fk in fks)

    # Exact 16 UniqueConstraints
    uqs = {
        c.name
        for tbl in MIG_0006_TABLES
        for c in Base.metadata.tables[tbl].constraints
        if c.__class__.__name__ == "UniqueConstraint"
    }
    assert len(uqs) == 16
    assert uqs == {
        "uq_invoices_number",
        "uq_invoices_idempotency",
        "uq_inv_fulfillment",
        "uq_inv_id_order",
        "uq_pay_idempotency",
        "uq_returns_number",
        "uq_returns_idempotency",
        "uq_ret_id_order",
        "uq_ret_id_inv",
        "uq_cn_number",
        "uq_cn_idempotency",
        "uq_cn_id_inv",
        "uq_refunds_number",
        "uq_refunds_idempotency",
        "uq_da_key",
        "uq_da_return_item",
    }

    # Exact 33 CheckConstraints + key financial expression checks
    chks = {
        c.name: str(c.sqltext)
        for tbl in MIG_0006_TABLES
        for c in Base.metadata.tables[tbl].constraints
        if c.__class__.__name__ == "CheckConstraint"
    }
    assert len(chks) == 33
    assert "grand_total = subtotal + tax_amount" in chks["chk_inv_grand_eq"]
    assert "amount_paid <= grand_total" in chks["chk_inv_paid"]
    assert "amount > 0.00" in chks["chk_pay_amount"]
    assert "disposition = 'damaged'" in chks["chk_ri_defect_no_restock"]
    assert "quantity_delta < 0.0000" in chks["chk_da_qty_neg"]

    # Exact 13 Explicit Indexes with ordered columns
    idxs = {
        ix.name: [col.name for col in ix.columns]
        for tbl in MIG_0006_TABLES
        for ix in Base.metadata.tables[tbl].indexes
    }
    assert idxs == {
        "idx_invoices_customer_date": ["customer_id", "invoice_date"],
        "idx_invoices_status": ["payment_status", "invoice_date"],
        "idx_ii_product": ["product_id"],
        "idx_payments_invoice_date": ["invoice_id", "payment_date"],
        "idx_returns_order": ["order_id"],
        "idx_returns_status": ["return_status", "created_at"],
        "idx_ri_order_item": ["order_item_id"],
        "idx_ri_product_class": ["product_id", "return_classification"],
        "idx_cn_invoice": ["invoice_id"],
        "idx_refunds_invoice_status": ["invoice_id", "refund_status", "created_at"],
        "idx_refunds_cn_status": ["credit_note_id", "refund_status", "created_at"],
        "idx_refunds_payout_batch": ["payout_batch_ref"],
        "idx_da_product_date": ["product_id", "effective_date"],
    }

    # Compile MySQL 8.x DDL for all 8 models
    for model_cls in (
        Invoice,
        InvoiceItem,
        Payment,
        Return,
        ReturnItem,
        CreditNote,
        Refund,
        DemandAdjustment,
    ):
        ddl = str(CreateTable(model_cls.__table__).compile(dialect=mysql.dialect()))
        assert "ENGINE=InnoDB" in ddl
        assert "utf8mb4_unicode_ci" in ddl

    inv_ddl = str(CreateTable(Invoice.__table__).compile(dialect=mysql.dialect()))
    assert "grand_total NUMERIC(12, 2) NOT NULL" in inv_ddl
    assert "currency_code VARCHAR(3) NOT NULL DEFAULT 'INR'" in inv_ddl


def test_financial_records_caller_owned_atomicity_and_rollback():
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
        future=True,
    )

    @event.listens_for(engine, "connect")
    def _do_connect(dbapi_connection, _connection_record):
        dbapi_connection.isolation_level = None

    @event.listens_for(engine, "begin")
    def _do_begin(conn):
        conn.exec_driver_sql("BEGIN")

    with engine.begin() as conn:
        conn.execute(text("CREATE TABLE customers (id INTEGER PRIMARY KEY AUTOINCREMENT, customer_name TEXT)"))
        conn.execute(
            text(
                """
                CREATE TABLE invoices (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    invoice_number VARCHAR(64) NOT NULL UNIQUE,
                    idempotency_key VARCHAR(128) UNIQUE,
                    order_id INTEGER,
                    order_fulfillment_id INTEGER,
                    customer_id INTEGER NOT NULL,
                    billing_snapshot JSON NOT NULL,
                    currency_code CHAR(3) NOT NULL DEFAULT 'INR',
                    invoice_date DATE NOT NULL,
                    subtotal NUMERIC(12, 2) NOT NULL,
                    tax_rate NUMERIC(5, 2) NOT NULL,
                    tax_amount NUMERIC(12, 2) NOT NULL,
                    grand_total NUMERIC(12, 2) NOT NULL,
                    amount_paid NUMERIC(12, 2) NOT NULL DEFAULT 0.00,
                    payment_status VARCHAR(32) NOT NULL DEFAULT 'unpaid',
                    selected_workspace VARCHAR(32),
                    action_source VARCHAR(16) NOT NULL DEFAULT 'UI',
                    operator_ref VARCHAR(64),
                    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
                )
                """
            )
        )
        conn.execute(
            text(
                """
                CREATE TABLE payments (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    invoice_id INTEGER NOT NULL,
                    idempotency_key VARCHAR(128) UNIQUE,
                    payment_reference VARCHAR(100),
                    currency_code CHAR(3) NOT NULL DEFAULT 'INR',
                    amount NUMERIC(12, 2) NOT NULL,
                    payment_method VARCHAR(32) NOT NULL,
                    payment_date DATE NOT NULL,
                    notes VARCHAR(255),
                    selected_workspace VARCHAR(32),
                    action_source VARCHAR(16) NOT NULL DEFAULT 'UI',
                    operator_ref VARCHAR(64),
                    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
                )
                """
            )
        )

    SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)

    # Atomic rollback: invoice + payment both rolled back on outer error
    with SessionLocal() as s:
        try:
            with s.begin():
                inv = Invoice(
                    invoice_number="INV-RB-1",
                    customer_id=1,
                    billing_snapshot={"name": "Acme"},
                    invoice_date=date(2026, 11, 30),
                    subtotal=Decimal("100.00"),
                    tax_rate=Decimal("18.00"),
                    tax_amount=Decimal("18.00"),
                    grand_total=Decimal("118.00"),
                    amount_paid=Decimal("118.00"),
                    payment_status="paid",
                )
                s.add(inv)
                s.flush()
                pay = Payment(
                    invoice_id=inv.id,
                    amount=Decimal("118.00"),
                    payment_method="bank_transfer",
                    payment_date=date(2026, 11, 30),
                )
                s.add(pay)
                raise RuntimeError("Simulated downstream failure")
        except RuntimeError:
            pass

    with SessionLocal() as s:
        assert s.execute(select(Invoice)).scalar_one_or_none() is None
        assert s.execute(select(Payment)).scalar_one_or_none() is None

    # Atomic commit
    with SessionLocal() as s, s.begin():
        inv = Invoice(
            invoice_number="INV-OK-1",
            customer_id=1,
            billing_snapshot={"name": "Acme"},
            invoice_date=date(2026, 11, 30),
            subtotal=Decimal("100.00"),
            tax_rate=Decimal("18.00"),
            tax_amount=Decimal("18.00"),
            grand_total=Decimal("118.00"),
            amount_paid=Decimal("118.00"),
            payment_status="paid",
        )
        s.add(inv)
        s.flush()
        s.add(
            Payment(
                invoice_id=inv.id,
                amount=Decimal("118.00"),
                payment_method="bank_transfer",
                payment_date=date(2026, 11, 30),
            )
        )

    with SessionLocal() as s:
        assert s.execute(select(Invoice).where(Invoice.invoice_number == "INV-OK-1")).scalar_one()
        assert s.execute(select(Payment)).scalar_one().amount == Decimal("118.00")
