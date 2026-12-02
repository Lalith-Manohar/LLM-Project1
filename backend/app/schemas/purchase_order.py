"""M11 Stage B Purchase Order Lifecycle & DDR-09 Governance schemas."""

from datetime import date, datetime
from decimal import Decimal
from typing import Any, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.schemas.category import ActionSourceLiteral, WorkspaceLiteral
from app.services.quantity_validation import QuantityValidationError, parse_exact_decimal


class PurchaseOrderItemInput(BaseModel):
    """Line item input for creating or updating a Purchase Order."""

    model_config = ConfigDict(extra="forbid")

    product_id: int = Field(..., ge=1)
    supplier_product_id: Optional[int] = Field(default=None, ge=1)
    uom_code: str = Field(default="unit", min_length=1, max_length=32)
    ordered_quantity: Decimal = Field(..., gt=Decimal("0.0000"), max_digits=14, decimal_places=4)
    unit_cost: Optional[Decimal] = Field(
        default=None, ge=Decimal("0.00"), max_digits=10, decimal_places=2
    )

    @field_validator("uom_code")
    @classmethod
    def clean_uom(cls, v: str) -> str:
        cleaned = v.strip()
        if not cleaned:
            raise ValueError("uom_code cannot be empty.")
        return cleaned

    @field_validator("ordered_quantity", "unit_cost", mode="before")
    @classmethod
    def validate_decimals(cls, v: Any) -> Any:
        if v is None:
            return None
        try:
            return parse_exact_decimal(v)
        except QuantityValidationError as exc:
            raise ValueError(str(exc)) from exc


class PurchaseOrderCreate(BaseModel):
    """Create a draft Purchase Order (zero stock impact)."""

    model_config = ConfigDict(extra="forbid")

    supplier_id: int = Field(..., ge=1)
    order_date: Optional[date] = None
    expected_delivery_date: Optional[date] = None
    items: list[PurchaseOrderItemInput] = Field(..., min_length=1)
    selected_workspace: Optional[WorkspaceLiteral] = None
    action_source: ActionSourceLiteral = "UI"
    operator_ref: Optional[str] = Field(default=None, max_length=64)


class PurchaseOrderUpdate(BaseModel):
    """Update a draft, submitted, or approved (invalidates approval) Purchase Order."""

    model_config = ConfigDict(extra="forbid")

    supplier_id: Optional[int] = Field(default=None, ge=1)
    order_date: Optional[date] = None
    expected_delivery_date: Optional[date] = None
    items: Optional[list[PurchaseOrderItemInput]] = Field(default=None, min_length=1)
    selected_workspace: Optional[WorkspaceLiteral] = None
    action_source: ActionSourceLiteral = "UI"
    operator_ref: Optional[str] = Field(default=None, max_length=64)


class PurchaseOrderActionInput(BaseModel):
    """Request body for submit, approve, or cancel actions."""

    model_config = ConfigDict(extra="forbid")

    review_notes: Optional[str] = Field(default=None, max_length=2000)
    selected_workspace: Optional[WorkspaceLiteral] = None
    action_source: ActionSourceLiteral = "UI"
    operator_ref: Optional[str] = Field(default=None, max_length=64)


class PurchaseOrderRejectInput(BaseModel):
    """Request body for rejecting a submitted Purchase Order (mandatory notes)."""

    model_config = ConfigDict(extra="forbid")

    review_notes: str = Field(..., min_length=1, max_length=2000)
    selected_workspace: Optional[WorkspaceLiteral] = None
    action_source: ActionSourceLiteral = "UI"
    operator_ref: Optional[str] = Field(default=None, max_length=64)

    @field_validator("review_notes")
    @classmethod
    def clean_notes(cls, v: str) -> str:
        cleaned = v.strip()
        if not cleaned:
            raise ValueError("review_notes is required when rejecting a Purchase Order.")
        return cleaned


class PurchaseOrderItemResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    purchase_order_id: int
    supplier_id: int
    product_id: int
    supplier_product_id: Optional[int] = None
    supplier_product_code_snapshot: Optional[str] = None
    lead_time_days_snapshot: Optional[int] = None
    moq_snapshot: Optional[Decimal] = None
    uom_code: str
    ordered_quantity: Decimal
    received_quantity: Decimal
    base_uom_conversion_factor: Decimal
    base_uom_ordered_quantity: Decimal
    base_uom_received_quantity: Decimal
    unit_cost: Decimal
    line_total: Decimal


class PurchaseOrderApprovalResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    purchase_order_id: int
    decision_event: str
    approval_tier: Optional[str] = None
    po_total_cost: Decimal
    tier1_limit_snapshot: Optional[Decimal] = None
    escalation_reason: Optional[str] = None
    split_review_flagged: bool
    review_notes: Optional[str] = None
    selected_workspace: Optional[str] = None
    action_source: str
    operator_ref: Optional[str] = None
    event_at: datetime


class PurchaseOrderResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    po_number: str
    supplier_id: int
    order_status: str
    order_date: date
    expected_delivery_date: Optional[date] = None
    currency_code: str
    total_cost: Decimal
    approval_tier: Optional[str] = None
    applied_tier1_limit: Optional[Decimal] = None
    escalation_required: bool
    escalation_reason: Optional[str] = None
    split_review_flagged: bool
    created_workspace: Optional[str] = None
    created_action_source: str
    created_operator_ref: Optional[str] = None
    reviewed_workspace: Optional[str] = None
    reviewed_action_source: Optional[str] = None
    reviewed_operator_ref: Optional[str] = None
    review_notes: Optional[str] = None
    reviewed_at: Optional[datetime] = None
    created_at: datetime
    updated_at: datetime
    items: list[PurchaseOrderItemResponse] = Field(default_factory=list)
    approvals: list[PurchaseOrderApprovalResponse] = Field(default_factory=list)


class PaginatedPurchaseOrderResponse(BaseModel):
    items: list[PurchaseOrderResponse]
    total: int
    page: int
    page_size: int
    total_pages: int


class ProcurementSettingsResponse(BaseModel):
    po_tier1_approval_limit: Decimal
    po_split_window_days: int
    po_split_count_threshold: int


class ProcurementSettingsUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    po_tier1_approval_limit: Optional[Decimal] = Field(
        default=None, gt=Decimal("0.00"), max_digits=12, decimal_places=2
    )
    po_split_window_days: Optional[int] = Field(default=None, ge=1, le=90)
    po_split_count_threshold: Optional[int] = Field(default=None, ge=2, le=100)
    selected_workspace: Optional[WorkspaceLiteral] = None
    action_source: ActionSourceLiteral = "UI"
    operator_ref: Optional[str] = Field(default=None, max_length=64)

    @field_validator("po_tier1_approval_limit", mode="before")
    @classmethod
    def validate_limit(cls, v: Any) -> Any:
        if v is None:
            return None
        try:
            return parse_exact_decimal(v)
        except QuantityValidationError as exc:
            raise ValueError(str(exc)) from exc

    @model_validator(mode="after")
    def require_at_least_one(self) -> "ProcurementSettingsUpdate":
        if (
            self.po_tier1_approval_limit is None
            and self.po_split_window_days is None
            and self.po_split_count_threshold is None
        ):
            raise ValueError("At least one procurement setting field must be provided.")
        return self


class PurchaseOrderReceiveItemInput(BaseModel):
    """Single item quantity received in a PO delivery batch."""

    model_config = ConfigDict(extra="forbid")

    purchase_order_item_id: int = Field(..., ge=1)
    quantity_received: Decimal = Field(
        ..., gt=Decimal("0.0000"), max_digits=14, decimal_places=4
    )

    @field_validator("quantity_received", mode="before")
    @classmethod
    def validate_qty(cls, v: Any) -> Any:
        try:
            return parse_exact_decimal(v)
        except QuantityValidationError as exc:
            raise ValueError(str(exc)) from exc


class PurchaseOrderReceiveInput(BaseModel):
    """Request payload for POST /api/v1/purchase-orders/{po_id}/receive."""

    model_config = ConfigDict(extra="forbid")

    items: list[PurchaseOrderReceiveItemInput] = Field(..., min_length=1)
    notes: Optional[str] = Field(default=None, max_length=255)
    idempotency_key: Optional[str] = Field(default=None, min_length=1, max_length=128)
    selected_workspace: Optional[WorkspaceLiteral] = None
    action_source: ActionSourceLiteral = "UI"
    operator_ref: Optional[str] = Field(default=None, max_length=64)

    @model_validator(mode="after")
    def ensure_unique_item_ids(self) -> "PurchaseOrderReceiveInput":
        ids = [item.purchase_order_item_id for item in self.items]
        if len(ids) != len(set(ids)):
            raise ValueError("Duplicate purchase_order_item_id entries are not allowed in one receipt.")
        return self


class PurchaseOrderReceiptItemResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    purchase_order_item_id: int
    quantity_received: Decimal
    base_uom_quantity_received: Decimal


class PurchaseOrderReceiptResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    purchase_order_id: int
    receipt_number: str
    idempotency_key: str
    notes: Optional[str] = None
    selected_workspace: Optional[str] = None
    action_source: str
    operator_ref: Optional[str] = None
    received_at: datetime
    items: list[PurchaseOrderReceiptItemResponse] = Field(default_factory=list)


class PurchaseOrderReceiveResponse(BaseModel):
    purchase_order: PurchaseOrderResponse
    receipt: PurchaseOrderReceiptResponse
    movement_ids: list[int] = Field(default_factory=list)
