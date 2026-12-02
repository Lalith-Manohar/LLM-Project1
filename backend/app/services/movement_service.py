"""M10 Stock Movement Tracking read-only query service."""

from datetime import datetime, timezone
from decimal import Decimal
import math
from typing import Optional

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.base import MOVEMENT_REF_TYPE_VALUES, MOVEMENT_TYPE_VALUES, WORKSPACE_VALUES
from app.models.inventory_movement import InventoryMovement
from app.models.product import Product
from app.schemas.movement import MovementResponse

_QUANT_4 = Decimal("0.0001")


class MovementNotFoundError(LookupError):
    """Raised when the requested product does not exist (404)."""


class MovementValidationError(ValueError):
    """Raised when movement query filters, sort keys, or pagination are invalid (422)."""


def _to_dec4(value: object) -> Decimal:
    return Decimal(str(value if value is not None else "0")).quantize(_QUANT_4)


def _to_utc_naive(dt: Optional[datetime]) -> Optional[datetime]:
    if dt is None:
        return None
    if dt.tzinfo is not None:
        return dt.astimezone(timezone.utc).replace(tzinfo=None)
    return dt


class M10MovementService:
    """Strictly read-only query service for the append-only inventory_movements ledger."""

    def list_movements(
        self,
        session: Session,
        *,
        page: int = 1,
        page_size: int = 25,
        product_id: Optional[int] = None,
        movement_type: Optional[str] = None,
        reference_type: Optional[str] = None,
        reference_id: Optional[int] = None,
        selected_workspace: Optional[str] = None,
        date_from: Optional[datetime] = None,
        date_to: Optional[datetime] = None,
        sort_by: str = "created_at",
        sort_dir: str = "desc",
    ) -> tuple[list[MovementResponse], int, int, int, int]:
        if page < 1:
            raise MovementValidationError("page must be greater than or equal to 1.")
        if page_size < 1 or page_size > 100:
            raise MovementValidationError("page_size must be between 1 and 100.")
        if movement_type is not None and movement_type not in MOVEMENT_TYPE_VALUES:
            raise MovementValidationError(
                f"Invalid movement_type '{movement_type}'. Allowed: {', '.join(MOVEMENT_TYPE_VALUES)}."
            )
        if reference_type is not None and reference_type not in MOVEMENT_REF_TYPE_VALUES:
            raise MovementValidationError(
                f"Invalid reference_type '{reference_type}'. Allowed: {', '.join(MOVEMENT_REF_TYPE_VALUES)}."
            )
        if selected_workspace is not None and selected_workspace not in WORKSPACE_VALUES:
            raise MovementValidationError(
                f"Invalid selected_workspace '{selected_workspace}'. Allowed: {', '.join(WORKSPACE_VALUES)}."
            )

        utc_from = _to_utc_naive(date_from)
        utc_to = _to_utc_naive(date_to)
        if utc_from is not None and utc_to is not None and utc_from > utc_to:
            raise MovementValidationError("date_from cannot be after date_to.")

        allowed_sort_fields = {
            "created_at": InventoryMovement.created_at,
            "id": InventoryMovement.id,
            "movement_type": InventoryMovement.movement_type,
            "quantity_delta": InventoryMovement.quantity_delta,
            "resulting_quantity": InventoryMovement.resulting_quantity,
            "stock_code": Product.stock_code,
        }
        if sort_by not in allowed_sort_fields:
            raise MovementValidationError(
                f"Invalid sort_by '{sort_by}'. Allowed: {', '.join(sorted(allowed_sort_fields))}."
            )
        sort_dir_norm = sort_dir.lower()
        if sort_dir_norm not in ("asc", "desc"):
            raise MovementValidationError("sort_dir must be 'asc' or 'desc'.")

        conditions = []
        if product_id is not None:
            conditions.append(InventoryMovement.product_id == product_id)
        if movement_type is not None:
            conditions.append(InventoryMovement.movement_type == movement_type)
        if reference_type is not None:
            conditions.append(InventoryMovement.reference_type == reference_type)
        if reference_id is not None:
            conditions.append(InventoryMovement.reference_id == reference_id)
        if selected_workspace is not None:
            conditions.append(InventoryMovement.selected_workspace == selected_workspace)
        if utc_from is not None:
            conditions.append(InventoryMovement.created_at >= utc_from)
        if utc_to is not None:
            conditions.append(InventoryMovement.created_at <= utc_to)

        count_stmt = (
            select(func.count())
            .select_from(InventoryMovement)
            .join(Product, Product.id == InventoryMovement.product_id)
        )
        for cond in conditions:
            count_stmt = count_stmt.where(cond)

        total = int(session.execute(count_stmt).scalar_one())
        total_pages = math.ceil(total / page_size) if total > 0 else 0
        offset = (page - 1) * page_size

        stmt = (
            select(
                InventoryMovement.id,
                InventoryMovement.product_id,
                Product.stock_code,
                Product.description.label("product_description"),
                InventoryMovement.movement_type,
                InventoryMovement.quantity_delta,
                InventoryMovement.previous_quantity,
                InventoryMovement.resulting_quantity,
                InventoryMovement.reference_type,
                InventoryMovement.reference_id,
                InventoryMovement.reason,
                InventoryMovement.selected_workspace,
                InventoryMovement.action_source,
                InventoryMovement.operator_ref,
                InventoryMovement.created_at,
            )
            .join(Product, Product.id == InventoryMovement.product_id)
        )
        for cond in conditions:
            stmt = stmt.where(cond)

        sort_col = allowed_sort_fields[sort_by]
        primary_order = sort_col.asc() if sort_dir_norm == "asc" else sort_col.desc()
        tie_order = InventoryMovement.id.asc() if sort_dir_norm == "asc" else InventoryMovement.id.desc()
        rows = session.execute(
            stmt.order_by(primary_order, tie_order).offset(offset).limit(page_size)
        ).all()

        items = [
            MovementResponse(
                id=row.id,
                product_id=row.product_id,
                stock_code=row.stock_code,
                product_description=row.product_description,
                movement_type=row.movement_type,
                quantity_delta=_to_dec4(row.quantity_delta),
                previous_quantity=_to_dec4(row.previous_quantity),
                resulting_quantity=_to_dec4(row.resulting_quantity),
                reference_type=row.reference_type,
                reference_id=row.reference_id,
                reason=row.reason,
                selected_workspace=row.selected_workspace,
                action_source=row.action_source,
                operator_ref=row.operator_ref,
                created_at=row.created_at,
            )
            for row in rows
        ]
        return items, total, page, page_size, total_pages

    def list_product_movements(
        self,
        session: Session,
        product_id: int,
        *,
        page: int = 1,
        page_size: int = 25,
        movement_type: Optional[str] = None,
        reference_type: Optional[str] = None,
        reference_id: Optional[int] = None,
        selected_workspace: Optional[str] = None,
        date_from: Optional[datetime] = None,
        date_to: Optional[datetime] = None,
        sort_by: str = "created_at",
        sort_dir: str = "desc",
    ) -> tuple[list[MovementResponse], int, int, int, int]:
        exists = session.execute(
            select(Product.id).where(Product.id == product_id)
        ).scalar_one_or_none()
        if exists is None:
            raise MovementNotFoundError(f"Product {product_id} not found.")
        return self.list_movements(
            session,
            page=page,
            page_size=page_size,
            product_id=product_id,
            movement_type=movement_type,
            reference_type=reference_type,
            reference_id=reference_id,
            selected_workspace=selected_workspace,
            date_from=date_from,
            date_to=date_to,
            sort_by=sort_by,
            sort_dir=sort_dir,
        )


m10_movement_service = M10MovementService()
