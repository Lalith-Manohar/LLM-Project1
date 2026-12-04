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
