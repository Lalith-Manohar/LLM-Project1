"""Stage B1 — M02 & M03 Parties Seed (Fictional Suppliers, Sourcing Mappings & Demo Customers).

Preserves NEXORA_WALK_IN_GUEST and existing user-created suppliers/customers.
Run independently:
    python -m app.seeds.parties_seed [--dry-run]
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import Dict, Optional, Tuple

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.customer import Customer
from app.models.product import Product
from app.models.supplier import Supplier
from app.models.supplier_product import SupplierProduct
from app.schemas.customer import CustomerCreate
from app.schemas.supplier import SupplierCreate, SupplierProductCreate
from app.seeds.common import SEED_OPERATOR_REF, SeedResult, run_seed_cli
from app.services import customer_service, supplier_service


@dataclass(frozen=True)
class DemoSupplierSpec:
    supplier_name: str
    contact_person: str
    email: str
    phone: str
    address: str
    lead_time_days: Optional[int]


@dataclass(frozen=True)
class DemoSourcingSpec:
    supplier_name: str
    stock_code: str
    purchase_price_inr: Decimal
    lead_time_days: Optional[int]
    minimum_order_quantity: Decimal
    is_preferred: bool


@dataclass(frozen=True)
class DemoCustomerSpec:
    customer_name: str
    email: str
    phone: str
    billing_address: str
    city: str
    state: str
    postal_code: str
    country: str = "India"


DEMO_SUPPLIERS: Tuple[DemoSupplierSpec, ...] = (
    DemoSupplierSpec(
        supplier_name="Demo Northstar Wholesale Ltd",
        contact_person="Aarav Mehta",
        email="orders.northstar@example.com",
        phone="+91-98000-11001",
        address="Plot 14, Demo Industrial Estate, Okhla Phase II, New Delhi",
        lead_time_days=3,
    ),
    DemoSupplierSpec(
        supplier_name="Demo Meridian Homewares Pvt Ltd",
        contact_person="Priya Nair",
        email="sourcing.meridian@example.com",
        phone="+91-98000-11002",
        address="Unit 8, Demo Logistics Park, Bhiwandi, Maharashtra",
        lead_time_days=7,
    ),
    DemoSupplierSpec(
        supplier_name="Demo Crescent Paper & Crafts",
        contact_person="Rohan Kulkarni",
        email="sales.crescent@example.com",
        phone="+91-98000-11003",
        address="22 Demo Trade Center, Peenya, Bengaluru",
        lead_time_days=14,
    ),
    DemoSupplierSpec(
        supplier_name="Demo Horizon Imports Co",
        contact_person="Neha Sharma",
        email="imports.horizon@example.com",
        phone="+91-98000-11004",
        address="Sector 5, Demo Export Zone, Mundra, Gujarat",
        lead_time_days=21,
    ),
    DemoSupplierSpec(
        supplier_name="Demo Unscheduled Vendor",
        contact_person="Vikram Joshi",
        email="unscheduled.vendor@example.com",
        phone="+91-98000-11005",
        address="99 Demo Market Yard, Pune, Maharashtra",
        lead_time_days=None,  # Deliberately missing for M14 UNAVAILABLE risk demo
    ),
)

DEMO_SOURCING: Tuple[DemoSourcingSpec, ...] = (
    DemoSourcingSpec("Demo Northstar Wholesale Ltd", "84077", Decimal("92.00"), 3, Decimal("24.0000"), True),
    DemoSourcingSpec("Demo Meridian Homewares Pvt Ltd", "85099B", Decimal("185.00"), 5, Decimal("10.0000"), True),
    DemoSourcingSpec("Demo Meridian Homewares Pvt Ltd", "85123A", Decimal("220.00"), 7, Decimal("12.0000"), True),
    DemoSourcingSpec("Demo Crescent Paper & Crafts", "21212", Decimal("52.00"), 10, Decimal("24.0000"), True),
    DemoSourcingSpec("Demo Northstar Wholesale Ltd", "22197", Decimal("78.00"), 4, Decimal("12.0000"), True),
    DemoSourcingSpec("Demo Horizon Imports Co", "15044C", Decimal("155.00"), None, Decimal("6.0000"), True),
    DemoSourcingSpec("Demo Horizon Imports Co", "15044D", Decimal("162.00"), 21, Decimal("6.0000"), True),
    DemoSourcingSpec("Demo Crescent Paper & Crafts", "16225", Decimal("45.00"), 14, Decimal("12.0000"), True),
    DemoSourcingSpec("Demo Crescent Paper & Crafts", "10124A", Decimal("34.00"), 12, Decimal("10.0000"), True),
    DemoSourcingSpec("Demo Meridian Homewares Pvt Ltd", "20697", Decimal("125.00"), 7, Decimal("6.0000"), True),
    # 10123G mapped to vendor with lead_time_days=None; 10134 intentionally unmapped (both demonstrate M14 UNAVAILABLE)
    DemoSourcingSpec("Demo Unscheduled Vendor", "10123G", Decimal("70.00"), None, Decimal("5.0000"), True),
)

DEMO_CUSTOMERS: Tuple[DemoCustomerSpec, ...] = (
    DemoCustomerSpec(
        customer_name="Demo Retail Mart — Mumbai",
        email="buyer.mumbai@example.com",
        phone="+91-98111-22001",
        billing_address="Shop 12, Demo Commercial Complex, Andheri East",
        city="Mumbai",
        state="Maharashtra",
        postal_code="400069",
    ),
    DemoCustomerSpec(
        customer_name="Demo Celebration Hub — Bengaluru",
        email="orders.blr@example.com",
        phone="+91-98111-22002",
        billing_address="45 Demo Residency Road, Ashok Nagar",
        city="Bengaluru",
        state="Karnataka",
        postal_code="560025",
    ),
    DemoCustomerSpec(
        customer_name="Demo Metro Gifting Co — Delhi",
        email="procurement.delhi@example.com",
        phone="+91-98111-22003",
        billing_address="B-19 Demo Connaught Place",
        city="New Delhi",
        state="Delhi",
        postal_code="110001",
    ),
    DemoCustomerSpec(
        customer_name="Demo Coastal Stores — Chennai",
        email="supply.chennai@example.com",
        phone="+91-98111-22004",
        billing_address="88 Demo Anna Salai, Teynampet",
        city="Chennai",
        state="Tamil Nadu",
        postal_code="600018",
    ),
    DemoCustomerSpec(
        customer_name="Demo Heritage Decor — Jaipur",
        email="desk.jaipur@example.com",
        phone="+91-98111-22005",
        billing_address="17 Demo MI Road",
        city="Jaipur",
        state="Rajasthan",
        postal_code="302001",
    ),
)


def seed_parties(session: Session, *, dry_run: bool = False) -> SeedResult:
    """Idempotently seed fictional M02 suppliers, supplier-products, and M03 customers."""
    result = SeedResult(unit_name="parties_seed", dry_run=dry_run)

    if not dry_run and not session.in_transaction():
        # Preserve Walk-In Guest customer safeguard (requires no active caller transaction on MySQL)
        customer_service.ensure_guest_customer_initialized(session)

    tx = session.begin_nested() if session.in_transaction() else session.begin()
    try:
        if dry_run or session.in_transaction():
            existing_guest = session.execute(
                select(Customer.id).where(Customer.customer_name == "Walk-In Guest").limit(1)
            ).scalar_one_or_none()
            if existing_guest is None and not session.in_transaction():
                customer_service.ensure_guest_customer_initialized(session)

        # 1. Seed Suppliers (M02)
        supplier_map: Dict[str, Supplier] = {}
        for spec in DEMO_SUPPLIERS:
            existing = session.execute(
                select(Supplier).where(func.lower(Supplier.supplier_name) == spec.supplier_name.lower())
            ).scalar_one_or_none()
            if existing is not None:
                if existing.operator_ref != SEED_OPERATOR_REF:
                    result.conflicts.append(
                        f"Supplier '{spec.supplier_name}' exists with non-seed provenance; preserving."
                    )
                else:
                    result.skipped += 1
                supplier_map[spec.supplier_name] = existing
                continue

            created = supplier_service.create_supplier(
                session,
                SupplierCreate(
                    supplier_name=spec.supplier_name,
                    contact_person=spec.contact_person,
                    email=spec.email,
                    phone=spec.phone,
                    address=spec.address,
                    lead_time_days=spec.lead_time_days,
                    operator_ref=SEED_OPERATOR_REF,
                ),
                workspace="purchase_manager",
            )
            supplier_map[spec.supplier_name] = created
            result.created += 1

        # 2. Seed Supplier-Product Mappings (M02 DDR-07)
        for sp_spec in DEMO_SOURCING:
            sup = supplier_map.get(sp_spec.supplier_name)
            prod = session.execute(
                select(Product).where(Product.stock_code == sp_spec.stock_code)
            ).scalar_one_or_none()
            if sup is None or prod is None:
                result.conflicts.append(
                    f"Cannot map {sp_spec.supplier_name} -> {sp_spec.stock_code}: missing supplier or product."
                )
                continue

            existing_sp = session.execute(
                select(SupplierProduct).where(
                    SupplierProduct.supplier_id == sup.id,
                    SupplierProduct.product_id == prod.id,
                    SupplierProduct.is_active.is_(True),
                )
            ).scalar_one_or_none()
            if existing_sp is not None:
                result.skipped += 1
                continue

            supplier_service.create_supplier_product(
                session,
                sup.id,
                SupplierProductCreate(
                    product_id=prod.id,
                    supplier_product_code=f"SUP-{sup.id}-{sp_spec.stock_code}",
                    purchase_price=sp_spec.purchase_price_inr,
                    currency_code="INR",
                    lead_time_days=sp_spec.lead_time_days,
                    minimum_order_quantity=sp_spec.minimum_order_quantity,
                    uom_code=prod.base_uom,
                    is_preferred=sp_spec.is_preferred,
                    operator_ref=SEED_OPERATOR_REF,
                ),
                workspace="purchase_manager",
            )
            result.created += 1

        # 3. Seed Synthetic Demo Customers (M03)
        for cust_spec in DEMO_CUSTOMERS:
            existing_cust = session.execute(
                select(Customer).where(
                    func.lower(Customer.customer_name) == cust_spec.customer_name.lower()
                )
            ).scalar_one_or_none()
            if existing_cust is not None:
                if existing_cust.operator_ref != SEED_OPERATOR_REF:
                    result.conflicts.append(
                        f"Customer '{cust_spec.customer_name}' exists with non-seed provenance; preserving."
                    )
                else:
                    result.skipped += 1
                continue

            customer_service.create_customer(
                session,
                CustomerCreate(
                    customer_name=cust_spec.customer_name,
                    email=cust_spec.email,
                    phone=cust_spec.phone,
                    billing_address=cust_spec.billing_address,
                    shipping_address=cust_spec.billing_address,
                    city=cust_spec.city,
                    state=cust_spec.state,
                    postal_code=cust_spec.postal_code,
                    country=cust_spec.country,
                    operator_ref=SEED_OPERATOR_REF,
                ),
                workspace="finance_staff",
                action_source="SYSTEM",
                operator_ref=SEED_OPERATOR_REF,
            )
            result.created += 1

        result.reconciliation = {
            "total_suppliers": int(session.execute(select(func.count(Supplier.id))).scalar_one()),
            "active_supplier_products": int(
                session.execute(
                    select(func.count(SupplierProduct.id)).where(SupplierProduct.is_active.is_(True))
                ).scalar_one()
            ),
            "total_customers": int(session.execute(select(func.count(Customer.id))).scalar_one()),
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
            "parties_seed",
            "Seed fictional M02 suppliers, sourcing mappings, and M03 demo customers.",
            seed_parties,
        )
    )
