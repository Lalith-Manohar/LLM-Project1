"""FastAPI Routes for Phase B Demo User Management (/api/v1/demo-users*).

NOTE: Demonstration-level workspace authorization only — NOT real authentication.
"""

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.api.routes.categories import get_audit_service
from app.core.provenance import RequestProvenance, get_request_provenance
from app.db.session import get_db
from app.schemas.demo_user import (
    DemoUserCreate,
    DemoUserListResponse,
    DemoUserResponse,
    DemoUserStatusUpdate,
    DemoUserUpdate,
)
from app.services.contracts import AuditServiceProtocol
from app.services.demo_user_service import (
    DemoUserConflictError,
    DemoUserForbiddenError,
    DemoUserNotFoundError,
    demo_user_service,
)

router = APIRouter(prefix="/demo-users", tags=["Phase B Demo Users"])


def _handle_error(exc: Exception) -> HTTPException:
    if isinstance(exc, DemoUserForbiddenError):
        return HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc))
    if isinstance(exc, DemoUserNotFoundError):
        return HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))
    if isinstance(exc, DemoUserConflictError):
        return HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc))
    raise exc


@router.get("", response_model=DemoUserListResponse)
def list_demo_users(
    active_only: bool = Query(default=False),
    db: Session = Depends(get_db),
) -> DemoUserListResponse:
    return demo_user_service.list_users(db, active_only=active_only)


@router.post("", response_model=DemoUserResponse, status_code=status.HTTP_201_CREATED)
def create_demo_user(
    payload: DemoUserCreate,
    provenance: RequestProvenance = Depends(get_request_provenance),
    db: Session = Depends(get_db),
    audit_service: AuditServiceProtocol = Depends(get_audit_service),
) -> DemoUserResponse:
    try:
        return demo_user_service.create_user(db, payload, provenance, audit_service)
    except Exception as exc:
        raise _handle_error(exc) from exc


@router.patch("/{user_id}", response_model=DemoUserResponse)
def update_demo_user(
    user_id: int,
    payload: DemoUserUpdate,
    provenance: RequestProvenance = Depends(get_request_provenance),
    db: Session = Depends(get_db),
    audit_service: AuditServiceProtocol = Depends(get_audit_service),
) -> DemoUserResponse:
    try:
        return demo_user_service.update_user(db, user_id, payload, provenance, audit_service)
    except Exception as exc:
        raise _handle_error(exc) from exc


@router.patch("/{user_id}/status", response_model=DemoUserResponse)
def update_demo_user_status(
    user_id: int,
    payload: DemoUserStatusUpdate,
    provenance: RequestProvenance = Depends(get_request_provenance),
    db: Session = Depends(get_db),
    audit_service: AuditServiceProtocol = Depends(get_audit_service),
) -> DemoUserResponse:
    try:
        return demo_user_service.update_status(
            db, user_id, payload.is_active, provenance, audit_service
        )
    except Exception as exc:
        raise _handle_error(exc) from exc


@router.delete("/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_demo_user(
    user_id: int,
    provenance: RequestProvenance = Depends(get_request_provenance),
    db: Session = Depends(get_db),
    audit_service: AuditServiceProtocol = Depends(get_audit_service),
) -> None:
    try:
        demo_user_service.delete_user(db, user_id, provenance, audit_service)
    except Exception as exc:
        raise _handle_error(exc) from exc
