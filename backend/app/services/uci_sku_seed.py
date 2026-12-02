"""Idempotent historical UCI SKU baseline seeding utility (FEAT-V2-M01-11)."""

import csv
from dataclasses import dataclass
import logging
from pathlib import Path
from typing import Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.product import Product
from app.schemas.product import ProductCreate
from app.services.contracts import AuditServiceProtocol, InventoryInitializerProtocol
from app.services.product_service import product_service

logger = logging.getLogger(__name__)

DEFAULT_UCI_CSV_PATH = (
    Path(__file__).resolve().parent.parent.parent / "ml" / "data" / "raw" / "online_retail_II.csv"
)
MAX_STOCK_CODE_LENGTH = 50
MAX_DESCRIPTION_LENGTH = 255
EXPECTED_UCI_BASELINE_COUNT = 5105

# Non-merchandise, service, fee, adjustment, test, and gift-voucher StockCodes in UCI Online Retail II.
NON_PRODUCT_STOCK_CODES: frozenset[str] = frozenset(
    {
        "ADJUST",
        "ADJUST2",
        "AMAZONFEE",
        "B",
        "BANK CHARGES",
        "C2",
        "C3",
        "CRUK",
        "D",
        "DOT",
        "GIFT",
        "M",
        "PADS",
        "POST",
        "S",
        "TEST001",
        "TEST002",
    }
)


@dataclass(frozen=True)
class UciSeedResult:
    created: int
    skipped: int
    total_unique: int
    excluded: int = 0


def _classify_excluded_stock_code(stock_code: str) -> Optional[str]:
    """Return an exclusion reason if a normalized StockCode is not a valid retail SKU."""
    if not stock_code:
        return "empty_stock_code"
    if stock_code in NON_PRODUCT_STOCK_CODES or stock_code.startswith("GIFT_"):
        return "non_product_code"
    if any(ch.isspace() for ch in stock_code):
        return "contains_whitespace"
    if len(stock_code) > MAX_STOCK_CODE_LENGTH:
        return "exceeds_max_length"
    return None


def _read_uci_sku_descriptions(
    csv_path: Path,
) -> tuple[dict[str, Optional[str]], int]:
    """Read and deduplicate eligible (StockCode -> first non-blank Description) pairs."""
    for encoding in ("utf-8-sig", "latin-1"):
        try:
            with csv_path.open("r", encoding=encoding, newline="") as handle:
                reader = csv.DictReader(handle)
                if reader.fieldnames is None or "StockCode" not in reader.fieldnames:
                    raise ValueError(f"UCI CSV '{csv_path}' must contain a 'StockCode' column.")
                sku_descriptions: dict[str, Optional[str]] = {}
                excluded_reasons: dict[str, str] = {}
                empty_rows = 0
                for row in reader:
                    stock_code = (row.get("StockCode") or "").strip().upper()
                    reason = _classify_excluded_stock_code(stock_code)
                    if reason is not None:
                        if reason == "empty_stock_code":
                            empty_rows += 1
                        elif stock_code not in excluded_reasons:
                            excluded_reasons[stock_code] = reason
                        continue
                    desc = (row.get("Description") or "").strip()
                    if len(desc) > MAX_DESCRIPTION_LENGTH:
                        raise ValueError(
                            f"Description for StockCode '{stock_code}' exceeds "
                            f"{MAX_DESCRIPTION_LENGTH} characters ({len(desc)})."
                        )
                    if stock_code not in sku_descriptions:
                        sku_descriptions[stock_code] = desc or None
                    elif sku_descriptions[stock_code] is None and desc:
                        sku_descriptions[stock_code] = desc

                for code, reason in sorted(excluded_reasons.items()):
                    logger.info("UCI seed skipped StockCode %r (reason=%s)", code, reason)
                if empty_rows:
                    logger.info("UCI seed skipped %d row(s) with empty StockCode", empty_rows)

                excluded_count = len(excluded_reasons) + empty_rows
                return sku_descriptions, excluded_count
        except UnicodeDecodeError:
            continue
    raise ValueError(f"Unable to decode UCI CSV '{csv_path}' as UTF-8 or Latin-1.")


def get_eligible_uci_stock_codes(csv_path: Optional[Path] = None) -> frozenset[str]:
    """Return the exact set of normalized eligible UCI StockCodes from the CSV."""
    target_path = Path(csv_path) if csv_path is not None else DEFAULT_UCI_CSV_PATH
    sku_descriptions, _ = _read_uci_sku_descriptions(target_path)
    return frozenset(sku_descriptions.keys())


def seed_uci_baseline_skus(
    session: Session,
    *,
    inventory_initializer: InventoryInitializerProtocol,
    audit_service: AuditServiceProtocol,
    csv_path: Optional[Path] = None,
    correlation_id: Optional[str] = None,
    workspace_header: Optional[str] = None,
) -> UciSeedResult:
    """Idempotently seed historical UCI StockCodes into products via ProductService.

    Uses ``commit=False`` so the caller owns the outer transaction atomically.
    """
    target_path = Path(csv_path) if csv_path is not None else DEFAULT_UCI_CSV_PATH
    sku_descriptions, excluded = _read_uci_sku_descriptions(target_path)

    existing_codes = {
        code.strip().upper()
        for code in session.execute(select(Product.stock_code)).scalars().all()
    }

    created = 0
    skipped = 0
    for stock_code, desc in sku_descriptions.items():
        if stock_code in existing_codes:
            skipped += 1
            continue

        resolved_description = desc if desc is not None else stock_code
        if len(resolved_description) > MAX_DESCRIPTION_LENGTH:
            raise ValueError(
                f"Fallback description for StockCode '{stock_code}' exceeds "
                f"{MAX_DESCRIPTION_LENGTH} characters ({len(resolved_description)})."
            )

        product_service.create_product(
            session,
            ProductCreate(
                stock_code=stock_code,
                description=resolved_description,
                is_uci_baseline=True,
            ),
            inventory_initializer=inventory_initializer,
            audit_service=audit_service,
            correlation_id=correlation_id,
            workspace_header=workspace_header,
            commit=False,
        )
        created += 1

    if skipped:
        logger.info("UCI seed skipped %d already-existing StockCode(s)", skipped)

    return UciSeedResult(
        created=created,
        skipped=skipped,
        total_unique=len(sku_descriptions),
        excluded=excluded,
    )
