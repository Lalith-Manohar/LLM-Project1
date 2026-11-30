"""Realized commercial sales ORM models (M04) aligned with Schema v2.9."""

from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    Enum,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Numeric,
    String,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import (
    SOURCE_ORIGIN_VALUES,
    TRANSACTION_STATUS_VALUES,
    TRANSACTION_TYPE_VALUES,
    UNSIGNED_BIGINT,
    Base,
    ProvenanceMixin,
)


class Transaction(ProvenanceMixin, Base):
    """Realized commercial sale header (UCI historical vs operational)."""

    __tablename__ = "transactions"
    __table_args__ = (
        UniqueConstraint("id", "order_id", name="uq_trans_id_order"),
        ForeignKeyConstraint(
            ["order_id", "order_fulfillment_id"],
            ["order_fulfillments.order_id", "order_fulfillments.id"],
            name="fk_trans_fulfill_order",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["order_id", "customer_id"],
            ["orders.id", "orders.customer_id"],
            name="fk_trans_order_cust",
            ondelete="RESTRICT",
        ),
        CheckConstraint(
            "order_fulfillment_id IS NULL OR order_id IS NOT NULL",
            name="chk_trans_fulfill_needs_order",
        ),
        CheckConstraint(
            "order_id IS NULL OR customer_id IS NOT NULL",
            name="chk_trans_order_requires_cust",
        ),
        CheckConstraint("tax_rate >= 0.00", name="chk_trans_tax_rate"),
        Index("idx_trans_invoice", "invoice_number"),
        Index("idx_trans_date_origin", "transaction_date", "source_origin", "transaction_type"),
        Index("idx_trans_fulfillment", "order_fulfillment_id"),
        Index("idx_trans_country", "country"),
        Index("idx_trans_customer", "customer_id"),
        {"mysql_engine": "InnoDB", "mysql_charset": "utf8mb4", "mysql_collate": "utf8mb4_unicode_ci"},
    )

    id: Mapped[int] = mapped_column(UNSIGNED_BIGINT, primary_key=True, autoincrement=True)
    invoice_number: Mapped[str] = mapped_column(String(64), nullable=False)
    order_id: Mapped[int | None] = mapped_column(
        UNSIGNED_BIGINT,
        ForeignKey("orders.id", name="fk_trans_order", ondelete="RESTRICT"),
        nullable=True,
    )
    order_fulfillment_id: Mapped[int | None] = mapped_column(UNSIGNED_BIGINT, nullable=True)
    customer_id: Mapped[int | None] = mapped_column(
        UNSIGNED_BIGINT,
        ForeignKey("customers.id", name="fk_trans_customer", ondelete="RESTRICT"),
        nullable=True,
    )
    uci_customer_ref: Mapped[str | None] = mapped_column(String(64), nullable=True)
    transaction_date: Mapped[datetime] = mapped_column(DateTime(timezone=False), nullable=False)
    country: Mapped[str] = mapped_column(
        String(100), nullable=False, server_default=text("'India'"), default="India"
    )
    transaction_type: Mapped[str] = mapped_column(
        Enum(*TRANSACTION_TYPE_VALUES, name="transaction_type_enum", native_enum=True),
        nullable=False,
        server_default=text("'standard'"),
        default="standard",
    )
    source_origin: Mapped[str] = mapped_column(
        Enum(*SOURCE_ORIGIN_VALUES, name="source_origin_enum", native_enum=True),
        nullable=False,
        server_default=text("'operational'"),
        default="operational",
    )
    currency_code: Mapped[str] = mapped_column(
        String(3), nullable=False, server_default=text("'INR'"), default="INR"
    )
    tax_rate: Mapped[Decimal] = mapped_column(
        Numeric(5, 2, asdecimal=True), nullable=False, server_default=text("0.00"), default=Decimal("0.00")
    )
    tax_amount: Mapped[Decimal] = mapped_column(
        Numeric(12, 2, asdecimal=True), nullable=False, server_default=text("0.00"), default=Decimal("0.00")
    )
    total_amount: Mapped[Decimal] = mapped_column(Numeric(12, 2, asdecimal=True), nullable=False)
    status: Mapped[str] = mapped_column(
        Enum(*TRANSACTION_STATUS_VALUES, name="transaction_status_enum", native_enum=True),
        nullable=False,
        server_default=text("'completed'"),
        default="completed",
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=False), nullable=False, server_default=text("CURRENT_TIMESTAMP")
    )


class TransactionItem(Base):
    """Immutable realized sale line item with UoM conversion snapshot."""

    __tablename__ = "transaction_items"
    __table_args__ = (
        ForeignKeyConstraint(
            ["transaction_id", "order_id"],
            ["transactions.id", "transactions.order_id"],
            name="fk_ti_trans_order",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["order_id", "order_item_id", "product_id"],
            ["order_items.order_id", "order_items.id", "order_items.product_id"],
            name="fk_ti_oi_order_prod",
            ondelete="RESTRICT",
        ),
        CheckConstraint("order_item_id IS NULL OR order_id IS NOT NULL", name="chk_ti_oi_needs_order"),
        CheckConstraint("quantity <> 0.0000", name="chk_ti_qty_nonzero"),
        CheckConstraint("base_uom_conversion_factor > 0.000000", name="chk_ti_uom_factor"),
        CheckConstraint("base_uom_quantity <> 0.0000", name="chk_ti_base_nonzero"),
        CheckConstraint("(quantity > 0.0000) = (base_uom_quantity > 0.0000)", name="chk_ti_sign_match"),
        Index("idx_ti_product", "product_id"),
        {"mysql_engine": "InnoDB", "mysql_charset": "utf8mb4", "mysql_collate": "utf8mb4_unicode_ci"},
    )

    id: Mapped[int] = mapped_column(UNSIGNED_BIGINT, primary_key=True, autoincrement=True)
    transaction_id: Mapped[int] = mapped_column(
        UNSIGNED_BIGINT,
        ForeignKey("transactions.id", name="fk_ti_transaction", ondelete="RESTRICT"),
        nullable=False,
    )
    order_id: Mapped[int | None] = mapped_column(UNSIGNED_BIGINT, nullable=True)
    order_item_id: Mapped[int | None] = mapped_column(UNSIGNED_BIGINT, nullable=True)
    product_id: Mapped[int] = mapped_column(
        UNSIGNED_BIGINT,
        ForeignKey("products.id", name="fk_ti_product", ondelete="RESTRICT"),
        nullable=False,
    )
    uom_code: Mapped[str] = mapped_column(
        String(32), nullable=False, server_default=text("'unit'"), default="unit"
    )
    quantity: Mapped[Decimal] = mapped_column(Numeric(14, 4, asdecimal=True), nullable=False)
    base_uom_conversion_factor: Mapped[Decimal] = mapped_column(
        Numeric(12, 6, asdecimal=True), nullable=False, server_default=text("1.000000"), default=Decimal("1.000000")
    )
    base_uom_quantity: Mapped[Decimal] = mapped_column(Numeric(14, 4, asdecimal=True), nullable=False)
    unit_price: Mapped[Decimal] = mapped_column(Numeric(10, 2, asdecimal=True), nullable=False)
    line_total: Mapped[Decimal] = mapped_column(Numeric(12, 2, asdecimal=True), nullable=False)
