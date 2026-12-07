"""Foundation ORM model registry for SQLAlchemy and Alembic metadata discovery.

Imports all table models across catalog, inventory, orders, shipping, finance, ML,
monitoring, and audit so Alembic migrations (`0001` -> `0008_demo_users`) see the full schema.
"""

from app.db.base import Base
from app.models.audit import AuditLog, AuditOutbox
from app.models.category import Category
from app.models.customer import Customer
from app.models.demand import DailyDemandObservation, DemandQuarantine
from app.models.demo_user import DemoUser
from app.models.finance import CreditNote, Invoice, InvoiceItem, Payment, Refund
from app.models.forecasting import Forecast, ModelRun
from app.models.idempotency_record import IdempotencyRecord
from app.models.inventory import Inventory
from app.models.inventory_movement import InventoryMovement
from app.models.lifecycle import ProductLifecycleSnapshot, ProductLifecycleState
from app.models.monitoring import Alert, AnomalyEvent
from app.models.operational_setting import OperationalSetting
from app.models.order import Order, OrderFulfillment, OrderFulfillmentItem, OrderItem
from app.models.product import Product
from app.models.purchase_order import (
    PurchaseOrder,
    PurchaseOrderApproval,
    PurchaseOrderItem,
    PurchaseOrderReceipt,
    PurchaseOrderReceiptItem,
)
from app.models.returns import DemandAdjustment, Return, ReturnItem
from app.models.shipping import PackingSlip, Shipment, ShipmentEvent, ShipmentItem
from app.models.supplier import Supplier
from app.models.supplier_product import SupplierProduct
from app.models.transaction import Transaction, TransactionItem
from app.models.uom_conversion import UomConversion

__all__ = [
    "Alert",
    "AnomalyEvent",
    "AuditLog",
    "AuditOutbox",
    "Base",
    "Category",
    "CreditNote",
    "Customer",
    "DailyDemandObservation",
    "DemandAdjustment",
    "DemandQuarantine",
    "DemoUser",
    "Forecast",
    "IdempotencyRecord",
    "Inventory",
    "InventoryMovement",
    "Invoice",
    "InvoiceItem",
    "ModelRun",
    "OperationalSetting",
    "Order",
    "OrderFulfillment",
    "OrderFulfillmentItem",
    "OrderItem",
    "PackingSlip",
    "Payment",
    "Product",
    "ProductLifecycleSnapshot",
    "ProductLifecycleState",
    "PurchaseOrder",
    "PurchaseOrderApproval",
    "PurchaseOrderItem",
    "PurchaseOrderReceipt",
    "PurchaseOrderReceiptItem",
    "Refund",
    "Return",
    "ReturnItem",
    "Shipment",
    "ShipmentEvent",
    "ShipmentItem",
    "Supplier",
    "SupplierProduct",
    "Transaction",
    "TransactionItem",
    "UomConversion",
]
