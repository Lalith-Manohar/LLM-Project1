"""Pydantic v2 schemas for M04 Sales Management."""

from datetime import date, datetime
from decimal import Decimal
from typing import List, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field


class SaleItemCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    product_id: int = Field(..., gt=0)
    uom_code: str = Field(default="unit", min_length=1, max_length=32)
    quantity: Decimal = Field(..., gt=Decimal("0.0000"))
    unit_price: Optional[Decimal] = Field(default=None, ge=Decimal("0.00"))


class SaleCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    customer_id: Optional[int] = Field(default=None, gt=0)
    country: str = Field(default="India", min_length=1, max_length=100)
    tax_rate: Optional[Decimal] = Field(default=None, ge=Decimal("0.00"), le=Decimal("100.00"))
    items: List[SaleItemCreate] = Field(..., min_length=1)
    operator_ref: Optional[str] = Field(default=None, max_length=64)


class SaleReverseRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reason: str = Field(..., min_length=1, max_length=255)
    operator_ref: Optional[str] = Field(default=None, max_length=64)


class SaleItemResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    transaction_id: int
    product_id: int
    uom_code: str
    quantity: Decimal
    base_uom_conversion_factor: Decimal
    base_uom_quantity: Decimal
    unit_price: Decimal
    line_total: Decimal


class SaleResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    invoice_number: str
    order_id: Optional[int] = None
    order_fulfillment_id: Optional[int] = None
    customer_id: Optional[int] = None
    transaction_date: datetime
    country: str
    transaction_type: str
    source_origin: str
    currency_code: str
    tax_rate: Decimal
    tax_amount: Decimal
    total_amount: Decimal
    status: str
    created_at: datetime
    items: List[SaleItemResponse] = []


class PaginatedSaleResponse(BaseModel):
    items: List[SaleResponse]
    total: int
    page: int
    page_size: int


class SalesSummaryResponse(BaseModel):
    source_origin: str
    currency_code: str
    gross_units: Decimal
    cancellation_units: Decimal
    return_units: Decimal
    net_units: Decimal
    net_revenue: Decimal
    transaction_count: int


class SaleFilterParams(BaseModel):
    source_origin: Optional[Literal["uci_historical", "operational"]] = None
    transaction_type: Optional[Literal["standard", "cancellation", "return", "exceptional"]] = None
    date_from: Optional[date] = None
    date_to: Optional[date] = None
