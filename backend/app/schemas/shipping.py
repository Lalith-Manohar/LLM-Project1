"""Pydantic v2 schemas for M18 Shipping & Delivery (DDR-05, EXCL-02)."""

from datetime import datetime
from decimal import Decimal
from typing import List, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field

ShippingStatusLiteral = Literal["pending", "packed", "dispatched", "delivered", "cancelled"]


class ShipmentItemCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    order_item_id: int = Field(..., gt=0)
    order_fulfillment_item_id: Optional[int] = Field(default=None, gt=0)
    quantity: Decimal = Field(..., gt=Decimal("0"))


class ShipmentCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    order_id: int = Field(..., gt=0)
    order_fulfillment_id: Optional[int] = Field(default=None, gt=0)
    invoice_id: Optional[int] = Field(default=None, gt=0)
    delivery_method: str = Field(default="Standard Delivery", min_length=1, max_length=50)
    internal_tracking_ref: Optional[str] = Field(default=None, max_length=100)
    items: List[ShipmentItemCreate] = Field(..., min_length=1)
    operator_ref: Optional[str] = Field(default=None, max_length=64)


class ShipmentStatusUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    shipping_status: ShippingStatusLiteral
    internal_tracking_ref: Optional[str] = Field(default=None, max_length=100)
    delivery_method: Optional[str] = Field(default=None, min_length=1, max_length=50)
    notes: Optional[str] = Field(default=None, max_length=255)
    operator_ref: Optional[str] = Field(default=None, max_length=64)


class PackingSlipCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    operator_ref: Optional[str] = Field(default=None, max_length=64)


class ShipmentItemResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    order_id: int
    shipment_id: int
    order_item_id: int
    order_fulfillment_id: Optional[int] = None
    order_fulfillment_item_id: Optional[int] = None
    product_id: Optional[int] = None
    stock_code: Optional[str] = None
    description: Optional[str] = None
    uom_code: Optional[str] = None
    quantity: Decimal
    base_uom_quantity: Decimal


class ShipmentEventResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    shipment_id: int
    status: ShippingStatusLiteral
    notes: Optional[str] = None
    selected_workspace: Optional[str] = None
    action_source: str
    operator_ref: Optional[str] = None
    event_at: datetime


class PackingSlipResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    shipment_id: int
    shipment_number: Optional[str] = None
    order_id: Optional[int] = None
    order_number: Optional[str] = None
    shipping_address: Optional[str] = None
    delivery_method: Optional[str] = None
    slip_number: str
    revision_no: int
    selected_workspace: Optional[str] = None
    action_source: str
    operator_ref: Optional[str] = None
    generated_at: datetime
    items: List[ShipmentItemResponse] = Field(default_factory=list)


class ShipmentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    shipment_number: str
    order_id: int
    order_number: Optional[str] = None
    order_fulfillment_id: Optional[int] = None
    invoice_id: Optional[int] = None
    shipping_address: str
    delivery_method: str
    shipping_status: ShippingStatusLiteral
    internal_tracking_ref: Optional[str] = None
    selected_workspace: Optional[str] = None
    action_source: str
    operator_ref: Optional[str] = None
    created_at: datetime
    updated_at: datetime
    items: List[ShipmentItemResponse] = Field(default_factory=list)
    events: List[ShipmentEventResponse] = Field(default_factory=list)
    packing_slips: List[PackingSlipResponse] = Field(default_factory=list)


class PaginatedShipmentResponse(BaseModel):
    items: List[ShipmentResponse]
    total: int
    page: int
    page_size: int


class ShippingOrderItemSummary(BaseModel):
    order_item_id: int
    product_id: int
    stock_code: str
    description: str
    uom_code: str
    ordered_quantity: Decimal
    fulfilled_quantity: Decimal
    shipped_quantity: Decimal
    remaining_to_ship: Decimal


class ShippingOrderSummary(BaseModel):
    order_id: int
    order_number: str
    customer_id: int
    customer_name: str
    order_status: str
    resolved_shipping_address: Optional[str] = None
    shipment_count: int
    items: List[ShippingOrderItemSummary] = Field(default_factory=list)


class PaginatedShippingOrderResponse(BaseModel):
    items: List[ShippingOrderSummary]
    total: int
    page: int
    page_size: int


class PickListItemResponse(BaseModel):
    product_id: int
    stock_code: str
    description: str
    uom_code: str
    total_quantity_to_pick: Decimal
    total_base_uom_quantity: Decimal
    shipment_count: int
    shipment_numbers: List[str] = Field(default_factory=list)


class PickListResponse(BaseModel):
    pending_shipment_count: int
    items: List[PickListItemResponse] = Field(default_factory=list)


class DispatchLabelResponse(BaseModel):
    shipment_id: int
    shipment_number: str
    order_id: int
    order_number: str
    shipping_address: str
    delivery_method: str
    internal_tracking_ref: Optional[str] = None
    shipping_status: ShippingStatusLiteral
    total_items: int
    generated_at: datetime
