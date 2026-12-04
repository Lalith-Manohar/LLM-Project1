"""FastAPI Routes for M07 — Seasonal Demand Calendar (/api/v1/intelligence/seasonality/*)."""

from datetime import date
from decimal import Decimal
import logging
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status

from app.core.provenance import RequestProvenance, get_request_provenance
from app.repositories.analytics_repository import AnalyticsDataUnavailableError
from app.schemas.analytics import SourceOriginFilter
from app.schemas.seasonality import (
    SeasonalityCompareResponse,
    SeasonalityDayOfWeekResponse,
    SeasonalityHeatmapResponse,
    SeasonalityMonthlyResponse,
)
from app.services.seasonality_service import (
    DEFAULT_SURGE_THRESHOLD,
    SeasonalityValidationError,
    seasonality_service,
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/intelligence/seasonality", tags=["M07 Seasonal Demand Calendar"])


def _handle_seasonality_errors(exc: Exception) -> HTTPException:
    if isinstance(exc, SeasonalityValidationError):
        return HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(exc),
        )
    if isinstance(exc, AnalyticsDataUnavailableError):
        return HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        )
    logger.error("Unexpected M07 seasonality failure: %s", exc, exc_info=True)
    return HTTPException(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        detail="An unexpected error occurred while computing seasonal demand metrics.",
    )


@router.get(
    "/day-of-week",
    response_model=SeasonalityDayOfWeekResponse,
    summary="Weekday Demand Patterns (Mon-Sun)",
)
def get_day_of_week(
    source_origin: SourceOriginFilter = Query(default="all"),
    start_date: Optional[date] = Query(default=None),
    end_date: Optional[date] = Query(default=None),
    stock_code: Optional[str] = Query(default=None),
    category_id: Optional[int] = Query(default=None, ge=1),
    _provenance: RequestProvenance = Depends(get_request_provenance),
) -> SeasonalityDayOfWeekResponse:
    try:
        return seasonality_service.get_day_of_week(
            source_origin=source_origin,
            start_date=start_date,
            end_date=end_date,
            stock_code=stock_code,
            category_id=category_id,
        )
    except Exception as exc:
        raise _handle_seasonality_errors(exc) from exc


@router.get(
    "/heatmap",
    response_model=SeasonalityHeatmapResponse,
    summary="12x7 Month x Weekday Demand Heatmap",
)
def get_heatmap(
    source_origin: SourceOriginFilter = Query(default="all"),
    start_date: Optional[date] = Query(default=None),
    end_date: Optional[date] = Query(default=None),
    stock_code: Optional[str] = Query(default=None),
    category_id: Optional[int] = Query(default=None, ge=1),
    _provenance: RequestProvenance = Depends(get_request_provenance),
) -> SeasonalityHeatmapResponse:
    try:
        return seasonality_service.get_heatmap(
            source_origin=source_origin,
            start_date=start_date,
            end_date=end_date,
            stock_code=stock_code,
            category_id=category_id,
        )
    except Exception as exc:
        raise _handle_seasonality_errors(exc) from exc


@router.get(
    "/monthly",
    response_model=SeasonalityMonthlyResponse,
    summary="Monthly Seasonal Indices, Surges & Multi-Year Overlays",
)
def get_monthly(
    source_origin: SourceOriginFilter = Query(default="all"),
    start_date: Optional[date] = Query(default=None),
    end_date: Optional[date] = Query(default=None),
    stock_code: Optional[str] = Query(default=None),
    category_id: Optional[int] = Query(default=None, ge=1),
    surge_threshold: Decimal = Query(default=DEFAULT_SURGE_THRESHOLD, gt=Decimal("0.00")),
    _provenance: RequestProvenance = Depends(get_request_provenance),
) -> SeasonalityMonthlyResponse:
    try:
        return seasonality_service.get_monthly(
            source_origin=source_origin,
            start_date=start_date,
            end_date=end_date,
            stock_code=stock_code,
            category_id=category_id,
            surge_threshold=surge_threshold,
        )
    except Exception as exc:
        raise _handle_seasonality_errors(exc) from exc


@router.get(
    "/compare",
    response_model=SeasonalityCompareResponse,
    summary="Historical Period-over-Period Comparison",
)
def get_compare(
    period_a_start: date = Query(...),
    period_a_end: date = Query(...),
    period_b_start: date = Query(...),
    period_b_end: date = Query(...),
    source_origin: SourceOriginFilter = Query(default="all"),
    stock_code: Optional[str] = Query(default=None),
    category_id: Optional[int] = Query(default=None, ge=1),
    _provenance: RequestProvenance = Depends(get_request_provenance),
) -> SeasonalityCompareResponse:
    try:
        return seasonality_service.get_compare(
            period_a_start=period_a_start,
            period_a_end=period_a_end,
            period_b_start=period_b_start,
            period_b_end=period_b_end,
            source_origin=source_origin,
            stock_code=stock_code,
            category_id=category_id,
        )
    except Exception as exc:
        raise _handle_seasonality_errors(exc) from exc
