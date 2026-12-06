"""Pydantic schemas for M12 Demand Forecasting operational & SKU lookup endpoints."""

from datetime import date, datetime
from typing import Any, Dict, List, Literal, Optional
from pydantic import BaseModel, Field

from app.schemas.forecast import HorizonPredictionDetail


ForecastSourceType = Literal[
    "ml_historical",
    "persisted_mysql",
    "operational_fallback",
]


class PersistedForecastEntry(BaseModel):
    """Summary of a persisted MySQL forecast row."""

    id: int
    product_id: int
    model_run_id: int
    forecast_date: date
    horizon_days: int
    predicted_quantity: float = Field(..., ge=0.0)
    status_flag: str
    selected_workspace: Optional[str] = None
    action_source: str
    created_at: datetime


class SkuForecastLookupResponse(BaseModel):
    """Unified M12 SKU forecast response supporting both UCI and M01 operational SKUs."""

    sku_id: str = Field(..., description="Requested SKU identifier (stock_code or numeric product_id)")
    product_id: Optional[int] = Field(default=None, description="M01 MySQL product ID if present")
    stock_code: str = Field(..., description="Canonical SKU stock_code")
    description: Optional[str] = Field(default=None, description="Product description from M01 if available")
    is_uci_baseline: bool = Field(default=False, description="Whether SKU exists in historical UCI dataset")
    horizons: List[int] = Field(default_factory=lambda: [7, 15, 30, 90])
    predictions: Dict[int, float] = Field(..., description="Clamped non-negative predicted units per horizon")
    forecast_details: List[HorizonPredictionDetail] = Field(default_factory=list)
    model_version: str
    model_generation: str = Field(default="production")
    source: ForecastSourceType
    persisted_to_db: bool = Field(default=False)
    persisted_runs: List[PersistedForecastEntry] = Field(default_factory=list)
    generated_at: str


class CatalogSkuOption(BaseModel):
    """Searchable SKU option combining M01 catalog products and UCI presets."""

    stock_code: str
    product_id: Optional[int] = None
    description: str
    is_uci_baseline: bool = False
    is_active: bool = True
    source: Literal["m01_catalog", "uci_preset"]


class CatalogSkuListResponse(BaseModel):
    """Paginated/filtered list of SKUs for M12 forecast selection."""

    items: List[CatalogSkuOption]
    total: int
    metadata: Dict[str, Any] = Field(default_factory=dict)


class B2BAggregateRequest(BaseModel):
    """Request to aggregate confirmed B2B orders into daily_demand_observations."""

    start_date: Optional[date] = None
    end_date: Optional[date] = None


class B2BAggregateResponse(BaseModel):
    """Summary of B2B demand aggregation, adjustments, and quarantine capture."""

    observations_upserted: int = Field(..., ge=0)
    quarantined_count: int = Field(..., ge=0)
    adjustments_applied: int = Field(..., ge=0)
    bulk_tender_orders_isolated: int = Field(..., ge=0)
    censored_days_marked: int = Field(..., ge=0)


class ForecastHistoryItem(BaseModel):
    """Persisted Forecast joined with ModelRun evaluation & drift metadata."""

    id: int
    product_id: int
    stock_code: str
    model_run_id: int
    model_name: str
    model_version: str
    drift_status: str
    evaluation_metrics: Dict[str, Any]
    forecast_date: date
    horizon_days: int
    predicted_quantity: float
    status_flag: str
    selected_workspace: Optional[str] = None
    created_at: datetime


class ForecastHistoryResponse(BaseModel):
    """Paginated persisted forecast history for GET /api/v1/forecast/history/{product_id}."""

    product_id: int
    stock_code: str
    items: List[ForecastHistoryItem]
    total: int = Field(..., ge=0)
    limit: int = Field(..., ge=1)
    offset: int = Field(..., ge=0)


class QuarantineItemResponse(BaseModel):
    """Quarantined demand observation for GET /api/v1/intelligence/demand-quarantine."""

    id: int
    source_type: str
    source_reference: str
    product_id: Optional[int] = None
    stock_code: Optional[str] = None
    failure_code: str
    failure_reason: str
    quarantine_status: str
    raw_payload: Dict[str, Any]
    selected_workspace: Optional[str] = None
    quarantined_at: datetime
    resolved_at: Optional[datetime] = None


class PaginatedQuarantineResponse(BaseModel):
    """Paginated demand quarantine records."""

    items: List[QuarantineItemResponse]
    total: int = Field(..., ge=0)
    limit: int = Field(..., ge=1)
    offset: int = Field(..., ge=0)


class RetrainRunRequest(BaseModel):
    """Request to execute an offline/scheduled retraining & drift evaluation run."""

    horizon_days: int = Field(default=30)
    model_version: str = Field(default="b2b_retrain_v1", min_length=1, max_length=50)
    simulate_failure: bool = Field(default=False, description="Testing hook for failed run safety")


class RetrainRunResponse(BaseModel):
    """Result of ModelRun retraining & drift evaluation."""

    model_run_id: int
    horizon_days: int
    model_version: str
    drift_status: str
    is_active: bool
    evaluation_metrics: Dict[str, Any]
    drift_metrics: Dict[str, Any]
