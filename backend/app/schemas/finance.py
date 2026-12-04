"""Pydantic v2 Request & Response Schemas for M17 — Billing & Finance."""

from datetime import date, datetime
from decimal import Decimal
from typing import Any, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.schemas.category import ActionSourceLiteral, WorkspaceLiteral
from app.services.quantity_validation import QuantityValidationError, parse_exact_decimal

PaymentMethodLiteral = Literal["cash", "card_manual", "bank_transfer", "cheque", "other"]
InvoicePaymentStatusLiteral = Literal[
    "unpaid",
    "partially_paid",
    "paid",
    "partially_credited",
    "fully_credited",
    "refunded",
]
RefundStatusLiteral = Literal["pending", "reconciliation_required", "completed", "cancelled"]


class InvoiceItemCreateInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    product_id: int = Field(..., ge=1)
    order_item_id: Optional[int] = Field(default=None, ge=1)
    description: Optional[str] = Field(default=None, min_length=1, max_length=255)
    uom_code: str = Field(default="unit", min_length=1, max_length=32)
    quantity: Decimal = Field(..., gt=Decimal("0.0000"), max_digits=14, decimal_places=4)
    unit_price: Optional[Decimal] = Field(
        default=None, ge=Decimal("0.00"), max_digits=10, decimal_places=2
    )

    @field_validator("quantity", "unit_price", mode="before")
    @classmethod
    def validate_decimals(cls, v: Any) -> Any:
        if v is None:
            return None
        try:
            return parse_exact_decimal(v)
        except QuantityValidationError as exc:
            raise ValueError(str(exc)) from exc


class InvoiceCreateInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    customer_id: int = Field(..., ge=1)
    order_id: Optional[int] = Field(default=None, ge=1)
    order_fulfillment_id: Optional[int] = Field(default=None, ge=1)
    invoice_date: Optional[date] = None
    idempotency_key: Optional[str] = Field(default=None, min_length=1, max_length=128)
    items: list[InvoiceItemCreateInput] = Field(..., min_length=1)
    selected_workspace: Optional[WorkspaceLiteral] = None
    action_source: ActionSourceLiteral = "UI"
    operator_ref: Optional[str] = Field(default=None, max_length=64)


class InvoiceItemResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    invoice_id: int
    order_id: Optional[int] = None
    order_item_id: Optional[int] = None
    product_id: int
    description: str
    uom_code: str
    quantity: Decimal
    base_uom_conversion_factor: Decimal
    base_uom_quantity: Decimal
    unit_price: Decimal
    line_total: Decimal


class InvoiceResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    invoice_number: str
    idempotency_key: Optional[str] = None
    order_id: Optional[int] = None
    order_fulfillment_id: Optional[int] = None
    customer_id: int
    billing_snapshot: dict[str, Any]
    currency_code: str
    invoice_date: date
    subtotal: Decimal
    tax_rate: Decimal
    tax_amount: Decimal
    grand_total: Decimal
    amount_paid: Decimal
    payment_status: InvoicePaymentStatusLiteral
    selected_workspace: Optional[str] = None
    action_source: str
    operator_ref: Optional[str] = None
    created_at: datetime
    items: list[InvoiceItemResponse] = Field(default_factory=list)


class PaginatedInvoiceResponse(BaseModel):
    items: list[InvoiceResponse]
    total: int
    page: int
    page_size: int
    total_pages: int


class FinanceSettingsResponse(BaseModel):
    default_tax_rate: Decimal
    currency_code: str = "INR"


class FinanceSettingsUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    default_tax_rate: Decimal = Field(
        ..., ge=Decimal("0.00"), le=Decimal("100.00"), max_digits=5, decimal_places=2
    )
    selected_workspace: Optional[WorkspaceLiteral] = None
    action_source: ActionSourceLiteral = "UI"
    operator_ref: Optional[str] = Field(default=None, max_length=64)

    @field_validator("default_tax_rate", mode="before")
    @classmethod
    def validate_tax(cls, v: Any) -> Any:
        try:
            return parse_exact_decimal(v)
        except QuantityValidationError as exc:
            raise ValueError(str(exc)) from exc


class PaymentCreateInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    amount: Decimal = Field(..., gt=Decimal("0.00"), max_digits=12, decimal_places=2)
    payment_method: PaymentMethodLiteral
    payment_date: Optional[date] = None
    payment_reference: Optional[str] = Field(default=None, max_length=100)
    notes: Optional[str] = Field(default=None, max_length=255)
    idempotency_key: Optional[str] = Field(default=None, min_length=1, max_length=128)
    selected_workspace: Optional[WorkspaceLiteral] = None
    action_source: ActionSourceLiteral = "UI"
    operator_ref: Optional[str] = Field(default=None, max_length=64)

    @field_validator("amount", mode="before")
    @classmethod
    def validate_amt(cls, v: Any) -> Any:
        try:
            return parse_exact_decimal(v)
        except QuantityValidationError as exc:
            raise ValueError(str(exc)) from exc


class PaymentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    invoice_id: int
    idempotency_key: Optional[str] = None
    payment_reference: Optional[str] = None
    currency_code: str
    amount: Decimal
    payment_method: PaymentMethodLiteral
    payment_date: date
    notes: Optional[str] = None
    selected_workspace: Optional[str] = None
    action_source: str
    operator_ref: Optional[str] = None
    created_at: datetime


class CreditNoteCreateInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    invoice_id: int = Field(..., ge=1)
    return_id: Optional[int] = Field(default=None, ge=1)
    amount: Optional[Decimal] = Field(
        default=None, gt=Decimal("0.00"), max_digits=12, decimal_places=2
    )
    reason: str = Field(..., min_length=1, max_length=2000)
    idempotency_key: Optional[str] = Field(default=None, min_length=1, max_length=128)
    selected_workspace: Optional[WorkspaceLiteral] = None
    action_source: ActionSourceLiteral = "UI"
    operator_ref: Optional[str] = Field(default=None, max_length=64)

    @field_validator("amount", mode="before")
    @classmethod
    def validate_amt(cls, v: Any) -> Any:
        if v is None:
            return None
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
    def require_amount_or_return(self) -> "CreditNoteCreateInput":
        if self.return_id is None and self.amount is None:
            raise ValueError("Either return_id or amount must be provided.")
        return self


class CreditNoteResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    credit_note_number: str
    idempotency_key: Optional[str] = None
    invoice_id: int
    return_id: Optional[int] = None
    currency_code: str
    amount: Decimal
    reason: str
    selected_workspace: Optional[str] = None
    action_source: str
    operator_ref: Optional[str] = None
    created_at: datetime


class PaginatedCreditNoteResponse(BaseModel):
    items: list[CreditNoteResponse]
    total: int
    page: int
    page_size: int
    total_pages: int


class RefundCreateInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    invoice_id: int = Field(..., ge=1)
    credit_note_id: int = Field(..., ge=1)
    amount: Decimal = Field(..., gt=Decimal("0.00"), max_digits=12, decimal_places=2)
    refund_method: PaymentMethodLiteral
    refund_reference: Optional[str] = Field(default=None, max_length=100)
    payout_batch_ref: Optional[str] = Field(default=None, max_length=64)
    notes: Optional[str] = Field(default=None, max_length=255)
    idempotency_key: Optional[str] = Field(default=None, min_length=1, max_length=128)
    selected_workspace: Optional[WorkspaceLiteral] = None
    action_source: ActionSourceLiteral = "UI"
    operator_ref: Optional[str] = Field(default=None, max_length=64)

    @field_validator("amount", mode="before")
    @classmethod
    def validate_amt(cls, v: Any) -> Any:
        try:
            return parse_exact_decimal(v)
        except QuantityValidationError as exc:
            raise ValueError(str(exc)) from exc


class RefundResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    refund_number: str
    idempotency_key: str
    payout_batch_ref: Optional[str] = None
    invoice_id: int
    credit_note_id: int
    currency_code: str
    amount: Decimal
    refund_method: PaymentMethodLiteral
    refund_reference: Optional[str] = None
    refund_status: RefundStatusLiteral
    notes: Optional[str] = None
    selected_workspace: Optional[str] = None
    action_source: str
    operator_ref: Optional[str] = None
    refunded_at: Optional[datetime] = None
    cancelled_at: Optional[datetime] = None
    created_at: datetime


class PaginatedRefundResponse(BaseModel):
    items: list[RefundResponse]
    total: int
    page: int
    page_size: int
    total_pages: int


class FinanceReconciliationResponse(BaseModel):
    currency_code: str = "INR"
    invoice_count: int
    total_invoiced: Decimal
    total_paid: Decimal
    total_credited: Decimal
    total_refunded: Decimal
    outstanding_collectible_balance: Decimal
