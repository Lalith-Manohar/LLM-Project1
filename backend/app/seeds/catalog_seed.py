"""Stage B1 — M01 Catalog Seed (Categories, Curated Showcase INR Prices, UoM Conversions).

Preserves all 5,105 UCI baseline SKUs and existing user-modified records.
Run independently:
    python -m app.seeds.catalog_seed [--dry-run]
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path
from typing import Dict, List, Optional, Tuple
import uuid

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.category import Category
from app.models.product import Product
from app.models.uom_conversion import UomConversion
from app.schemas.category import CategoryCreate
from app.schemas.product import ProductUpdate, UomConversionCreate
from app.seeds.common import SEED_OPERATOR_REF, SeedResult, run_seed_cli
from app.services.audit_service import audit_service
from app.services.category_service import CategoryService
from app.services.inventory_foundation import m09_inventory_initializer
from app.services.product_service import ProductService
from app.services.uci_sku_seed import EXPECTED_UCI_BASELINE_COUNT, seed_uci_baseline_skus


@dataclass(frozen=True)
class ShowcaseProductSpec:
    stock_code: str
    category_name: str
    unit_price_inr: Decimal
    uom_conversions: Tuple[Tuple[str, Decimal], ...] = ()


SHOWCASE_CATEGORIES: Tuple[Tuple[str, str], ...] = (
    ("Home & Kitchen", "Everyday household, tableware, and kitchenware merchandise."),
    ("Party & Stationery", "Paper goods, gift wrap, cake cases, and stationery supplies."),
    ("Gifts & Seasonal", "Decorative gifts, seasonal ornaments, and novelty items."),
    ("Storage & Accessories", "Bags, tins, organizers, and utility accessories."),
)

# 12 real UCI StockCodes verified in daily_product_demand.csv across fast, medium, slow, and dormant profiles.
SHOWCASE_PRODUCTS: Tuple[ShowcaseProductSpec, ...] = (
    ShowcaseProductSpec("84077", "Gifts & Seasonal", Decimal("149.00"), (("BOX", Decimal("12.000000")),)),
    ShowcaseProductSpec("85099B", "Storage & Accessories", Decimal("299.00"), (("PACK", Decimal("10.000000")),)),
    ShowcaseProductSpec("85123A", "Home & Kitchen", Decimal("349.00"), (("CASE", Decimal("24.000000")),)),
    ShowcaseProductSpec("21212", "Party & Stationery", Decimal("89.00"), (("BOX", Decimal("12.000000")),)),
    ShowcaseProductSpec("22197", "Storage & Accessories", Decimal("129.00")),
    ShowcaseProductSpec("15044C", "Gifts & Seasonal", Decimal("249.00")),
    ShowcaseProductSpec("15044D", "Gifts & Seasonal", Decimal("259.00")),
    ShowcaseProductSpec("16225", "Party & Stationery", Decimal("79.00"), (("PACK", Decimal("6.000000")),)),
    ShowcaseProductSpec("10124A", "Party & Stationery", Decimal("59.00")),
    ShowcaseProductSpec("20697", "Home & Kitchen", Decimal("199.00")),
    ShowcaseProductSpec("10123G", "Gifts & Seasonal", Decimal("119.00")),
    ShowcaseProductSpec("10134", "Storage & Accessories", Decimal("179.00")),
)


def seed_catalog(
    session: Session,
    *,
    dry_run: bool = False,
    uci_csv_path: Optional[Path] = None,
    ensure_uci_if_empty: bool = True,
) -> SeedResult:
    """Idempotently seed M01 categories, showcase INR prices, and UoM conversions."""
    result = SeedResult(unit_name="catalog_seed", dry_run=dry_run)
    corr_id = f"seed-cat-{uuid.uuid4().hex[:10]}"
    cat_service = CategoryService()
    prod_service = ProductService()

    tx = session.begin_nested() if session.in_transaction() else session.begin()
    try:
        # 1. Ensure UCI baseline SKUs exist if products table is completely empty
        total_products = int(session.execute(select(func.count(Product.id))).scalar_one())
        if total_products == 0 and ensure_uci_if_empty:
            uci_res = seed_uci_baseline_skus(
                session,
                csv_path=uci_csv_path,
                inventory_initializer=m09_inventory_initializer,
                audit_service=audit_service,
                correlation_id=corr_id,
                workspace_header="store_manager",
            )
            result.created += uci_res.created

        # 2. Seed missing categories idempotently
        category_map: Dict[str, Category] = {}
        for cat_name, cat_desc in SHOWCASE_CATEGORIES:
            existing_cat = session.execute(
                select(Category).where(func.lower(Category.name) == cat_name.lower())
            ).scalar_one_or_none()
            if existing_cat is not None:
                category_map[cat_name] = existing_cat
                result.skipped += 1
                continue

            created_cat = cat_service.create_category(
                session,
                CategoryCreate(
                    name=cat_name,
                    description=cat_desc,
                    selected_workspace="store_manager",
                    action_source="SYSTEM",
                    operator_ref=SEED_OPERATOR_REF,
                ),
                audit_service=audit_service,
                correlation_id=corr_id,
                workspace_header="store_manager",
                idempotency_key=f"seed-cat-{cat_name.lower().replace(' ', '-')}",
                commit=False,
            )
            category_map[cat_name] = created_cat
            result.created += 1

        # 3. Enrich curated showcase UCI SKUs with categories, INR prices, and UoM conversions
        for spec in SHOWCASE_PRODUCTS:
            product = session.execute(
                select(Product).where(Product.stock_code == spec.stock_code)
            ).scalar_one_or_none()
            if product is None:
                result.conflicts.append(
                    f"Showcase StockCode '{spec.stock_code}' not found in products; skipping."
                )
                continue

            target_cat = category_map[spec.category_name]
            current_price = Decimal(str(product.current_unit_price))

            if (
                product.category_id == target_cat.id
                and current_price == spec.unit_price_inr
                and product.operator_ref == SEED_OPERATOR_REF
            ):
                result.skipped += 1
            elif product.category_id is not None or current_price > Decimal("0.00"):
                # Pre-existing user/non-seed values must never be overwritten
                if product.operator_ref != SEED_OPERATOR_REF:
                    result.conflicts.append(
                        f"Product '{spec.stock_code}' already has non-seed category/price; preserving."
                    )
                else:
                    result.skipped += 1
            else:
                prod_service.update_product(
                    session,
                    product.id,
                    ProductUpdate(
                        description=product.description,
                        category_id=target_cat.id,
                        current_unit_price=spec.unit_price_inr,
                        selected_workspace="store_manager",
                        action_source="SYSTEM",
                        operator_ref=SEED_OPERATOR_REF,
                    ),
                    audit_service=audit_service,
                    correlation_id=corr_id,
                    workspace_header="store_manager",
                    idempotency_key=f"seed-prod-enrich-{spec.stock_code}",
                    commit=False,
                )
                result.updated += 1

            # 4. Valid UoM conversions
            for uom_code, factor in spec.uom_conversions:
                existing_uom = session.execute(
                    select(UomConversion).where(
                        UomConversion.product_id == product.id,
                        UomConversion.uom_code == uom_code,
                        UomConversion.is_active.is_(True),
                    )
                ).scalar_one_or_none()
                if existing_uom is not None:
                    result.skipped += 1
                    continue

                prod_service.rollover_uom_conversion(
                    session,
                    product.id,
                    UomConversionCreate(
                        uom_code=uom_code,
                        conversion_to_base=factor,
                        selected_workspace="store_manager",
                        action_source="SYSTEM",
                        operator_ref=SEED_OPERATOR_REF,
                    ),
                    audit_service=audit_service,
                    correlation_id=corr_id,
                    workspace_header="store_manager",
                    idempotency_key=f"seed-uom-{spec.stock_code}-{uom_code}",
                    commit=False,
                )
                result.created += 1

        # Reconciliation snapshot
        final_products = int(session.execute(select(func.count(Product.id))).scalar_one())
        final_uci = int(
            session.execute(select(func.count(Product.id)).where(Product.is_uci_baseline.is_(True))).scalar_one()
        )
        final_cats = int(session.execute(select(func.count(Category.id))).scalar_one())
        enriched_count = int(
            session.execute(
                select(func.count(Product.id)).where(Product.current_unit_price > Decimal("0.00"))
            ).scalar_one()
        )
        result.reconciliation = {
            "total_products": final_products,
            "uci_baseline_products": final_uci,
            "expected_uci_baseline": EXPECTED_UCI_BASELINE_COUNT,
            "total_categories": final_cats,
            "priced_products_inr": enriched_count,
        }

        if dry_run:
            tx.rollback()
        else:
            tx.commit()
    except Exception:
        tx.rollback()
        raise

    return result


if __name__ == "__main__":
    raise SystemExit(
        run_seed_cli(
            "catalog_seed",
            "Seed M01 categories, curated showcase INR prices, and UoM conversions.",
            seed_catalog,
        )
    )
