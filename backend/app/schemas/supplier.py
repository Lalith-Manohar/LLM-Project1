"""Pydantic v2 schemas for M02 Supplier Management."""

from datetime import datetime
from decimal import Decimal
from typing import List, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field


class SupplierCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    supplier_name: str = Field(..., min_length=1, max_length=150)
    contact_person: Optional[str] = Field(default=None, max_length=100)
    email: Optional[str] = Field(default=None, max_length=255)
    phone: Optional[str] = Field(default=None, max_length=50)
    address: Optional[str] = None
    lead_time_days: Optional[int] = Field(default=None, ge=1, le=365)
    operator_ref: Optional[str] = Field(default=None, max_length=64)


class SupplierUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    supplier_name: Optional[str] = Field(default=None, min_length=1, max_length=150)
    contact_person: Optional[str] = Field(default=None, max_length=100)
    email: Optional[str] = Field(default=None, max_length=255)
    phone: Optional[str] = Field(default=None, max_length=50)
    address: Optional[str] = None
    lead_time_days: Optional[int] = Field(default=None, ge=1, le=365)
    operator_ref: Optional[str] = Field(default=None, max_length=64)


class SupplierStatusUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    is_active: bool
    operator_ref: Optional[str] = Field(default=None, max_length=64)


class SupplierResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    supplier_name: str
    contact_person: Optional[str] = None
    email: Optional[str] = None
    phone: Optional[str] = None
    address: Optional[str] = None
    lead_time_days: Optional[int] = None
    is_active: bool
    selected_workspace: Optional[str] = None
    action_source: str
    operator_ref: Optional[str] = None
    created_at: datetime
    updated_at: datetime


class PaginatedSupplierResponse(BaseModel):
    items: List[SupplierResponse]
    total: int
    page: int
    page_size: int


class SupplierProductCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    product_id: int = Field(..., gt=0)
    supplier_product_code: Optional[str] = Field(default=None, max_length=64)
    purchase_price: Decimal = Field(..., ge=Decimal("0.00"))
    currency_code: str = Field(default="INR", min_length=3, max_length=3)
    lead_time_days: Optional[int] = Field(default=None, ge=1, le=365)
    minimum_order_quantity: Decimal = Field(default=Decimal("1.0000"), gt=Decimal("0.0000"))
    uom_code: str = Field(default="unit", min_length=1, max_length=32)
    is_preferred: bool = False
    operator_ref: Optional[str] = Field(default=None, max_length=64)


class SupplierProductUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    supplier_product_code: Optional[str] = Field(default=None, max_length=64)
    purchase_price: Optional[Decimal] = Field(default=None, ge=Decimal("0.00"))
    currency_code: Optional[str] = Field(default=None, min_length=3, max_length=3)
    lead_time_days: Optional[int] = Field(default=None, ge=1, le=365)
    minimum_order_quantity: Optional[Decimal] = Field(default=None, gt=Decimal("0.0000"))
    uom_code: Optional[str] = Field(default=None, min_length=1, max_length=32)
    is_preferred: Optional[bool] = None
    operator_ref: Optional[str] = Field(default=None, max_length=64)


class SupplierProductStatusUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    is_active: bool
    operator_ref: Optional[str] = Field(default=None, max_length=64)


class SupplierProductResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    supplier_id: int
    product_id: int
    supplier_product_code: Optional[str] = None
    purchase_price: Decimal
    currency_code: str
    lead_time_days: Optional[int] = None
    minimum_order_quantity: Decimal
    uom_code: str
    is_preferred: bool
    is_active: bool
    effective_from: datetime
    effective_to: Optional[datetime] = None


class ResolvedLeadTimeResponse(BaseModel):
    product_id: int
    supplier_id: Optional[int] = None
    lead_time_days: Optional[int] = None
    source: Literal["supplier_product", "supplier_default", "UNAVAILABLE"]
