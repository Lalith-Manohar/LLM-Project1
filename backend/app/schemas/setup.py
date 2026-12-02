"""Pydantic v2 schemas for the local MySQL First-Time Setup Wizard."""

from typing import Optional
from pydantic import BaseModel, ConfigDict, Field, field_validator


class MySQLConnectionInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    host: str = Field(default="localhost", min_length=1, max_length=255)
    port: int = Field(default=3306, ge=1, le=65535)
    user: str = Field(default="root", min_length=1, max_length=128)
    password: str = Field(default="", max_length=512)
    database_name: str = Field(default="nexora_db", min_length=1, max_length=64)

    @field_validator("database_name")
    @classmethod
    def validate_db_name(cls, v: str) -> str:
        val = v.strip()
        if not val.replace("_", "").isalnum():
            raise ValueError("Database name may only contain letters, digits, and underscores.")
        return val


class CreateDatabaseInput(MySQLConnectionInput):
    confirm_create: bool = False


class SetupStatusResponse(BaseModel):
    configured: bool
    db_reachable: bool
    database_exists: bool
    schema_ready: bool
    needs_setup: bool
    host: str
    port: int
    user: str
    database_name: str
    current_revision: Optional[str] = None
    head_revision: Optional[str] = None
    table_count: int = 0
    message: str


class TestConnectionResponse(BaseModel):
    reachable: bool
    server_version: Optional[str] = None
    meets_min_version: bool = False
    database_exists: bool = False
    message: str


class CreateDatabaseResponse(BaseModel):
    created: bool
    already_existed: bool
    database_name: str
    message: str


class ConfigureDatabaseResponse(BaseModel):
    configured: bool
    database_name: str
    message: str


class MigrateDatabaseResponse(BaseModel):
    migrated: bool
    current_revision: Optional[str] = None
    head_revision: Optional[str] = None
    table_count: int = 0
    message: str


class VerifyDatabaseResponse(BaseModel):
    verified: bool
    table_count: int = 0
    current_revision: Optional[str] = None
    head_revision: Optional[str] = None
    missing_core_tables: list[str] = Field(default_factory=list)
    message: str
