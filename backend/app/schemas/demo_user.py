"""Pydantic v2 Schemas for Phase B Demo User Management."""

from datetime import datetime
from typing import List, Literal, Optional
from pydantic import BaseModel, Field

DemoWorkspaceLiteral = Literal[
    "store_manager",
    "inventory_staff",
    "purchase_manager",
    "finance_staff",
]


class DemoUserCreate(BaseModel):
    display_name: str = Field(..., min_length=1, max_length=120)
    access_level: DemoWorkspaceLiteral
    assigned_workspace: Optional[DemoWorkspaceLiteral] = None
    user_key: Optional[str] = Field(default=None, min_length=2, max_length=64)


class DemoUserUpdate(BaseModel):
    display_name: Optional[str] = Field(default=None, min_length=1, max_length=120)
    access_level: Optional[DemoWorkspaceLiteral] = None
    assigned_workspace: Optional[DemoWorkspaceLiteral] = None


class DemoUserStatusUpdate(BaseModel):
    is_active: bool


class DemoUserResponse(BaseModel):
    id: int
    user_key: str
    display_name: str
    access_level: DemoWorkspaceLiteral
    assigned_workspace: DemoWorkspaceLiteral
    is_active: bool
    created_at: datetime
    updated_at: datetime


class DemoUserListResponse(BaseModel):
    items: List[DemoUserResponse]
    total: int
