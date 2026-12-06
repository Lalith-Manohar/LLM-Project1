"""Pydantic v2 Request & Response Schemas for M15 — Anomaly Detection."""

from datetime import date, datetime
from decimal import Decimal
from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, Field

AnomalyTypeLiteral = Literal[
    "demand_spike",
    "demand_drop",
    "return_surge",
    "cancellation_surge",
    "rapid_depletion",
    "inventory_integrity",
    "procurement_variance",
]
DetectionMethodLiteral = Literal["deterministic_rule", "statistical_zscore", "hybrid"]
AnomalySeverityLiteral = Literal["LOW", "MEDIUM", "HIGH", "CRITICAL"]


class AnomalyConfigResponse(BaseModel):
    """Bounded M15 anomaly detection configuration (DDR-08)."""

    anomaly_rolling_window_days: int = Field(..., ge=7, le=90)
    anomaly_min_sample_days: int = Field(..., ge=3, le=30)
    anomaly_z_threshold: Decimal = Field(..., ge=Decimal("1.50"), le=Decimal("5.00"))
    anomaly_price_variance_pct: Decimal = Field(..., ge=Decimal("5.00"), le=Decimal("100.00"))
    anomaly_return_surge_ratio: Decimal = Field(..., ge=Decimal("1.20"), le=Decimal("10.00"))
    anomaly_cancel_surge_ratio: Decimal = Field(..., ge=Decimal("1.20"), le=Decimal("10.00"))
    anomaly_depletion_ratio: Decimal = Field(..., ge=Decimal("0.25"), le=Decimal("1.00"))


class AnomalyConfigUpdate(BaseModel):
    """Partial update payload for bounded M15 anomaly settings."""

    anomaly_rolling_window_days: Optional[int] = Field(default=None)
    anomaly_min_sample_days: Optional[int] = Field(default=None)
    anomaly_z_threshold: Optional[Decimal] = Field(default=None)
    anomaly_price_variance_pct: Optional[Decimal] = Field(default=None)
    anomaly_return_surge_ratio: Optional[Decimal] = Field(default=None)
    anomaly_cancel_surge_ratio: Optional[Decimal] = Field(default=None)
    anomaly_depletion_ratio: Optional[Decimal] = Field(default=None)


class AnomalyEventResponse(BaseModel):
    """Immutable persisted AnomalyEvent record (FEAT-V2-M15-09, M15-10)."""

    id: int
    product_id: Optional[int] = None
    stock_code: Optional[str] = None
    description: Optional[str] = None
    reference_type: Optional[str] = None
    reference_id: Optional[int] = None
    anomaly_type: AnomalyTypeLiteral
    detection_method: DetectionMethodLiteral
    severity: AnomalySeverityLiteral
    detection_date: date
    observed_value: Decimal
    expected_baseline: Optional[Decimal] = None
    deviation_score: Optional[Decimal] = None
    is_censored_context: bool
    details: Dict[str, Any]
    applied_thresholds_snapshot: Optional[Dict[str, Any]] = None
    action_source: str
    detected_at: datetime


class PaginatedAnomalyResponse(BaseModel):
    """Paginated anomaly history response for GET /api/v1/intelligence/anomalies."""

    items: List[AnomalyEventResponse]
    total: int = Field(..., ge=0)
    limit: int = Field(..., ge=1)
    offset: int = Field(..., ge=0)
    severity_counts: Dict[str, int]
    type_counts: Dict[str, int]


class AnomalyScanRequest(BaseModel):
    """Optional scan target date (defaults to today)."""

    scan_date: Optional[date] = None
    emit_alerts: bool = True


class AnomalyScanResponse(BaseModel):
    """Summary returned by POST /api/v1/intelligence/anomalies/scan."""

    scan_date: date
    detected_count: int = Field(..., ge=0)
    created_count: int = Field(..., ge=0)
    deduplicated_count: int = Field(..., ge=0)
    alerts_created_count: int = Field(..., ge=0)
    alerts_suppressed_count: int = Field(..., ge=0)
    applied_config: AnomalyConfigResponse
    events: List[AnomalyEventResponse]
