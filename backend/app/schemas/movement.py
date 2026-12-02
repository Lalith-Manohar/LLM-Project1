"""M10 Stock Movement Tracking read-only Pydantic schemas."""

from datetime import datetime
from decimal import Decimal
from typing import Optional

from pydantic import BaseModel, ConfigDict


class MovementResponse(BaseModel):
    """Read-only ledger entry from M10 inventory_movements."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    product_id: int
    stock_code: str
    product_description: str
    movement_type: str
    quantity_delta: Decimal
    previous_quantity: Decimal
    resulting_quantity: Decimal
    reference_type: str
    reference_id: Optional[int] = None
    reason: Optional[str] = None
    selected_workspace: Optional[str] = None
    action_source: str
    operator_ref: Optional[str] = None
    created_at: datetime


class PaginatedMovementResponse(BaseModel):
    """Paginated M10 movement ledger envelope."""

    items: list[MovementResponse]
    total: int
    page: int
    page_size: int
    total_pages: int
