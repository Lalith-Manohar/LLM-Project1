"""Return intelligence (M16) and demand adjustment (M12, DDR-06) ORM models aligned with Schema v2.9."""

from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    CheckConstraint,
    Date,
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
    DATETIME6,
    DEMAND_ADJUSTMENT_REASON_VALUES,
    RETURN_CLASSIFICATION_VALUES,
    RETURN_DISPOSITION_VALUES,
    RETURN_STATUS_VALUES,
    UNSIGNED_BIGINT,
    Base,
    ProvenanceMixin,
)


class Return(ProvenanceMixin, Base):
    """Customer return (RMA) header (M16)."""

    __tablename__ = "returns"
    __table_args__ = (
        UniqueConstraint("return_number", name="uq_returns_number"),
        UniqueConstraint("idempotency_key", name="uq_returns_idempotency"),
        UniqueConstraint("id", "order_id", name="uq_ret_id_order"),
        UniqueConstraint("id", "invoice_id", name="uq_ret_id_inv"),
        ForeignKeyConstraint(
            ["sale_id", "order_id"],
            ["transactions.id", "transactions.order_id"],
            name="fk_ret_sale_order",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["invoice_id", "order_id"],
            ["invoices.id", "invoices.order_id"],
            name="fk_ret_inv_order",
            ondelete="RESTRICT",
        ),
        CheckConstraint(
            "order_id IS NOT NULL OR sale_id IS NOT NULL OR invoice_id IS NOT NULL",
            name="chk_ret_parent_present",
        ),
        CheckConstraint("total_refund_amount >= 0.00", name="chk_ret_refund_nonneg"),
        CheckConstraint(
            "(return_status = 'completed' AND completed_at IS NOT NULL) OR "
            "(return_status <> 'completed' AND completed_at IS NULL)",
            name="chk_ret_completed_state",
        ),
        Index("idx_returns_order", "order_id"),
        Index("idx_returns_status", "return_status", "created_at"),
        {"mysql_engine": "InnoDB", "mysql_charset": "utf8mb4", "mysql_collate": "utf8mb4_unicode_ci"},
    )

    id: Mapped[int] = mapped_column(UNSIGNED_BIGINT, primary_key=True, autoincrement=True)
    return_number: Mapped[str] = mapped_column(String(64), nullable=False)
    idempotency_key: Mapped[str | None] = mapped_column(String(128), nullable=True)
    order_id: Mapped[int | None] = mapped_column(
        UNSIGNED_BIGINT, ForeignKey("orders.id", name="fk_ret_order", ondelete="RESTRICT"), nullable=True
    )
    sale_id: Mapped[int | None] = mapped_column(
        UNSIGNED_BIGINT, ForeignKey("transactions.id", name="fk_ret_sale", ondelete="RESTRICT"), nullable=True
    )
    invoice_id: Mapped[int | None] = mapped_column(
        UNSIGNED_BIGINT, ForeignKey("invoices.id", name="fk_ret_invoice", ondelete="RESTRICT"), nullable=True
    )
    return_status: Mapped[str] = mapped_column(
        Enum(*RETURN_STATUS_VALUES, name="return_status_enum", native_enum=True),
        nullable=False,
        server_default=text("'requested'"),
        default="requested",
    )
    currency_code: Mapped[str] = mapped_column(
        String(3), nullable=False, server_default=text("'INR'"), default="INR"
    )
    total_refund_amount: Mapped[Decimal] = mapped_column(
        Numeric(12, 2, asdecimal=True), nullable=False, server_default=text("0.00"), default=Decimal("0.00")
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=False), nullable=False, server_default=text("CURRENT_TIMESTAMP")
    )
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=False), nullable=True)


class ReturnItem(Base):
    """Item-level return line separating classification (DDR-06) from warehouse disposition."""

    __tablename__ = "return_items"
    __table_args__ = (
        ForeignKeyConstraint(
            ["return_id", "order_id"],
            ["returns.id", "returns.order_id"],
            name="fk_ri_ret_order",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["order_id", "order_item_id", "product_id"],
            ["order_items.order_id", "order_items.id", "order_items.product_id"],
            name="fk_ri_oi_order_prod",
            ondelete="RESTRICT",
        ),
        CheckConstraint("order_item_id IS NULL OR order_id IS NOT NULL", name="chk_ri_oi_needs_order"),
        CheckConstraint("quantity > 0.0000", name="chk_ri_qty"),
        CheckConstraint("base_uom_conversion_factor > 0.000000", name="chk_ri_uom_factor"),
        CheckConstraint("base_uom_quantity > 0.0000", name="chk_ri_base_qty"),
        CheckConstraint("unit_price >= 0.00", name="chk_ri_price"),
        CheckConstraint("line_refund >= 0.00", name="chk_ri_refund"),
        CheckConstraint(
            "return_classification NOT IN ('defective', 'damaged') OR disposition = 'damaged'",
            name="chk_ri_defect_no_restock",
        ),
        CheckConstraint("TRIM(reason) <> ''", name="chk_ri_reason_nonblank"),
        Index("idx_ri_order_item", "order_item_id"),
        Index("idx_ri_product_class", "product_id", "return_classification"),
        {"mysql_engine": "InnoDB", "mysql_charset": "utf8mb4", "mysql_collate": "utf8mb4_unicode_ci"},
    )

    id: Mapped[int] = mapped_column(UNSIGNED_BIGINT, primary_key=True, autoincrement=True)
    return_id: Mapped[int] = mapped_column(
        UNSIGNED_BIGINT, ForeignKey("returns.id", name="fk_ri_return", ondelete="RESTRICT"), nullable=False
    )
    order_id: Mapped[int | None] = mapped_column(UNSIGNED_BIGINT, nullable=True)
    order_item_id: Mapped[int | None] = mapped_column(UNSIGNED_BIGINT, nullable=True)
    product_id: Mapped[int] = mapped_column(
        UNSIGNED_BIGINT, ForeignKey("products.id", name="fk_ri_product", ondelete="RESTRICT"), nullable=False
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
    line_refund: Mapped[Decimal] = mapped_column(Numeric(12, 2, asdecimal=True), nullable=False)
    return_classification: Mapped[str] = mapped_column(
        Enum(*RETURN_CLASSIFICATION_VALUES, name="return_classification_enum", native_enum=True),
        nullable=False,
    )
    disposition: Mapped[str] = mapped_column(
        Enum(*RETURN_DISPOSITION_VALUES, name="return_disposition_enum", native_enum=True), nullable=False
    )
    reason: Mapped[str] = mapped_column(String(255), nullable=False)


class DemandAdjustment(ProvenanceMixin, Base):
    """Negative demand-adjustment ledger for excess-stock returns & order cancellations (DDR-06)."""

    __tablename__ = "demand_adjustments"
    __table_args__ = (
        UniqueConstraint("adjustment_key", name="uq_da_key"),
        UniqueConstraint("return_id", "order_item_id", name="uq_da_return_item"),
        ForeignKeyConstraint(
            ["order_id", "order_item_id", "product_id"],
            ["order_items.order_id", "order_items.id", "order_items.product_id"],
            name="fk_da_oi_prod",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["return_id", "order_id"],
            ["returns.id", "returns.order_id"],
            name="fk_da_ret_order",
            ondelete="RESTRICT",
        ),
        CheckConstraint(
            "(adjustment_reason = 'excess_stock_return' AND return_id IS NOT NULL) OR "
            "(adjustment_reason <> 'excess_stock_return' AND return_id IS NULL)",
            name="chk_da_reason_return_ref",
        ),
        CheckConstraint("quantity_delta < 0.0000", name="chk_da_qty_neg"),
        CheckConstraint("base_uom_conversion_factor > 0.000000", name="chk_da_factor_pos"),
        CheckConstraint("base_uom_quantity_delta < 0.0000", name="chk_da_base_neg"),
        Index("idx_da_product_date", "product_id", "effective_date"),
        {"mysql_engine": "InnoDB", "mysql_charset": "utf8mb4", "mysql_collate": "utf8mb4_unicode_ci"},
    )

    id: Mapped[int] = mapped_column(UNSIGNED_BIGINT, primary_key=True, autoincrement=True)
    adjustment_key: Mapped[str] = mapped_column(String(128), nullable=False)
    order_id: Mapped[int] = mapped_column(UNSIGNED_BIGINT, nullable=False)
    order_item_id: Mapped[int] = mapped_column(UNSIGNED_BIGINT, nullable=False)
    return_id: Mapped[int | None] = mapped_column(UNSIGNED_BIGINT, nullable=True)
    product_id: Mapped[int] = mapped_column(UNSIGNED_BIGINT, nullable=False)
    uom_code: Mapped[str] = mapped_column(
        String(32), nullable=False, server_default=text("'unit'"), default="unit"
    )
    adjustment_reason: Mapped[str] = mapped_column(
        Enum(*DEMAND_ADJUSTMENT_REASON_VALUES, name="demand_adjustment_reason_enum", native_enum=True),
        nullable=False,
    )
    quantity_delta: Mapped[Decimal] = mapped_column(Numeric(14, 4, asdecimal=True), nullable=False)
    base_uom_conversion_factor: Mapped[Decimal] = mapped_column(
        Numeric(12, 6, asdecimal=True), nullable=False
    )
    base_uom_quantity_delta: Mapped[Decimal] = mapped_column(Numeric(14, 4, asdecimal=True), nullable=False)
    effective_date: Mapped[date] = mapped_column(Date, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DATETIME6, nullable=False, server_default=text("CURRENT_TIMESTAMP(6)")
    )
