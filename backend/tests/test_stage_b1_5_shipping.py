"""Stage B1.5 unit, DDL compilation, Alembic 0007 accounting, and 43-table / 77-FK tests."""

import io
from pathlib import Path

from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy.dialects import mysql
from sqlalchemy.schema import CreateTable

from app.models import (
    Base,
    PackingSlip,
    Shipment,
    ShipmentEvent,
    ShipmentItem,
)

BACKEND_DIR = Path(__file__).resolve().parent.parent

MIG_0007_TABLES = (
    "shipments",
    "shipment_items",
    "packing_slips",
    "shipment_events",
)


def _alembic_config(db_url: str = "mysql+pymysql://u:p@localhost:3306/nexora_test") -> Config:
    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
    cfg.set_main_option("sqlalchemy.url", db_url)
    return cfg


def test_alembic_0007_linear_chain_and_offline_upgrade_downgrade():
    cfg = _alembic_config()
    script = ScriptDirectory.from_config(cfg)
    assert script.get_heads() == ["0008_demo_users"]

    walk = [(r.revision, r.down_revision) for r in script.walk_revisions()]
    assert walk == [
        ("0008_demo_users", "0007_shipping"),
        ("0007_shipping", "0006_finance_and_returns"),
        ("0006_finance_and_returns", "0005_intelligence_and_alerts"),
        ("0005_intelligence_and_alerts", "0004_sales_and_procurement"),
        ("0004_sales_and_procurement", "0003_orders_and_movements"),
        ("0003_orders_and_movements", "0002_shared_config_and_parties"),
        ("0002_shared_config_and_parties", "0001_stage1_foundation"),
        ("0001_stage1_foundation", None),
    ]

    buf_up = io.StringIO()
    cfg_up = _alembic_config()
    cfg_up.output_buffer = buf_up
    command.upgrade(cfg_up, "0006_finance_and_returns:0007_shipping", sql=True)
    sql_up = buf_up.getvalue()
    for tbl in MIG_0007_TABLES:
        assert f"CREATE TABLE {tbl}" in sql_up

    buf_dn = io.StringIO()
    cfg_dn = _alembic_config()
    cfg_dn.output_buffer = buf_dn
    command.downgrade(cfg_dn, "0007_shipping:0006_finance_and_returns", sql=True)
    sql_dn = buf_dn.getvalue()
    assert (
        sql_dn.index("DROP TABLE shipment_events")
        < sql_dn.index("DROP TABLE packing_slips")
        < sql_dn.index("DROP TABLE shipment_items")
        < sql_dn.index("DROP TABLE shipments")
    )


def test_b1_5_exact_43_tables_77_fks_and_0007_schema_accounting():
    # Complete central schema: 6 + 5 + 5 + 7 + 8 + 8 + 4 + 1 (demo_users in 0008) = 44 tables
    assert len(Base.metadata.tables) == 44

    # Complete central schema: 3 + 2 + 8 + 18 + 11 + 26 + 9 = 77 ForeignKeyConstraints (all RESTRICT)
    all_fks = [
        fk
        for tbl in Base.metadata.tables.values()
        for fk in tbl.foreign_key_constraints
    ]
    assert len(all_fks) == 77
    assert all(fk.ondelete == "RESTRICT" for fk in all_fks)

    # Migration 0007: 4 tables, 9 FKs
    fks_0007 = [
        fk
        for tbl in MIG_0007_TABLES
        for fk in Base.metadata.tables[tbl].foreign_key_constraints
    ]
    assert len(fks_0007) == 9
    assert {fk.name for fk in fks_0007} == {
        "fk_ship_order",
        "fk_ship_fulfill_order",
        "fk_ship_inv_order",
        "fk_si_order",
        "fk_si_ship_order",
        "fk_si_oi",
        "fk_si_ofi",
        "fk_ps_shipment",
        "fk_se_shipment",
    }

    # Exact 5 UniqueConstraints
    uqs = {
        c.name
        for tbl in MIG_0007_TABLES
        for c in Base.metadata.tables[tbl].constraints
        if c.__class__.__name__ == "UniqueConstraint"
    }
    assert uqs == {
        "uq_shipments_number",
        "uq_ship_order_id",
        "uq_ship_item_line",
        "uq_ps_number",
        "uq_ps_ship_rev",
    }

    # Exact 4 CheckConstraints with exact expressions
    chks = {
        c.name: str(c.sqltext)
        for tbl in MIG_0007_TABLES
        for c in Base.metadata.tables[tbl].constraints
        if c.__class__.__name__ == "CheckConstraint"
    }
    assert len(chks) == 4
    assert "(order_fulfillment_item_id IS NULL) = (order_fulfillment_id IS NULL)" in chks["chk_si_ofi_pair"]
    assert "quantity > 0.0000" in chks["chk_si_qty"]
    assert "base_uom_quantity > 0.0000" in chks["chk_si_base_qty"]
    assert "revision_no >= 1" in chks["chk_ps_rev"]

    # Exact 5 Explicit Indexes with ordered columns
    idxs = {
        ix.name: [col.name for col in ix.columns]
        for tbl in MIG_0007_TABLES
        for ix in Base.metadata.tables[tbl].indexes
    }
    assert idxs == {
        "idx_shipments_order_status": ["order_id", "shipping_status"],
        "idx_shipments_fulfillment": ["order_fulfillment_id"],
        "idx_si_order_item": ["order_item_id"],
        "idx_si_ofi": ["order_fulfillment_item_id"],
        "idx_se_shipment_time": ["shipment_id", "event_at"],
    }

    # Compile MySQL 8.x DDL for all 4 models
    for model_cls in (Shipment, ShipmentItem, PackingSlip, ShipmentEvent):
        ddl = str(CreateTable(model_cls.__table__).compile(dialect=mysql.dialect()))
        assert "ENGINE=InnoDB" in ddl
        assert "utf8mb4_unicode_ci" in ddl
