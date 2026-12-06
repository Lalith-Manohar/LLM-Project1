"""M14 Predictive Planner FastAPI Routes (/api/v1/planner/*).

Visible in UI workspaces: store_manager, inventory_staff, purchase_manager.
Hidden from finance_staff (enforced per modules.ts alignment).
"""

import logging
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.api.routes.categories import get_audit_service
from app.core.provenance import RequestProvenance, get_request_provenance
from app.db.session import get_db
from app.schemas.planner import (
    EvaluateSkuRequest,
    EvaluateSkuResponse,
    PlannerRecommendationsResponse,
    PlannerRefreshRequest,
    PlannerRefreshResponse,
    RiskStatus,
)
from app.services.contracts import AuditServiceProtocol
from app.services.planner_service import (
    PlannerConflictError,
    PlannerSkuNotFoundError,
    PlannerValidationError,
    planner_service,
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/planner", tags=["M14 Predictive Planner"])

M14_ALLOWED_WORKSPACES = {"store_manager", "inventory_staff", "purchase_manager"}


def require_m14_workspace(
    provenance: RequestProvenance = Depends(get_request_provenance),
) -> RequestProvenance:
    """Aligns M14 route access with modules.ts (hidden from Finance Staff)."""
    if provenance.selected_workspace is not None and provenance.selected_workspace not in M14_ALLOWED_WORKSPACES:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=(
                f"M14 Predictive Planner is not available in workspace '{provenance.workspace_label}'. "
                "Approved workspaces: Store Manager (Admin), Inventory Staff, Purchase Manager."
            ),
        )
    return provenance


@router.get(
    "/recommendations",
    response_model=PlannerRecommendationsResponse,
    summary="Evaluate all active M01 SKUs for stockout risk and replenishment",
    description=(
        "Combines M12 demand forecasts, M09 5-metric live warehouse stock (Physical, Reserved, "
        "Available, Incoming from approved POs only, Projected Available), and M02 verified "
        "supplier lead times (UNAVAILABLE when missing — never invented)."
    ),
)
def get_planner_recommendations(
    horizon_days: int = Query(default=30, description="Forecast horizon in days (7, 15, 30, or 90)"),
    risk_status: Optional[RiskStatus] = Query(default=None, description="Filter by CRITICAL, ELEVATED, SAFE, or UNAVAILABLE"),
    search: Optional[str] = Query(default=None, description="Search by stock_code or description"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
    provenance: RequestProvenance = Depends(require_m14_workspace),
    db: Session = Depends(get_db),
) -> PlannerRecommendationsResponse:
    try:
        return planner_service.get_recommendations(
            db,
            horizon_days=horizon_days,
            risk_filter=risk_status,
            search=search,
            page=page,
            page_size=page_size,
        )
    except PlannerValidationError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc
    except Exception as exc:
        logger.error("Unexpected M14 recommendations error: %s", exc, exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Predictive planner evaluation failed: {str(exc)}",
        ) from exc


@router.post(
    "/evaluate-sku",
    response_model=EvaluateSkuResponse,
    summary="Evaluate a single M01 SKU with full replenishment calculation transparency",
)
def evaluate_planner_sku(
    request: EvaluateSkuRequest,
    provenance: RequestProvenance = Depends(require_m14_workspace),
    db: Session = Depends(get_db),
) -> EvaluateSkuResponse:
    try:
        return planner_service.evaluate_sku(db, request=request, provenance=provenance)
    except PlannerSkuNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except PlannerValidationError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc
    except Exception as exc:
        logger.error("Unexpected M14 single-SKU evaluation error: %s", exc, exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Single-SKU planner evaluation failed: {str(exc)}",
        ) from exc


@router.post(
    "/refresh",
    response_model=PlannerRefreshResponse,
    summary="Batch-evaluate active SKUs and dispatch deduplicated SYS-03 stockout alerts (M14-13)",
)
def refresh_planner_portfolio(
    payload: Optional[PlannerRefreshRequest] = None,
    provenance: RequestProvenance = Depends(require_m14_workspace),
    db: Session = Depends(get_db),
    audit_service: AuditServiceProtocol = Depends(get_audit_service),
) -> PlannerRefreshResponse:
    req = payload or PlannerRefreshRequest()
    try:
        return planner_service.refresh_portfolio(
            db,
            horizon_days=req.horizon_days,
            search=req.search,
            provenance=provenance,
            audit_service=audit_service,
        )
    except PlannerValidationError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc
    except PlannerConflictError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    except Exception as exc:
        logger.error("Unexpected M14 portfolio refresh error: %s", exc, exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Portfolio refresh failed: {str(exc)}",
        ) from exc
