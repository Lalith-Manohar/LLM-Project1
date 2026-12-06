"""FastAPI Routes for SYS-04 — Reports & Export (/api/v1/reports*)."""

from datetime import date
import io
import logging
from typing import Optional

from fastapi import APIRouter, Depends, Header, HTTPException, Query, status
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.api.routes.categories import _normalize_workspace_header, get_audit_service
from app.db.session import get_db
from app.schemas.report import ExportFormatLiteral, ReportPreviewResponse, ReportTypeLiteral
from app.services.contracts import AuditServiceProtocol
from app.services.report_service import (
    MAX_EXPORT_ROWS,
    ReportForbiddenError,
    ReportValidationError,
    report_service,
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/reports", tags=["SYS-04 Reports & Export"])


def _handle_report_error(exc: Exception) -> HTTPException:
    if isinstance(exc, ReportForbiddenError):
        return HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc))
    if isinstance(exc, ReportValidationError):
        return HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc))
    logger.error("Unexpected SYS-04 report error: %s", exc, exc_info=True)
    return HTTPException(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        detail="An unexpected error occurred in SYS-04 Reports & Export.",
    )


@router.get(
    "",
    response_model=ReportPreviewResponse,
    summary="Paginated Workspace-Scoped Report Preview (SYS-04)",
)
def preview_report(
    report_type: ReportTypeLiteral = Query(...),
    start_date: Optional[date] = Query(default=None),
    end_date: Optional[date] = Query(default=None),
    source_origin: Optional[str] = Query(default=None),
    status_filter: Optional[str] = Query(default=None, alias="status"),
    stock_code: Optional[str] = Query(default=None, min_length=1, max_length=50),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    x_nexora_workspace: Optional[str] = Header(default=None, alias="X-NEXORA-Workspace"),
    db: Session = Depends(get_db),
) -> ReportPreviewResponse:
    try:
        return report_service.preview_report(
            db=db,
            report_type=report_type,
            workspace=_normalize_workspace_header(x_nexora_workspace),
            start_date=start_date,
            end_date=end_date,
            source_origin=source_origin,
            status=status_filter,
            stock_code=stock_code,
            limit=limit,
            offset=offset,
        )
    except Exception as exc:
        raise _handle_report_error(exc) from exc


@router.get(
    "/export",
    summary="Stream Formula-Safe CSV or JSON Report Export (SYS-04, Tier 1 Audit)",
)
def export_report(
    report_type: ReportTypeLiteral = Query(...),
    format: ExportFormatLiteral = Query(default="csv"),
    max_rows: int = Query(default=MAX_EXPORT_ROWS, ge=1),
    start_date: Optional[date] = Query(default=None),
    end_date: Optional[date] = Query(default=None),
    source_origin: Optional[str] = Query(default=None),
    status_filter: Optional[str] = Query(default=None, alias="status"),
    stock_code: Optional[str] = Query(default=None, min_length=1, max_length=50),
    x_nexora_workspace: Optional[str] = Header(default=None, alias="X-NEXORA-Workspace"),
    x_operator_ref: Optional[str] = Header(default=None, alias="X-Operator-Ref"),
    x_correlation_id: Optional[str] = Header(default=None, alias="X-Correlation-ID"),
    db: Session = Depends(get_db),
    audit_service: AuditServiceProtocol = Depends(get_audit_service),
) -> StreamingResponse:
    try:
        content, media_type, filename = report_service.export_report(
            db=db,
            report_type=report_type,
            export_format=format,
            audit_service=audit_service,
            workspace=_normalize_workspace_header(x_nexora_workspace),
            operator_ref=x_operator_ref,
            correlation_id=x_correlation_id,
            start_date=start_date,
            end_date=end_date,
            source_origin=source_origin,
            status=status_filter,
            stock_code=stock_code,
            max_rows=max_rows,
        )
        return StreamingResponse(
            io.BytesIO(content),
            media_type=media_type,
            headers={"Content-Disposition": f'attachment; filename="{filename}"'},
        )
    except Exception as exc:
        raise _handle_report_error(exc) from exc
