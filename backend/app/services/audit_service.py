"""SYS-02 AuditService (Tier 1 fail-closed & Tier 2 outbox) and OutboxWorker (Stage B1.6).

Invariants:
- Tier 1 writes commit atomically inside the caller's business transaction (fail-closed).
- Tier 2 events enqueue into `audit_outbox` for retryable background delivery without blocking reads/non-critical writes.
"""

from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
import threading
from typing import Any, Dict, List, Optional, Tuple
import uuid

from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError, OperationalError
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings
from app.models.audit import AuditLog, AuditOutbox
from app.services.contracts import AuditEventPayload
from app.services.idempotency import is_expected_mysql_duplicate_key_error

_RETRYABLE_MYSQL_ERRNOS = frozenset({1205, 1213, 2006, 2013})
_SENSITIVE_KEY_FRAGMENTS = (
    "password",
    "token",
    "secret",
    "api_key",
    "authorization",
    "cookie",
    "credential",
    "private_key",
    "ssn",
    "pan",
)


def redact_sensitive_audit_data(obj: Any) -> Any:
    """Recursively mask sensitive keys before returning audit payloads over API."""
    if isinstance(obj, dict):
        cleaned: Dict[str, Any] = {}
        for k, v in obj.items():
            if any(frag in str(k).lower() for frag in _SENSITIVE_KEY_FRAGMENTS):
                cleaned[k] = "[REDACTED]"
            else:
                cleaned[k] = redact_sensitive_audit_data(v)
        return cleaned
    if isinstance(obj, list):
        return [redact_sensitive_audit_data(item) for item in obj]
    return obj


class OutboxPayloadMismatchError(ValueError):
    """Raised when a duplicate idempotency_key in audit_logs has a different payload."""


class OutboxReplayDisabledError(PermissionError):
    """Raised because manual dead-letter replay is disabled until server-side auth exists."""


@dataclass(frozen=True)
class OutboxItemOutcome:
    """Outcome of processing a single claimed outbox item."""

    outbox_id: int
    status: str  # 'delivered' | 'retrying' | 'dead_letter' | 'cas_skipped'


@dataclass(frozen=True)
class OutboxBatchResult:
    """Summary of a worker batch run."""

    claimed: int
    delivered: int
    retried: int
    dead_lettered: int
    cas_skipped: int


def _utcnow_naive() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def is_dev_outbox_worker_allowed(cfg: Settings) -> bool:
    """Return True ONLY in development when explicitly opted in (disabled by default)."""
    return cfg.ENVIRONMENT.strip().lower() == "development" and bool(cfg.ENABLE_DEV_OUTBOX_WORKER)


def _is_retryable_error(exc: Exception) -> bool:
    """Classify transient MySQL lock/deadlock/connection errors as retryable; fail permanently otherwise."""
    if not isinstance(exc, OperationalError):
        return False
    orig = getattr(exc, "orig", None)
    args = getattr(orig, "args", ())
    if args and isinstance(args[0], int):
        return args[0] in _RETRYABLE_MYSQL_ERRNOS
    return False


def _canonical_outbox_payload(event: AuditEventPayload, idempotency_key: str) -> dict[str, Any]:
    return {
        "module": event.module,
        "action": event.action,
        "entity_type": event.entity_type,
        "entity_id": event.entity_id,
        "outcome": event.outcome,
        "audit_tier": "TIER_2_OUTBOX_RESILIENT",
        "action_source": event.action_source,
        "selected_workspace": event.selected_workspace,
        "operator_ref": event.operator_ref,
        "correlation_id": event.correlation_id,
        "idempotency_key": idempotency_key,
        "before_values": event.before_values,
        "after_values": event.after_values,
        "error_summary": event.error_summary,
    }


def _payload_matches_audit_log(payload: dict[str, Any], existing: AuditLog) -> bool:
    """Full field-by-field comparison between outbox payload and existing AuditLog row."""
    return (
        existing.module == payload.get("module")
        and existing.action == payload.get("action")
        and existing.entity_type == payload.get("entity_type")
        and existing.entity_id == payload.get("entity_id")
        and existing.outcome == payload.get("outcome")
        and existing.audit_tier == payload.get("audit_tier", "TIER_2_OUTBOX_RESILIENT")
        and existing.action_source == payload.get("action_source")
        and existing.selected_workspace == payload.get("selected_workspace")
        and existing.operator_ref == payload.get("operator_ref")
        and existing.correlation_id == payload.get("correlation_id")
        and existing.before_values == payload.get("before_values")
        and existing.after_values == payload.get("after_values")
        and existing.error_summary == payload.get("error_summary")
    )


class AuditService:
    """Shared SYS-02 audit service participating strictly in caller-owned transactions."""

    def record_tier1_event(self, session: Session, event: AuditEventPayload) -> AuditLog:
        """Insert a Tier 1 fail-closed audit row inside the caller's active transaction."""
        if not session.in_transaction():
            raise RuntimeError("AuditService.record_tier1_event requires an active caller-owned transaction.")
        row = AuditLog(
            module=event.module,
            action=event.action,
            entity_type=event.entity_type,
            entity_id=event.entity_id,
            outcome=event.outcome,
            audit_tier="TIER_1_FAIL_CLOSED",
            action_source=event.action_source,
            selected_workspace=event.selected_workspace,
            operator_ref=event.operator_ref,
            correlation_id=event.correlation_id,
            idempotency_key=event.idempotency_key,
            before_values=event.before_values,
            after_values=event.after_values,
            error_summary=event.error_summary,
        )
        session.add(row)
        session.flush()
        return row

    def list_audit_logs(
        self,
        session: Session,
        *,
        module: Optional[str] = None,
        action: Optional[str] = None,
        entity_type: Optional[str] = None,
        entity_id: Optional[str] = None,
        outcome: Optional[str] = None,
        audit_tier: Optional[str] = None,
        selected_workspace: Optional[str] = None,
        correlation_id: Optional[str] = None,
        start_date: Optional[date] = None,
        end_date: Optional[date] = None,
        limit: int = 50,
        offset: int = 0,
    ) -> Tuple[List[AuditLog], int]:
        """Query immutable audit_logs with deterministic ordering and pagination."""
        stmt = select(AuditLog)
        cnt_stmt = select(func.count()).select_from(AuditLog)
        conds = []
        if module:
            conds.append(AuditLog.module == module.strip())
        if action:
            conds.append(AuditLog.action == action.strip())
        if entity_type:
            conds.append(AuditLog.entity_type == entity_type.strip())
        if entity_id:
            conds.append(AuditLog.entity_id == entity_id.strip())
        if outcome:
            conds.append(AuditLog.outcome == outcome.strip())
        if audit_tier:
            conds.append(AuditLog.audit_tier == audit_tier.strip())
        if selected_workspace:
            conds.append(AuditLog.selected_workspace == selected_workspace.strip())
        if correlation_id:
            conds.append(AuditLog.correlation_id == correlation_id.strip())
        if start_date:
            conds.append(AuditLog.timestamp >= datetime.combine(start_date, datetime.min.time()))
        if end_date:
            conds.append(AuditLog.timestamp <= datetime.combine(end_date, datetime.max.time()))

        for cond in conds:
            stmt = stmt.where(cond)
            cnt_stmt = cnt_stmt.where(cond)

        total = int(session.execute(cnt_stmt).scalar_one())
        rows = (
            session.execute(
                stmt.order_by(AuditLog.timestamp.desc(), AuditLog.id.desc())
                .limit(limit)
                .offset(offset)
            )
            .scalars()
            .all()
        )
        return list(rows), total

    def list_outbox_entries(
        self,
        session: Session,
        *,
        status: Optional[str] = None,
        correlation_id: Optional[str] = None,
        limit: int = 50,
        offset: int = 0,
    ) -> Tuple[List[AuditOutbox], int, Dict[str, int]]:
        """Query Tier 2 audit_outbox entries with aggregate status counts."""
        counts_rows = session.execute(
            select(AuditOutbox.status, func.count(AuditOutbox.id)).group_by(AuditOutbox.status)
        ).all()
        status_counts: Dict[str, int] = {
            "pending": 0,
            "retrying": 0,
            "delivered": 0,
            "dead_letter": 0,
        }
        for st, cnt in counts_rows:
            if st in status_counts:
                status_counts[st] = int(cnt)

        stmt = select(AuditOutbox)
        cnt_stmt = select(func.count()).select_from(AuditOutbox)
        conds = []
        if status:
            conds.append(AuditOutbox.status == status.strip())
        if correlation_id:
            conds.append(AuditOutbox.correlation_id == correlation_id.strip())
        for cond in conds:
            stmt = stmt.where(cond)
            cnt_stmt = cnt_stmt.where(cond)

        total = int(session.execute(cnt_stmt).scalar_one())
        rows = (
            session.execute(
                stmt.order_by(AuditOutbox.created_at.desc(), AuditOutbox.id.desc())
                .limit(limit)
                .offset(offset)
            )
            .scalars()
            .all()
        )
        return list(rows), total, status_counts

    def record_tier2_event(self, session: Session, event: AuditEventPayload) -> AuditOutbox:
        """Persist a Tier 2 durable outbox row inside the caller's active transaction."""
        if not session.in_transaction():
            raise RuntimeError("AuditService.record_tier2_event requires an active caller-owned transaction.")
        idem_key = (
            event.idempotency_key
            or f"tier2:{event.module}:{event.action}:{event.correlation_id}:{uuid.uuid4().hex[:12]}"
        )
        payload = _canonical_outbox_payload(event, idem_key)
        row = AuditOutbox(
            idempotency_key=idem_key,
            correlation_id=event.correlation_id,
            payload=payload,
            retry_count=0,
            max_retries=5,
            next_retry_at=None,
            status="pending",
            last_error=None,
        )
        session.add(row)
        session.flush()
        return row

    def list_audit_logs(
        self,
        session: Session,
        *,
        module: Optional[str] = None,
        action: Optional[str] = None,
        entity_type: Optional[str] = None,
        entity_id: Optional[str] = None,
        outcome: Optional[str] = None,
        audit_tier: Optional[str] = None,
        selected_workspace: Optional[str] = None,
        correlation_id: Optional[str] = None,
        start_date: Optional[date] = None,
        end_date: Optional[date] = None,
        limit: int = 50,
        offset: int = 0,
    ) -> Tuple[List[AuditLog], int]:
        """Query immutable audit_logs with deterministic ordering and pagination."""
        stmt = select(AuditLog)
        cnt_stmt = select(func.count()).select_from(AuditLog)
        conds = []
        if module:
            conds.append(AuditLog.module == module.strip())
        if action:
            conds.append(AuditLog.action == action.strip())
        if entity_type:
            conds.append(AuditLog.entity_type == entity_type.strip())
        if entity_id:
            conds.append(AuditLog.entity_id == entity_id.strip())
        if outcome:
            conds.append(AuditLog.outcome == outcome.strip())
        if audit_tier:
            conds.append(AuditLog.audit_tier == audit_tier.strip())
        if selected_workspace:
            conds.append(AuditLog.selected_workspace == selected_workspace.strip())
        if correlation_id:
            conds.append(AuditLog.correlation_id == correlation_id.strip())
        if start_date:
            conds.append(AuditLog.timestamp >= datetime.combine(start_date, datetime.min.time()))
        if end_date:
            conds.append(AuditLog.timestamp <= datetime.combine(end_date, datetime.max.time()))

        for cond in conds:
            stmt = stmt.where(cond)
            cnt_stmt = cnt_stmt.where(cond)

        total = int(session.execute(cnt_stmt).scalar_one())
        rows = (
            session.execute(
                stmt.order_by(AuditLog.timestamp.desc(), AuditLog.id.desc())
                .limit(limit)
                .offset(offset)
            )
            .scalars()
            .all()
        )
        return list(rows), total

    def list_outbox_entries(
        self,
        session: Session,
        *,
        status: Optional[str] = None,
        correlation_id: Optional[str] = None,
        limit: int = 50,
        offset: int = 0,
    ) -> Tuple[List[AuditOutbox], int, Dict[str, int]]:
        """Query Tier 2 audit_outbox entries with aggregate status counts."""
        counts_rows = session.execute(
            select(AuditOutbox.status, func.count(AuditOutbox.id)).group_by(AuditOutbox.status)
        ).all()
        status_counts: Dict[str, int] = {
            "pending": 0,
            "retrying": 0,
            "delivered": 0,
            "dead_letter": 0,
        }
        for st, cnt in counts_rows:
            if st in status_counts:
                status_counts[st] = int(cnt)

        stmt = select(AuditOutbox)
        cnt_stmt = select(func.count()).select_from(AuditOutbox)
        conds = []
        if status:
            conds.append(AuditOutbox.status == status.strip())
        if correlation_id:
            conds.append(AuditOutbox.correlation_id == correlation_id.strip())
        for cond in conds:
            stmt = stmt.where(cond)
            cnt_stmt = cnt_stmt.where(cond)

        total = int(session.execute(cnt_stmt).scalar_one())
        rows = (
            session.execute(
                stmt.order_by(AuditOutbox.created_at.desc(), AuditOutbox.id.desc())
                .limit(limit)
                .offset(offset)
            )
            .scalars()
            .all()
        )
        return list(rows), total, status_counts


class OutboxWorker:
    """Transactional SYS-02 outbox delivery worker using FOR UPDATE SKIP LOCKED."""

    def claim_and_deliver_one(
        self,
        session_factory: sessionmaker[Session],
        *,
        now: Optional[datetime] = None,
    ) -> Optional[OutboxItemOutcome]:
        """Claim one eligible outbox row, hold lock during local delivery, and commit or record failure."""
        eval_now = now or _utcnow_naive()
        observed_id: Optional[int] = None
        observed_status: Optional[str] = None
        observed_retry_count: int = 0
        max_retries: int = 5

        session = session_factory()
        try:
            with session.begin():
                stmt = (
                    select(AuditOutbox)
                    .where(
                        AuditOutbox.status.in_(("pending", "retrying")),
                        (AuditOutbox.next_retry_at.is_(None) | (AuditOutbox.next_retry_at <= eval_now)),
                    )
                    .order_by(AuditOutbox.created_at, AuditOutbox.id)
                    .limit(1)
                    .with_for_update(skip_locked=True)
                )
                outbox_row = session.execute(stmt).scalar_one_or_none()
                if outbox_row is None:
                    return None

                observed_id = outbox_row.id
                observed_status = outbox_row.status
                observed_retry_count = outbox_row.retry_count
                max_retries = outbox_row.max_retries
                idem_key = outbox_row.idempotency_key
                payload = outbox_row.payload

                if not isinstance(payload, dict):
                    raise ValueError("Malformed audit_outbox payload: expected JSON object.")

                audit_row = AuditLog(
                    module=payload["module"],
                    action=payload["action"],
                    entity_type=payload["entity_type"],
                    entity_id=payload.get("entity_id"),
                    outcome=payload["outcome"],
                    audit_tier=payload.get("audit_tier", "TIER_2_OUTBOX_RESILIENT"),
                    action_source=payload["action_source"],
                    selected_workspace=payload.get("selected_workspace"),
                    operator_ref=payload.get("operator_ref"),
                    correlation_id=payload.get("correlation_id") or outbox_row.correlation_id,
                    idempotency_key=idem_key,
                    before_values=payload.get("before_values"),
                    after_values=payload.get("after_values"),
                    error_summary=payload.get("error_summary"),
                )

                try:
                    with session.begin_nested():
                        session.add(audit_row)
                        session.flush()
                except IntegrityError as exc:
                    if not is_expected_mysql_duplicate_key_error(
                        exc,
                        expected_table="audit_logs",
                        expected_constraint="uq_audit_idempotency",
                    ):
                        raise
                    existing = session.execute(
                        select(AuditLog).where(AuditLog.idempotency_key == idem_key)
                    ).scalar_one_or_none()
                    if existing is None or not _payload_matches_audit_log(payload, existing):
                        raise OutboxPayloadMismatchError(
                            f"Duplicate idempotency_key '{idem_key}' payload mismatch against audit_logs."
                        ) from exc

                outbox_row.status = "delivered"
                outbox_row.last_error = None
                session.flush()
                return OutboxItemOutcome(outbox_id=observed_id, status="delivered")
        except Exception as exc:
            if observed_id is None or observed_status is None:
                raise
            return self._record_failure(
                session_factory,
                outbox_id=observed_id,
                observed_status=observed_status,
                observed_retry_count=observed_retry_count,
                max_retries=max_retries,
                exc=exc,
                now=eval_now,
            )
        finally:
            session.close()

    def _record_failure(
        self,
        session_factory: sessionmaker[Session],
        *,
        outbox_id: int,
        observed_status: str,
        observed_retry_count: int,
        max_retries: int,
        exc: Exception,
        now: datetime,
    ) -> OutboxItemOutcome:
        """Record retry or dead_letter in a separate transaction with guarded (status, retry_count) CAS."""
        retryable = _is_retryable_error(exc)
        next_retry_count = observed_retry_count + 1
        if not retryable or next_retry_count >= max_retries:
            next_status = "dead_letter"
            recorded_retry_count = min(next_retry_count, max_retries)
            next_retry_at = None
        else:
            next_status = "retrying"
            recorded_retry_count = next_retry_count
            next_retry_at = now + timedelta(seconds=min(300, 2**next_retry_count))

        err_session = session_factory()
        try:
            with err_session.begin():
                res = err_session.execute(
                    update(AuditOutbox)
                    .where(
                        AuditOutbox.id == outbox_id,
                        AuditOutbox.status == observed_status,
                        AuditOutbox.retry_count == observed_retry_count,
                    )
                    .values(
                        status=next_status,
                        retry_count=recorded_retry_count,
                        next_retry_at=next_retry_at,
                        last_error=f"{type(exc).__name__}: {exc}"[:1000],
                    )
                )
                if res.rowcount != 1:
                    return OutboxItemOutcome(outbox_id=outbox_id, status="cas_skipped")
            return OutboxItemOutcome(outbox_id=outbox_id, status=next_status)
        finally:
            err_session.close()

    def process_batch(
        self,
        session_factory: sessionmaker[Session],
        *,
        batch_size: int = 50,
        now: Optional[datetime] = None,
        stop_event: Optional[threading.Event] = None,
    ) -> OutboxBatchResult:
        """Process up to batch_size eligible outbox items sequentially."""
        claimed = delivered = retried = dead_lettered = cas_skipped = 0
        for _ in range(max(1, batch_size)):
            if stop_event is not None and stop_event.is_set():
                break
            outcome = self.claim_and_deliver_one(session_factory, now=now)
            if outcome is None:
                break
            claimed += 1
            if outcome.status == "delivered":
                delivered += 1
            elif outcome.status == "retrying":
                retried += 1
            elif outcome.status == "dead_letter":
                dead_lettered += 1
            elif outcome.status == "cas_skipped":
                cas_skipped += 1
        return OutboxBatchResult(
            claimed=claimed,
            delivered=delivered,
            retried=retried,
            dead_lettered=dead_lettered,
            cas_skipped=cas_skipped,
        )

    def replay_dead_letter(self, *_args: Any, **_kwargs: Any) -> None:
        """Manual dead-letter replay remains disabled until genuine server-side auth exists."""
        raise OutboxReplayDisabledError(
            "Manual dead-letter replay is disabled until genuine server-side authentication "
            "and authorization are implemented."
        )


audit_service = AuditService()
outbox_worker = OutboxWorker()
