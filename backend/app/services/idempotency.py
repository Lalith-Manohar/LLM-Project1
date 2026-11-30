"""Shared caller-owned idempotency service, validation, and MySQL 1062 duplicate parser (Stage B1.1)."""

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from enum import Enum
import hashlib
import json
import re
from typing import Any, Mapping, Optional

from sqlalchemy import delete, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.idempotency_record import IdempotencyRecord

MAX_KEY_BYTES = 128
OPERATIONAL_RETENTION_DAYS = 30
FINANCIAL_RESPONSE_RETENTION_DAYS = 365
FINANCIAL_PURGE_GRACE_DAYS = 30

DEFAULT_HEADER_ALLOWLIST: frozenset[str] = frozenset(
    {"content-type", "location", "x-correlation-id"}
)

# Matches MySQL ER_DUP_ENTRY trailing clause: for key 'table.key' or for key 'key'
_MYSQL_DUP_KEY_RE = re.compile(
    r"Duplicate entry '.*' for key '(?:(?P<table>[A-Za-z0-9_]+)\.)?(?P<key>[A-Za-z0-9_]+)'$"
)


class IdempotencyRetentionClass(str, Enum):
    """Retention classification distinguishing 30-day operational keys from permanent financial tombstones."""

    OPERATIONAL = "operational"
    FINANCIAL = "financial"


class IdempotencyValidationError(ValueError):
    """Raised on invalid idempotency_key, scope_key, or input metadata (maps to HTTP 422/400)."""


class IdempotencyConflictError(ValueError):
    """Raised on fingerprint mismatch, expired key before cleanup, or purged tombstone (maps to HTTP 409)."""


@dataclass(frozen=True)
class IdempotencyReplayResult:
    """Cached response payload returned on a valid idempotency replay."""

    http_status: int
    response_headers: Optional[dict[str, str]]
    response_body: Any
    result_ref: Optional[str]


@dataclass(frozen=True)
class IdempotencyRecordOutcome:
    """Result of savepoint-isolated claim insertion."""

    record: Optional[IdempotencyRecord]
    replay: Optional[IdempotencyReplayResult]

    @property
    def is_replay(self) -> bool:
        return self.replay is not None


def _utcnow_naive() -> datetime:
    """Return UTC naive datetime matching MySQL DATETIME(6) storage."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


def validate_binary_key(value: str, *, field_name: str) -> bytes:
    """Validate strict UTF-8 <= 128 bytes without trimming, normalizing, or case-folding."""
    if not isinstance(value, str):
        raise IdempotencyValidationError(f"{field_name} must be a string.")
    if value == "" or value.strip() == "":
        raise IdempotencyValidationError(f"{field_name} must not be empty or whitespace-only.")
    try:
        encoded = value.encode("utf-8", errors="strict")
    except UnicodeEncodeError as exc:
        raise IdempotencyValidationError(f"{field_name} must be valid UTF-8.") from exc
    if len(encoded) > MAX_KEY_BYTES:
        raise IdempotencyValidationError(
            f"{field_name} exceeds maximum length of {MAX_KEY_BYTES} UTF-8 bytes ({len(encoded)} bytes)."
        )
    return encoded


def compute_request_hash(payload: Any) -> str:
    """Compute deterministic 64-char SHA-256 hex fingerprint of canonical JSON payload."""
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def filter_allowlisted_headers(
    headers: Optional[Mapping[str, str]],
    allowlist: frozenset[str] = DEFAULT_HEADER_ALLOWLIST,
) -> Optional[dict[str, str]]:
    """Retain only explicitly allowlisted response headers."""
    if not headers:
        return None
    filtered = {
        str(k).lower(): str(v)
        for k, v in headers.items()
        if str(k).lower() in allowlist
    }
    return filtered or None


def is_expected_mysql_duplicate_key_error(
    exc: IntegrityError,
    *,
    expected_table: str,
    expected_constraint: str,
) -> bool:
    """Return True ONLY when exc is positively identified as MySQL 1062 on expected_table.expected_constraint.

    Fails closed (returns False) on non-1062 errors, missing/malformed args, wrong table qualifier,
    or unrecognized key names.
    """
    orig = getattr(exc, "orig", None)
    args = getattr(orig, "args", ())
    if not isinstance(args, tuple) or len(args) < 2:
        return False
    errno, msg = args[0], args[1]
    if errno != 1062 or not isinstance(msg, str):
        return False
    match = _MYSQL_DUP_KEY_RE.search(msg.strip())
    if not match:
        return False
    table = match.group("table")
    key = match.group("key")
    if table is not None and table != expected_table:
        return False
    return key == expected_constraint


def _evaluate_existing_record(
    existing: IdempotencyRecord,
    *,
    request_hash: str,
    now: datetime,
) -> IdempotencyReplayResult:
    """Validate fingerprint, purge state, and expiration on an existing idempotency record."""
    if existing.request_hash != request_hash:
        raise IdempotencyConflictError(
            "Idempotency key reuse with a different request payload is forbidden."
        )
    if existing.response_purged:
        raise IdempotencyConflictError(
            "Idempotency tombstone response has been purged; replay is unavailable."
        )
    if existing.key_expires_at is not None and existing.key_expires_at <= now:
        raise IdempotencyConflictError(
            "Idempotency key has expired and has not yet been cleaned up."
        )
    return IdempotencyReplayResult(
        http_status=existing.http_status,
        response_headers=existing.response_headers,
        response_body=existing.response_body,
        result_ref=existing.result_ref,
    )


class IdempotencyService:
    """Composable, caller-owned idempotency helper (never calls session.commit() or session.rollback())."""

    def lookup_for_replay(
        self,
        session: Session,
        *,
        module: str,
        operation: str,
        scope_key: str,
        idempotency_key: str,
        request_hash: str,
        now: Optional[datetime] = None,
    ) -> Optional[IdempotencyReplayResult]:
        """Perform a locking current read (FOR UPDATE) to check for an existing claim/tombstone."""
        if not session.in_transaction():
            raise RuntimeError("IdempotencyService requires an active caller-owned transaction.")
        scope_bytes = validate_binary_key(scope_key, field_name="scope_key")
        key_bytes = validate_binary_key(idempotency_key, field_name="idempotency_key")
        eval_now = now or _utcnow_naive()

        stmt = (
            select(IdempotencyRecord)
            .where(
                IdempotencyRecord.module == module,
                IdempotencyRecord.operation == operation,
                IdempotencyRecord.scope_key == scope_bytes,
                IdempotencyRecord.idempotency_key == key_bytes,
            )
            .with_for_update()
        )
        existing = session.execute(stmt).scalar_one_or_none()
        if existing is None:
            return None
        return _evaluate_existing_record(existing, request_hash=request_hash, now=eval_now)

    def record_completed(
        self,
        session: Session,
        *,
        module: str,
        operation: str,
        scope_key: str,
        idempotency_key: str,
        request_hash: str,
        http_status: int,
        response_headers: Optional[Mapping[str, str]] = None,
        response_body: Any = None,
        result_ref: Optional[str] = None,
        retention_class: IdempotencyRetentionClass = IdempotencyRetentionClass.OPERATIONAL,
        financial_grace_days: int = FINANCIAL_PURGE_GRACE_DAYS,
        now: Optional[datetime] = None,
    ) -> IdempotencyRecordOutcome:
        """Flush preceding caller work, then insert completed claim inside an isolated SAVEPOINT.

        On exact MySQL 1062 collision against `uq_idem_scope_key`, rolls back only the SAVEPOINT
        and performs a `SELECT ... FOR UPDATE` locking current read to return replay or raise HTTP 409.
        """
        if not session.in_transaction():
            raise RuntimeError("IdempotencyService requires an active caller-owned transaction.")

        scope_bytes = validate_binary_key(scope_key, field_name="scope_key")
        key_bytes = validate_binary_key(idempotency_key, field_name="idempotency_key")
        eval_now = now or _utcnow_naive()

        if retention_class == IdempotencyRetentionClass.FINANCIAL:
            key_expires_at = None
            response_expires_at = eval_now + timedelta(
                days=FINANCIAL_RESPONSE_RETENTION_DAYS + max(0, financial_grace_days)
            )
        else:
            key_expires_at = eval_now + timedelta(days=OPERATIONAL_RETENTION_DAYS)
            response_expires_at = key_expires_at

        record = IdempotencyRecord(
            module=module,
            operation=operation,
            scope_key=scope_bytes,
            idempotency_key=key_bytes,
            request_hash=request_hash,
            status="completed",
            http_status=http_status,
            response_headers=filter_allowlisted_headers(response_headers),
            response_body=response_body,
            result_ref=result_ref,
            response_purged=False,
            key_expires_at=key_expires_at,
            response_expires_at=response_expires_at,
        )

        # Explicitly flush validated caller business state BEFORE begin_nested() so
        # Session.begin_nested()'s _take_snapshot() pre-flush never mixes business writes
        # into the duplicate-isolated SAVEPOINT.
        session.flush()

        try:
            with session.begin_nested():
                session.add(record)
                session.flush()
            return IdempotencyRecordOutcome(record=record, replay=None)
        except IntegrityError as exc:
            if not is_expected_mysql_duplicate_key_error(
                exc,
                expected_table="idempotency_records",
                expected_constraint="uq_idem_scope_key",
            ):
                raise

        # Locking current read bypasses REPEATABLE READ MVCC snapshot.
        stmt = (
            select(IdempotencyRecord)
            .where(
                IdempotencyRecord.module == module,
                IdempotencyRecord.operation == operation,
                IdempotencyRecord.scope_key == scope_bytes,
                IdempotencyRecord.idempotency_key == key_bytes,
            )
            .with_for_update()
        )
        existing = session.execute(stmt).scalar_one_or_none()
        if existing is None:
            raise IdempotencyConflictError(
                "Concurrent idempotency collision occurred but record was removed by cleanup; "
                "aborting outer transaction to prevent duplicate execution."
            )
        replay = _evaluate_existing_record(existing, request_hash=request_hash, now=eval_now)
        return IdempotencyRecordOutcome(record=None, replay=replay)

    def purge_expired_financial_responses(
        self,
        session: Session,
        *,
        now: Optional[datetime] = None,
        batch_size: int = 500,
    ) -> int:
        """Purge response_headers, response_body, and result_ref on expired financial tombstones."""
        if not session.in_transaction():
            raise RuntimeError("IdempotencyService requires an active caller-owned transaction.")
        eval_now = now or _utcnow_naive()
        target_ids = (
            session.execute(
                select(IdempotencyRecord.id)
                .where(
                    IdempotencyRecord.key_expires_at.is_(None),
                    IdempotencyRecord.response_purged.is_(False),
                    IdempotencyRecord.response_expires_at.is_not(None),
                    IdempotencyRecord.response_expires_at <= eval_now,
                )
                .limit(batch_size)
            )
            .scalars()
            .all()
        )
        if not target_ids:
            return 0
        res = session.execute(
            update(IdempotencyRecord)
            .where(IdempotencyRecord.id.in_(target_ids))
            .values(
                response_headers=None,
                response_body=None,
                result_ref=None,
                response_purged=True,
            )
        )
        return int(res.rowcount or 0)

    def cleanup_expired_operational_records(
        self,
        session: Session,
        *,
        now: Optional[datetime] = None,
        batch_size: int = 500,
    ) -> int:
        """Delete expired operational idempotency records so keys may be reused after cleanup."""
        if not session.in_transaction():
            raise RuntimeError("IdempotencyService requires an active caller-owned transaction.")
        eval_now = now or _utcnow_naive()
        target_ids = (
            session.execute(
                select(IdempotencyRecord.id)
                .where(
                    IdempotencyRecord.key_expires_at.is_not(None),
                    IdempotencyRecord.key_expires_at <= eval_now,
                )
                .limit(batch_size)
            )
            .scalars()
            .all()
        )
        if not target_ids:
            return 0
        res = session.execute(
            delete(IdempotencyRecord).where(IdempotencyRecord.id.in_(target_ids))
        )
        return int(res.rowcount or 0)


idempotency_service = IdempotencyService()
