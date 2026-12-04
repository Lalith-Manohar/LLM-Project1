"""Pydantic v2 Request & Response Schemas for M16 — Return Intelligence."""

from datetime import datetime
from decimal import Decimal
from typing import Any, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.schemas.category import ActionSourceLiteral, WorkspaceLiteral
from app.services.quantity_validation import QuantityValidationError, parse_exact_decimal

ReturnClassificationLiteral = Literal["excess_stock", "defective", "damaged", "other"]
ReturnDispositionLiteral = Literal["restock", "damaged"]
ReturnStatusLiteral = Literal["requested", "approved", "completed", "rejected"]


class ReturnItemCreateInput(BaseModel):
    """Single item line in a customer return intake request."""

    model_config = ConfigDict(extra="forbid")

    order_item_id: Optional[int] = Field(default=None, ge=1)
    product_id: int = Field(..., ge=1)
    quantity: Decimal = Field(..., gt=Decimal("0.0000"), max_digits=14, decimal_places=4)
    return_classification: ReturnClassificationLiteral
    disposition: ReturnDispositionLiteral
    reason: str = Field(..., min_length=1, max_length=255)

    @field_validator("quantity", mode="before")
    @classmethod
    def validate_qty(cls, v: Any) -> Any:
        try:
            return parse_exact_decimal(v)
        except QuantityValidationError as exc:
            raise ValueError(str(exc)) from exc

    @field_validator("reason")
    @classmethod
    def clean_reason(cls, v: str) -> str:
        cleaned = v.strip()
        if not cleaned:
            raise ValueError("reason cannot be blank.")
        return cleaned

    @model_validator(mode="after")
    def validate_disposition_rule(self) -> "ReturnItemCreateInput":
        if self.return_classification in ("defective", "damaged") and self.disposition != "damaged":
            raise ValueError(
                "Defective or damaged returns must have disposition='damaged' and cannot be restocked."
            )
        return self


class ReturnCreateInput(BaseModel):
    """Request payload for POST /api/v1/returns."""

    model_config = ConfigDict(extra="forbid")

    order_id: Optional[int] = Field(default=None, ge=1)
    sale_id: Optional[int] = Field(default=None, ge=1)
    invoice_id: Optional[int] = Field(default=None, ge=1)
    idempotency_key: Optional[str] = Field(default=None, min_length=1, max_length=128)
    items: list[ReturnItemCreateInput] = Field(..., min_length=1)
    selected_workspace: Optional[WorkspaceLiteral] = None
    action_source: ActionSourceLiteral = "UI"
    operator_ref: Optional[str] = Field(default=None, max_length=64)

    @model_validator(mode="after")
    def validate_parent_and_unique_lines(self) -> "ReturnCreateInput":
        if self.order_id is None and self.sale_id is None and self.invoice_id is None:
            raise ValueError("At least one of order_id, sale_id, or invoice_id must be provided.")
        seen_keys: set[tuple[Optional[int], int]] = set()
        for item in self.items:
            key = (item.order_item_id, item.product_id)
            if key in seen_keys:
                raise ValueError("Duplicate return item line in request.")
            seen_keys.add(key)
        return self


class ReturnItemResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    return_id: int
    order_id: Optional[int] = None
    order_item_id: Optional[int] = None
    product_id: int
    uom_code: str
    quantity: Decimal
    base_uom_conversion_factor: Decimal
    base_uom_quantity: Decimal
    unit_price: Decimal
    line_refund: Decimal
    return_classification: ReturnClassificationLiteral
    disposition: ReturnDispositionLiteral
    reason: str


class ReturnResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    return_number: str
    idempotency_key: Optional[str] = None
    order_id: Optional[int] = None
    sale_id: Optional[int] = None
    invoice_id: Optional[int] = None
    return_status: ReturnStatusLiteral
    currency_code: str
    total_refund_amount: Decimal
    selected_workspace: Optional[str] = None
    action_source: str
    operator_ref: Optional[str] = None
    created_at: datetime
    completed_at: Optional[datetime] = None
    items: list[ReturnItemResponse] = Field(default_factory=list)


class PaginatedReturnResponse(BaseModel):
    items: list[ReturnResponse]
    total: int
    page: int
    page_size: int
    total_pages: int


class ReturnSummarySkuItem(BaseModel):
    product_id: int
    stock_code: str
    description: str
    returned_units: Decimal
    restocked_units: Decimal
    damaged_units: Decimal
    refund_amount: Decimal


class ReturnIntelligenceSummaryResponse(BaseModel):
    total_returns: int
    total_returned_units: Decimal
    restocked_units: Decimal
    damaged_units: Decimal
    total_refund_amount: Decimal
    currency_code: str = "INR"
    sku_breakdown: list[ReturnSummarySkuItem] = Field(default_factory=list)
