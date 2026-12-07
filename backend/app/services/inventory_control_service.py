"""M09 Inventory Control read/query service (Stage 1: 5-metric stock views).

Always keeps Physical, Reserved, Available (Physical - Reserved), Incoming (approved/
partially_received POs only), and Projected Available (Available + Incoming) separate.
"""

from contextlib import contextmanager
from decimal import Decimal
import math
from typing import Iterator, Optional
import uuid

from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import Session

from app.models.category import Category
from app.models.inventory import Inventory
from app.models.inventory_movement import InventoryMovement
from app.models.product import Product
from app.models.purchase_order import PurchaseOrder, PurchaseOrderItem
from app.schemas.inventory import (
    InventoryAdjustmentCreate,
    InventoryAdjustmentResponse,
    InventorySettingsUpdate,
    InventoryStockItemResponse,
    InventorySummaryResponse,
)
from app.services.contracts import AuditEventPayload, AuditServiceProtocol

INCOMING_PO_STATUSES = ("approved", "partially_received")
ALLOWED_STOCK_STATUSES = ("in_stock", "low_stock", "out_of_stock", "inactive")
_QUANT_4 = Decimal("0.0001")
_QUANT_2 = Decimal("0.01")
_ZERO_4 = Decimal("0.0000")


class InventoryNotFoundError(LookupError):
    """Raised when the requested product or inventory record does not exist."""


class InventoryValidationError(ValueError):
    """Raised when inventory query or mutation parameters are invalid."""


class InventoryConflictError(ValueError):
    """Raised when a stock adjustment would violate physical/reserved invariants (409)."""


@contextmanager
def _transaction(session: Session, *, commit: bool = True) -> Iterator[None]:
    """Transaction ownership contract matching M01 ProductService."""
    if not commit:
        if not session.in_transaction():
            raise RuntimeError("commit=False requires an active caller-managed transaction.")
        with session.begin_nested():
            yield
        return

    if not session.in_transaction():
        with session.begin():
            yield
        return

    try:
        with session.begin_nested():
            yield
        session.commit()
    except Exception:
        session.rollback()
        raise


def _escape_like(term: str) -> str:
    return term.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def _to_dec4(value: object) -> Decimal:
    return Decimal(str(value if value is not None else "0")).quantize(_QUANT_4)


def _to_dec2(value: object) -> Decimal:
    return Decimal(str(value if value is not None else "1.20")).quantize(_QUANT_2)


def _compute_stock_status(
    *,
    is_active: bool,
    available_stock: Decimal,
    minimum_stock: Decimal,
) -> str:
    if not is_active:
        return "inactive"
    if available_stock <= _ZERO_4:
        return "out_of_stock"
    if available_stock <= minimum_stock:
        return "low_stock"
    return "in_stock"


class M09InventoryControlService:
    """Read-only M09 inventory queries computing all five DDR-02/DDR-03 metrics."""

    def _incoming_subquery(self):
        return (
            select(
                PurchaseOrderItem.product_id.label("product_id"),
                func.coalesce(
                    func.sum(
                        PurchaseOrderItem.base_uom_ordered_quantity
                        - PurchaseOrderItem.base_uom_received_quantity
                    ),
                    _ZERO_4,
                ).label("incoming_stock"),
            )
            .join(PurchaseOrder, PurchaseOrder.id == PurchaseOrderItem.purchase_order_id)
            .where(PurchaseOrder.order_status.in_(INCOMING_PO_STATUSES))
            .group_by(PurchaseOrderItem.product_id)
            .subquery()
        )

    def _base_select(self, incoming_subq, incoming_expr):
        return (
            select(
                Inventory.id.label("inventory_id"),
                Product.id.label("product_id"),
                Product.stock_code,
                Product.description,
                Product.category_id,
                Category.name.label("category_name"),
                Product.base_uom,
                Product.is_active,
                Product.is_uci_baseline,
                Inventory.current_quantity,
                Inventory.reserved_quantity,
                incoming_expr.label("incoming_stock"),
                Inventory.minimum_stock,
                Inventory.safety_factor,
                Inventory.updated_at,
            )
            .join(Product, Product.id == Inventory.product_id)
            .outerjoin(Category, Category.id == Product.category_id)
            .outerjoin(incoming_subq, incoming_subq.c.product_id == Product.id)
        )

    def _build_item(self, row) -> InventoryStockItemResponse:
        physical = _to_dec4(row.current_quantity)
        reserved = _to_dec4(row.reserved_quantity)
        available = (physical - reserved).quantize(_QUANT_4)
        incoming = _to_dec4(row.incoming_stock)
        projected = (available + incoming).quantize(_QUANT_4)
        minimum_stock = _to_dec4(row.minimum_stock)
        safety_factor = _to_dec2(row.safety_factor)
        stock_status = _compute_stock_status(
            is_active=bool(row.is_active),
            available_stock=available,
            minimum_stock=minimum_stock,
        )
        return InventoryStockItemResponse(
            inventory_id=row.inventory_id,
            product_id=row.product_id,
            stock_code=row.stock_code,
            description=row.description,
            category_id=row.category_id,
            category_name=row.category_name,
            base_uom=row.base_uom,
            is_active=bool(row.is_active),
            is_uci_baseline=bool(row.is_uci_baseline),
            physical_stock=physical,
            reserved_stock=reserved,
            available_stock=available,
            incoming_stock=incoming,
            projected_available_stock=projected,
            minimum_stock=minimum_stock,
            safety_factor=safety_factor,
            stock_status=stock_status,  # type: ignore[arg-type]
            updated_at=row.updated_at,
        )

    def list_inventory(
        self,
        session: Session,
        *,
        page: int = 1,
        page_size: int = 25,
        search: Optional[str] = None,
        category_id: Optional[int] = None,
        is_active: Optional[bool] = None,
        is_uci_baseline: Optional[bool] = None,
        stock_status: Optional[str] = None,
        low_stock_only: Optional[bool] = None,
        sort_by: str = "stock_code",
        sort_dir: str = "asc",
    ) -> tuple[list[InventoryStockItemResponse], int, int, int, int]:
        if page < 1:
            raise InventoryValidationError("page must be greater than or equal to 1.")
        if page_size < 1 or page_size > 100:
            raise InventoryValidationError("page_size must be between 1 and 100.")
        if stock_status is not None and stock_status not in ALLOWED_STOCK_STATUSES:
            raise InventoryValidationError(
                f"Invalid stock_status '{stock_status}'. Allowed: {', '.join(ALLOWED_STOCK_STATUSES)}."
            )

        incoming_subq = self._incoming_subquery()
        physical_expr = Inventory.current_quantity
        reserved_expr = Inventory.reserved_quantity
        available_expr = Inventory.current_quantity - Inventory.reserved_quantity
        incoming_expr = func.coalesce(incoming_subq.c.incoming_stock, _ZERO_4)
        projected_expr = available_expr + incoming_expr

        allowed_sort_fields = {
            "stock_code": Product.stock_code,
            "description": Product.description,
            "physical_stock": physical_expr,
            "reserved_stock": reserved_expr,
            "available_stock": available_expr,
            "incoming_stock": incoming_expr,
            "projected_available_stock": projected_expr,
            "minimum_stock": Inventory.minimum_stock,
            "updated_at": Inventory.updated_at,
        }
        if sort_by not in allowed_sort_fields:
            raise InventoryValidationError(
                f"Invalid sort_by '{sort_by}'. Allowed: {', '.join(sorted(allowed_sort_fields))}."
            )
        sort_dir_norm = sort_dir.lower()
        if sort_dir_norm not in ("asc", "desc"):
            raise InventoryValidationError("sort_dir must be 'asc' or 'desc'.")

        conditions = []
        if category_id is not None:
            conditions.append(Product.category_id == category_id)
        if is_active is not None:
            conditions.append(Product.is_active == is_active)
        if is_uci_baseline is not None:
            conditions.append(Product.is_uci_baseline == is_uci_baseline)
        if search is not None and search.strip():
            escaped = f"%{_escape_like(search.strip())}%"
            conditions.append(
                or_(
                    Product.stock_code.ilike(escaped, escape="\\"),
                    Product.description.ilike(escaped, escape="\\"),
                )
            )
        if low_stock_only is True:
            conditions.append(and_(Product.is_active.is_(True), available_expr <= Inventory.minimum_stock))
        if stock_status == "inactive":
            conditions.append(Product.is_active.is_(False))
        elif stock_status == "out_of_stock":
            conditions.append(and_(Product.is_active.is_(True), available_expr <= _ZERO_4))
        elif stock_status == "low_stock":
            conditions.append(
                and_(
                    Product.is_active.is_(True),
                    available_expr > _ZERO_4,
                    available_expr <= Inventory.minimum_stock,
                )
            )
        elif stock_status == "in_stock":
            conditions.append(and_(Product.is_active.is_(True), available_expr > Inventory.minimum_stock))

        count_stmt = (
            select(func.count())
            .select_from(Inventory)
            .join(Product, Product.id == Inventory.product_id)
        )
        for cond in conditions:
            count_stmt = count_stmt.where(cond)

        total = int(session.execute(count_stmt).scalar_one())
        total_pages = math.ceil(total / page_size) if total > 0 else 0
        offset = (page - 1) * page_size

        stmt = self._base_select(incoming_subq, incoming_expr)
        for cond in conditions:
            stmt = stmt.where(cond)

        sort_col = allowed_sort_fields[sort_by]
        primary_order = sort_col.asc() if sort_dir_norm == "asc" else sort_col.desc()
        rows = session.execute(
            stmt.order_by(primary_order, Product.id.asc()).offset(offset).limit(page_size)
        ).all()

        items = [self._build_item(row) for row in rows]
        return items, total, page, page_size, total_pages

    def get_inventory_summary(self, session: Session) -> InventorySummaryResponse:
        """Return whole-inventory aggregate metrics independent of pagination and filters."""
        inv_row = session.execute(
            select(
                func.count(Inventory.id),
                func.coalesce(func.sum(Inventory.current_quantity), _ZERO_4),
                func.coalesce(func.sum(Inventory.reserved_quantity), _ZERO_4),
            )
        ).one()
        incoming_total = session.execute(
            select(
                func.coalesce(
                    func.sum(
                        PurchaseOrderItem.base_uom_ordered_quantity
                        - PurchaseOrderItem.base_uom_received_quantity
                    ),
                    _ZERO_4,
                )
            )
            .join(PurchaseOrder, PurchaseOrder.id == PurchaseOrderItem.purchase_order_id)
            .where(PurchaseOrder.order_status.in_(INCOMING_PO_STATUSES))
        ).scalar_one()

        total_items = int(inv_row[0] or 0)
        physical = _to_dec4(inv_row[1])
        reserved = _to_dec4(inv_row[2])
        available = (physical - reserved).quantize(_QUANT_4)
        incoming = _to_dec4(incoming_total)
        projected = (available + incoming).quantize(_QUANT_4)

        return InventorySummaryResponse(
            total_inventory_items=total_items,
            physical_stock=physical,
            reserved_stock=reserved,
            available_stock=available,
            incoming_stock=incoming,
            projected_available_stock=projected,
        )

    def get_inventory_by_product_id(
        self,
        session: Session,
        product_id: int,
    ) -> InventoryStockItemResponse:
        incoming_subq = self._incoming_subquery()
        incoming_expr = func.coalesce(incoming_subq.c.incoming_stock, _ZERO_4)
        row = session.execute(
            self._base_select(incoming_subq, incoming_expr).where(Product.id == product_id)
        ).one_or_none()

        if row is None:
            raise InventoryNotFoundError(f"Inventory record for product_id={product_id} not found.")
        return self._build_item(row)

    def adjust_stock(
        self,
        session: Session,
        payload: InventoryAdjustmentCreate,
        *,
        audit_service: AuditServiceProtocol,
        correlation_id: Optional[str] = None,
        workspace_header: Optional[str] = None,
        idempotency_key: Optional[str] = None,
        commit: bool = True,
    ) -> InventoryAdjustmentResponse:
        """Atomically adjust Physical Stock, append M10 movement, and write Tier 1 audit."""
        corr_id = (correlation_id or "").strip() or f"req-{uuid.uuid4().hex[:12]}"
        selected_ws = payload.selected_workspace or workspace_header

        with _transaction(session, commit=commit):
            product = session.execute(
                select(Product).where(Product.id == payload.product_id).with_for_update()
            ).scalar_one_or_none()
            if product is None:
                raise InventoryNotFoundError(f"Product {payload.product_id} not found.")

            inv = session.execute(
                select(Inventory).where(Inventory.product_id == payload.product_id).with_for_update()
            ).scalar_one_or_none()
            if inv is None:
                raise InventoryNotFoundError(f"Inventory record for product_id={payload.product_id} not found.")

            delta = _to_dec4(payload.quantity_delta)
            if not product.allow_fractional_qty and delta != delta.to_integral_value():
                raise InventoryValidationError(
                    f"Fractional adjustment quantity {delta} is disallowed when allow_fractional_qty=False."
                )

            prev_qty = _to_dec4(inv.current_quantity)
            reserved_qty = _to_dec4(inv.reserved_quantity)
            resulting_qty = (prev_qty + delta).quantize(_QUANT_4)

            if resulting_qty < _ZERO_4:
                raise InventoryConflictError(
                    f"Insufficient physical stock: current={prev_qty}, delta={delta}."
                )
            if reserved_qty > resulting_qty:
                raise InventoryConflictError(
                    f"Adjustment would violate reserved stock: reserved={reserved_qty}, resulting={resulting_qty}."
                )

            inv.current_quantity = resulting_qty
            session.flush()

            movement = InventoryMovement(
                product_id=product.id,
                movement_type=payload.movement_type,
                quantity_delta=delta,
                previous_quantity=prev_qty,
                resulting_quantity=resulting_qty,
                reference_type="manual",
                reference_id=None,
                reason=payload.reason,
                selected_workspace=selected_ws,
                action_source=payload.action_source,
                operator_ref=payload.operator_ref,
            )
            session.add(movement)
            session.flush()

            audit_row = audit_service.record_tier1_event(
                session,
                AuditEventPayload(
                    module="M09",
                    action="STOCK_ADJUSTED",
                    entity_type="inventory",
                    entity_id=str(inv.id),
                    outcome="SUCCESS",
                    action_source=payload.action_source,
                    selected_workspace=selected_ws,
                    operator_ref=payload.operator_ref,
                    correlation_id=corr_id,
                    idempotency_key=idempotency_key,
                    before_values={
                        "current_quantity": str(prev_qty),
                        "reserved_quantity": str(reserved_qty),
                    },
                    after_values={
                        "current_quantity": str(resulting_qty),
                        "quantity_delta": str(delta),
                        "movement_id": movement.id,
                        "movement_type": payload.movement_type,
                        "reason": payload.reason,
                    },
                ),
            )

            item = self.get_inventory_by_product_id(session, product.id)

        return InventoryAdjustmentResponse(
            inventory=item,
            movement_id=movement.id,
            movement_type=movement.movement_type,
            quantity_delta=delta,
            previous_quantity=prev_qty,
            resulting_quantity=resulting_qty,
            reason=payload.reason,
            audit_log_id=audit_row.id,
        )

    def update_settings(
        self,
        session: Session,
        product_id: int,
        payload: InventorySettingsUpdate,
        *,
        audit_service: AuditServiceProtocol,
        correlation_id: Optional[str] = None,
        workspace_header: Optional[str] = None,
        idempotency_key: Optional[str] = None,
        commit: bool = True,
    ) -> InventoryStockItemResponse:
        """Update minimum_stock and/or safety_factor under FOR UPDATE + Tier 1 audit."""
        corr_id = (correlation_id or "").strip() or f"req-{uuid.uuid4().hex[:12]}"
        selected_ws = payload.selected_workspace or workspace_header

        with _transaction(session, commit=commit):
            inv = session.execute(
                select(Inventory).where(Inventory.product_id == product_id).with_for_update()
            ).scalar_one_or_none()
            if inv is None:
                raise InventoryNotFoundError(f"Inventory record for product_id={product_id} not found.")

            before_values = {
                "minimum_stock": str(_to_dec4(inv.minimum_stock)),
                "safety_factor": str(_to_dec2(inv.safety_factor)),
            }

            if payload.minimum_stock is not None:
                inv.minimum_stock = _to_dec4(payload.minimum_stock)
            if payload.safety_factor is not None:
                inv.safety_factor = _to_dec2(payload.safety_factor)
            session.flush()

            after_values = {
                "minimum_stock": str(_to_dec4(inv.minimum_stock)),
                "safety_factor": str(_to_dec2(inv.safety_factor)),
            }

            audit_service.record_tier1_event(
                session,
                AuditEventPayload(
                    module="M09",
                    action="INVENTORY_SETTINGS_UPDATED",
                    entity_type="inventory",
                    entity_id=str(inv.id),
                    outcome="SUCCESS",
                    action_source=payload.action_source,
                    selected_workspace=selected_ws,
                    operator_ref=payload.operator_ref,
                    correlation_id=corr_id,
                    idempotency_key=idempotency_key,
                    before_values=before_values,
                    after_values=after_values,
                ),
            )

            item = self.get_inventory_by_product_id(session, product_id)

        return item

    def seed_opening_balance(
        self,
        session: Session,
        product_id: int,
        opening_quantity: Decimal,
        *,
        minimum_stock: Optional[Decimal] = None,
        safety_factor: Optional[Decimal] = None,
        audit_service: AuditServiceProtocol,
        correlation_id: Optional[str] = None,
        workspace_header: Optional[str] = "inventory_staff",
        operator_ref: str = "NEXORA_SEED",
        reason: str = "Opening balance seed",
        commit: bool = True,
    ) -> tuple[InventoryStockItemResponse, bool]:
        """Idempotently establish an opening balance using reference_type='onboarding'.

        Never overwrites non-zero inventory, never violates reserved_quantity <= current_quantity,
        and skips if any prior movement already exists for the product.
        Returns (inventory_item, applied).
        """
        corr_id = (correlation_id or "").strip() or f"seed-{uuid.uuid4().hex[:12]}"
        qty = _to_dec4(opening_quantity)
        if qty < _ZERO_4:
            raise InventoryValidationError("opening_quantity cannot be negative.")

        with _transaction(session, commit=commit):
            product = session.execute(
                select(Product).where(Product.id == product_id).with_for_update()
            ).scalar_one_or_none()
            if product is None:
                raise InventoryNotFoundError(f"Product {product_id} not found.")

            if not product.allow_fractional_qty and qty != qty.to_integral_value():
                raise InventoryValidationError(
                    f"Fractional opening quantity {qty} is disallowed when allow_fractional_qty=False."
                )

            inv = session.execute(
                select(Inventory).where(Inventory.product_id == product_id).with_for_update()
            ).scalar_one_or_none()
            if inv is None:
                raise InventoryNotFoundError(f"Inventory record for product_id={product_id} not found.")

            prev_qty = _to_dec4(inv.current_quantity)
            reserved_qty = _to_dec4(inv.reserved_quantity)
            has_existing_movement = session.execute(
                select(InventoryMovement.id)
                .where(InventoryMovement.product_id == product_id)
                .limit(1)
            ).scalar_one_or_none() is not None

            if prev_qty > _ZERO_4 or reserved_qty > _ZERO_4 or has_existing_movement:
                return self.get_inventory_by_product_id(session, product_id), False

            changed = False
            if minimum_stock is not None:
                target_min = _to_dec4(minimum_stock)
                if _to_dec4(inv.minimum_stock) != target_min:
                    inv.minimum_stock = target_min
                    changed = True
            if safety_factor is not None:
                target_sf = _to_dec2(safety_factor)
                if _to_dec2(inv.safety_factor) != target_sf:
                    inv.safety_factor = target_sf
                    changed = True

            movement_id: Optional[int] = None
            if qty > _ZERO_4:
                inv.current_quantity = qty
                session.flush()
                movement = InventoryMovement(
                    product_id=product.id,
                    movement_type="adjustment",
                    quantity_delta=qty,
                    previous_quantity=_ZERO_4,
                    resulting_quantity=qty,
                    reference_type="onboarding",
                    reference_id=None,
                    reason=reason,
                    selected_workspace=workspace_header,
                    action_source="SYSTEM",
                    operator_ref=operator_ref,
                )
                session.add(movement)
                session.flush()
                movement_id = movement.id
                changed = True
            elif changed:
                session.flush()

            if changed:
                audit_service.record_tier1_event(
                    session,
                    AuditEventPayload(
                        module="M09",
                        action="OPENING_BALANCE_SEEDED",
                        entity_type="inventory",
                        entity_id=str(inv.id),
                        outcome="SUCCESS",
                        action_source="SYSTEM",
                        selected_workspace=workspace_header,
                        operator_ref=operator_ref,
                        correlation_id=corr_id,
                        idempotency_key=f"m09-onboarding-{product.id}",
                        before_values={
                            "current_quantity": str(prev_qty),
                            "reserved_quantity": str(reserved_qty),
                        },
                        after_values={
                            "current_quantity": str(_to_dec4(inv.current_quantity)),
                            "minimum_stock": str(_to_dec4(inv.minimum_stock)),
                            "safety_factor": str(_to_dec2(inv.safety_factor)),
                            "movement_id": movement_id,
                            "reference_type": "onboarding" if movement_id is not None else None,
                        },
                    ),
                )

            item = self.get_inventory_by_product_id(session, product.id)

        return item, changed


m09_inventory_control_service = M09InventoryControlService()
