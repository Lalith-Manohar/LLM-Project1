"""Pydantic v2 Schemas for SYS-02 — Centralized History & Audit (/api/v1/history*)."""

from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


class AuditLogItem(BaseModel):
    """Immutable audit_logs row with sensitive fields redacted."""

    id: int
    timestamp: str
    module: str
    action: str
    entity_type: str
    entity_id: Optional[str] = None
    outcome: str
    audit_tier: str
    action_source: str
    selected_workspace: Optional[str] = None
    operator_ref: Optional[str] = None
    correlation_id: str
    idempotency_key: Optional[str] = None
    before_values: Optional[Dict[str, Any]] = None
    after_values: Optional[Dict[str, Any]] = None
    error_summary: Optional[str] = None


class AuditLogListResponse(BaseModel):
    """Paginated response for GET /api/v1/history."""

    items: List[AuditLogItem]
    total: int = Field(..., ge=0)
    limit: int = Field(..., ge=1, le=200)
    offset: int = Field(..., ge=0)
    coverage_notice: str = Field(
        default=(
            "Records instrumented Tier 1 (fail-closed) and delivered Tier 2 (outbox) governance events. "
            "Uninstrumented actions (e.g. M02 supplier CRUD, fallback forecast persistence, and M08 scheduled snapshots) "
            "are not captured here."
        )
    )
    workspace_context: Optional[str] = None
    correlation_id: str


class AuditOutboxStatusCounts(BaseModel):
    """Aggregate counts by outbox delivery status."""

    pending: int = 0
    retrying: int = 0
    delivered: int = 0
    dead_letter: int = 0


class AuditOutboxItem(BaseModel):
    """Tier 2 audit_outbox diagnostic row with sensitive payload fields redacted."""

    id: int
    idempotency_key: str
    correlation_id: str
    status: str
    retry_count: int = Field(..., ge=0)
    max_retries: int = Field(..., ge=1)
    next_retry_at: Optional[str] = None
    last_error: Optional[str] = None
    created_at: str
    updated_at: str
    payload: Dict[str, Any]


class AuditOutboxListResponse(BaseModel):
    """Paginated response for GET /api/v1/history/outbox."""

    status_counts: AuditOutboxStatusCounts
    items: List[AuditOutboxItem]
    total: int = Field(..., ge=0)
    limit: int = Field(..., ge=1, le=200)
    offset: int = Field(..., ge=0)
    manual_replay_enabled: bool = False
    manual_replay_notice: str = Field(
        default=(
            "Manual dead-letter replay is disabled until server-side authentication and authorization are implemented."
        )
    )
    workspace_context: Optional[str] = None
    correlation_id: str
