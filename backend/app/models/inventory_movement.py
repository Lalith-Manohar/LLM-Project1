"""Immutable physical stock movement ledger ORM model (M10) aligned with Schema v2.9."""

from datetime import datetime
from decimal import Decimal

from sqlalchemy import CheckConstraint, Enum, ForeignKey, Index, Numeric, String, text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import (
    DATETIME6,
    MOVEMENT_REF_TYPE_VALUES,
    MOVEMENT_TYPE_VALUES,
    UNSIGNED_BIGINT,
    Base,
    ProvenanceMixin,
)


class InventoryMovement(ProvenanceMixin, Base):
    """Append-only physical inventory movement ledger (M10)."""

    __tablename__ = "inventory_movements"
    __table_args__ = (
        CheckConstraint("quantity_delta <> 0.0000", name="chk_im_delta_nonzero"),
        CheckConstraint("previous_quantity >= 0.0000", name="chk_im_prev_nonneg"),
        CheckConstraint("resulting_quantity >= 0.0000", name="chk_im_res_nonneg"),
        CheckConstraint("resulting_quantity = previous_quantity + quantity_delta", name="chk_im_math"),
        CheckConstraint(
            "(movement_type NOT IN ('purchase_receipt', 'return_restock', 'fulfillment_reversal') "
            "OR quantity_delta > 0.0000) AND "
            "(movement_type NOT IN ('sale_fulfillment', 'damaged') OR quantity_delta < 0.0000)",
            name="chk_im_sign",
        ),
        Index("idx_im_product_time", "product_id", "created_at"),
        Index("idx_im_type_time", "movement_type", "created_at"),
        Index("idx_im_ref", "reference_type", "reference_id"),
        {"mysql_engine": "InnoDB", "mysql_charset": "utf8mb4", "mysql_collate": "utf8mb4_unicode_ci"},
    )

    id: Mapped[int] = mapped_column(UNSIGNED_BIGINT, primary_key=True, autoincrement=True)
    product_id: Mapped[int] = mapped_column(
        UNSIGNED_BIGINT,
        ForeignKey("products.id", name="fk_im_product", ondelete="RESTRICT"),
        nullable=False,
    )
    movement_type: Mapped[str] = mapped_column(
        Enum(*MOVEMENT_TYPE_VALUES, name="movement_type_enum", native_enum=True), nullable=False
    )
    quantity_delta: Mapped[Decimal] = mapped_column(Numeric(14, 4, asdecimal=True), nullable=False)
    previous_quantity: Mapped[Decimal] = mapped_column(Numeric(14, 4, asdecimal=True), nullable=False)
    resulting_quantity: Mapped[Decimal] = mapped_column(Numeric(14, 4, asdecimal=True), nullable=False)
    reference_type: Mapped[str] = mapped_column(
        Enum(*MOVEMENT_REF_TYPE_VALUES, name="movement_ref_type_enum", native_enum=True), nullable=False
    )
    reference_id: Mapped[int | None] = mapped_column(UNSIGNED_BIGINT, nullable=True)
    reason: Mapped[str | None] = mapped_column(String(255), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DATETIME6, nullable=False, server_default=text("CURRENT_TIMESTAMP(6)")
    )
