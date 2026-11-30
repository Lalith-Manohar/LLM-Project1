"""Billing & Finance ORM models (M17, DDR-04) aligned with Schema v2.9."""

from datetime import date, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    JSON,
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
    INVOICE_PAYMENT_STATUS_VALUES,
    PAYMENT_METHOD_VALUES,
    REFUND_STATUS_VALUES,
    UNSIGNED_BIGINT,
    Base,
    ProvenanceMixin,
)


class Invoice(ProvenanceMixin, Base):
    """Immutable INR customer invoice header (M17, DDR-04)."""

    __tablename__ = "invoices"
    __table_args__ = (
        UniqueConstraint("invoice_number", name="uq_invoices_number"),
        UniqueConstraint("idempotency_key", name="uq_invoices_idempotency"),
        UniqueConstraint("order_fulfillment_id", name="uq_inv_fulfillment"),
        UniqueConstraint("id", "order_id", name="uq_inv_id_order"),
        ForeignKeyConstraint(
            ["order_id", "order_fulfillment_id"],
            ["order_fulfillments.order_id", "order_fulfillments.id"],
            name="fk_inv_fulfill_order",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["order_id", "customer_id"],
            ["orders.id", "orders.customer_id"],
            name="fk_inv_order_cust",
            ondelete="RESTRICT",
        ),
        CheckConstraint("order_fulfillment_id IS NULL OR order_id IS NOT NULL", name="chk_inv_fulfill_needs_order"),
        CheckConstraint("subtotal >= 0.00", name="chk_inv_subtotal"),
        CheckConstraint("tax_rate >= 0.00 AND tax_rate <= 100.00", name="chk_inv_tax_rate"),
        CheckConstraint("tax_amount >= 0.00", name="chk_inv_tax_amt"),
        CheckConstraint("grand_total >= 0.00", name="chk_inv_grand"),
        CheckConstraint("grand_total = subtotal + tax_amount", name="chk_inv_grand_eq"),
        CheckConstraint("amount_paid >= 0.00 AND amount_paid <= grand_total", name="chk_inv_paid"),
        Index("idx_invoices_customer_date", "customer_id", "invoice_date"),
        Index("idx_invoices_status", "payment_status", "invoice_date"),
        {"mysql_engine": "InnoDB", "mysql_charset": "utf8mb4", "mysql_collate": "utf8mb4_unicode_ci"},
    )

    id: Mapped[int] = mapped_column(UNSIGNED_BIGINT, primary_key=True, autoincrement=True)
    invoice_number: Mapped[str] = mapped_column(String(64), nullable=False)
    idempotency_key: Mapped[str | None] = mapped_column(String(128), nullable=True)
    order_id: Mapped[int | None] = mapped_column(
        UNSIGNED_BIGINT, ForeignKey("orders.id", name="fk_inv_order", ondelete="RESTRICT"), nullable=True
    )
    order_fulfillment_id: Mapped[int | None] = mapped_column(UNSIGNED_BIGINT, nullable=True)
    customer_id: Mapped[int] = mapped_column(
        UNSIGNED_BIGINT, ForeignKey("customers.id", name="fk_inv_customer", ondelete="RESTRICT"), nullable=False
    )
    billing_snapshot: Mapped[Any] = mapped_column(JSON, nullable=False)
    currency_code: Mapped[str] = mapped_column(
        String(3), nullable=False, server_default=text("'INR'"), default="INR"
    )
    invoice_date: Mapped[date] = mapped_column(Date, nullable=False)
    subtotal: Mapped[Decimal] = mapped_column(Numeric(12, 2, asdecimal=True), nullable=False)
    tax_rate: Mapped[Decimal] = mapped_column(Numeric(5, 2, asdecimal=True), nullable=False)
    tax_amount: Mapped[Decimal] = mapped_column(Numeric(12, 2, asdecimal=True), nullable=False)
    grand_total: Mapped[Decimal] = mapped_column(Numeric(12, 2, asdecimal=True), nullable=False)
    amount_paid: Mapped[Decimal] = mapped_column(
        Numeric(12, 2, asdecimal=True), nullable=False, server_default=text("0.00"), default=Decimal("0.00")
    )
    payment_status: Mapped[str] = mapped_column(
        Enum(*INVOICE_PAYMENT_STATUS_VALUES, name="invoice_payment_status_enum", native_enum=True),
        nullable=False,
        server_default=text("'unpaid'"),
        default="unpaid",
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=False), nullable=False, server_default=text("CURRENT_TIMESTAMP")
    )


class InvoiceItem(Base):
    """Immutable billed invoice line item."""

    __tablename__ = "invoice_items"
    __table_args__ = (
        ForeignKeyConstraint(
            ["invoice_id", "order_id"],
            ["invoices.id", "invoices.order_id"],
            name="fk_ii_inv_order",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["order_id", "order_item_id", "product_id"],
            ["order_items.order_id", "order_items.id", "order_items.product_id"],
            name="fk_ii_oi_order_prod",
            ondelete="RESTRICT",
        ),
        CheckConstraint("order_item_id IS NULL OR order_id IS NOT NULL", name="chk_ii_oi_needs_order"),
        CheckConstraint("quantity > 0.0000", name="chk_ii_qty"),
        CheckConstraint("base_uom_conversion_factor > 0.000000", name="chk_ii_uom_factor"),
        CheckConstraint("base_uom_quantity > 0.0000", name="chk_ii_base_qty"),
        CheckConstraint("unit_price >= 0.00", name="chk_ii_price"),
        CheckConstraint("line_total >= 0.00", name="chk_ii_total"),
        Index("idx_ii_product", "product_id"),
        {"mysql_engine": "InnoDB", "mysql_charset": "utf8mb4", "mysql_collate": "utf8mb4_unicode_ci"},
    )

    id: Mapped[int] = mapped_column(UNSIGNED_BIGINT, primary_key=True, autoincrement=True)
    invoice_id: Mapped[int] = mapped_column(
        UNSIGNED_BIGINT, ForeignKey("invoices.id", name="fk_ii_invoice", ondelete="RESTRICT"), nullable=False
    )
    order_id: Mapped[int | None] = mapped_column(UNSIGNED_BIGINT, nullable=True)
    order_item_id: Mapped[int | None] = mapped_column(UNSIGNED_BIGINT, nullable=True)
    product_id: Mapped[int] = mapped_column(
        UNSIGNED_BIGINT, ForeignKey("products.id", name="fk_ii_product", ondelete="RESTRICT"), nullable=False
    )
    description: Mapped[str] = mapped_column(String(255), nullable=False)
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


class Payment(ProvenanceMixin, Base):
    """Manual payment collection record (M17)."""

    __tablename__ = "payments"
    __table_args__ = (
        UniqueConstraint("idempotency_key", name="uq_pay_idempotency"),
        CheckConstraint("amount > 0.00", name="chk_pay_amount"),
        Index("idx_payments_invoice_date", "invoice_id", "payment_date"),
        {"mysql_engine": "InnoDB", "mysql_charset": "utf8mb4", "mysql_collate": "utf8mb4_unicode_ci"},
    )

    id: Mapped[int] = mapped_column(UNSIGNED_BIGINT, primary_key=True, autoincrement=True)
    invoice_id: Mapped[int] = mapped_column(
        UNSIGNED_BIGINT, ForeignKey("invoices.id", name="fk_pay_invoice", ondelete="RESTRICT"), nullable=False
    )
    idempotency_key: Mapped[str | None] = mapped_column(String(128), nullable=True)
    payment_reference: Mapped[str | None] = mapped_column(String(100), nullable=True)
    currency_code: Mapped[str] = mapped_column(
        String(3), nullable=False, server_default=text("'INR'"), default="INR"
    )
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2, asdecimal=True), nullable=False)
    payment_method: Mapped[str] = mapped_column(
        Enum(*PAYMENT_METHOD_VALUES, name="payment_method_enum", native_enum=True), nullable=False
    )
    payment_date: Mapped[date] = mapped_column(Date, nullable=False)
    notes: Mapped[str | None] = mapped_column(String(255), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=False), nullable=False, server_default=text("CURRENT_TIMESTAMP")
    )


class CreditNote(ProvenanceMixin, Base):
    """Immutable credit note reducing net recognized value on parent invoice."""

    __tablename__ = "credit_notes"
    __table_args__ = (
        UniqueConstraint("credit_note_number", name="uq_cn_number"),
        UniqueConstraint("idempotency_key", name="uq_cn_idempotency"),
        UniqueConstraint("id", "invoice_id", name="uq_cn_id_inv"),
        ForeignKeyConstraint(
            ["return_id", "invoice_id"],
            ["returns.id", "returns.invoice_id"],
            name="fk_cn_ret_inv",
            ondelete="RESTRICT",
        ),
        CheckConstraint("amount > 0.00", name="chk_cn_amount"),
        CheckConstraint("TRIM(reason) <> ''", name="chk_cn_reason_nonblank"),
        Index("idx_cn_invoice", "invoice_id"),
        {"mysql_engine": "InnoDB", "mysql_charset": "utf8mb4", "mysql_collate": "utf8mb4_unicode_ci"},
    )

    id: Mapped[int] = mapped_column(UNSIGNED_BIGINT, primary_key=True, autoincrement=True)
    credit_note_number: Mapped[str] = mapped_column(String(64), nullable=False)
    idempotency_key: Mapped[str | None] = mapped_column(String(128), nullable=True)
    invoice_id: Mapped[int] = mapped_column(
        UNSIGNED_BIGINT, ForeignKey("invoices.id", name="fk_cn_invoice", ondelete="RESTRICT"), nullable=False
    )
    return_id: Mapped[int | None] = mapped_column(
        UNSIGNED_BIGINT, ForeignKey("returns.id", name="fk_cn_return", ondelete="RESTRICT"), nullable=True
    )
    currency_code: Mapped[str] = mapped_column(
        String(3), nullable=False, server_default=text("'INR'"), default="INR"
    )
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2, asdecimal=True), nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=False), nullable=False, server_default=text("CURRENT_TIMESTAMP")
    )


class Refund(ProvenanceMixin, Base):
    """Customer cash/bank refund disbursement ledger (M17, DDR-04)."""

    __tablename__ = "refunds"
    __table_args__ = (
        UniqueConstraint("refund_number", name="uq_refunds_number"),
        UniqueConstraint("idempotency_key", name="uq_refunds_idempotency"),
        ForeignKeyConstraint(
            ["credit_note_id", "invoice_id"],
            ["credit_notes.id", "credit_notes.invoice_id"],
            name="fk_ref_cn_inv",
            ondelete="RESTRICT",
        ),
        CheckConstraint("amount > 0.00", name="chk_ref_amount"),
        CheckConstraint(
            "(refund_status IN ('pending', 'reconciliation_required') AND refunded_at IS NULL AND cancelled_at IS NULL) OR "
            "(refund_status = 'completed' AND refunded_at IS NOT NULL AND cancelled_at IS NULL) OR "
            "(refund_status = 'cancelled' AND refunded_at IS NULL AND cancelled_at IS NOT NULL)",
            name="chk_ref_state_timestamps",
        ),
        Index("idx_refunds_invoice_status", "invoice_id", "refund_status", "created_at"),
        Index("idx_refunds_cn_status", "credit_note_id", "refund_status", "created_at"),
        Index("idx_refunds_payout_batch", "payout_batch_ref"),
        {"mysql_engine": "InnoDB", "mysql_charset": "utf8mb4", "mysql_collate": "utf8mb4_unicode_ci"},
    )

    id: Mapped[int] = mapped_column(UNSIGNED_BIGINT, primary_key=True, autoincrement=True)
    refund_number: Mapped[str] = mapped_column(String(64), nullable=False)
    idempotency_key: Mapped[str] = mapped_column(String(128), nullable=False)
    payout_batch_ref: Mapped[str | None] = mapped_column(String(64), nullable=True)
    invoice_id: Mapped[int] = mapped_column(
        UNSIGNED_BIGINT, ForeignKey("invoices.id", name="fk_ref_invoice", ondelete="RESTRICT"), nullable=False
    )
    credit_note_id: Mapped[int] = mapped_column(
        UNSIGNED_BIGINT,
        ForeignKey("credit_notes.id", name="fk_ref_credit_note", ondelete="RESTRICT"),
        nullable=False,
    )
    currency_code: Mapped[str] = mapped_column(
        String(3), nullable=False, server_default=text("'INR'"), default="INR"
    )
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2, asdecimal=True), nullable=False)
    refund_method: Mapped[str] = mapped_column(
        Enum(*PAYMENT_METHOD_VALUES, name="payment_method_enum", native_enum=True), nullable=False
    )
    refund_reference: Mapped[str | None] = mapped_column(String(100), nullable=True)
    refund_status: Mapped[str] = mapped_column(
        Enum(*REFUND_STATUS_VALUES, name="refund_status_enum", native_enum=True),
        nullable=False,
        server_default=text("'pending'"),
        default="pending",
    )
    notes: Mapped[str | None] = mapped_column(String(255), nullable=True)
    refunded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=False), nullable=True)
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=False), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=False), nullable=False, server_default=text("CURRENT_TIMESTAMP")
    )
