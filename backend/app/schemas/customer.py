"""Pydantic v2 schemas for M03 Customer Management."""

from datetime import datetime
from typing import List, Optional
from pydantic import BaseModel, ConfigDict, Field


class CustomerCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    customer_name: str = Field(..., min_length=1, max_length=150)
    uci_customer_ref: Optional[str] = Field(default=None, max_length=64)
    phone: Optional[str] = Field(default=None, max_length=50)
    email: Optional[str] = Field(default=None, max_length=255)
    billing_address: str = Field(..., min_length=1)
    shipping_address: Optional[str] = Field(default=None)
    city: str = Field(..., min_length=1, max_length=100)
    state: Optional[str] = Field(default=None, max_length=100)
    postal_code: str = Field(..., min_length=1, max_length=20)
    country: str = Field(default="India", min_length=1, max_length=100)
    operator_ref: Optional[str] = Field(default=None, max_length=64)


class CustomerUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    customer_name: Optional[str] = Field(default=None, min_length=1, max_length=150)
    phone: Optional[str] = Field(default=None, max_length=50)
    email: Optional[str] = Field(default=None, max_length=255)
    billing_address: Optional[str] = Field(default=None, min_length=1)
    shipping_address: Optional[str] = Field(default=None)
    city: Optional[str] = Field(default=None, min_length=1, max_length=100)
    state: Optional[str] = Field(default=None, max_length=100)
    postal_code: Optional[str] = Field(default=None, min_length=1, max_length=20)
    country: Optional[str] = Field(default=None, min_length=1, max_length=100)
    operator_ref: Optional[str] = Field(default=None, max_length=64)


class CustomerStatusUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    is_active: bool
    operator_ref: Optional[str] = Field(default=None, max_length=64)


class CustomerResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    uci_customer_ref: Optional[str] = None
    customer_name: str
    phone: Optional[str] = None
    email: Optional[str] = None
    billing_address: str
    shipping_address: Optional[str] = None
    city: str
    state: Optional[str] = None
    postal_code: str
    country: str
    is_active: bool
    selected_workspace: Optional[str] = None
    created_at: datetime
    updated_at: datetime


class PaginatedCustomerResponse(BaseModel):
    items: List[CustomerResponse]
    total: int
    page: int
    page_size: int
