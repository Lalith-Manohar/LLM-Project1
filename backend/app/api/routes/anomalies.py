"""FastAPI Routes for M15 — Anomaly Detection (/api/v1/intelligence/anomalies* & /api/v1/settings/anomalies*)."""

from datetime import date
import logging
from typing import Optional

from fastapi import APIRouter, Depends, Header, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.api.routes.categories import _normalize_workspace_header, get_audit_service
from app.db.session import get_db
from app.schemas.anomaly import (
    AnomalyConfigResponse,
    AnomalyConfigUpdate,
    AnomalySeverityLiteral,
    AnomalyTypeLiteral,
    DetectionMethodLiteral,
    AnomalyScanRequest,
    AnomalyScanResponse,
    PaginatedAnomalyResponse,
)
from app.services.anomaly_service import AnomalyValidationError, anomaly_service
from app.services.contracts import AuditServiceProtocol

logger = logging.getLogger(__name__)
anomalies_router = APIRouter(prefix="/intelligence/anomalies", tags=["M15 Anomaly Detection"])
anomaly_settings_router = APIRouter(prefix="/settings/anomalies", tags=["M15 Anomaly Settings"])


def _handle_anomaly_error(exc: Exception) -> HTTPException:
    if isinstance(exc, AnomalyValidationError):
        return HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc))
    logger.error("Unexpected M15 anomaly detection error: %s", exc, exc_info=True)
    return HTTPException(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        detail="An unexpected error occurred in M15 Anomaly Detection.",
    )


@anomalies_router.get(
    "",
    response_model=PaginatedAnomalyResponse,
    summary="List & Filter Anomaly Events (M15-10)",
)
def list_anomalies(
    anomaly_type: Optional[AnomalyTypeLiteral] = Query(default=None),
    detection_method: Optional[DetectionMethodLiteral] = Query(default=None),
    severity: Optional[AnomalySeverityLiteral] = Query(default=None),
    product_id: Optional[int] = Query(default=None, ge=1),
    start_date: Optional[date] = Query(default=None),
    end_date: Optional[date] = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
) -> PaginatedAnomalyResponse:
    try:
        return anomaly_service.list_anomalies(
            db=db,
            anomaly_type=anomaly_type,
            detection_method=detection_method,
            severity=severity,
            product_id=product_id,
            start_date=start_date,
            end_date=end_date,
            limit=limit,
            offset=offset,
        )
    except Exception as exc:
        raise _handle_anomaly_error(exc) from exc


@anomalies_router.post(
    "/scan",
    response_model=AnomalyScanResponse,
    summary="Run Hybrid Anomaly Scan & Persist Immutable Events (M15-01..05, M15-08..09, M15-11..12)",
)
def run_anomaly_scan(
    payload: Optional[AnomalyScanRequest] = None,
    x_nexora_workspace: Optional[str] = Header(default=None, alias="X-NEXORA-Workspace"),
    x_operator_ref: Optional[str] = Header(default=None, alias="X-Operator-Ref"),
    x_correlation_id: Optional[str] = Header(default=None, alias="X-Correlation-ID"),
    db: Session = Depends(get_db),
    audit_service: AuditServiceProtocol = Depends(get_audit_service),
) -> AnomalyScanResponse:
    req = payload or AnomalyScanRequest()
    try:
        return anomaly_service.run_scan(
            db=db,
            audit_service=audit_service,
            scan_date=req.scan_date,
            emit_alerts=req.emit_alerts,
            workspace=_normalize_workspace_header(x_nexora_workspace),
            operator_ref=x_operator_ref,
            correlation_id=x_correlation_id,
        )
    except Exception as exc:
        raise _handle_anomaly_error(exc) from exc


@anomaly_settings_router.get(
    "",
    response_model=AnomalyConfigResponse,
    summary="Get Bounded Anomaly Detection Configuration (M15-06, M15-07)",
)
def get_anomaly_config(db: Session = Depends(get_db)) -> AnomalyConfigResponse:
    try:
        return anomaly_service.get_config(db)
    except Exception as exc:
        raise _handle_anomaly_error(exc) from exc


@anomaly_settings_router.put(
    "",
    response_model=AnomalyConfigResponse,
    summary="Update Bounded Anomaly Detection Configuration (DDR-08, Tier 1 Audit)",
)
def update_anomaly_config(
    payload: AnomalyConfigUpdate,
    x_nexora_workspace: Optional[str] = Header(default=None, alias="X-NEXORA-Workspace"),
    x_operator_ref: Optional[str] = Header(default=None, alias="X-Operator-Ref"),
    x_correlation_id: Optional[str] = Header(default=None, alias="X-Correlation-ID"),
    db: Session = Depends(get_db),
    audit_service: AuditServiceProtocol = Depends(get_audit_service),
) -> AnomalyConfigResponse:
    try:
        return anomaly_service.update_config(
            db=db,
            payload=payload,
            audit_service=audit_service,
            workspace=_normalize_workspace_header(x_nexora_workspace),
            operator_ref=x_operator_ref,
            correlation_id=x_correlation_id,
        )
    except Exception as exc:
        raise _handle_anomaly_error(exc) from exc


@anomaly_settings_router.post(
    "/reset",
    response_model=AnomalyConfigResponse,
    summary="Reset Anomaly Configuration to System Defaults (DDR-08, Tier 1 Audit)",
)
def reset_anomaly_config(
    x_nexora_workspace: Optional[str] = Header(default=None, alias="X-NEXORA-Workspace"),
    x_operator_ref: Optional[str] = Header(default=None, alias="X-Operator-Ref"),
    x_correlation_id: Optional[str] = Header(default=None, alias="X-Correlation-ID"),
    db: Session = Depends(get_db),
    audit_service: AuditServiceProtocol = Depends(get_audit_service),
) -> AnomalyConfigResponse:
    try:
        return anomaly_service.reset_config(
            db=db,
            audit_service=audit_service,
            workspace=_normalize_workspace_header(x_nexora_workspace),
            operator_ref=x_operator_ref,
            correlation_id=x_correlation_id,
        )
    except Exception as exc:
        raise _handle_anomaly_error(exc) from exc
