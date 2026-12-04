"""FastAPI Routes for M16 — Return Intelligence."""

from datetime import date
from typing import Optional

from fastapi import APIRouter, Depends, Header, HTTPException, Path, Query, status
from sqlalchemy.orm import Session

from app.api.routes.categories import _normalize_workspace_header, get_audit_service
from app.db.session import get_db
from app.schemas.returns import (
    PaginatedReturnResponse,
    ReturnClassificationLiteral,
    ReturnCreateInput,
    ReturnDispositionLiteral,
    ReturnIntelligenceSummaryResponse,
    ReturnResponse,
)
from app.services.contracts import AuditServiceProtocol
from app.services.return_service import (
    ReturnConflictError,
    ReturnForbiddenError,
    ReturnNotFoundError,
    ReturnValidationError,
    m16_return_service,
)

returns_router = APIRouter(prefix="/returns", tags=["M16 Return Intelligence"])
returns_intelligence_router = APIRouter(
    prefix="/intelligence/returns", tags=["M16 Return Intelligence"]
)


def _handle_return_error(exc: Exception) -> HTTPException:
    if isinstance(exc, ReturnNotFoundError):
        return HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))
    if isinstance(exc, ReturnForbiddenError):
        return HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc))
    if isinstance(exc, ReturnConflictError):
        return HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc))
    if isinstance(exc, ReturnValidationError):
        return HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc))
    return HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(exc))


@returns_router.post(
    "",
    response_model=ReturnResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create and process a customer return",
)
def create_return(
    payload: ReturnCreateInput,
    db: Session = Depends(get_db),
    audit_service: AuditServiceProtocol = Depends(get_audit_service),
    x_nexora_workspace: Optional[str] = Header(default=None, alias="X-NEXORA-Workspace"),
    x_correlation_id: Optional[str] = Header(default=None, alias="X-Correlation-ID"),
) -> ReturnResponse:
    try:
        return m16_return_service.create_return(
            db,
            payload,
            audit_service=audit_service,
            correlation_id=x_correlation_id,
            workspace_header=_normalize_workspace_header(x_nexora_workspace),
        )
    except Exception as exc:
        raise _handle_return_error(exc)


@returns_router.get(
    "",
    response_model=PaginatedReturnResponse,
    summary="List customer returns with pagination and filters",
)
def list_returns(
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=100),
    order_id: Optional[int] = Query(default=None, ge=1),
    disposition: Optional[ReturnDispositionLiteral] = Query(default=None),
    return_classification: Optional[ReturnClassificationLiteral] = Query(default=None),
    date_from: Optional[date] = Query(default=None),
    date_to: Optional[date] = Query(default=None),
    db: Session = Depends(get_db),
    x_nexora_workspace: Optional[str] = Header(default=None, alias="X-NEXORA-Workspace"),
) -> PaginatedReturnResponse:
    try:
        items, total, cur_page, cur_size, total_pages = m16_return_service.list_returns(
            db,
            workspace=_normalize_workspace_header(x_nexora_workspace),
            page=page,
            page_size=page_size,
            order_id=order_id,
            disposition=disposition,
            return_classification=return_classification,
            date_from=date_from,
            date_to=date_to,
        )
    except Exception as exc:
        raise _handle_return_error(exc)
    return PaginatedReturnResponse(
        items=items, total=total, page=cur_page, page_size=cur_size, total_pages=total_pages
    )


@returns_router.get(
    "/{return_id}",
    response_model=ReturnResponse,
    summary="Get return detail",
)
def get_return(
    return_id: int = Path(..., ge=1),
    db: Session = Depends(get_db),
    x_nexora_workspace: Optional[str] = Header(default=None, alias="X-NEXORA-Workspace"),
) -> ReturnResponse:
    try:
        return m16_return_service.get_return(
            db,
            return_id,
            workspace=_normalize_workspace_header(x_nexora_workspace),
        )
    except Exception as exc:
        raise _handle_return_error(exc)


@returns_intelligence_router.get(
    "/summary",
    response_model=ReturnIntelligenceSummaryResponse,
    summary="Return rate and disposition summary",
)
def get_return_summary(
    db: Session = Depends(get_db),
    x_nexora_workspace: Optional[str] = Header(default=None, alias="X-NEXORA-Workspace"),
) -> ReturnIntelligenceSummaryResponse:
    try:
        return m16_return_service.get_summary(
            db,
            workspace=_normalize_workspace_header(x_nexora_workspace),
        )
    except Exception as exc:
        raise _handle_return_error(exc)
