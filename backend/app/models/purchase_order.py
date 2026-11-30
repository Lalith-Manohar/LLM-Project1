"""Procurement ORM models (M11, DDR-02, DDR-09) aligned with Schema v2.9."""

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
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import (
    ACTION_SOURCE_VALUES,
    DATETIME6,
    PO_APPROVAL_TIER_VALUES,
    PO_DECISION_EVENT_VALUES,
    PO_STATUS_VALUES,
    UNSIGNED_BIGINT,
    WORKSPACE_VALUES,
    Base,
    ProvenanceMixin,
)


class PurchaseOrder(Base):
    """Purchase Order header with DDR-09 tiered governance & split-review flags."""

    __tablename__ = "purchase_orders"
    __table_args__ = (
        UniqueConstraint("po_number", name="uq_po_number"),
        UniqueConstraint("supplier_id", "id", name="uq_po_sup_id"),
        CheckConstraint("total_cost >= 0.00", name="chk_po_total"),
        CheckConstraint("applied_tier1_limit IS NULL OR applied_tier1_limit > 0.00", name="chk_po_limit"),
        Index("idx_po_status_supplier", "order_status", "supplier_id", "order_date"),
        Index("idx_po_split_window", "supplier_id", "created_at", "order_status"),
        {"mysql_engine": "InnoDB", "mysql_charset": "utf8mb4", "mysql_collate": "utf8mb4_unicode_ci"},
    )

    id: Mapped[int] = mapped_column(UNSIGNED_BIGINT, primary_key=True, autoincrement=True)
    po_number: Mapped[str] = mapped_column(String(64), nullable=False)
    supplier_id: Mapped[int] = mapped_column(
        UNSIGNED_BIGINT,
        ForeignKey("suppliers.id", name="fk_po_supplier", ondelete="RESTRICT"),
        nullable=False,
    )
    order_status: Mapped[str] = mapped_column(
        Enum(*PO_STATUS_VALUES, name="po_status_enum", native_enum=True),
        nullable=False,
        server_default=text("'draft'"),
        default="draft",
    )
    order_date: Mapped[date] = mapped_column(Date, nullable=False)
    expected_delivery_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    currency_code: Mapped[str] = mapped_column(
        String(3), nullable=False, server_default=text("'INR'"), default="INR"
    )
    total_cost: Mapped[Decimal] = mapped_column(
        Numeric(12, 2, asdecimal=True), nullable=False, server_default=text("0.00"), default=Decimal("0.00")
    )
    approval_tier: Mapped[str | None] = mapped_column(
        Enum(*PO_APPROVAL_TIER_VALUES, name="po_approval_tier_enum", native_enum=True), nullable=True
    )
    applied_tier1_limit: Mapped[Decimal | None] = mapped_column(
        Numeric(12, 2, asdecimal=True), nullable=True
    )
    escalation_required: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=text("0"), default=False
    )
    escalation_reason: Mapped[str | None] = mapped_column(String(255), nullable=True)
    split_review_flagged: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=text("0"), default=False
    )
    created_workspace: Mapped[str | None] = mapped_column(
        Enum(*WORKSPACE_VALUES, name="selected_workspace_enum", native_enum=True), nullable=True
    )
    created_action_source: Mapped[str] = mapped_column(
        Enum(*ACTION_SOURCE_VALUES, name="action_source_enum", native_enum=True),
        nullable=False,
        server_default=text("'UI'"),
        default="UI",
    )
    created_operator_ref: Mapped[str | None] = mapped_column(String(64), nullable=True)
    reviewed_workspace: Mapped[str | None] = mapped_column(
        Enum(*WORKSPACE_VALUES, name="selected_workspace_enum", native_enum=True), nullable=True
    )
    reviewed_action_source: Mapped[str | None] = mapped_column(
        Enum(*ACTION_SOURCE_VALUES, name="action_source_enum", native_enum=True), nullable=True
    )
    reviewed_operator_ref: Mapped[str | None] = mapped_column(String(64), nullable=True)
    review_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    reviewed_at: Mapped[datetime | None] = mapped_column(DATETIME6, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=False), nullable=False, server_default=text("CURRENT_TIMESTAMP")
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=False),
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP"),
    )


class PurchaseOrderItem(Base):
    """PO SKU line item with sourcing snapshots and base-UoM equivalents."""

    __tablename__ = "purchase_order_items"
    __table_args__ = (
        UniqueConstraint("purchase_order_id", "id", name="uq_poi_po_item"),
        ForeignKeyConstraint(
            ["supplier_id", "purchase_order_id"],
            ["purchase_orders.supplier_id", "purchase_orders.id"],
            name="fk_poi_po_sup",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["supplier_product_id", "supplier_id", "product_id"],
            ["supplier_products.id", "supplier_products.supplier_id", "supplier_products.product_id"],
            name="fk_poi_sp_ver",
            ondelete="RESTRICT",
        ),
        CheckConstraint("ordered_quantity > 0.0000", name="chk_poi_ordered"),
        CheckConstraint(
            "received_quantity >= 0.0000 AND received_quantity <= ordered_quantity", name="chk_poi_received"
        ),
        CheckConstraint("base_uom_conversion_factor > 0.000000", name="chk_poi_uom_factor"),
        CheckConstraint("base_uom_ordered_quantity > 0.0000", name="chk_poi_base_ordered"),
        CheckConstraint(
            "base_uom_received_quantity >= 0.0000 AND base_uom_received_quantity <= base_uom_ordered_quantity",
            name="chk_poi_base_received",
        ),
        CheckConstraint(
            "(received_quantity = 0.0000) = (base_uom_received_quantity = 0.0000)",
            name="chk_poi_zero_rec_sync",
        ),
        CheckConstraint(
            "(received_quantity = ordered_quantity) = (base_uom_received_quantity = base_uom_ordered_quantity)",
            name="chk_poi_full_rec_sync",
        ),
        CheckConstraint("unit_cost >= 0.00", name="chk_poi_cost"),
        CheckConstraint("line_total >= 0.00", name="chk_poi_total"),
        CheckConstraint(
            "lead_time_days_snapshot IS NULL OR (lead_time_days_snapshot BETWEEN 1 AND 365)",
            name="chk_poi_lt_snap",
        ),
        CheckConstraint("moq_snapshot IS NULL OR moq_snapshot > 0.0000", name="chk_poi_moq_snap"),
        Index("idx_poi_product", "product_id"),
        {"mysql_engine": "InnoDB", "mysql_charset": "utf8mb4", "mysql_collate": "utf8mb4_unicode_ci"},
    )

    id: Mapped[int] = mapped_column(UNSIGNED_BIGINT, primary_key=True, autoincrement=True)
    purchase_order_id: Mapped[int] = mapped_column(
        UNSIGNED_BIGINT,
        ForeignKey("purchase_orders.id", name="fk_poi_po", ondelete="RESTRICT"),
        nullable=False,
    )
    supplier_id: Mapped[int] = mapped_column(UNSIGNED_BIGINT, nullable=False)
    product_id: Mapped[int] = mapped_column(
        UNSIGNED_BIGINT,
        ForeignKey("products.id", name="fk_poi_product", ondelete="RESTRICT"),
        nullable=False,
    )
    supplier_product_id: Mapped[int | None] = mapped_column(UNSIGNED_BIGINT, nullable=True)
    supplier_product_code_snapshot: Mapped[str | None] = mapped_column(String(64), nullable=True)
    lead_time_days_snapshot: Mapped[int | None] = mapped_column(Integer, nullable=True)
    moq_snapshot: Mapped[Decimal | None] = mapped_column(Numeric(14, 4, asdecimal=True), nullable=True)
    uom_code: Mapped[str] = mapped_column(
        String(32), nullable=False, server_default=text("'unit'"), default="unit"
    )
    ordered_quantity: Mapped[Decimal] = mapped_column(Numeric(14, 4, asdecimal=True), nullable=False)
    received_quantity: Mapped[Decimal] = mapped_column(
        Numeric(14, 4, asdecimal=True), nullable=False, server_default=text("0.0000"), default=Decimal("0.0000")
    )
    base_uom_conversion_factor: Mapped[Decimal] = mapped_column(
        Numeric(12, 6, asdecimal=True), nullable=False, server_default=text("1.000000"), default=Decimal("1.000000")
    )
    base_uom_ordered_quantity: Mapped[Decimal] = mapped_column(Numeric(14, 4, asdecimal=True), nullable=False)
    base_uom_received_quantity: Mapped[Decimal] = mapped_column(
        Numeric(14, 4, asdecimal=True), nullable=False, server_default=text("0.0000"), default=Decimal("0.0000")
    )
    unit_cost: Mapped[Decimal] = mapped_column(Numeric(10, 2, asdecimal=True), nullable=False)
    line_total: Mapped[Decimal] = mapped_column(Numeric(12, 2, asdecimal=True), nullable=False)


class PurchaseOrderApproval(ProvenanceMixin, Base):
    """Append-only PO review & governance decision ledger (DDR-09)."""

    __tablename__ = "purchase_order_approvals"
    __table_args__ = (
        UniqueConstraint("idempotency_key", name="uq_poa_idempotency"),
        CheckConstraint("po_total_cost >= 0.00", name="chk_poa_total"),
        Index("idx_poa_po_time", "purchase_order_id", "event_at"),
        {"mysql_engine": "InnoDB", "mysql_charset": "utf8mb4", "mysql_collate": "utf8mb4_unicode_ci"},
    )

    id: Mapped[int] = mapped_column(UNSIGNED_BIGINT, primary_key=True, autoincrement=True)
    purchase_order_id: Mapped[int] = mapped_column(
        UNSIGNED_BIGINT,
        ForeignKey("purchase_orders.id", name="fk_poa_po", ondelete="RESTRICT"),
        nullable=False,
    )
    idempotency_key: Mapped[str | None] = mapped_column(String(128), nullable=True)
    decision_event: Mapped[str] = mapped_column(
        Enum(*PO_DECISION_EVENT_VALUES, name="po_decision_event_enum", native_enum=True), nullable=False
    )
    approval_tier: Mapped[str | None] = mapped_column(
        Enum(*PO_APPROVAL_TIER_VALUES, name="po_approval_tier_enum", native_enum=True), nullable=True
    )
    po_total_cost: Mapped[Decimal] = mapped_column(Numeric(12, 2, asdecimal=True), nullable=False)
    tier1_limit_snapshot: Mapped[Decimal | None] = mapped_column(Numeric(12, 2, asdecimal=True), nullable=True)
    escalation_reason: Mapped[str | None] = mapped_column(String(255), nullable=True)
    split_review_flagged: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=text("0"), default=False
    )
    review_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    event_at: Mapped[datetime] = mapped_column(
        DATETIME6, nullable=False, server_default=text("CURRENT_TIMESTAMP(6)")
    )


class PurchaseOrderReceipt(ProvenanceMixin, Base):
    """Idempotent PO goods-receipt header (M11, DDR-02)."""

    __tablename__ = "purchase_order_receipts"
    __table_args__ = (
        UniqueConstraint("receipt_number", name="uq_por_number"),
        UniqueConstraint("idempotency_key", name="uq_por_idempotency"),
        UniqueConstraint("purchase_order_id", "id", name="uq_por_po_id"),
        Index("idx_por_po_time", "purchase_order_id", "received_at"),
        {"mysql_engine": "InnoDB", "mysql_charset": "utf8mb4", "mysql_collate": "utf8mb4_unicode_ci"},
    )

    id: Mapped[int] = mapped_column(UNSIGNED_BIGINT, primary_key=True, autoincrement=True)
    purchase_order_id: Mapped[int] = mapped_column(
        UNSIGNED_BIGINT,
        ForeignKey("purchase_orders.id", name="fk_por_po", ondelete="RESTRICT"),
        nullable=False,
    )
    receipt_number: Mapped[str] = mapped_column(String(64), nullable=False)
    idempotency_key: Mapped[str] = mapped_column(String(128), nullable=False)
    notes: Mapped[str | None] = mapped_column(String(255), nullable=True)
    received_at: Mapped[datetime] = mapped_column(
        DATETIME6, nullable=False, server_default=text("CURRENT_TIMESTAMP(6)")
    )


class PurchaseOrderReceiptItem(Base):
    """PO goods-receipt line item enforcing same-PO receipt and PO line consistency."""

    __tablename__ = "purchase_order_receipt_items"
    __table_args__ = (
        UniqueConstraint("receipt_id", "purchase_order_item_id", name="uq_pori_receipt_item"),
        ForeignKeyConstraint(
            ["purchase_order_id", "receipt_id"],
            ["purchase_order_receipts.purchase_order_id", "purchase_order_receipts.id"],
            name="fk_pori_receipt_po",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["purchase_order_id", "purchase_order_item_id"],
            ["purchase_order_items.purchase_order_id", "purchase_order_items.id"],
            name="fk_pori_item_po",
            ondelete="RESTRICT",
        ),
        CheckConstraint("quantity_received > 0.0000", name="chk_pori_qty"),
        CheckConstraint("base_uom_quantity_received > 0.0000", name="chk_pori_base_qty"),
        Index("idx_pori_poi", "purchase_order_item_id"),
        {"mysql_engine": "InnoDB", "mysql_charset": "utf8mb4", "mysql_collate": "utf8mb4_unicode_ci"},
    )

    id: Mapped[int] = mapped_column(UNSIGNED_BIGINT, primary_key=True, autoincrement=True)
    purchase_order_id: Mapped[int] = mapped_column(
        UNSIGNED_BIGINT,
        ForeignKey("purchase_orders.id", name="fk_pori_po", ondelete="RESTRICT"),
        nullable=False,
    )
    receipt_id: Mapped[int] = mapped_column(UNSIGNED_BIGINT, nullable=False)
    purchase_order_item_id: Mapped[int] = mapped_column(UNSIGNED_BIGINT, nullable=False)
    quantity_received: Mapped[Decimal] = mapped_column(Numeric(14, 4, asdecimal=True), nullable=False)
    base_uom_quantity_received: Mapped[Decimal] = mapped_column(
        Numeric(14, 4, asdecimal=True), nullable=False
    )
