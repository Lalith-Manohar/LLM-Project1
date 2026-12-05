"""FastAPI Routes for M13 — Price & Revenue Intelligence (/api/v1/intelligence/*)."""

from datetime import date
from decimal import Decimal
import logging
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.repositories.analytics_repository import AnalyticsDataUnavailableError
from app.schemas.intelligence import (
    GranularityLiteral,
    PriceCorrelationResponse,
    PriceDistributionResponse,
    RevenueContributionResponse,
    SourceOriginLiteral,
)
from app.services.price_revenue_service import (
    IntelligenceValidationError,
    price_revenue_service,
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/intelligence", tags=["M13 Price & Revenue Intelligence"])


def _handle_m13_error(exc: Exception) -> HTTPException:
    if isinstance(exc, IntelligenceValidationError):
        return HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        )
    if isinstance(exc, AnalyticsDataUnavailableError):
        return HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        )
    logger.error("Unexpected M13 intelligence failure: %s", exc, exc_info=True)
    return HTTPException(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        detail="An unexpected error occurred while computing price and revenue intelligence.",
    )


@router.get(
    "/price-distribution",
    response_model=PriceDistributionResponse,
    summary="Unit Price Distribution & Price History (M13-01, M13-05, M13-06, M13-08)",
)
def get_price_distribution(
    source_origin: SourceOriginLiteral = Query(default="operational"),
    category_id: Optional[int] = Query(default=None, ge=1),
    stock_code: Optional[str] = Query(default=None, min_length=1, max_length=50),
    start_date: Optional[date] = Query(default=None),
    end_date: Optional[date] = Query(default=None),
    min_price: Optional[Decimal] = Query(default=None, ge=0),
    max_price: Optional[Decimal] = Query(default=None, ge=0),
    db: Session = Depends(get_db),
) -> PriceDistributionResponse:
    try:
        return price_revenue_service.get_price_distribution(
            db=db,
            source_origin=source_origin,
            category_id=category_id,
            stock_code=stock_code,
            start_date=start_date,
            end_date=end_date,
            min_price=min_price,
            max_price=max_price,
        )
    except Exception as exc:
        raise _handle_m13_error(exc) from exc


@router.get(
    "/price-correlation",
    response_model=PriceCorrelationResponse,
    summary="Quantity-Price Correlation & Comparative Pricing (M13-02, M13-06, M13-07, M13-08)",
)
def get_price_correlation(
    source_origin: SourceOriginLiteral = Query(default="operational"),
    category_id: Optional[int] = Query(default=None, ge=1),
    stock_code: Optional[str] = Query(default=None, min_length=1, max_length=50),
    start_date: Optional[date] = Query(default=None),
    end_date: Optional[date] = Query(default=None),
    min_price: Optional[Decimal] = Query(default=None, ge=0),
    max_price: Optional[Decimal] = Query(default=None, ge=0),
    db: Session = Depends(get_db),
) -> PriceCorrelationResponse:
    try:
        return price_revenue_service.get_price_correlation(
            db=db,
            source_origin=source_origin,
            category_id=category_id,
            stock_code=stock_code,
            start_date=start_date,
            end_date=end_date,
            min_price=min_price,
            max_price=max_price,
        )
    except Exception as exc:
        raise _handle_m13_error(exc) from exc


@router.get(
    "/revenue-contribution",
    response_model=RevenueContributionResponse,
    summary="Revenue by SKU, Pareto Share & Trend Analysis (M13-03, M13-04, M13-06, M13-07)",
)
def get_revenue_contribution(
    source_origin: SourceOriginLiteral = Query(default="operational"),
    category_id: Optional[int] = Query(default=None, ge=1),
    stock_code: Optional[str] = Query(default=None, min_length=1, max_length=50),
    start_date: Optional[date] = Query(default=None),
    end_date: Optional[date] = Query(default=None),
    min_price: Optional[Decimal] = Query(default=None, ge=0),
    max_price: Optional[Decimal] = Query(default=None, ge=0),
    granularity: GranularityLiteral = Query(default="month"),
    limit: int = Query(default=50, ge=1, le=500),
    db: Session = Depends(get_db),
) -> RevenueContributionResponse:
    try:
        return price_revenue_service.get_revenue_contribution(
            db=db,
            source_origin=source_origin,
            category_id=category_id,
            stock_code=stock_code,
            start_date=start_date,
            end_date=end_date,
            min_price=min_price,
            max_price=max_price,
            granularity=granularity,
            limit=limit,
        )
    except Exception as exc:
        raise _handle_m13_error(exc) from exc
