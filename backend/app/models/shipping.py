"""Shipping & Delivery ORM models (M18, DDR-05) aligned with Schema v2.9."""

from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    Enum,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import (
    DATETIME6,
    SHIPPING_STATUS_VALUES,
    UNSIGNED_BIGINT,
    Base,
    ProvenanceMixin,
)


class Shipment(ProvenanceMixin, Base):
    """Outbound shipment header supporting 1:N split shipments (M18, DDR-05)."""

    __tablename__ = "shipments"
    __table_args__ = (
        UniqueConstraint("shipment_number", name="uq_shipments_number"),
        UniqueConstraint("order_id", "id", name="uq_ship_order_id"),
        ForeignKeyConstraint(
            ["order_id", "order_fulfillment_id"],
            ["order_fulfillments.order_id", "order_fulfillments.id"],
            name="fk_ship_fulfill_order",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["invoice_id", "order_id"],
            ["invoices.id", "invoices.order_id"],
            name="fk_ship_inv_order",
            ondelete="RESTRICT",
        ),
        Index("idx_shipments_order_status", "order_id", "shipping_status"),
        Index("idx_shipments_fulfillment", "order_fulfillment_id"),
        {"mysql_engine": "InnoDB", "mysql_charset": "utf8mb4", "mysql_collate": "utf8mb4_unicode_ci"},
    )

    id: Mapped[int] = mapped_column(UNSIGNED_BIGINT, primary_key=True, autoincrement=True)
    shipment_number: Mapped[str] = mapped_column(String(64), nullable=False)
    order_id: Mapped[int] = mapped_column(
        UNSIGNED_BIGINT, ForeignKey("orders.id", name="fk_ship_order", ondelete="RESTRICT"), nullable=False
    )
    order_fulfillment_id: Mapped[int | None] = mapped_column(UNSIGNED_BIGINT, nullable=True)
    invoice_id: Mapped[int | None] = mapped_column(UNSIGNED_BIGINT, nullable=True)
    shipping_address: Mapped[str] = mapped_column(Text, nullable=False)
    delivery_method: Mapped[str] = mapped_column(
        String(50), nullable=False, server_default=text("'Standard Delivery'"), default="Standard Delivery"
    )
    shipping_status: Mapped[str] = mapped_column(
        Enum(*SHIPPING_STATUS_VALUES, name="shipping_status_enum", native_enum=True),
        nullable=False,
        server_default=text("'pending'"),
        default="pending",
    )
    internal_tracking_ref: Mapped[str | None] = mapped_column(String(100), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=False), nullable=False, server_default=text("CURRENT_TIMESTAMP")
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=False),
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP"),
    )


class ShipmentItem(Base):
    """Parcel line-item quantities enforcing same-order, batch, and order-line consistency."""

    __tablename__ = "shipment_items"
    __table_args__ = (
        UniqueConstraint("shipment_id", "order_item_id", name="uq_ship_item_line"),
        ForeignKeyConstraint(
            ["order_id", "shipment_id"],
            ["shipments.order_id", "shipments.id"],
            name="fk_si_ship_order",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["order_id", "order_item_id"],
            ["order_items.order_id", "order_items.id"],
            name="fk_si_oi",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["order_id", "order_fulfillment_id", "order_item_id", "order_fulfillment_item_id"],
            [
                "order_fulfillment_items.order_id",
                "order_fulfillment_items.order_fulfillment_id",
                "order_fulfillment_items.order_item_id",
                "order_fulfillment_items.id",
            ],
            name="fk_si_ofi",
            ondelete="RESTRICT",
        ),
        CheckConstraint(
            "(order_fulfillment_item_id IS NULL) = (order_fulfillment_id IS NULL)",
            name="chk_si_ofi_pair",
        ),
        CheckConstraint("quantity > 0.0000", name="chk_si_qty"),
        CheckConstraint("base_uom_quantity > 0.0000", name="chk_si_base_qty"),
        Index("idx_si_order_item", "order_item_id"),
        Index("idx_si_ofi", "order_fulfillment_item_id"),
        {"mysql_engine": "InnoDB", "mysql_charset": "utf8mb4", "mysql_collate": "utf8mb4_unicode_ci"},
    )

    id: Mapped[int] = mapped_column(UNSIGNED_BIGINT, primary_key=True, autoincrement=True)
    order_id: Mapped[int] = mapped_column(
        UNSIGNED_BIGINT, ForeignKey("orders.id", name="fk_si_order", ondelete="RESTRICT"), nullable=False
    )
    shipment_id: Mapped[int] = mapped_column(UNSIGNED_BIGINT, nullable=False)
    order_item_id: Mapped[int] = mapped_column(UNSIGNED_BIGINT, nullable=False)
    order_fulfillment_id: Mapped[int | None] = mapped_column(UNSIGNED_BIGINT, nullable=True)
    order_fulfillment_item_id: Mapped[int | None] = mapped_column(UNSIGNED_BIGINT, nullable=True)
    quantity: Mapped[Decimal] = mapped_column(Numeric(14, 4, asdecimal=True), nullable=False)
    base_uom_quantity: Mapped[Decimal] = mapped_column(Numeric(14, 4, asdecimal=True), nullable=False)


class PackingSlip(ProvenanceMixin, Base):
    """Internal warehouse packing slip log (M18, EXCL-02)."""

    __tablename__ = "packing_slips"
    __table_args__ = (
        UniqueConstraint("slip_number", name="uq_ps_number"),
        UniqueConstraint("shipment_id", "revision_no", name="uq_ps_ship_rev"),
        CheckConstraint("revision_no >= 1", name="chk_ps_rev"),
        {"mysql_engine": "InnoDB", "mysql_charset": "utf8mb4", "mysql_collate": "utf8mb4_unicode_ci"},
    )

    id: Mapped[int] = mapped_column(UNSIGNED_BIGINT, primary_key=True, autoincrement=True)
    shipment_id: Mapped[int] = mapped_column(
        UNSIGNED_BIGINT,
        ForeignKey("shipments.id", name="fk_ps_shipment", ondelete="RESTRICT"),
        nullable=False,
    )
    slip_number: Mapped[str] = mapped_column(String(64), nullable=False)
    revision_no: Mapped[int] = mapped_column(
        Integer, nullable=False, server_default=text("1"), default=1
    )
    generated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=False), nullable=False, server_default=text("CURRENT_TIMESTAMP")
    )


class ShipmentEvent(ProvenanceMixin, Base):
    """Append-only parcel status transition log (M18)."""

    __tablename__ = "shipment_events"
    __table_args__ = (
        Index("idx_se_shipment_time", "shipment_id", "event_at"),
        {"mysql_engine": "InnoDB", "mysql_charset": "utf8mb4", "mysql_collate": "utf8mb4_unicode_ci"},
    )

    id: Mapped[int] = mapped_column(UNSIGNED_BIGINT, primary_key=True, autoincrement=True)
    shipment_id: Mapped[int] = mapped_column(
        UNSIGNED_BIGINT,
        ForeignKey("shipments.id", name="fk_se_shipment", ondelete="RESTRICT"),
        nullable=False,
    )
    status: Mapped[str] = mapped_column(
        Enum(*SHIPPING_STATUS_VALUES, name="shipping_status_enum", native_enum=True), nullable=False
    )
    notes: Mapped[str | None] = mapped_column(String(255), nullable=True)
    event_at: Mapped[datetime] = mapped_column(
        DATETIME6, nullable=False, server_default=text("CURRENT_TIMESTAMP(6)")
    )
