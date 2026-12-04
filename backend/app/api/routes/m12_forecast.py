"""M12 Demand Forecasting — Operational SKU Lookup & MySQL Persistence Routes (/api/v1/forecast/*).

Complements existing UCI baseline routes in `forecast.py` without modifying them.
Visible in all 4 workspaces: store_manager, inventory_staff, purchase_manager, finance_staff.
"""

import logging
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Path, Query, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.provenance import RequestProvenance, get_request_provenance
from app.db.session import get_db
from app.schemas.forecast import SUPPORTED_HORIZONS
from app.schemas.m12_forecast import CatalogSkuListResponse, SkuForecastLookupResponse
from app.services.forecast_persistence_service import (
    SkuNotFoundError,
    forecast_persistence_service,
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/forecast", tags=["M12 Demand Forecasting"])


class OperationalPredictRequest(BaseModel):
    """Request body for operational M12 SKU forecast generation & optional MySQL persistence."""

    sku_id: str = Field(..., min_length=1, max_length=50, description="M01 product_id or stock_code")
    horizons: List[int] = Field(default_factory=lambda: list(SUPPORTED_HORIZONS))
    persist: bool = Field(default=True, description="Persist forecast rows to MySQL forecasts table")


@router.get(
    "/catalog-skus",
    response_model=CatalogSkuListResponse,
    summary="Searchable M01 & UCI SKU catalog for M12 forecasting",
)
def list_forecast_catalog_skus(
    search: Optional[str] = Query(default=None, description="Filter by stock_code or description"),
    limit: int = Query(default=30, ge=1, le=100),
    provenance: RequestProvenance = Depends(get_request_provenance),
    db: Session = Depends(get_db),
) -> CatalogSkuListResponse:
    items = forecast_persistence_service.list_catalog_skus(db, search=search, limit=limit)
    return CatalogSkuListResponse(
        items=items,
        total=len(items),
        metadata={"workspace": provenance.selected_workspace, "correlation_id": provenance.correlation_id},
    )


@router.get(
    "/sku/{sku_id}",
    response_model=SkuForecastLookupResponse,
    summary="Get multi-horizon demand forecast for an M01 or UCI SKU",
    description=(
        "Resolves an SKU by numeric M01 product_id or stock_code, runs read-only ML inference "
        "(or operational/persisted fallback for non-UCI SKUs), clamps all outputs >= 0, "
        "and optionally persists results to MySQL `forecasts` and `model_runs`."
    ),
)
def get_sku_forecast(
    sku_id: str = Path(..., min_length=1, max_length=50),
    horizons: Optional[List[int]] = Query(default=None, description="Subset of [7, 15, 30, 90]"),
    persist: bool = Query(default=False, description="Persist generated forecast into MySQL"),
    provenance: RequestProvenance = Depends(get_request_provenance),
    db: Session = Depends(get_db),
) -> SkuForecastLookupResponse:
    if horizons:
        invalid = [h for h in horizons if h not in SUPPORTED_HORIZONS]
        if invalid:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=f"Unsupported horizon(s): {invalid}. Supported: {SUPPORTED_HORIZONS}.",
            )
    try:
        return forecast_persistence_service.get_or_generate_sku_forecast(
            db,
            sku_identifier=sku_id,
            horizons=horizons or list(SUPPORTED_HORIZONS),
            persist=persist,
            provenance=provenance,
        )
    except SkuNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except Exception as exc:
        logger.error("Unexpected M12 SKU forecast error for '%s': %s", sku_id, exc, exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to generate SKU forecast: {str(exc)}",
        ) from exc


@router.post(
    "/operational/predict",
    response_model=SkuForecastLookupResponse,
    summary="Generate & persist operational M12 SKU forecast",
)
def predict_operational_sku(
    payload: OperationalPredictRequest,
    provenance: RequestProvenance = Depends(get_request_provenance),
    db: Session = Depends(get_db),
) -> SkuForecastLookupResponse:
    invalid = [h for h in payload.horizons if h not in SUPPORTED_HORIZONS]
    if invalid:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Unsupported horizon(s): {invalid}. Supported: {SUPPORTED_HORIZONS}.",
        )
    try:
        return forecast_persistence_service.get_or_generate_sku_forecast(
            db,
            sku_identifier=payload.sku_id,
            horizons=payload.horizons,
            persist=payload.persist,
            provenance=provenance,
        )
    except SkuNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except Exception as exc:
        logger.error("Unexpected M12 operational predict error for '%s': %s", payload.sku_id, exc, exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Operational forecast prediction failed: {str(exc)}",
        ) from exc
