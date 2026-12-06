"""Pydantic schemas for M14 Predictive Planner (DDR-01, DDR-02, DDR-03, DDR-07)."""

from typing import Dict, List, Literal, Optional
from pydantic import BaseModel, Field


RiskStatus = Literal["CRITICAL", "ELEVATED", "SAFE", "UNAVAILABLE"]
LeadTimeSource = Literal["supplier_products", "suppliers", "unavailable"]
PlannerForecastSource = Literal["ml_historical", "persisted_mysql", "operational_fallback"]


class StockMetrics(BaseModel):
    """Five separate inventory metrics mandated by DDR-03."""

    physical_stock: float = Field(..., ge=0.0, description="Physical on-hand quantity (inventory.current_quantity)")
    reserved_stock: float = Field(..., ge=0.0, description="Confirmed unfulfilled order allocations (inventory.reserved_quantity)")
    available_stock: float = Field(..., ge=0.0, description="Physical Stock - Reserved Stock")
    incoming_stock: float = Field(
        ...,
        ge=0.0,
        description="Unreceived quantity on approved / partially_received POs only (DDR-02)",
    )
    projected_available_stock: float = Field(..., ge=0.0, description="Available Stock + Incoming Stock")
    minimum_stock: float = Field(default=10.0, ge=0.0)
    safety_factor: float = Field(default=1.20, ge=1.0)


class SupplierLeadTimeInfo(BaseModel):
    """Verified supplier lead-time resolution per DDR-01 & DDR-07."""

    supplier_id: Optional[int] = None
    supplier_name: Optional[str] = None
    supplier_product_id: Optional[int] = None
    lead_time_days: Optional[int] = Field(
        default=None,
        ge=1,
        le=365,
        description="Verified lead time in days, or None when unavailable (never invented)",
    )
    lead_time_source: LeadTimeSource = "unavailable"
    minimum_order_quantity: Optional[float] = Field(default=None, gt=0.0)
    purchase_price: Optional[float] = Field(default=None, ge=0.0)
    currency_code: str = Field(default="INR")
    is_preferred: bool = False


class ReplenishmentCalculation(BaseModel):
    """Transparent deterministic replenishment math per AGENTS.md Section 6."""

    forecast_horizon_days: int = Field(..., ge=1)
    forecast_demand: float = Field(..., ge=0.0)
    daily_demand_rate: float = Field(..., ge=0.0)
    lead_time_demand: Optional[float] = Field(
        default=None,
        ge=0.0,
        description="(Forecast Demand / Forecast Horizon Days) * Supplier Lead Time Days; None if lead time unavailable",
    )
    safety_factor: float = Field(..., ge=1.0)
    replenishment_risk_threshold: Optional[float] = Field(
        default=None,
        ge=0.0,
        description="Lead-Time Demand * Safety Factor; None if lead time unavailable",
    )
    recommended_reorder_qty: float = Field(..., ge=0.0)
    days_of_cover_available: Optional[float] = Field(default=None, ge=0.0)
    days_of_cover_projected: Optional[float] = Field(default=None, ge=0.0)
    formula_notes: str


class PurchasePlannerHandoff(BaseModel):
    """M11 Purchase Planning Simulator draft PO handoff payload."""

    product_id: int
    stock_code: str
    description: str
    supplier_id: Optional[int] = None
    supplier_name: Optional[str] = None
    supplier_product_id: Optional[int] = None
    recommended_qty: float = Field(..., ge=0.0)
    suggested_order_qty: float = Field(
        ...,
        ge=0.0,
        description="Recommended quantity adjusted upward to supplier MOQ if applicable",
    )
    uom_code: str = "unit"
    estimated_unit_cost: Optional[float] = Field(default=None, ge=0.0)
    estimated_total_cost: Optional[float] = Field(default=None, ge=0.0)
    currency_code: str = "INR"
    risk_status: RiskStatus
    notes: str


class PlannerSkuEvaluation(BaseModel):
    """Complete M14 risk and replenishment evaluation for a single M01 SKU."""

    product_id: int
    stock_code: str
    description: str
    is_active: bool
    is_uci_baseline: bool
    base_uom: str
    stock_metrics: StockMetrics
    supplier_info: SupplierLeadTimeInfo
    forecast_predictions: Dict[int, float]
    forecast_source: PlannerForecastSource
    risk_status: RiskStatus
    horizon_risk_note: Optional[str] = Field(
        default=None,
        description="Separate horizon-based stock note when supplier lead time is UNAVAILABLE",
    )
    calculation: ReplenishmentCalculation
    handoff_payload: PurchasePlannerHandoff


class PlannerRecommendationsSummary(BaseModel):
    """Portfolio-level M14 risk counts."""

    total_evaluated: int = Field(..., ge=0)
    critical_count: int = Field(..., ge=0)
    elevated_count: int = Field(..., ge=0)
    safe_count: int = Field(..., ge=0)
    unavailable_count: int = Field(..., ge=0)
    horizon_days: int
    evaluated_at: str


class PlannerRecommendationsResponse(BaseModel):
    """Paginated M14 predictive planner recommendations across active M01 SKUs."""

    summary: PlannerRecommendationsSummary
    items: List[PlannerSkuEvaluation]
    total: int
    page: int
    page_size: int
    total_pages: int


class EvaluateSkuRequest(BaseModel):
    """Request payload for single-SKU M14 evaluation."""

    product_id: Optional[int] = Field(default=None, ge=1)
    stock_code: Optional[str] = Field(default=None, min_length=1, max_length=50)
    horizon_days: int = Field(default=30, description="Forecast horizon in days (7, 15, 30, or 90)")
    safety_factor_override: Optional[float] = Field(default=None, ge=1.0, le=5.0)
    persist_forecast: bool = Field(default=False)


class EvaluateSkuResponse(BaseModel):
    """Single-SKU M14 evaluation response with full calculation transparency."""

    evaluation: PlannerSkuEvaluation
    persisted_forecast_id: Optional[int] = None


class PlannerRefreshRequest(BaseModel):
    """Request payload for M14-13 batch portfolio refresh and SYS-03 alert dispatch."""

    horizon_days: int = Field(default=30, description="Forecast horizon in days (7, 15, 30, or 90)")
    search: Optional[str] = Field(default=None, description="Optional SKU/description filter")


class PlannerRefreshResponse(BaseModel):
    """Summary of M14-13 batch portfolio refresh and deduplicated SYS-03 alerts."""

    horizon_days: int
    evaluated_skus: int = Field(..., ge=0)
    critical_risks: int = Field(..., ge=0)
    elevated_risks: int = Field(..., ge=0)
    safe_skus: int = Field(..., ge=0)
    unavailable_skus: int = Field(..., ge=0)
    alerts_created: int = Field(..., ge=0)
    alerts_suppressed: int = Field(..., ge=0)
    failures: List[str] = Field(default_factory=list)
    refreshed_at: str
