"""FastAPI Routes for SYS-03 — Smart Alerts (/api/v1/alerts*)."""

import logging
from typing import Optional

from fastapi import APIRouter, Depends, Header, HTTPException, Path, Query, status
from sqlalchemy.orm import Session

from app.api.routes.categories import _normalize_workspace_header, get_audit_service
from app.db.session import get_db
from app.schemas.alert import (
    AlertResponse,
    AlertSeverityLiteral,
    AlertSourceModuleLiteral,
    AlertStatusLiteral,
    PaginatedAlertResponse,
)
from app.services.alert_service import (
    AlertConflictError,
    AlertForbiddenError,
    AlertNotFoundError,
    alert_service,
)
from app.services.contracts import AuditServiceProtocol

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/alerts", tags=["SYS-03 Smart Alerts"])


def _handle_alert_error(exc: Exception) -> HTTPException:
    if isinstance(exc, AlertNotFoundError):
        return HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))
    if isinstance(exc, AlertForbiddenError):
        return HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc))
    if isinstance(exc, AlertConflictError):
        return HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc))
    logger.error("Unexpected SYS-03 alert error: %s", exc, exc_info=True)
    return HTTPException(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        detail="An unexpected error occurred in SYS-03 Smart Alerts.",
    )


@router.get(
    "",
    response_model=PaginatedAlertResponse,
    summary="List & Filter Workspace-Scoped Smart Alerts (SYS-03)",
)
def list_alerts(
    alert_status: Optional[AlertStatusLiteral] = Query(default=None),
    severity: Optional[AlertSeverityLiteral] = Query(default=None),
    source_module: Optional[AlertSourceModuleLiteral] = Query(default=None),
    product_id: Optional[int] = Query(default=None, ge=1),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    x_nexora_workspace: Optional[str] = Header(default=None, alias="X-NEXORA-Workspace"),
    db: Session = Depends(get_db),
) -> PaginatedAlertResponse:
    try:
        return alert_service.list_alerts(
            db=db,
            workspace=_normalize_workspace_header(x_nexora_workspace),
            alert_status=alert_status,
            severity=severity,
            source_module=source_module,
            product_id=product_id,
            limit=limit,
            offset=offset,
        )
    except Exception as exc:
        raise _handle_alert_error(exc) from exc


@router.patch(
    "/{alert_id}/acknowledge",
    response_model=AlertResponse,
    summary="Acknowledge Active Alert (SYS-03, Tier 1 Audit)",
)
def acknowledge_alert(
    alert_id: int = Path(..., ge=1),
    x_nexora_workspace: Optional[str] = Header(default=None, alias="X-NEXORA-Workspace"),
    x_operator_ref: Optional[str] = Header(default=None, alias="X-Operator-Ref"),
    x_correlation_id: Optional[str] = Header(default=None, alias="X-Correlation-ID"),
    db: Session = Depends(get_db),
    audit_service: AuditServiceProtocol = Depends(get_audit_service),
) -> AlertResponse:
    try:
        return alert_service.acknowledge_alert(
            db=db,
            alert_id=alert_id,
            audit_service=audit_service,
            workspace=_normalize_workspace_header(x_nexora_workspace),
            operator_ref=x_operator_ref,
            correlation_id=x_correlation_id,
        )
    except Exception as exc:
        raise _handle_alert_error(exc) from exc


@router.patch(
    "/{alert_id}/resolve",
    response_model=AlertResponse,
    summary="Resolve Active or Acknowledged Alert (SYS-03, Tier 1 Audit)",
)
def resolve_alert(
    alert_id: int = Path(..., ge=1),
    x_nexora_workspace: Optional[str] = Header(default=None, alias="X-NEXORA-Workspace"),
    x_operator_ref: Optional[str] = Header(default=None, alias="X-Operator-Ref"),
    x_correlation_id: Optional[str] = Header(default=None, alias="X-Correlation-ID"),
    db: Session = Depends(get_db),
    audit_service: AuditServiceProtocol = Depends(get_audit_service),
) -> AlertResponse:
    try:
        return alert_service.resolve_alert(
            db=db,
            alert_id=alert_id,
            audit_service=audit_service,
            workspace=_normalize_workspace_header(x_nexora_workspace),
            operator_ref=x_operator_ref,
            correlation_id=x_correlation_id,
        )
    except Exception as exc:
        raise _handle_alert_error(exc) from exc
