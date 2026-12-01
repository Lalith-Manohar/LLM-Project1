"""Idempotent historical UCI SKU baseline seeding utility (FEAT-V2-M01-11)."""

import csv
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.product import Product
from app.schemas.product import ProductCreate
from app.services.contracts import AuditServiceProtocol, InventoryInitializerProtocol
from app.services.product_service import product_service

DEFAULT_UCI_CSV_PATH = (
    Path(__file__).resolve().parent.parent.parent / "ml" / "data" / "raw" / "online_retail_II.csv"
)
MAX_DESCRIPTION_LENGTH = 255


@dataclass(frozen=True)
class UciSeedResult:
    created: int
    skipped: int
    total_unique: int


def _read_uci_sku_descriptions(csv_path: Path) -> dict[str, Optional[str]]:
    """Read and deduplicate normalized (StockCode -> first non-blank Description) pairs."""
    for encoding in ("utf-8-sig", "latin-1"):
        try:
            with csv_path.open("r", encoding=encoding, newline="") as handle:
                reader = csv.DictReader(handle)
                if reader.fieldnames is None or "StockCode" not in reader.fieldnames:
                    raise ValueError(f"UCI CSV '{csv_path}' must contain a 'StockCode' column.")
                sku_descriptions: dict[str, Optional[str]] = {}
                for row in reader:
                    stock_code = (row.get("StockCode") or "").strip().upper()
                    if not stock_code:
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
                return sku_descriptions
        except UnicodeDecodeError:
            continue
    raise ValueError(f"Unable to decode UCI CSV '{csv_path}' as UTF-8 or Latin-1.")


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
    sku_descriptions = _read_uci_sku_descriptions(target_path)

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

    return UciSeedResult(created=created, skipped=skipped, total_unique=len(sku_descriptions))
