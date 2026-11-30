"""Shared idempotency_records ORM model (Stage B1A.13 v2.10)."""

from datetime import datetime
from typing import Any

from sqlalchemy import (
    CHAR,
    JSON,
    VARBINARY,
    Boolean,
    CheckConstraint,
    Enum,
    Index,
    Integer,
    String,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.mysql import SMALLINT
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import DATETIME6, IDEMPOTENCY_STATUS_VALUES, UNSIGNED_BIGINT, Base


class IdempotencyRecord(Base):
    """Completed-only API idempotency claim and financial tombstone table."""

    __tablename__ = "idempotency_records"
    __table_args__ = (
        UniqueConstraint(
            "module",
            "operation",
            "scope_key",
            "idempotency_key",
            name="uq_idem_scope_key",
        ),
        CheckConstraint(
            "LENGTH(scope_key) >= 1 AND LENGTH(idempotency_key) >= 1",
            name="chk_idem_nonempty_keys",
        ),
        CheckConstraint(
            "(response_purged = FALSE) OR "
            "(response_purged = TRUE AND response_headers IS NULL "
            "AND response_body IS NULL AND result_ref IS NULL)",
            name="chk_idem_purge_state",
        ),
        Index("idx_idem_key_expires", "key_expires_at"),
        Index("idx_idem_resp_purge", "response_purged", "response_expires_at"),
        {
            "mysql_engine": "InnoDB",
            "mysql_charset": "utf8mb4",
            "mysql_collate": "utf8mb4_unicode_ci",
        },
    )

    id: Mapped[int] = mapped_column(UNSIGNED_BIGINT, primary_key=True, autoincrement=True)
    module: Mapped[str] = mapped_column(String(64), nullable=False)
    operation: Mapped[str] = mapped_column(String(64), nullable=False)
    scope_key: Mapped[bytes] = mapped_column(VARBINARY(128), nullable=False)
    idempotency_key: Mapped[bytes] = mapped_column(VARBINARY(128), nullable=False)
    request_hash: Mapped[str] = mapped_column(CHAR(64), nullable=False)
    status: Mapped[str] = mapped_column(
        Enum(*IDEMPOTENCY_STATUS_VALUES, name="idempotency_status_enum", native_enum=True),
        nullable=False,
        server_default=text("'completed'"),
        default="completed",
    )
    http_status: Mapped[int] = mapped_column(
        Integer().with_variant(SMALLINT(unsigned=True), "mysql"),
        nullable=False,
    )
    response_headers: Mapped[dict[str, str] | None] = mapped_column(JSON, nullable=True)
    response_body: Mapped[Any | None] = mapped_column(JSON, nullable=True)
    result_ref: Mapped[str | None] = mapped_column(String(128), nullable=True)
    response_purged: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        server_default=text("0"),
        default=False,
    )
    key_expires_at: Mapped[datetime | None] = mapped_column(DATETIME6, nullable=True)
    response_expires_at: Mapped[datetime | None] = mapped_column(DATETIME6, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DATETIME6,
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP(6)"),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DATETIME6,
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP(6) ON UPDATE CURRENT_TIMESTAMP(6)"),
    )
