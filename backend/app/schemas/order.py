"""Pydantic v2 schemas for M05 Order Management."""

from datetime import date, datetime
from decimal import Decimal
from typing import List, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field


class OrderItemCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    product_id: int = Field(..., gt=0)
    uom_code: str = Field(default="unit", min_length=1, max_length=32)
    quantity: Decimal = Field(..., gt=Decimal("0.0000"))
    unit_price: Optional[Decimal] = Field(default=None, ge=Decimal("0.00"))


class OrderCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    customer_id: int = Field(..., gt=0)
    order_demand_type: Literal["recurring_replenishment", "one_time_bulk", "contract", "tender"] = "recurring_replenishment"
    requested_delivery_date: Optional[date] = None
    notes: Optional[str] = None
    items: List[OrderItemCreate] = Field(..., min_length=1)
    operator_ref: Optional[str] = Field(default=None, max_length=64)


class OrderUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    order_demand_type: Optional[Literal["recurring_replenishment", "one_time_bulk", "contract", "tender"]] = None
    requested_delivery_date: Optional[date] = None
    notes: Optional[str] = None
    items: Optional[List[OrderItemCreate]] = Field(default=None, min_length=1)
    operator_ref: Optional[str] = Field(default=None, max_length=64)


class OrderFulfillItemInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    order_item_id: int = Field(..., gt=0)
    quantity_fulfilled: Decimal = Field(..., gt=Decimal("0.0000"))


class OrderFulfillRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    idempotency_key: str = Field(..., min_length=1, max_length=128)
    notes: Optional[str] = Field(default=None, max_length=255)
    items: List[OrderFulfillItemInput] = Field(..., min_length=1)
    operator_ref: Optional[str] = Field(default=None, max_length=64)


class OrderReverseFulfillmentRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    idempotency_key: str = Field(..., min_length=1, max_length=128)
    reason: str = Field(..., min_length=1, max_length=255)
    operator_ref: Optional[str] = Field(default=None, max_length=64)


class OrderActionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reason: Optional[str] = Field(default=None, max_length=255)
    operator_ref: Optional[str] = Field(default=None, max_length=64)


class OrderItemResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    order_id: int
    product_id: int
    uom_code: str
    quantity: Decimal
    fulfilled_quantity: Decimal
    base_uom_conversion_factor: Decimal
    base_uom_quantity: Decimal
    base_uom_fulfilled_quantity: Decimal
    unit_price: Decimal
    line_total: Decimal


class OrderFulfillmentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    order_id: int
    fulfillment_number: str
    idempotency_key: str
    fulfillment_status: str
    notes: Optional[str] = None
    fulfilled_at: datetime


class OrderResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    order_number: str
    customer_id: int
    order_status: str
    order_demand_type: str
    requested_delivery_date: Optional[date] = None
    is_censored_demand: bool
    inventory_deducted: bool
    currency_code: str
    subtotal: Decimal
    notes: Optional[str] = None
    confirmed_at: Optional[datetime] = None
    cancelled_at: Optional[datetime] = None
    created_at: datetime
    items: List[OrderItemResponse] = []
    fulfillments: List[OrderFulfillmentResponse] = []


class PaginatedOrderResponse(BaseModel):
    items: List[OrderResponse]
    total: int
    page: int
    page_size: int
