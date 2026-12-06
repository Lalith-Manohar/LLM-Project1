"""Pydantic v2 Request & Response Schemas for SYS-03 — Smart Alerts."""

from datetime import datetime
from typing import Dict, List, Literal, Optional

from pydantic import BaseModel, Field

AlertSourceModuleLiteral = Literal[
    "inventory_control",
    "predictive_planner",
    "anomaly_detection",
    "lifecycle_intelligence",
    "procurement",
    "demand_forecasting",
    "system",
]
AlertSeverityLiteral = Literal["INFO", "WARNING", "ELEVATED", "CRITICAL"]
AlertStatusLiteral = Literal["active", "acknowledged", "resolved"]


class AlertResponse(BaseModel):
    """Single Smart Alert notification record (SYS-03)."""

    id: int
    product_id: Optional[int] = None
    stock_code: Optional[str] = None
    description: Optional[str] = None
    anomaly_event_id: Optional[int] = None
    purchase_order_id: Optional[int] = None
    source_module: AlertSourceModuleLiteral
    alert_type: str
    severity: AlertSeverityLiteral
    dedup_key: Optional[str] = None
    title: str
    message: str
    alert_status: AlertStatusLiteral
    created_source: str
    acknowledged_workspace: Optional[str] = None
    acknowledged_operator_ref: Optional[str] = None
    resolved_workspace: Optional[str] = None
    resolved_operator_ref: Optional[str] = None
    acknowledged_at: Optional[datetime] = None
    resolved_at: Optional[datetime] = None
    created_at: datetime


class PaginatedAlertResponse(BaseModel):
    """Paginated workspace-scoped alert list with active & severity counts.

    Counts (`total`, `active_count`, `severity_counts`) reflect the workspace-scoped
    and filtered result set; `active_count` counts `alert_status == 'active'` within
    the workspace-scoped filter (ignoring `alert_status` filter if omitted, or
    reflecting the filtered set).
    """

    items: List[AlertResponse]
    total: int = Field(..., ge=0)
    active_count: int = Field(..., ge=0)
    limit: int = Field(..., ge=1)
    offset: int = Field(..., ge=0)
    severity_counts: Dict[str, int]
