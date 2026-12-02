"""M11 Stage A Procurement Simulator Pydantic schemas (DDR-01, DDR-02, DDR-03)."""

from decimal import Decimal
from typing import Any, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.services.quantity_validation import QuantityValidationError, parse_exact_decimal

ForecastHorizonLiteral = Literal[7, 15, 30, 90]


class SimulatorCalculateRequest(BaseModel):
    """Stateless what-if procurement calculation request."""

    model_config = ConfigDict(extra="forbid")

    product_id: int = Field(..., ge=1)
    supplier_id: Optional[int] = Field(default=None, ge=1)
    forecast_horizon_days: ForecastHorizonLiteral = 30
    forecast_override: Optional[Decimal] = Field(
        default=None, ge=Decimal("0.0000"), max_digits=14, decimal_places=4
    )
    safety_factor_override: Optional[Decimal] = Field(
        default=None, ge=Decimal("1.00"), max_digits=4, decimal_places=2
    )
    lead_time_override_days: Optional[int] = Field(default=None, ge=1, le=365)
    simulated_po_quantity: Decimal = Field(
        default=Decimal("0.0000"), ge=Decimal("0.0000"), max_digits=14, decimal_places=4
    )

    @field_validator("forecast_override", "safety_factor_override", "simulated_po_quantity", mode="before")
    @classmethod
    def validate_exact_decimal(cls, value: Any) -> Any:
        if value is None:
            return None
        try:
            return parse_exact_decimal(value)
        except QuantityValidationError as exc:
            raise ValueError(str(exc)) from exc


class SimulatorCalculateResponse(BaseModel):
    """Stateless procurement simulation result with separate 5-metric stock and risk breakdown."""

    product_id: int
    stock_code: str
    description: str
    supplier_id: Optional[int] = None
    physical_stock: Decimal
    reserved_stock: Decimal
    available_stock: Decimal
    incoming_stock: Decimal
    projected_available_stock: Decimal
    forecast_horizon_days: int
    forecast_demand: Decimal
    forecast_source: str
    lead_time_days: Optional[int] = None
    lead_time_source: str
    safety_factor: Decimal
    lead_time_demand: Optional[Decimal] = None
    replenishment_risk_threshold: Optional[Decimal] = None
    suggested_po_quantity: Optional[int] = None
    simulated_po_quantity: Decimal
    simulated_ending_stock: Optional[Decimal] = None
    lead_time_risk_status: Literal["LOW", "AT_RISK", "UNAVAILABLE"]
    explanation: str
