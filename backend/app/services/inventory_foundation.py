"""Concrete M09 Inventory foundation services for M01 onboarding and fractional policy."""

from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.inventory import Inventory
from app.models.order import Order, OrderItem
from app.models.product import Product
from app.models.purchase_order import PurchaseOrder, PurchaseOrderItem

OPEN_ORDER_STATUSES = ("draft", "pending", "confirmed", "partially_fulfilled")
OPEN_PO_STATUSES = ("draft", "submitted", "approved", "partially_received")


def _has_fractional_part(value: Decimal | None) -> bool:
    if value is None:
        return False
    return value != value.to_integral_value()


class M09InventoryInitializer:
    """Concrete M09 implementation of InventoryInitializerProtocol."""

    def initialize_product_inventory(self, session: Session, *, product_id: int) -> Inventory:
        if not session.in_transaction():
            raise RuntimeError(
                "M09InventoryInitializer.initialize_product_inventory requires an active transaction."
            )
        existing = session.execute(
            select(Inventory).where(Inventory.product_id == product_id)
        ).scalar_one_or_none()
        if existing is not None:
            raise ValueError(f"Inventory row already exists for product_id={product_id}.")

        row = Inventory(product_id=product_id)
        session.add(row)
        session.flush()
        return row


class M09FractionalPolicyChecker:
    """Concrete M09 implementation of FractionalPolicyCheckerProtocol.

    Acquires row locks strictly in the approved order:
    products -> orders -> order_items -> purchase_orders -> purchase_order_items -> inventory.
    """

    def has_fractional_inventory_or_commitments(
        self,
        session: Session,
        *,
        product_id: int,
    ) -> tuple[bool, bool]:
        if not session.in_transaction():
            raise RuntimeError(
                "M09FractionalPolicyChecker requires an active caller-owned transaction."
            )

        # 1. products
        session.execute(
            select(Product.id).where(Product.id == product_id).with_for_update()
        ).scalar_one_or_none()

        # 2. orders
        session.execute(
            select(Order.id)
            .join(OrderItem, OrderItem.order_id == Order.id)
            .where(
                OrderItem.product_id == product_id,
                Order.order_status.in_(OPEN_ORDER_STATUSES),
            )
            .order_by(Order.id)
            .with_for_update()
        ).all()

        # 3. order_items
        open_order_items = session.execute(
            select(
                OrderItem.quantity,
                OrderItem.fulfilled_quantity,
                OrderItem.base_uom_quantity,
                OrderItem.base_uom_fulfilled_quantity,
            )
            .join(Order, Order.id == OrderItem.order_id)
            .where(
                OrderItem.product_id == product_id,
                Order.order_status.in_(OPEN_ORDER_STATUSES),
            )
            .order_by(OrderItem.id)
            .with_for_update()
        ).all()

        # 4. purchase_orders
        session.execute(
            select(PurchaseOrder.id)
            .join(PurchaseOrderItem, PurchaseOrderItem.purchase_order_id == PurchaseOrder.id)
            .where(
                PurchaseOrderItem.product_id == product_id,
                PurchaseOrder.order_status.in_(OPEN_PO_STATUSES),
            )
            .order_by(PurchaseOrder.id)
            .with_for_update()
        ).all()

        # 5. purchase_order_items
        open_po_items = session.execute(
            select(
                PurchaseOrderItem.ordered_quantity,
                PurchaseOrderItem.received_quantity,
                PurchaseOrderItem.base_uom_ordered_quantity,
                PurchaseOrderItem.base_uom_received_quantity,
            )
            .join(PurchaseOrder, PurchaseOrder.id == PurchaseOrderItem.purchase_order_id)
            .where(
                PurchaseOrderItem.product_id == product_id,
                PurchaseOrder.order_status.in_(OPEN_PO_STATUSES),
            )
            .order_by(PurchaseOrderItem.id)
            .with_for_update()
        ).all()

        # 6. inventory
        inv = session.execute(
            select(Inventory.current_quantity, Inventory.reserved_quantity)
            .where(Inventory.product_id == product_id)
            .with_for_update()
        ).one_or_none()

        has_fractional_inventory = inv is not None and (
            _has_fractional_part(inv.current_quantity) or _has_fractional_part(inv.reserved_quantity)
        )

        has_fractional_open_commitments = any(
            (
                (oi.quantity - oi.fulfilled_quantity > Decimal("0") and _has_fractional_part(oi.quantity - oi.fulfilled_quantity))
                or (
                    oi.base_uom_quantity - oi.base_uom_fulfilled_quantity > Decimal("0")
                    and _has_fractional_part(oi.base_uom_quantity - oi.base_uom_fulfilled_quantity)
                )
            )
            for oi in open_order_items
        ) or any(
            (
                (
                    poi.ordered_quantity - poi.received_quantity > Decimal("0")
                    and _has_fractional_part(poi.ordered_quantity - poi.received_quantity)
                )
                or (
                    poi.base_uom_ordered_quantity - poi.base_uom_received_quantity > Decimal("0")
                    and _has_fractional_part(poi.base_uom_ordered_quantity - poi.base_uom_received_quantity)
                )
            )
            for poi in open_po_items
        )

        return has_fractional_inventory, has_fractional_open_commitments


m09_inventory_initializer = M09InventoryInitializer()
m09_fractional_policy_checker = M09FractionalPolicyChecker()
