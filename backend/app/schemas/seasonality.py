"""Pydantic v2 Request & Response Schemas for M07 — Seasonal Demand Calendar."""

from decimal import Decimal
from typing import List, Optional

from pydantic import BaseModel, Field

from app.schemas.analytics import (
    CurrencyCode,
    DataSpanMetadata,
    SingleSourceOrigin,
    SourceOriginFilter,
)

NON_GUARANTEE_DISCLAIMER = (
    "Observed historical patterns only; past seasonal demand surges or weekday "
    "concentrations do not guarantee future recurrence."
)


class CoverageWarning(BaseModel):
    """Explicit data coverage and sparsity disclosure."""

    is_sparse: bool = Field(..., description="True when observed span is short or coverage is thin")
    observed_days: int = Field(..., ge=0, description="Distinct calendar days with >= 1 gross positive sale")
    span_days: int = Field(..., ge=0, description="Total calendar days in the evaluated span")
    warning_message: Optional[str] = Field(
        None,
        description="Human-readable warning for sparse, new, or partial-boundary data",
    )


class WeekdayDemandPoint(BaseModel):
    """Aggregated gross positive demand for a single weekday (Mon-Sun)."""

    weekday_index: int = Field(..., ge=0, le=6, description="0=Monday .. 6=Sunday")
    weekday_name: str = Field(..., description="Short weekday label (Mon..Sun)")
    gross_units: Decimal = Field(..., description="Total gross positive units sold (DECIMAL 14,4)")
    gross_revenue: Decimal = Field(..., description="Total gross positive revenue (DECIMAL 12,2)")
    calendar_day_count: int = Field(..., ge=0, description="Calendar occurrences of this weekday in span")
    zero_demand_days: int = Field(..., ge=0, description="Calendar occurrences with zero gross positive sales")
    average_daily_units: Decimal = Field(..., description="gross_units / calendar_day_count (DECIMAL 14,4)")
    average_daily_revenue: Decimal = Field(..., description="gross_revenue / calendar_day_count (DECIMAL 12,2)")
    share_pct: Optional[Decimal] = Field(
        None,
        description="Percentage share of total gross units; null when total_gross_units is 0",
    )


class SourceDayOfWeekBlock(BaseModel):
    """Weekday demand distribution isolated to a single source_origin and currency."""

    source_origin: SingleSourceOrigin
    currency: CurrencyCode
    label: str
    data_span: DataSpanMetadata
    total_gross_units: Decimal
    total_gross_revenue: Decimal
    coverage: CoverageWarning
    weekdays: List[WeekdayDemandPoint]


class SeasonalityDayOfWeekResponse(BaseModel):
    """Response for GET /api/v1/intelligence/seasonality/day-of-week."""

    disclaimer: str = NON_GUARANTEE_DISCLAIMER
    sources: List[SourceDayOfWeekBlock]


class HeatmapCell(BaseModel):
    """Single Month (1-12) x Weekday (0-6) cell in the 84-cell matrix."""

    month: int = Field(..., ge=1, le=12)
    month_name: str
    weekday_index: int = Field(..., ge=0, le=6)
    weekday_name: str
    gross_units: Decimal
    gross_revenue: Decimal
    calendar_day_count: int = Field(..., ge=0)
    average_daily_units: Decimal
    is_partial_month: bool = False


class SourceHeatmapBlock(BaseModel):
    """12x7 Month x Weekday heatmap isolated to a single source_origin and currency."""

    source_origin: SingleSourceOrigin
    currency: CurrencyCode
    label: str
    data_span: DataSpanMetadata
    total_gross_units: Decimal
    total_gross_revenue: Decimal
    partial_months: List[int] = Field(default_factory=list)
    cells: List[HeatmapCell]


class SeasonalityHeatmapResponse(BaseModel):
    """Response for GET /api/v1/intelligence/seasonality/heatmap."""

    disclaimer: str = NON_GUARANTEE_DISCLAIMER
    sources: List[SourceHeatmapBlock]


class MonthlyDemandPoint(BaseModel):
    """Aggregated monthly demand and seasonal index ratio."""

    month: int = Field(..., ge=1, le=12)
    month_name: str
    gross_units: Decimal
    gross_revenue: Decimal
    calendar_day_count: int = Field(..., ge=0)
    average_daily_units: Decimal
    seasonal_index: Optional[Decimal] = Field(
        None,
        description="month average_daily_units / overall_daily_average; null when baseline is 0",
    )
    is_surge: bool = False
    is_partial_month: bool = False


class YearlyOverlayPoint(BaseModel):
    """Single month point within a historical year overlay series."""

    month: int = Field(..., ge=1, le=12)
    month_name: str
    gross_units: Optional[Decimal] = None
    gross_revenue: Optional[Decimal] = None
    average_daily_units: Optional[Decimal] = None
    calendar_day_count: int = Field(..., ge=0)
    is_available: bool
    is_partial_month: bool = False


class YearlyOverlaySeries(BaseModel):
    """12-month series for a single calendar year."""

    year: int
    points: List[YearlyOverlayPoint]


class SourceMonthlyBlock(BaseModel):
    """Monthly seasonal indices, surge flags, and multi-year overlays for one source."""

    source_origin: SingleSourceOrigin
    currency: CurrencyCode
    label: str
    data_span: DataSpanMetadata
    surge_threshold: Decimal
    overall_daily_average: Decimal
    coverage: CoverageWarning
    months: List[MonthlyDemandPoint]
    yearly_overlays: List[YearlyOverlaySeries]


class SeasonalityMonthlyResponse(BaseModel):
    """Response for GET /api/v1/intelligence/seasonality/monthly."""

    disclaimer: str = NON_GUARANTEE_DISCLAIMER
    sources: List[SourceMonthlyBlock]


class PeriodWindowSummary(BaseModel):
    """Gross positive demand summary for one comparison window."""

    start_date: str
    end_date: str
    calendar_days: int = Field(..., ge=0)
    gross_units: Decimal
    gross_revenue: Decimal
    average_daily_units: Decimal


class SourceCompareBlock(BaseModel):
    """Period B vs Period A comparison isolated to a single source_origin and currency."""

    source_origin: SingleSourceOrigin
    currency: CurrencyCode
    label: str
    period_a: PeriodWindowSummary
    period_b: PeriodWindowSummary
    units_delta: Decimal
    units_delta_pct: Optional[Decimal] = None
    revenue_delta: Decimal
    revenue_delta_pct: Optional[Decimal] = None
    daily_velocity_delta: Decimal
    daily_velocity_delta_pct: Optional[Decimal] = None


class SeasonalityCompareResponse(BaseModel):
    """Response for GET /api/v1/intelligence/seasonality/compare."""

    disclaimer: str = NON_GUARANTEE_DISCLAIMER
    sources: List[SourceCompareBlock]


__all__ = [
    "CoverageWarning",
    "HeatmapCell",
    "MonthlyDemandPoint",
    "NON_GUARANTEE_DISCLAIMER",
    "PeriodWindowSummary",
    "SeasonalityCompareResponse",
    "SeasonalityDayOfWeekResponse",
    "SeasonalityHeatmapResponse",
    "SeasonalityMonthlyResponse",
    "SourceCompareBlock",
    "SourceDayOfWeekBlock",
    "SourceHeatmapBlock",
    "SourceMonthlyBlock",
    "SourceOriginFilter",
    "WeekdayDemandPoint",
    "YearlyOverlayPoint",
    "YearlyOverlaySeries",
]
