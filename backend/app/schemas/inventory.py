"""Inventory Management & Purchasing Pydantic Schemas.

Implements request and response schemas for inventory replenishment recommendations,
decision support, and safety stock calculations matching AGENTS.md Section 6.
"""

from decimal import Decimal
from typing import Any, Literal, Optional
from datetime import datetime
from pydantic import BaseModel, Field, ConfigDict, field_validator, model_validator

from app.schemas.category import ActionSourceLiteral, WorkspaceLiteral
from app.services.quantity_validation import QuantityValidationError, parse_exact_decimal


class InventoryRecommendationRequest(BaseModel):
    """Request schema for inventory replenishment recommendation."""
    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "stock_code": "85123A",
                "current_stock": 100.0,
                "lead_time_days": 7,
                "review_period_days": 7,
                "safety_stock_days": 3.0,
                "use_experimental": False
            }
        }
    )

    stock_code: str = Field(
        ..., min_length=1,
        description="Unique product SKU or stock code (e.g. '85123A')."
    )
    current_stock: float = Field(
        ..., ge=0.0,
        description="Current physical or available on-hand stock quantity. Must be non-negative."
    )
    lead_time_days: int = Field(
        default=7, ge=1, le=180,
        description="Supplier replenishment lead time in calendar days (default: 7)."
    )
    review_period_days: int = Field(
        default=7, ge=1, le=180,
        description="Inventory review and reorder cycle period in calendar days (default: 7)."
    )
    safety_stock_days: float = Field(
        default=3.0, ge=0.0, le=90.0,
        description="Safety buffer expressed in days of projected daily demand (default: 3.0)."
    )
    use_experimental: bool = Field(
        default=False,
        description="Whether to use Task 12 experimental models instead of baseline production models."
    )

    @model_validator(mode="after")
    def clean_and_validate(self) -> "InventoryRecommendationRequest":
        cleaned = self.stock_code.strip()
        if not cleaned:
            raise ValueError("stock_code cannot be empty or whitespace.")
        self.stock_code = cleaned
        return self


class InventoryRecommendationResponse(BaseModel):
    """Response schema for inventory replenishment recommendation."""
    stock_code: str = Field(..., description="Unique product SKU identifier")
    current_stock: float = Field(..., description="Current available on-hand stock units")
    lead_time_days: int = Field(..., description="Supplier replenishment lead time in days")
    review_period_days: int = Field(..., description="Inventory review period in days")
    coverage_period_days: int = Field(..., description="Total coverage cycle window in days (lead_time + review_period)")
    forecast_demand: float = Field(..., description="Projected cumulative customer demand over coverage period")
    daily_demand_rate: float = Field(..., description="Average daily projected demand rate (forecast_demand / coverage_period_days)")
    safety_stock_days: float = Field(..., description="Safety buffer duration in days")
    safety_stock: float = Field(..., description="Calculated safety stock buffer units")
    target_stock: float = Field(..., description="Total target inventory level (forecast_demand + safety_stock)")
    recommended_purchase_quantity: float = Field(..., description="Recommended additional stock units to purchase (max(0, target_stock - current_stock))")
    stock_condition: str = Field(..., description="Operational stock condition risk classification ('CRITICAL', 'ELEVATED', 'SAFE')")
    recommendation: str = Field(..., description="Actionable replenishment recommendation directive")
    calculation_explanation: str = Field(..., description="Transparent mathematical breakdown of the recommendation calculation")
    model_used: str = Field(..., description="ML model pipeline version utilized for demand inference")
    timestamp: str = Field(..., description="ISO-8601 timestamp of recommendation calculation")


StockStatusLiteral = Literal["in_stock", "low_stock", "out_of_stock", "inactive"]


class InventoryStockItemResponse(BaseModel):
    """M09 read model exposing all five DDR-02/DDR-03 stock metrics and thresholds."""

    model_config = ConfigDict(from_attributes=True)

    inventory_id: int
    product_id: int
    stock_code: str
    description: str
    category_id: Optional[int] = None
    category_name: Optional[str] = None
    base_uom: str
    is_active: bool
    is_uci_baseline: bool
    physical_stock: Decimal
    reserved_stock: Decimal
    available_stock: Decimal
    incoming_stock: Decimal
    projected_available_stock: Decimal
    minimum_stock: Decimal
    safety_factor: Decimal
    stock_status: StockStatusLiteral
    updated_at: datetime


class InventorySummaryResponse(BaseModel):
    """Whole-inventory aggregate metrics independent of pagination and filters."""

    total_inventory_items: int
    physical_stock: Decimal
    reserved_stock: Decimal
    available_stock: Decimal
    incoming_stock: Decimal
    projected_available_stock: Decimal


class PaginatedInventoryResponse(BaseModel):
    """Paginated M09 inventory listing envelope."""

    items: list[InventoryStockItemResponse]
    total: int
    page: int
    page_size: int
    total_pages: int
    summary: InventorySummaryResponse


class InventoryAdjustmentCreate(BaseModel):
    """Request schema for manual stock adjustment or damaged write-off (FEAT-V2-M09-03)."""

    product_id: int = Field(..., ge=1)
    quantity_delta: Decimal = Field(..., max_digits=14, decimal_places=4)
    movement_type: Literal["adjustment", "damaged"] = "adjustment"
    reason: str = Field(..., min_length=1, max_length=255)
    selected_workspace: Optional[WorkspaceLiteral] = None
    action_source: ActionSourceLiteral = "UI"
    operator_ref: Optional[str] = Field(default=None, max_length=64)

    @field_validator("quantity_delta", mode="before")
    @classmethod
    def validate_exact_delta(cls, value: Any) -> Decimal:
        try:
            parsed = parse_exact_decimal(value)
        except QuantityValidationError as exc:
            raise ValueError(str(exc)) from exc
        if parsed == Decimal("0"):
            raise ValueError("quantity_delta must be non-zero.")
        return parsed

    @field_validator("reason")
    @classmethod
    def validate_reason(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("reason cannot be empty or whitespace.")
        return cleaned

    @model_validator(mode="after")
    def validate_damaged_sign(self) -> "InventoryAdjustmentCreate":
        if self.movement_type == "damaged" and self.quantity_delta > Decimal("0"):
            raise ValueError("damaged movement_type requires a negative quantity_delta.")
        return self


class InventoryAdjustmentResponse(BaseModel):
    """Response schema for an atomic M09 stock adjustment + M10 movement + Tier 1 audit."""

    inventory: InventoryStockItemResponse
    movement_id: int
    movement_type: str
    quantity_delta: Decimal
    previous_quantity: Decimal
    resulting_quantity: Decimal
    reason: str
    audit_log_id: int


class InventorySettingsUpdate(BaseModel):
    """Request schema for updating M09 minimum_stock and/or safety_factor (FEAT-V2-M09-04/05)."""

    minimum_stock: Optional[Decimal] = Field(
        default=None, ge=Decimal("0.0000"), max_digits=14, decimal_places=4
    )
    safety_factor: Optional[Decimal] = Field(
        default=None, ge=Decimal("1.00"), max_digits=4, decimal_places=2
    )
    selected_workspace: Optional[WorkspaceLiteral] = None
    action_source: ActionSourceLiteral = "UI"
    operator_ref: Optional[str] = Field(default=None, max_length=64)

    @field_validator("minimum_stock", "safety_factor", mode="before")
    @classmethod
    def validate_exact_setting(cls, value: Any) -> Optional[Decimal]:
        if value is None:
            return None
        try:
            return parse_exact_decimal(value)
        except QuantityValidationError as exc:
            raise ValueError(str(exc)) from exc

    @model_validator(mode="after")
    def validate_at_least_one_setting(self) -> "InventorySettingsUpdate":
        if self.minimum_stock is None and self.safety_factor is None:
            raise ValueError("At least one of minimum_stock or safety_factor must be provided.")
        return self
