"""FastAPI Routes for SYS-02 — Centralized History & Audit (/api/v1/history*).

Read-only endpoints exposing immutable `audit_logs` and Tier 2 `audit_outbox`
diagnostics. No UPDATE, DELETE, or manual dead-letter replay endpoints exist.
"""

from datetime import date
import logging
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.core.provenance import RequestProvenance, get_request_provenance
from app.db.session import get_db
from app.schemas.audit import (
    AuditLogItem,
    AuditLogListResponse,
    AuditOutboxItem,
    AuditOutboxListResponse,
    AuditOutboxStatusCounts,
)
from app.services.audit_service import audit_service, redact_sensitive_audit_data

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/history", tags=["SYS-02 Centralized History & Audit"])


def _require_store_manager(provenance: RequestProvenance) -> None:
    if provenance.selected_workspace != "store_manager":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=(
                "SYS-02 cross-module audit history and outbox diagnostics require "
                "'Store Manager (Admin)' workspace context (X-NEXORA-Workspace)."
            ),
        )


@router.get(
    "",
    response_model=AuditLogListResponse,
    summary="Query Immutable Audit History (SYS-02)",
    description=(
        "Returns paginated, filtered records from immutable `audit_logs` with sensitive "
        "fields redacted. Requires Store Manager (Admin) workspace context."
    ),
)
def list_audit_history(
    module: Optional[str] = Query(default=None, max_length=64),
    action: Optional[str] = Query(default=None, max_length=64),
    entity_type: Optional[str] = Query(default=None, max_length=64),
    entity_id: Optional[str] = Query(default=None, max_length=64),
    outcome: Optional[str] = Query(default=None, max_length=32),
    audit_tier: Optional[str] = Query(default=None, max_length=32),
    selected_workspace: Optional[str] = Query(default=None, max_length=32),
    correlation_id: Optional[str] = Query(default=None, max_length=64),
    start_date: Optional[date] = Query(default=None),
    end_date: Optional[date] = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    provenance: RequestProvenance = Depends(get_request_provenance),
    db: Session = Depends(get_db),
) -> AuditLogListResponse:
    _require_store_manager(provenance)
    rows, total = audit_service.list_audit_logs(
        db,
        module=module,
        action=action,
        entity_type=entity_type,
        entity_id=entity_id,
        outcome=outcome,
        audit_tier=audit_tier,
        selected_workspace=selected_workspace,
        correlation_id=correlation_id,
        start_date=start_date,
        end_date=end_date,
        limit=limit,
        offset=offset,
    )
    items = [
        AuditLogItem(
            id=int(r.id),
            timestamp=r.timestamp.isoformat() if hasattr(r.timestamp, "isoformat") else str(r.timestamp),
            module=r.module,
            action=r.action,
            entity_type=r.entity_type,
            entity_id=r.entity_id,
            outcome=r.outcome,
            audit_tier=r.audit_tier,
            action_source=r.action_source,
            selected_workspace=r.selected_workspace,
            operator_ref=r.operator_ref,
            correlation_id=r.correlation_id,
            idempotency_key=r.idempotency_key,
            before_values=redact_sensitive_audit_data(r.before_values),
            after_values=redact_sensitive_audit_data(r.after_values),
            error_summary=r.error_summary,
        )
        for r in rows
    ]
    return AuditLogListResponse(
        items=items,
        total=total,
        limit=limit,
        offset=offset,
        workspace_context=provenance.workspace_label,
        correlation_id=provenance.correlation_id,
    )


@router.get(
    "/outbox",
    response_model=AuditOutboxListResponse,
    summary="Inspect Tier 2 Audit Outbox Diagnostics (SYS-02)",
    description=(
        "Returns aggregate status counts and paginated rows from `audit_outbox` with sensitive "
        "payload fields redacted. Manual replay remains disabled until server-side auth exists."
    ),
)
def list_audit_outbox(
    status_filter: Optional[str] = Query(default=None, alias="status", max_length=32),
    correlation_id: Optional[str] = Query(default=None, max_length=64),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    provenance: RequestProvenance = Depends(get_request_provenance),
    db: Session = Depends(get_db),
) -> AuditOutboxListResponse:
    _require_store_manager(provenance)
    rows, total, counts = audit_service.list_outbox_entries(
        db,
        status=status_filter,
        correlation_id=correlation_id,
        limit=limit,
        offset=offset,
    )
    items = [
        AuditOutboxItem(
            id=int(r.id),
            idempotency_key=r.idempotency_key,
            correlation_id=r.correlation_id,
            status=r.status,
            retry_count=int(r.retry_count),
            max_retries=int(r.max_retries),
            next_retry_at=r.next_retry_at.isoformat() if r.next_retry_at else None,
            last_error=r.last_error,
            created_at=r.created_at.isoformat() if hasattr(r.created_at, "isoformat") else str(r.created_at),
            updated_at=r.updated_at.isoformat() if hasattr(r.updated_at, "isoformat") else str(r.updated_at),
            payload=redact_sensitive_audit_data(r.payload if isinstance(r.payload, dict) else {}),
        )
        for r in rows
    ]
    return AuditOutboxListResponse(
        status_counts=AuditOutboxStatusCounts(**counts),
        items=items,
        total=total,
        limit=limit,
        offset=offset,
        workspace_context=provenance.workspace_label,
        correlation_id=provenance.correlation_id,
    )
