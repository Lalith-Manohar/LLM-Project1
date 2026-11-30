"""Order and fulfillment ORM models (M05, DDR-05) aligned with Schema v2.9."""

from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    Enum,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import (
    DATETIME6,
    FULFILLMENT_STATUS_VALUES,
    ORDER_DEMAND_TYPE_VALUES,
    ORDER_STATUS_VALUES,
    UNSIGNED_BIGINT,
    Base,
    ProvenanceMixin,
)


class Order(ProvenanceMixin, Base):
    """Customer sales order header (M05)."""

    __tablename__ = "orders"
    __table_args__ = (
        UniqueConstraint("order_number", name="uq_orders_number"),
        UniqueConstraint("id", "customer_id", name="uq_orders_id_cust"),
        CheckConstraint("subtotal >= 0.00", name="chk_orders_subtotal"),
        CheckConstraint(
            "(order_status IN ('draft', 'pending') AND confirmed_at IS NULL "
            "AND cancelled_at IS NULL AND inventory_deducted = FALSE) OR "
            "(order_status = 'confirmed' AND confirmed_at IS NOT NULL "
            "AND cancelled_at IS NULL AND inventory_deducted = FALSE) OR "
            "(order_status IN ('partially_fulfilled', 'fulfilled') AND confirmed_at IS NOT NULL "
            "AND cancelled_at IS NULL AND inventory_deducted = TRUE) OR "
            "(order_status = 'cancelled' AND cancelled_at IS NOT NULL)",
            name="chk_orders_lifecycle_dates",
        ),
        Index("idx_orders_status_date", "order_status", "created_at"),
        Index(
            "idx_orders_demand_timing",
            "order_status",
            "order_demand_type",
            "requested_delivery_date",
            "created_at",
        ),
        Index("idx_orders_customer", "customer_id"),
        {"mysql_engine": "InnoDB", "mysql_charset": "utf8mb4", "mysql_collate": "utf8mb4_unicode_ci"},
    )

    id: Mapped[int] = mapped_column(UNSIGNED_BIGINT, primary_key=True, autoincrement=True)
    order_number: Mapped[str] = mapped_column(String(64), nullable=False)
    customer_id: Mapped[int] = mapped_column(
        UNSIGNED_BIGINT,
        ForeignKey("customers.id", name="fk_orders_customer", ondelete="RESTRICT"),
        nullable=False,
    )
    order_status: Mapped[str] = mapped_column(
        Enum(*ORDER_STATUS_VALUES, name="order_status_enum", native_enum=True),
        nullable=False,
        server_default=text("'draft'"),
        default="draft",
    )
    order_demand_type: Mapped[str] = mapped_column(
        Enum(*ORDER_DEMAND_TYPE_VALUES, name="order_demand_type_enum", native_enum=True),
        nullable=False,
        server_default=text("'recurring_replenishment'"),
        default="recurring_replenishment",
    )
    requested_delivery_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    is_censored_demand: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=text("0"), default=False
    )
    inventory_deducted: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=text("0"), default=False
    )
    currency_code: Mapped[str] = mapped_column(
        String(3), nullable=False, server_default=text("'INR'"), default="INR"
    )
    subtotal: Mapped[Decimal] = mapped_column(
        Numeric(12, 2, asdecimal=True),
        nullable=False,
        server_default=text("0.00"),
        default=Decimal("0.00"),
    )
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=False), nullable=True)
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=False), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=False), nullable=False, server_default=text("CURRENT_TIMESTAMP")
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=False),
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP"),
    )


class OrderItem(Base):
    """Order line item with frozen UoM conversion and cumulative fulfilment tracking."""

    __tablename__ = "order_items"
    __table_args__ = (
        UniqueConstraint("order_id", "id", name="uq_oi_order_item"),
        UniqueConstraint("order_id", "id", "product_id", name="uq_oi_order_item_prod"),
        CheckConstraint("quantity > 0.0000", name="chk_oi_qty"),
        CheckConstraint("fulfilled_quantity >= 0.0000 AND fulfilled_quantity <= quantity", name="chk_oi_fulfilled"),
        CheckConstraint("base_uom_conversion_factor > 0.000000", name="chk_oi_uom_factor"),
        CheckConstraint("base_uom_quantity > 0.0000", name="chk_oi_base_qty"),
        CheckConstraint(
            "base_uom_fulfilled_quantity >= 0.0000 AND base_uom_fulfilled_quantity <= base_uom_quantity",
            name="chk_oi_base_fulfilled",
        ),
        CheckConstraint(
            "(fulfilled_quantity = 0.0000) = (base_uom_fulfilled_quantity = 0.0000)",
            name="chk_oi_zero_fulfill_sync",
        ),
        CheckConstraint(
            "(fulfilled_quantity = quantity) = (base_uom_fulfilled_quantity = base_uom_quantity)",
            name="chk_oi_full_fulfill_sync",
        ),
        CheckConstraint("unit_price >= 0.00", name="chk_oi_price"),
        CheckConstraint("line_total >= 0.00", name="chk_oi_total"),
        Index("idx_oi_product", "product_id"),
        {"mysql_engine": "InnoDB", "mysql_charset": "utf8mb4", "mysql_collate": "utf8mb4_unicode_ci"},
    )

    id: Mapped[int] = mapped_column(UNSIGNED_BIGINT, primary_key=True, autoincrement=True)
    order_id: Mapped[int] = mapped_column(
        UNSIGNED_BIGINT,
        ForeignKey("orders.id", name="fk_order_items_order", ondelete="RESTRICT"),
        nullable=False,
    )
    product_id: Mapped[int] = mapped_column(
        UNSIGNED_BIGINT,
        ForeignKey("products.id", name="fk_order_items_product", ondelete="RESTRICT"),
        nullable=False,
    )
    uom_code: Mapped[str] = mapped_column(
        String(32), nullable=False, server_default=text("'unit'"), default="unit"
    )
    quantity: Mapped[Decimal] = mapped_column(Numeric(14, 4, asdecimal=True), nullable=False)
    fulfilled_quantity: Mapped[Decimal] = mapped_column(
        Numeric(14, 4, asdecimal=True), nullable=False, server_default=text("0.0000"), default=Decimal("0.0000")
    )
    base_uom_conversion_factor: Mapped[Decimal] = mapped_column(
        Numeric(12, 6, asdecimal=True), nullable=False, server_default=text("1.000000"), default=Decimal("1.000000")
    )
    base_uom_quantity: Mapped[Decimal] = mapped_column(Numeric(14, 4, asdecimal=True), nullable=False)
    base_uom_fulfilled_quantity: Mapped[Decimal] = mapped_column(
        Numeric(14, 4, asdecimal=True), nullable=False, server_default=text("0.0000"), default=Decimal("0.0000")
    )
    unit_price: Mapped[Decimal] = mapped_column(Numeric(10, 2, asdecimal=True), nullable=False)
    line_total: Mapped[Decimal] = mapped_column(Numeric(12, 2, asdecimal=True), nullable=False)


class OrderFulfillment(ProvenanceMixin, Base):
    """Idempotent partial/full order fulfilment batch header (DDR-05)."""

    __tablename__ = "order_fulfillments"
    __table_args__ = (
        UniqueConstraint("fulfillment_number", name="uq_fulfillments_number"),
        UniqueConstraint("idempotency_key", name="uq_fulfillments_idempotency"),
        UniqueConstraint("order_id", "id", name="uq_of_order_id"),
        Index("idx_fulfillments_order_time", "order_id", "fulfilled_at"),
        {"mysql_engine": "InnoDB", "mysql_charset": "utf8mb4", "mysql_collate": "utf8mb4_unicode_ci"},
    )

    id: Mapped[int] = mapped_column(UNSIGNED_BIGINT, primary_key=True, autoincrement=True)
    order_id: Mapped[int] = mapped_column(
        UNSIGNED_BIGINT,
        ForeignKey("orders.id", name="fk_fulfillments_order", ondelete="RESTRICT"),
        nullable=False,
    )
    fulfillment_number: Mapped[str] = mapped_column(String(64), nullable=False)
    idempotency_key: Mapped[str] = mapped_column(String(128), nullable=False)
    fulfillment_status: Mapped[str] = mapped_column(
        Enum(*FULFILLMENT_STATUS_VALUES, name="fulfillment_status_enum", native_enum=True),
        nullable=False,
        server_default=text("'completed'"),
        default="completed",
    )
    notes: Mapped[str | None] = mapped_column(String(255), nullable=True)
    fulfilled_at: Mapped[datetime] = mapped_column(
        DATETIME6, nullable=False, server_default=text("CURRENT_TIMESTAMP(6)")
    )


class OrderFulfillmentItem(Base):
    """Line-level batch quantities fulfilled per order_fulfillments header."""

    __tablename__ = "order_fulfillment_items"
    __table_args__ = (
        UniqueConstraint("order_fulfillment_id", "order_item_id", name="uq_ofi_batch_item"),
        UniqueConstraint(
            "order_id", "order_fulfillment_id", "order_item_id", "id", name="uq_ofi_ship_link"
        ),
        ForeignKeyConstraint(
            ["order_id", "order_fulfillment_id"],
            ["order_fulfillments.order_id", "order_fulfillments.id"],
            name="fk_ofi_fulfill_order",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["order_id", "order_item_id"],
            ["order_items.order_id", "order_items.id"],
            name="fk_ofi_item_order",
            ondelete="RESTRICT",
        ),
        CheckConstraint("quantity_fulfilled > 0.0000", name="chk_ofi_qty"),
        CheckConstraint("base_uom_quantity_fulfilled > 0.0000", name="chk_ofi_base_qty"),
        Index("idx_ofi_order_item", "order_item_id"),
        {"mysql_engine": "InnoDB", "mysql_charset": "utf8mb4", "mysql_collate": "utf8mb4_unicode_ci"},
    )

    id: Mapped[int] = mapped_column(UNSIGNED_BIGINT, primary_key=True, autoincrement=True)
    order_id: Mapped[int] = mapped_column(
        UNSIGNED_BIGINT,
        ForeignKey("orders.id", name="fk_ofi_order", ondelete="RESTRICT"),
        nullable=False,
    )
    order_fulfillment_id: Mapped[int] = mapped_column(UNSIGNED_BIGINT, nullable=False)
    order_item_id: Mapped[int] = mapped_column(UNSIGNED_BIGINT, nullable=False)
    quantity_fulfilled: Mapped[Decimal] = mapped_column(Numeric(14, 4, asdecimal=True), nullable=False)
    base_uom_quantity_fulfilled: Mapped[Decimal] = mapped_column(
        Numeric(14, 4, asdecimal=True), nullable=False
    )
