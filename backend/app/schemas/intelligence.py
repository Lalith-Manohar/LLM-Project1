"""Pydantic v2 Request & Response Schemas for M13 — Price & Revenue Intelligence.

Enforces strict GBP (uci_historical) vs. INR (operational) isolation, Decimal
monetary precision, read-only EXCL-04 observational disclaimers, and explicit
gross/net revenue reconciliation definitions.
"""

from datetime import date
from decimal import Decimal
from typing import List, Literal, Optional

from pydantic import BaseModel, Field

SourceOriginLiteral = Literal["operational", "uci_historical"]
CurrencyCodeLiteral = Literal["INR", "GBP"]
GranularityLiteral = Literal["day", "week", "month"]
SkuNetRevenueStatusLiteral = Literal["reconciled", "partially_reconciled", "unavailable"]

EXCL_04_DISCLAIMER = (
    "Observational analytics only (EXCL-04): price-quantity correlation and price "
    "intelligence are descriptive and non-causal. NEXORA does not perform autonomous "
    "dynamic pricing or automated markdowns."
)

REVENUE_RECONCILIATION_NOTE = (
    "Gross Revenue sums positive standard TransactionItem.line_total values only "
    "(InvoiceItem is never added to avoid double counting; Refund.amount is cash "
    "disbursement and never subtracted). Operational Net Revenue deducts SKU-level "
    "completed ReturnItem.line_refund and non-return CreditNote amounts without double "
    "subtraction; invoice-level CreditNotes without SKU allocation are reported at the "
    "aggregate level only. UCI Net Revenue deducts return credits from Gross Revenue "
    "while reporting 'C'-prefix cancellations separately."
)


class M13FilterContext(BaseModel):
    """Echoed filter & provenance context for M13 responses."""

    source_origin: SourceOriginLiteral
    currency_code: CurrencyCodeLiteral
    category_id: Optional[int] = None
    stock_code: Optional[str] = None
    start_date: Optional[date] = None
    end_date: Optional[date] = None
    min_price: Optional[Decimal] = None
    max_price: Optional[Decimal] = None


class PriceBandBucket(BaseModel):
    """Histogram bucket for M13-01 Unit Price Distribution."""

    band_label: str
    band_min: Decimal
    band_max: Decimal
    line_count: int = Field(..., ge=0)
    total_units: Decimal


class PriceDistributionSummary(BaseModel):
    """Quantiles and summary statistics for M13-01."""

    sample_count: int = Field(..., ge=0)
    excluded_invalid_price_count: int = Field(..., ge=0)
    min_price: Optional[Decimal] = None
    p25_price: Optional[Decimal] = None
    median_price: Optional[Decimal] = None
    mean_price: Optional[Decimal] = None
    p75_price: Optional[Decimal] = None
    max_price: Optional[Decimal] = None


class PriceHistoryPoint(BaseModel):
    """Realized selling price observation for M13-05 Product Price History."""

    observation_date: date
    stock_code: str
    description: str
    realized_unit_price: Decimal
    quantity: Decimal
    catalog_unit_price: Optional[Decimal] = None


class PriceAnomalyIndicator(BaseModel):
    """Read-only M13-08 price anomaly indicator (zero DB writes)."""

    indicator_type: Literal[
        "catalog_price_deviation",
        "low_revenue_bulk",
        "m15_anomaly_context",
    ]
    severity: Literal["LOW", "MEDIUM", "HIGH", "CRITICAL"]
    stock_code: str
    description: str
    observation_date: date
    observed_unit_price: Optional[Decimal] = None
    baseline_unit_price: Optional[Decimal] = None
    deviation_pct: Optional[Decimal] = None
    quantity: Optional[Decimal] = None
    threshold_rule: str
    m15_anomaly_type: Optional[str] = None
    read_only: bool = True


class PriceDistributionResponse(BaseModel):
    """Response for GET /api/v1/intelligence/price-distribution."""

    filters: M13FilterContext
    has_data: bool
    empty_state_reason: Optional[str] = None
    distribution: PriceDistributionSummary
    price_bands: List[PriceBandBucket]
    price_history: List[PriceHistoryPoint]
    anomaly_indicators: List[PriceAnomalyIndicator]
    disclaimer: str = EXCL_04_DISCLAIMER


class ComparativePriceRow(BaseModel):
    """M13-07 Comparative Price Analysis per SKU."""

    stock_code: str
    description: str
    catalog_unit_price: Optional[Decimal] = None
    avg_realized_unit_price: Optional[Decimal] = None
    latest_po_unit_cost: Optional[Decimal] = None
    realized_vs_catalog_diff_pct: Optional[Decimal] = None
    realized_margin_vs_po_pct: Optional[Decimal] = None
    total_units_sold: Decimal
    observation_count: int = Field(..., ge=0)


class CorrelationScatterPoint(BaseModel):
    """Aggregated price-quantity observation for M13-02."""

    stock_code: str
    unit_price: Decimal
    quantity: Decimal
    observation_date: date


class PriceCorrelationResponse(BaseModel):
    """Response for GET /api/v1/intelligence/price-correlation."""

    filters: M13FilterContext
    has_data: bool
    empty_state_reason: Optional[str] = None
    sample_count: int = Field(..., ge=0)
    pearson_r: Optional[Decimal] = Field(
        None,
        description="Pearson correlation between unit_price and quantity; null when sample < 2 or zero variance.",
    )
    correlation_status: Literal["computed", "zero_variance", "insufficient_data"]
    scatter_sample: List[CorrelationScatterPoint]
    comparative_pricing: List[ComparativePriceRow]
    anomaly_indicators: List[PriceAnomalyIndicator]
    disclaimer: str = EXCL_04_DISCLAIMER


class SkuRevenueRow(BaseModel):
    """M13-03 Revenue by SKU & Pareto contribution."""

    stock_code: str
    description: str
    gross_revenue: Decimal
    return_deduction: Decimal
    net_revenue: Optional[Decimal] = Field(
        None,
        description="SKU net revenue; null if unallocated invoice-level credit notes affect this SKU.",
    )
    net_revenue_status: SkuNetRevenueStatusLiteral
    units_sold: Decimal
    avg_realized_unit_price: Optional[Decimal] = None
    latest_po_unit_cost: Optional[Decimal] = None
    revenue_share_pct: Decimal
    cumulative_pareto_pct: Decimal


class RevenueTrendPoint(BaseModel):
    """M13-04 Revenue Trend Analysis point."""

    period: str
    gross_revenue: Decimal
    return_amount: Decimal
    cancellation_amount: Decimal
    net_revenue: Decimal
    units_sold: Decimal


class RevenueContributionSummary(BaseModel):
    """Aggregate revenue reconciliation summary."""

    total_gross_revenue: Decimal
    total_allocated_return_deductions: Decimal
    total_unallocated_credit_notes: Decimal
    total_cancellation_amount: Decimal
    total_net_revenue: Decimal
    sku_count: int = Field(..., ge=0)
    reconciliation_note: str = REVENUE_RECONCILIATION_NOTE


class RevenueContributionResponse(BaseModel):
    """Response for GET /api/v1/intelligence/revenue-contribution."""

    filters: M13FilterContext
    granularity: GranularityLiteral
    has_data: bool
    empty_state_reason: Optional[str] = None
    summary: RevenueContributionSummary
    sku_revenues: List[SkuRevenueRow]
    revenue_trend: List[RevenueTrendPoint]
    disclaimer: str = EXCL_04_DISCLAIMER
