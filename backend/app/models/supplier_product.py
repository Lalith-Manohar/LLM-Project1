"""Effective-dated Supplier-Product sourcing ORM model (M02, DDR-07) aligned with Schema v2.9."""

from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Computed,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import DATETIME6, UNSIGNED_BIGINT, Base, ProvenanceMixin


class SupplierProduct(ProvenanceMixin, Base):
    """Versioned supplier-product sourcing terms with one active pair & preferred vendor per SKU."""

    __tablename__ = "supplier_products"
    __table_args__ = (
        UniqueConstraint("active_supplier_id", "active_product_id", name="uq_sp_one_active_pair"),
        UniqueConstraint("active_preferred_product_id", name="uq_sp_one_active_preferred"),
        UniqueConstraint("id", "supplier_id", "product_id", name="uq_sp_id_sup_prod"),
        CheckConstraint("purchase_price >= 0.00", name="chk_sp_price"),
        CheckConstraint(
            "lead_time_days IS NULL OR (lead_time_days BETWEEN 1 AND 365)",
            name="chk_sp_lt",
        ),
        CheckConstraint("minimum_order_quantity > 0.0000", name="chk_sp_moq"),
        CheckConstraint(
            "is_preferred = FALSE OR is_active = TRUE",
            name="chk_sp_pref_requires_active",
        ),
        CheckConstraint(
            "effective_to IS NULL OR effective_to >= effective_from",
            name="chk_sp_effective_window",
        ),
        CheckConstraint(
            "is_active = TRUE OR effective_to IS NOT NULL",
            name="chk_sp_inactive_closed",
        ),
        Index("idx_sp_product_history", "product_id", "supplier_id", "effective_from"),
        Index("idx_sp_supplier_active", "supplier_id", "is_active"),
        {
            "mysql_engine": "InnoDB",
            "mysql_charset": "utf8mb4",
            "mysql_collate": "utf8mb4_unicode_ci",
        },
    )

    id: Mapped[int] = mapped_column(UNSIGNED_BIGINT, primary_key=True, autoincrement=True)
    supplier_id: Mapped[int] = mapped_column(
        UNSIGNED_BIGINT,
        ForeignKey("suppliers.id", name="fk_sp_supplier", ondelete="RESTRICT"),
        nullable=False,
    )
    product_id: Mapped[int] = mapped_column(
        UNSIGNED_BIGINT,
        ForeignKey("products.id", name="fk_sp_product", ondelete="RESTRICT"),
        nullable=False,
    )
    supplier_product_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    purchase_price: Mapped[Decimal] = mapped_column(Numeric(10, 2, asdecimal=True), nullable=False)
    currency_code: Mapped[str] = mapped_column(
        String(3),
        nullable=False,
        server_default=text("'INR'"),
        default="INR",
    )
    lead_time_days: Mapped[int | None] = mapped_column(Integer, nullable=True)
    minimum_order_quantity: Mapped[Decimal] = mapped_column(
        Numeric(14, 4, asdecimal=True),
        nullable=False,
        server_default=text("1.0000"),
        default=Decimal("1.0000"),
    )
    uom_code: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        server_default=text("'unit'"),
        default="unit",
    )
    is_preferred: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        server_default=text("0"),
        default=False,
    )
    is_active: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        server_default=text("1"),
        default=True,
    )
    effective_from: Mapped[datetime] = mapped_column(
        DATETIME6,
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP(6)"),
    )
    effective_to: Mapped[datetime | None] = mapped_column(DATETIME6, nullable=True)
    active_supplier_id: Mapped[int | None] = mapped_column(
        UNSIGNED_BIGINT,
        Computed("IF(is_active = TRUE, supplier_id, NULL)", persisted=False),
        nullable=True,
    )
    active_product_id: Mapped[int | None] = mapped_column(
        UNSIGNED_BIGINT,
        Computed("IF(is_active = TRUE, product_id, NULL)", persisted=False),
        nullable=True,
    )
    active_preferred_product_id: Mapped[int | None] = mapped_column(
        UNSIGNED_BIGINT,
        Computed("IF(is_active = TRUE AND is_preferred = TRUE, product_id, NULL)", persisted=False),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=False),
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP"),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=False),
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP"),
    )
