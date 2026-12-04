"""Customer Management (M03) Pydantic v2 Schemas.

Aligned with docs/DATABASE_SCHEMA.md (v2.9) and docs/API_DOCUMENTATION.md (v2.1, Section 7.6 & Section 8).
"""

from datetime import datetime
from decimal import Decimal
import re
from typing import List, Optional
from pydantic import BaseModel, ConfigDict, Field, StrictBool, field_validator, model_validator

_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
_PHONE_RE = re.compile(r"^[0-9+\-()\s]{5,50}$")

_NON_NULL_UPDATE_FIELDS = (
    "customer_name",
    "billing_address",
    "city",
    "postal_code",
    "country",
)


def _normalize_optional_str(value: Optional[str]) -> Optional[str]:
    """Convert blank optional strings to None after whitespace stripping."""
    if value is None:
        return None
    cleaned = value.strip()
    return cleaned if cleaned else None


def _validate_email_value(value: Optional[str]) -> Optional[str]:
    cleaned = _normalize_optional_str(value)
    if cleaned is not None and not _EMAIL_RE.match(cleaned):
        raise ValueError("Invalid email address format.")
    return cleaned


def _validate_phone_value(value: Optional[str]) -> Optional[str]:
    cleaned = _normalize_optional_str(value)
    if cleaned is not None and not _PHONE_RE.match(cleaned):
        raise ValueError("Invalid phone number format.")
    return cleaned


class CustomerCreate(BaseModel):
    """Request schema for manual customer creation (POST /api/v1/customers)."""

    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    customer_name: str = Field(..., min_length=1, max_length=150)
    billing_address: str = Field(..., min_length=1)
    city: str = Field(..., min_length=1, max_length=100)
    postal_code: str = Field(..., min_length=1, max_length=20)
    country: str = Field(default="India", min_length=1, max_length=100)
    state: Optional[str] = Field(default=None, max_length=100)
    phone: Optional[str] = Field(default=None, max_length=50)
    email: Optional[str] = Field(default=None, max_length=255)
    shipping_address: Optional[str] = Field(default=None)
    uci_customer_ref: Optional[str] = Field(default=None, max_length=64)
    operator_ref: Optional[str] = Field(default=None, max_length=64)

    @field_validator("country", mode="before")
    @classmethod
    def default_country_when_none(cls, value: Optional[str]) -> str:
        return "India" if value is None else value

    @field_validator("state", "shipping_address", "uci_customer_ref", "operator_ref", mode="before")
    @classmethod
    def normalize_optional_text(cls, value: Optional[str]) -> Optional[str]:
        return _normalize_optional_str(value)

    @field_validator("email")
    @classmethod
    def validate_email(cls, value: Optional[str]) -> Optional[str]:
        return _validate_email_value(value)

    @field_validator("phone")
    @classmethod
    def validate_phone(cls, value: Optional[str]) -> Optional[str]:
        return _validate_phone_value(value)


class CustomerUpdate(BaseModel):
    """Request schema for updating customer profile (PUT /api/v1/customers/{customer_id})."""

    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    customer_name: Optional[str] = Field(default=None, min_length=1, max_length=150)
    billing_address: Optional[str] = Field(default=None, min_length=1)
    city: Optional[str] = Field(default=None, min_length=1, max_length=100)
    postal_code: Optional[str] = Field(default=None, min_length=1, max_length=20)
    country: Optional[str] = Field(default=None, min_length=1, max_length=100)
    state: Optional[str] = Field(default=None, max_length=100)
    phone: Optional[str] = Field(default=None, max_length=50)
    email: Optional[str] = Field(default=None, max_length=255)
    shipping_address: Optional[str] = Field(default=None)
    uci_customer_ref: Optional[str] = Field(default=None, max_length=64)
    operator_ref: Optional[str] = Field(default=None, max_length=64)

    @field_validator("state", "shipping_address", "uci_customer_ref", "operator_ref", mode="before")
    @classmethod
    def normalize_optional_text(cls, value: Optional[str]) -> Optional[str]:
        return _normalize_optional_str(value)

    @field_validator("email")
    @classmethod
    def validate_email(cls, value: Optional[str]) -> Optional[str]:
        return _validate_email_value(value)

    @field_validator("phone")
    @classmethod
    def validate_phone(cls, value: Optional[str]) -> Optional[str]:
        return _validate_phone_value(value)

    @model_validator(mode="after")
    def reject_explicit_null_for_required_fields(self) -> "CustomerUpdate":
        for field_name in _NON_NULL_UPDATE_FIELDS:
            if field_name in self.model_fields_set and getattr(self, field_name) is None:
                raise ValueError(f"{field_name} cannot be null.")
        return self


class CustomerStatusUpdate(BaseModel):
    """Request schema for soft-deactivating or reactivating a customer."""

    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    is_active: StrictBool
    operator_ref: Optional[str] = Field(default=None, max_length=64)

    @field_validator("operator_ref", mode="before")
    @classmethod
    def normalize_operator_ref(cls, value: Optional[str]) -> Optional[str]:
        return _normalize_optional_str(value)


class CurrencySpendSummary(BaseModel):
    """Currency-grouped spending summary (never mixes INR and GBP)."""

    currency_code: str
    sales_count: int = Field(default=0, ge=0)
    total_sales_amount: Decimal = Field(default=Decimal("0.00"))
    invoice_count: int = Field(default=0, ge=0)
    total_invoiced_amount: Decimal = Field(default=Decimal("0.00"))
    total_credited_amount: Decimal = Field(default=Decimal("0.00"))
    net_invoiced_amount: Decimal = Field(default=Decimal("0.00"))


class CustomerResponse(BaseModel):
    """Response schema representing a persisted customer record."""

    model_config = ConfigDict(from_attributes=True)

    id: int = Field(..., ge=1)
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
    action_source: Optional[str] = None
    operator_ref: Optional[str] = None
    created_at: datetime
    updated_at: datetime
    spending_summary: Optional[List[CurrencySpendSummary]] = None


class CustomerListResponse(BaseModel):
    """Paginated customer directory response following Section 8 envelope."""

    items: List[CustomerResponse]
    total: int = Field(..., ge=0)
    page: int = Field(..., ge=1)
    page_size: int = Field(..., ge=1, le=100)
    total_pages: Optional[int] = Field(default=None, ge=0)

    @model_validator(mode="after")
    def compute_total_pages(self) -> "CustomerListResponse":
        if self.total_pages is None:
            self.total_pages = (self.total + self.page_size - 1) // self.page_size if self.total > 0 else 0
        return self


PaginatedCustomerResponse = CustomerListResponse
