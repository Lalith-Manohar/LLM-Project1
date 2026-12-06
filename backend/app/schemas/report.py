"""Pydantic v2 Request & Response Schemas for SYS-04 — Reports & Export."""

from typing import Any, Dict, List, Literal

from pydantic import BaseModel, Field

ReportTypeLiteral = Literal[
    "sales",
    "inventory",
    "movements",
    "procurement",
    "forecasts",
    "returns",
    "finance",
    "shipping",
    "audit",
]
ExportFormatLiteral = Literal["csv", "json"]


class ReportPreviewResponse(BaseModel):
    """Paginated tabular report preview for GET /api/v1/reports."""

    report_type: ReportTypeLiteral
    columns: List[str]
    items: List[Dict[str, Any]]
    total: int = Field(..., ge=0)
    limit: int = Field(..., ge=1)
    offset: int = Field(..., ge=0)
