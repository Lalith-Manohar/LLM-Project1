"""M12 Demand Forecasting — Operational SKU Lookup & MySQL Persistence Routes (/api/v1/forecast/*).

Complements existing UCI baseline routes in `forecast.py` without modifying them.
Visible in all 4 workspaces: store_manager, inventory_staff, purchase_manager, finance_staff.
"""

import logging
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Path, Query, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.routes.categories import _normalize_workspace_header, get_audit_service
from app.core.provenance import RequestProvenance, get_request_provenance
from app.db.session import get_db
from app.schemas.forecast import SUPPORTED_HORIZONS
from app.schemas.m12_forecast import (
    B2BAggregateRequest,
    B2BAggregateResponse,
    CatalogSkuListResponse,
    ForecastHistoryResponse,
    PaginatedQuarantineResponse,
    RetrainRunRequest,
    RetrainRunResponse,
    SkuForecastLookupResponse,
)
from app.services.contracts import AuditServiceProtocol
from app.services.forecast_persistence_service import (
    SkuNotFoundError,
    forecast_persistence_service,
)
from app.services.m12_b2b_service import (
    M12ConflictError,
    M12NotFoundError,
    M12ValidationError,
    m12_b2b_service,
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/forecast", tags=["M12 Demand Forecasting"])
quarantine_router = APIRouter(prefix="/intelligence", tags=["M12 Demand Quarantine"])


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


@router.post(
    "/b2b-aggregate",
    response_model=B2BAggregateResponse,
    summary="Aggregate confirmed B2B orders into daily_demand_observations (M12-26, M12-29, M12-30)",
)
def aggregate_b2b_demand(
    payload: Optional[B2BAggregateRequest] = None,
    provenance: RequestProvenance = Depends(get_request_provenance),
    db: Session = Depends(get_db),
    audit_service: AuditServiceProtocol = Depends(get_audit_service),
) -> B2BAggregateResponse:
    req = payload or B2BAggregateRequest()
    try:
        return m12_b2b_service.aggregate_b2b_demand(
            db=db,
            audit_service=audit_service,
            start_date=req.start_date,
            end_date=req.end_date,
            workspace=_normalize_workspace_header(provenance.selected_workspace),
            operator_ref=provenance.operator_ref,
            correlation_id=provenance.correlation_id,
        )
    except M12ValidationError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc


@router.get(
    "/history/{product_id}",
    response_model=ForecastHistoryResponse,
    summary="Get persisted forecast history for a product (M12-27)",
)
def get_forecast_history(
    product_id: int = Path(..., ge=1),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    provenance: RequestProvenance = Depends(get_request_provenance),
    db: Session = Depends(get_db),
) -> ForecastHistoryResponse:
    try:
        return m12_b2b_service.get_forecast_history(
            db=db,
            product_id=product_id,
            workspace=_normalize_workspace_header(provenance.selected_workspace),
            limit=limit,
            offset=offset,
        )
    except M12NotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.post(
    "/retrain",
    response_model=RetrainRunResponse,
    summary="Run offline/scheduled retraining & drift monitoring (M12-31)",
)
def run_retraining(
    payload: Optional[RetrainRunRequest] = None,
    provenance: RequestProvenance = Depends(get_request_provenance),
    db: Session = Depends(get_db),
    audit_service: AuditServiceProtocol = Depends(get_audit_service),
) -> RetrainRunResponse:
    req = payload or RetrainRunRequest()
    try:
        return m12_b2b_service.run_retraining_and_drift_check(
            db=db,
            audit_service=audit_service,
            horizon_days=req.horizon_days,
            model_version=req.model_version,
            simulate_failure=req.simulate_failure,
            workspace=_normalize_workspace_header(provenance.selected_workspace),
            operator_ref=provenance.operator_ref,
            correlation_id=provenance.correlation_id,
        )
    except M12ValidationError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc
    except M12ConflictError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc


@quarantine_router.get(
    "/demand-quarantine",
    response_model=PaginatedQuarantineResponse,
    summary="List quarantined demand observations (M12-30)",
)
def list_demand_quarantine(
    quarantine_status: Optional[str] = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    provenance: RequestProvenance = Depends(get_request_provenance),
    db: Session = Depends(get_db),
) -> PaginatedQuarantineResponse:
    return m12_b2b_service.list_quarantined_demand(
        db=db,
        workspace=_normalize_workspace_header(provenance.selected_workspace),
        quarantine_status=quarantine_status,
        limit=limit,
        offset=offset,
    )
