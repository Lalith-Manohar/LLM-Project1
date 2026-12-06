"""Stage B2 — M05 Orders & M04 Operational Sales Seed.

Creates synthetic operational orders (draft, confirmed/reserved, partially fulfilled,
fulfilled, cancelled) and direct walk-in sales using M05/M04 services exclusively.
Never creates historical UCI rows or converts GBP to INR.

Run independently:
    python -m app.seeds.orders_sales_seed [--dry-run]
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal
from typing import Dict, List, Optional, Tuple

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.customer import Customer
from app.models.inventory import Inventory
from app.models.order import Order
from app.models.product import Product
from app.models.transaction import Transaction
from app.schemas.order import (
    OrderCreate,
    OrderFulfillItemInput,
    OrderFulfillRequest,
    OrderItemCreate,
)
from app.schemas.sale import SaleCreate, SaleItemCreate
from app.seeds.common import SEED_OPERATOR_REF, SeedResult, run_seed_cli
from app.services import order_service, sales_service
from app.services.customer_service import WALK_IN_GUEST_REF


@dataclass(frozen=True)
class DemoOrderSpec:
    key: str
    customer_name: str
    target_status: str  # draft | confirmed | partially_fulfilled | fulfilled | cancelled
    items: Tuple[Tuple[str, Decimal, Optional[Decimal]], ...]  # (stock_code, ordered_qty, fulfill_qty)
    demand_type: str = "recurring_replenishment"
    notes: str = ""


DEMO_ORDER_SPECS: Tuple[DemoOrderSpec, ...] = (
    DemoOrderSpec(
        key="ORD-DRAFT",
        customer_name="Demo Retail Mart — Mumbai",
        target_status="draft",
        items=(("15044C", Decimal("10.0000"), None),),
        notes="Draft B2B order (zero stock reservation).",
    ),
    DemoOrderSpec(
        key="ORD-CONFIRMED",
        customer_name="Demo Celebration Hub — Bengaluru",
        target_status="confirmed",
        items=(("22197", Decimal("30.0000"), None),),
        notes="Confirmed order holding M09 reserved stock.",
    ),
    DemoOrderSpec(
        key="ORD-PARTIAL",
        customer_name="Demo Metro Gifting Co — Delhi",
        target_status="partially_fulfilled",
        items=(
            ("85123A", Decimal("40.0000"), Decimal("25.0000")),
            ("22197", Decimal("20.0000"), Decimal("10.0000")),
        ),
        notes="Partially fulfilled order (remaining units stay reserved).",
    ),
    DemoOrderSpec(
        key="ORD-FULFILLED-1",
        customer_name="Demo Coastal Stores — Chennai",
        target_status="fulfilled",
        items=(
            ("15044D", Decimal("30.0000"), Decimal("30.0000")),
            ("16225", Decimal("20.0000"), Decimal("20.0000")),
        ),
        notes="Fulfilled order #1 for M18 delivery, M16 excess return, and M17 paid invoice.",
    ),
    DemoOrderSpec(
        key="ORD-FULFILLED-2",
        customer_name="Demo Heritage Decor — Jaipur",
        target_status="fulfilled",
        items=(("20697", Decimal("20.0000"), Decimal("20.0000")),),
        demand_type="contract",
        notes="Fulfilled order #2 for M18 split shipment, M16 damaged return, and M17 partial payment.",
    ),
    DemoOrderSpec(
        key="ORD-CANCELLED",
        customer_name="Demo Retail Mart — Mumbai",
        target_status="cancelled",
        items=(("10124A", Decimal("15.0000"), None),),
        notes="Confirmed then cancelled order (reservation released, zero sales).",
    ),
)


def _op_ref(key: str) -> str:
    return f"{SEED_OPERATOR_REF}:{key}"


def seed_orders_sales(session: Session, *, dry_run: bool = False) -> SeedResult:
    """Idempotently seed M05 operational orders/fulfilments and M04 direct walk-in sales."""
    result = SeedResult(unit_name="orders_sales_seed", dry_run=dry_run)

    tx = session.begin_nested() if session.in_transaction() else session.begin()
    try:
        # 1. Seed Orders & Fulfilments (M05 -> M04 operational transactions)
        for spec in DEMO_ORDER_SPECS:
            op_ref = _op_ref(spec.key)
            existing = session.execute(
                select(Order).where(Order.operator_ref == op_ref)
            ).scalar_one_or_none()

            if existing is not None and existing.order_status == spec.target_status:
                result.skipped += 1
                continue

            if existing is None:
                customer = session.execute(
                    select(Customer).where(Customer.customer_name == spec.customer_name)
                ).scalar_one_or_none()
                if customer is None:
                    result.conflicts.append(f"{spec.key}: missing customer '{spec.customer_name}'.")
                    continue

                order_items: List[OrderItemCreate] = []
                prod_by_code: Dict[str, Product] = {}
                missing_prod = False
                for stock_code, qty, _ in spec.items:
                    prod = session.execute(
                        select(Product).where(Product.stock_code == stock_code)
                    ).scalar_one_or_none()
                    if prod is None:
                        result.conflicts.append(f"{spec.key}: missing product '{stock_code}'.")
                        missing_prod = True
                        break
                    prod_by_code[stock_code] = prod
                    order_items.append(OrderItemCreate(product_id=prod.id, quantity=qty))
                if missing_prod:
                    continue

                ord_resp = order_service.create_order(
                    session,
                    OrderCreate(
                        customer_id=customer.id,
                        order_demand_type=spec.demand_type,
                        requested_delivery_date=date.today() + timedelta(days=5),
                        notes=f"[SEED:{spec.key}] {spec.notes}",
                        items=order_items,
                        operator_ref=op_ref,
                    ),
                    workspace="store_manager",
                )
                order_id = ord_resp.id
                current_status = ord_resp.order_status
                result.created += 1
            else:
                ord_resp = order_service.get_order(session, existing.id)
                order_id = ord_resp.id
                current_status = ord_resp.order_status
                prod_by_code = {
                    p.stock_code: p
                    for p in session.execute(
                        select(Product).where(Product.stock_code.in_([s[0] for s in spec.items]))
                    )
                    .scalars()
                    .all()
                }

            if current_status == "draft" and spec.target_status in (
                "confirmed",
                "partially_fulfilled",
                "fulfilled",
                "cancelled",
            ):
                ord_resp = order_service.confirm_order(
                    session, order_id, workspace="store_manager", operator_ref=op_ref
                )
                current_status = ord_resp.order_status

            if current_status == "confirmed" and spec.target_status == "cancelled":
                order_service.cancel_order(
                    session,
                    order_id,
                    reason=spec.notes,
                    workspace="store_manager",
                    operator_ref=op_ref,
                )
                if existing is not None:
                    result.updated += 1
                continue

            if current_status == "confirmed" and spec.target_status in ("partially_fulfilled", "fulfilled"):
                oi_by_prod = {oi.product_id: oi.id for oi in ord_resp.items}
                fulfill_items: List[OrderFulfillItemInput] = []
                for stock_code, _, ful_qty in spec.items:
                    if ful_qty is not None and ful_qty > Decimal("0"):
                        prod_id = prod_by_code[stock_code].id
                        fulfill_items.append(
                            OrderFulfillItemInput(
                                order_item_id=oi_by_prod[prod_id],
                                quantity_fulfilled=ful_qty,
                            )
                        )
                if fulfill_items:
                    order_service.fulfill_order(
                        session,
                        order_id,
                        OrderFulfillRequest(
                            idempotency_key=f"seed-ful-{spec.key}",
                            notes=spec.notes,
                            items=fulfill_items,
                            operator_ref=op_ref,
                        ),
                        workspace="inventory_staff",
                    )

            if existing is not None:
                result.updated += 1

        # 2. Seed one direct walk-in sale (M04 create_direct_sale)
        walkin_ref = _op_ref("SALE-WALKIN-1")
        existing_sale = session.execute(
            select(Transaction).where(
                Transaction.operator_ref == walkin_ref,
                Transaction.source_origin == "operational",
            )
        ).scalar_one_or_none()
        if existing_sale is not None:
            result.skipped += 1
        else:
            guest = session.execute(
                select(Customer).where(Customer.uci_customer_ref == WALK_IN_GUEST_REF)
            ).scalar_one_or_none()
            prod_15044c = session.execute(
                select(Product).where(Product.stock_code == "15044C")
            ).scalar_one_or_none()
            if guest is None or prod_15044c is None:
                result.conflicts.append("SALE-WALKIN-1: missing Walk-In Guest or product 15044C.")
            else:
                sales_service.create_direct_sale(
                    session,
                    SaleCreate(
                        customer_id=guest.id,
                        country="India",
                        tax_rate=Decimal("18.00"),
                        items=[SaleItemCreate(product_id=prod_15044c.id, quantity=Decimal("5.0000"))],
                        operator_ref=walkin_ref,
                    ),
                    workspace="store_manager",
                )
                result.created += 1

        # Reconciliation snapshot
        op_tx_count = int(
            session.execute(
                select(func.count(Transaction.id)).where(Transaction.source_origin == "operational")
            ).scalar_one()
        )
        inv_violations = int(
            session.execute(
                select(func.count(Inventory.id)).where(
                    Inventory.reserved_quantity > Inventory.current_quantity
                )
            ).scalar_one()
        )
        result.reconciliation = {
            "total_orders": int(session.execute(select(func.count(Order.id))).scalar_one()),
            "operational_transactions_inr": op_tx_count,
            "reserved_gt_physical_violations": inv_violations,
        }
        if inv_violations > 0:
            result.conflicts.append(
                f"Inventory invariant violation: {inv_violations} row(s) have reserved > physical."
            )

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
            "orders_sales_seed",
            "Seed M05 operational orders/fulfilments and M04 direct walk-in sales.",
            seed_orders_sales,
        )
    )
