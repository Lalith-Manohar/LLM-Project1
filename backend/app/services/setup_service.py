"""MySQL First-Time Setup Wizard service (connection test, safe DB creation, .env, Alembic migrate)."""

import logging
from pathlib import Path
import re
import sys
from typing import Dict, Optional, Tuple

from alembic import command
from alembic.config import Config
from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory
import pymysql
from sqlalchemy import func, inspect, select, text
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.session import get_engine, reset_engine, session_scope
from app.models.audit import AuditOutbox
from app.models.inventory import Inventory
from app.models.product import Product
from app.schemas.forecast import ComponentReadiness
from app.schemas.setup import (
    ConfigureDatabaseResponse,
    CreateDatabaseInput,
    CreateDatabaseResponse,
    MigrateDatabaseResponse,
    MySQLConnectionInput,
    SetupStatusResponse,
    TestConnectionResponse,
    VerifyDatabaseResponse,
)
from app.services.audit_service import audit_service
from app.services.customer_service import ensure_guest_customer_initialized
from app.services.demo_user_service import demo_user_service
from app.services.inventory_foundation import m09_inventory_initializer
from app.services.uci_sku_seed import (
    get_eligible_uci_stock_codes,
    seed_uci_baseline_skus,
)

logger = logging.getLogger(__name__)

BACKEND_DIR = Path(__file__).resolve().parent.parent.parent
ENV_FILE_PATH = BACKEND_DIR / ".env"
ALEMBIC_INI_PATH = BACKEND_DIR / "alembic.ini"
CORE_TABLES = (
    "categories",
    "products",
    "inventory",
    "suppliers",
    "supplier_products",
    "customers",
    "orders",
    "transactions",
    "audit_logs",
)


def _alembic_head() -> Optional[str]:
    if not ALEMBIC_INI_PATH.exists():
        return None
    cfg = Config(str(ALEMBIC_INI_PATH))
    cfg.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
    return ScriptDirectory.from_config(cfg).get_current_head()


def _parse_mysql_version(ver_str: str) -> Tuple[int, int, int]:
    nums = [int(x) for x in re.findall(r"\d+", ver_str)[:3]]
    while len(nums) < 3:
        nums.append(0)
    return (nums[0], nums[1], nums[2])


def _connect_mysql(host: str, port: int, user: str, password: str, database: Optional[str] = None):
    return pymysql.connect(
        host=host,
        port=port,
        user=user,
        password=password,
        database=database,
        charset="utf8mb4",
        connect_timeout=3,
        read_timeout=10,
        write_timeout=10,
    )


def _format_env_value(value: str) -> str:
    if any(ch in value for ch in (' ', '#', '"', "'", '$', '%', '=', '\n', '\r')):
        escaped = value.replace("\\", "\\\\").replace('"', '\\"')
        return f'"{escaped}"'
    return value


def _write_env_file(payload: MySQLConnectionInput) -> None:
    updates: Dict[str, str] = {
        "DB_HOST": payload.host.strip(),
        "DB_PORT": str(payload.port),
        "DB_USER": payload.user.strip(),
        "DB_PASSWORD": payload.password,
        "DB_NAME": payload.database_name.strip(),
    }
    lines = ENV_FILE_PATH.read_text(encoding="utf-8").splitlines() if ENV_FILE_PATH.exists() else []
    seen = set()
    new_lines = []
    for line in lines:
        stripped = line.strip()
        if stripped and not stripped.startswith("#") and "=" in line:
            key = line.split("=", 1)[0].strip()
            if key in updates:
                new_lines.append(f"{key}={_format_env_value(updates[key])}")
                seen.add(key)
                continue
        new_lines.append(line)
    for key, val in updates.items():
        if key not in seen:
            new_lines.append(f"{key}={_format_env_value(val)}")
    ENV_FILE_PATH.write_text("\n".join(new_lines) + "\n", encoding="utf-8")


def _apply_settings(payload: MySQLConnectionInput) -> None:
    settings.DB_HOST = payload.host.strip()
    settings.DB_PORT = payload.port
    settings.DB_USER = payload.user.strip()
    settings.DB_PASSWORD = payload.password
    settings.DB_NAME = payload.database_name.strip()
    reset_engine()


def get_db_readiness() -> ComponentReadiness:
    try:
        engine = get_engine()
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
            rev = MigrationContext.configure(conn).get_current_revision()
        head = _alembic_head()
        ready = bool(rev and head and rev == head)
        return ComponentReadiness(
            ready=ready,
            error=None if ready else f"Schema migration incomplete (current={rev}, head={head}).",
        )
    except Exception as exc:
        return ComponentReadiness(ready=False, error=str(exc).splitlines()[0][:200])


def get_setup_status() -> SetupStatusResponse:
    configured = ENV_FILE_PATH.exists() or bool(settings.DB_PASSWORD)
    head_rev = _alembic_head()
    db_reachable = False
    database_exists = False
    schema_ready = False
    current_rev: Optional[str] = None
    table_count = 0
    message = "Database configuration is required."

    try:
        conn = _connect_mysql(settings.DB_HOST, settings.DB_PORT, settings.DB_USER, settings.DB_PASSWORD)
        try:
            db_reachable = True
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT SCHEMA_NAME FROM INFORMATION_SCHEMA.SCHEMATA WHERE SCHEMA_NAME = %s",
                    (settings.DB_NAME,),
                )
                database_exists = cur.fetchone() is not None
        finally:
            conn.close()
    except Exception:
        message = "MySQL server is not reachable with current settings."

    if db_reachable and database_exists:
        try:
            engine = get_engine()
            with engine.connect() as sa_conn:
                sa_conn.execute(text("SELECT 1"))
                current_rev = MigrationContext.configure(sa_conn).get_current_revision()
                table_count = len(inspect(sa_conn).get_table_names())
            schema_ready = bool(current_rev and head_rev and current_rev == head_rev)
            message = "Database is configured and ready." if schema_ready else "Database exists; migrations required."
        except Exception:
            message = "Database connection failed during schema check."
    elif db_reachable and not database_exists:
        message = f"Connected to MySQL, but database '{settings.DB_NAME}' does not exist yet."

    needs_setup = not (configured and db_reachable and database_exists and schema_ready)
    return SetupStatusResponse(
        configured=configured,
        db_reachable=db_reachable,
        database_exists=database_exists,
        schema_ready=schema_ready,
        needs_setup=needs_setup,
        host=settings.DB_HOST,
        port=settings.DB_PORT,
        user=settings.DB_USER,
        database_name=settings.DB_NAME,
        current_revision=current_rev,
        head_revision=head_rev,
        table_count=table_count,
        message=message,
    )


def test_connection(payload: MySQLConnectionInput) -> TestConnectionResponse:
    try:
        conn = _connect_mysql(payload.host.strip(), payload.port, payload.user.strip(), payload.password)
        try:
            with conn.cursor() as cur:
                cur.execute("SELECT VERSION()")
                ver = str(cur.fetchone()[0])
                cur.execute(
                    "SELECT SCHEMA_NAME FROM INFORMATION_SCHEMA.SCHEMATA WHERE SCHEMA_NAME = %s",
                    (payload.database_name.strip(),),
                )
                exists = cur.fetchone() is not None
        finally:
            conn.close()
        meets_min = _parse_mysql_version(ver) >= (8, 0, 16)
        msg = (
            f"Connected to MySQL {ver}."
            if meets_min
            else f"Connected to MySQL {ver}, but MySQL 8.0.16+ is required."
        )
        return TestConnectionResponse(
            reachable=True,
            server_version=ver,
            meets_min_version=meets_min,
            database_exists=exists,
            message=msg,
        )
    except Exception as exc:
        return TestConnectionResponse(
            reachable=False,
            message=f"Connection failed: {str(exc).splitlines()[0][:200]}",
        )


def create_database(payload: CreateDatabaseInput) -> CreateDatabaseResponse:
    db_name = payload.database_name.strip()
    conn = _connect_mysql(payload.host.strip(), payload.port, payload.user.strip(), payload.password)
    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT SCHEMA_NAME FROM INFORMATION_SCHEMA.SCHEMATA WHERE SCHEMA_NAME = %s",
                (db_name,),
            )
            if cur.fetchone() is not None:
                return CreateDatabaseResponse(
                    created=False,
                    already_existed=True,
                    database_name=db_name,
                    message=f"Database '{db_name}' already exists; preserved untouched.",
                )
            if not payload.confirm_create:
                raise PermissionError(
                    f"Database '{db_name}' does not exist. Explicit confirmation is required to create it."
                )
            cur.execute(f"CREATE DATABASE `{db_name}` CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci")
        conn.commit()
        return CreateDatabaseResponse(
            created=True,
            already_existed=False,
            database_name=db_name,
            message=f"Database '{db_name}' created with utf8mb4.",
        )
    finally:
        conn.close()


def configure_database(payload: MySQLConnectionInput) -> ConfigureDatabaseResponse:
    check = test_connection(payload)
    if not check.reachable:
        raise ConnectionError(check.message)
    if not check.meets_min_version:
        raise ValueError(check.message)
    if not check.database_exists:
        raise LookupError(f"Database '{payload.database_name}' does not exist yet.")
    _write_env_file(payload)
    _apply_settings(payload)
    return ConfigureDatabaseResponse(
        configured=True,
        database_name=payload.database_name.strip(),
        message=f"Saved local configuration for database '{payload.database_name.strip()}'.",
    )


def ensure_uci_baseline_initialized(
    session: Optional[Session] = None,
    *,
    csv_path: Optional[Path] = None,
) -> Dict[str, int | str]:
    """Safely initialize the UCI baseline once on an empty products table.

    - Empty ``products`` table: seeds the UCI baseline atomically.
    - Complete, verified baseline (exact eligible UCI ``stock_code`` set with
      1:1 inventory and audit outbox records): skips seeding and preserves all
      operational records.
    - Partial or mismatched ``products`` state: raises ``RuntimeError`` without
      modifying or overwriting existing data.
    """

    def _run(db: Session) -> Dict[str, int | str]:
        total_products = db.execute(select(func.count(Product.id))).scalar_one()
        if total_products == 0:
            res = seed_uci_baseline_skus(
                db,
                inventory_initializer=m09_inventory_initializer,
                audit_service=audit_service,
                csv_path=csv_path,
                correlation_id="setup-uci-baseline",
                workspace_header="store_manager",
            )
            return {
                "status": "seeded",
                "created": res.created,
                "skipped": res.skipped,
                "excluded": res.excluded,
            }

        expected_codes = get_eligible_uci_stock_codes(csv_path)
        uci_rows = db.execute(
            select(Product.id, Product.stock_code).where(Product.is_uci_baseline.is_(True))
        ).all()
        actual_uci_ids = {row.id for row in uci_rows}
        actual_uci_codes = {row.stock_code.strip().upper() for row in uci_rows}

        missing_codes = expected_codes - actual_uci_codes
        unexpected_codes = actual_uci_codes - expected_codes

        missing_uci_inventory = db.execute(
            select(func.count(Product.id))
            .select_from(Product)
            .outerjoin(Inventory, Inventory.product_id == Product.id)
            .where(Product.is_uci_baseline.is_(True), Inventory.id.is_(None))
        ).scalar_one()

        audited_product_ids = {
            int(payload["entity_id"])
            for payload in db.execute(select(AuditOutbox.payload)).scalars().all()
            if isinstance(payload, dict)
            and payload.get("entity_type") == "product"
            and payload.get("entity_id") is not None
        }
        missing_uci_audit = len(actual_uci_ids - audited_product_ids)

        if (
            not missing_codes
            and not unexpected_codes
            and missing_uci_inventory == 0
            and missing_uci_audit == 0
        ):
            logger.info(
                "UCI baseline already complete (%d UCI SKUs, %d total products); skipping seed.",
                len(actual_uci_codes),
                total_products,
            )
            return {
                "status": "already_complete",
                "created": 0,
                "skipped": len(actual_uci_codes),
                "excluded": 0,
            }

        raise RuntimeError(
            "Refusing automatic UCI baseline initialization: unexpected database state "
            f"(total_products={total_products}, uci_products={len(actual_uci_codes)}, "
            f"expected_uci_baseline={len(expected_codes)}, "
            f"missing_codes={len(missing_codes)}, unexpected_codes={len(unexpected_codes)}, "
            f"missing_uci_inventory={missing_uci_inventory}, "
            f"missing_uci_audit={missing_uci_audit})."
        )

    if session is not None:
        return _run(session)
    with session_scope() as db:
        return _run(db)


def run_migrations() -> MigrateDatabaseResponse:
    cfg = Config(str(ALEMBIC_INI_PATH))
    cfg.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
    cfg.set_main_option("sqlalchemy.url", "")
    command.upgrade(cfg, "head")
    reset_engine()
    verify = verify_database()
    message = verify.message
    if verify.verified:
        baseline = ensure_uci_baseline_initialized()
        ensure_guest_customer_initialized()
        with session_scope() as db:
            demo_user_service.ensure_default_demo_users(db, commit=False)
        if baseline["status"] == "seeded":
            message = (
                "Alembic migrations applied and verified; "
                f"UCI baseline seeded ({baseline['created']} products)."
            )
        else:
            message = (
                "Alembic migrations applied and verified; "
                f"UCI baseline already complete ({baseline['skipped']} products)."
            )
    return MigrateDatabaseResponse(
        migrated=verify.verified,
        current_revision=verify.current_revision,
        head_revision=verify.head_revision,
        table_count=verify.table_count,
        message=message,
    )


def verify_database() -> VerifyDatabaseResponse:
    head_rev = _alembic_head()
    engine = get_engine()
    with engine.connect() as conn:
        conn.execute(text("SELECT 1"))
        current_rev = MigrationContext.configure(conn).get_current_revision()
        tables = set(inspect(conn).get_table_names())
    missing = [t for t in CORE_TABLES if t not in tables]
    verified = bool(current_rev and head_rev and current_rev == head_rev and not missing)
    msg = (
        f"Verified {len(tables)} tables at revision {current_rev}."
        if verified
        else f"Verification incomplete (rev={current_rev}, head={head_rev}, missing={missing})."
    )
    return VerifyDatabaseResponse(
        verified=verified,
        table_count=len(tables),
        current_revision=current_rev,
        head_revision=head_rev,
        missing_core_tables=missing,
        message=msg,
    )


if __name__ == "__main__":
    try:
        res = run_migrations()
        print(f"      {res.message}")
        sys.exit(0 if res.migrated else 1)
    except Exception as exc:
        print(f"[ERROR] {exc}", file=sys.stderr)
        sys.exit(1)
