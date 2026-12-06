"""Business Logic Service for Phase B Demo User Management & SYS-02 Audit Integration."""

from __future__ import annotations

import re
from typing import List, Optional
import uuid

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.provenance import RequestProvenance
from app.models.demo_user import DemoUser
from app.schemas.demo_user import (
    DemoUserCreate,
    DemoUserListResponse,
    DemoUserResponse,
    DemoUserUpdate,
)
from app.services.contracts import AuditEventPayload, AuditServiceProtocol

DEFAULT_DEMO_USERS = [
    ("demo_store_manager", "Store Manager (Admin)", "store_manager", "store_manager"),
    ("demo_inventory_staff", "Inventory Staff", "inventory_staff", "inventory_staff"),
    ("demo_purchase_manager", "Purchase Manager", "purchase_manager", "purchase_manager"),
    ("demo_finance_staff", "Finance Staff", "finance_staff", "finance_staff"),
]


class DemoUserNotFoundError(KeyError):
    """Raised when demo user does not exist (404)."""


class DemoUserConflictError(RuntimeError):
    """Raised on duplicate user_key or last-store-manager protection (409)."""


class DemoUserForbiddenError(PermissionError):
    """Raised when non-store_manager workspace attempts user management (403)."""


def _slugify_key(display_name: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "_", display_name.lower()).strip("_")
    base = f"demo_{slug or 'user'}"[:54]
    return f"{base}_{uuid.uuid4().hex[:6]}"


def _to_response(user: DemoUser) -> DemoUserResponse:
    return DemoUserResponse(
        id=user.id,
        user_key=user.user_key,
        display_name=user.display_name,
        access_level=user.access_level,  # type: ignore[arg-type]
        assigned_workspace=user.assigned_workspace,  # type: ignore[arg-type]
        is_active=user.is_active,
        created_at=user.created_at,
        updated_at=user.updated_at,
    )


class DemoUserService:
    """CRUD & workspace-assignment management for demonstration users."""

    @staticmethod
    def _require_store_manager(provenance: RequestProvenance) -> None:
        if provenance.selected_workspace != "store_manager":
            raise DemoUserForbiddenError(
                "Only the Store Manager (Admin) workspace may manage demo users."
            )

    @staticmethod
    def _count_other_active_managers(db: Session, exclude_id: int) -> int:
        return int(
            db.execute(
                select(func.count())
                .select_from(DemoUser)
                .where(
                    DemoUser.id != exclude_id,
                    DemoUser.is_active.is_(True),
                    DemoUser.access_level == "store_manager",
                )
            ).scalar_one()
        )

    def ensure_default_demo_users(self, db: Session, *, commit: bool = True) -> tuple[int, int]:
        existing_keys = {
            row[0]
            for row in db.execute(
                select(DemoUser.user_key).where(
                    DemoUser.user_key.in_([item[0] for item in DEFAULT_DEMO_USERS])
                )
            ).all()
        }
        created = 0
        skipped = 0
        for key, name, level, ws in DEFAULT_DEMO_USERS:
            if key in existing_keys:
                skipped += 1
                continue
            db.add(
                DemoUser(
                    user_key=key,
                    display_name=name,
                    access_level=level,
                    assigned_workspace=ws,
                    is_active=True,
                )
            )
            created += 1
        if created > 0 and commit:
            db.commit()
        elif created > 0:
            db.flush()
        return created, skipped

    def list_users(
        self, db: Session, *, active_only: bool = False, seed_if_empty: bool = True
    ) -> DemoUserListResponse:
        if seed_if_empty:
            self.ensure_default_demo_users(db)
        stmt = select(DemoUser).order_by(DemoUser.id.asc())
        if active_only:
            stmt = stmt.where(DemoUser.is_active.is_(True))
        rows: List[DemoUser] = list(db.execute(stmt).scalars().all())
        return DemoUserListResponse(
            items=[_to_response(u) for u in rows],
            total=len(rows),
        )

    def create_user(
        self,
        db: Session,
        payload: DemoUserCreate,
        provenance: RequestProvenance,
        audit_service: AuditServiceProtocol,
    ) -> DemoUserResponse:
        self._require_store_manager(provenance)
        key = (payload.user_key or _slugify_key(payload.display_name)).strip().lower()
        assigned_ws = payload.assigned_workspace or payload.access_level
        user = DemoUser(
            user_key=key,
            display_name=payload.display_name.strip(),
            access_level=payload.access_level,
            assigned_workspace=assigned_ws,
            is_active=True,
        )
        db.add(user)
        try:
            db.flush()
        except IntegrityError as exc:
            db.rollback()
            raise DemoUserConflictError(f"Demo user key '{key}' already exists.") from exc

        audit_service.record_tier1_event(
            db,
            AuditEventPayload(
                module="SYS-01",
                action="DEMO_USER_CREATED",
                entity_type="demo_users",
                entity_id=str(user.id),
                outcome="SUCCESS",
                action_source=provenance.action_source,
                correlation_id=provenance.correlation_id,
                selected_workspace=provenance.selected_workspace,
                operator_ref=provenance.operator_ref,
                after_values={
                    "user_key": user.user_key,
                    "display_name": user.display_name,
                    "access_level": user.access_level,
                    "assigned_workspace": user.assigned_workspace,
                    "is_active": user.is_active,
                },
            ),
        )
        db.commit()
        db.refresh(user)
        return _to_response(user)

    def update_user(
        self,
        db: Session,
        user_id: int,
        payload: DemoUserUpdate,
        provenance: RequestProvenance,
        audit_service: AuditServiceProtocol,
    ) -> DemoUserResponse:
        self._require_store_manager(provenance)
        user = db.execute(select(DemoUser).where(DemoUser.id == user_id)).scalar_one_or_none()
        if user is None:
            raise DemoUserNotFoundError(f"Demo user {user_id} not found.")

        before = {
            "display_name": user.display_name,
            "access_level": user.access_level,
            "assigned_workspace": user.assigned_workspace,
        }
        if (
            user.access_level == "store_manager"
            and user.is_active
            and payload.access_level is not None
            and payload.access_level != "store_manager"
            and self._count_other_active_managers(db, user.id) == 0
        ):
            raise DemoUserConflictError("Cannot downgrade the last active Store Manager.")

        access_changed = (
            payload.access_level is not None and payload.access_level != user.access_level
        )
        if payload.display_name is not None:
            user.display_name = payload.display_name.strip()
        if payload.access_level is not None:
            user.access_level = payload.access_level
            if payload.assigned_workspace is None:
                user.assigned_workspace = payload.access_level
        if payload.assigned_workspace is not None:
            user.assigned_workspace = payload.assigned_workspace
        db.flush()

        audit_service.record_tier1_event(
            db,
            AuditEventPayload(
                module="SYS-01",
                action="DEMO_USER_ACCESS_CHANGED" if access_changed else "DEMO_USER_UPDATED",
                entity_type="demo_users",
                entity_id=str(user.id),
                outcome="SUCCESS",
                action_source=provenance.action_source,
                correlation_id=provenance.correlation_id,
                selected_workspace=provenance.selected_workspace,
                operator_ref=provenance.operator_ref,
                before_values=before,
                after_values={
                    "display_name": user.display_name,
                    "access_level": user.access_level,
                    "assigned_workspace": user.assigned_workspace,
                },
            ),
        )
        db.commit()
        db.refresh(user)
        return _to_response(user)

    def update_status(
        self,
        db: Session,
        user_id: int,
        is_active: bool,
        provenance: RequestProvenance,
        audit_service: AuditServiceProtocol,
    ) -> DemoUserResponse:
        self._require_store_manager(provenance)
        user = db.execute(select(DemoUser).where(DemoUser.id == user_id)).scalar_one_or_none()
        if user is None:
            raise DemoUserNotFoundError(f"Demo user {user_id} not found.")

        if (
            not is_active
            and user.access_level == "store_manager"
            and user.is_active
            and self._count_other_active_managers(db, user.id) == 0
        ):
            raise DemoUserConflictError("Cannot deactivate the last active Store Manager.")

        before = {"is_active": user.is_active}
        user.is_active = is_active
        db.flush()

        audit_service.record_tier1_event(
            db,
            AuditEventPayload(
                module="SYS-01",
                action="DEMO_USER_REACTIVATED" if is_active else "DEMO_USER_DEACTIVATED",
                entity_type="demo_users",
                entity_id=str(user.id),
                outcome="SUCCESS",
                action_source=provenance.action_source,
                correlation_id=provenance.correlation_id,
                selected_workspace=provenance.selected_workspace,
                operator_ref=provenance.operator_ref,
                before_values=before,
                after_values={"is_active": user.is_active, "user_key": user.user_key},
            ),
        )
        db.commit()
        db.refresh(user)
        return _to_response(user)

    def delete_user(
        self,
        db: Session,
        user_id: int,
        provenance: RequestProvenance,
        audit_service: AuditServiceProtocol,
    ) -> None:
        self._require_store_manager(provenance)
        user = db.execute(select(DemoUser).where(DemoUser.id == user_id)).scalar_one_or_none()
        if user is None:
            raise DemoUserNotFoundError(f"Demo user {user_id} not found.")

        if (
            user.access_level == "store_manager"
            and user.is_active
            and self._count_other_active_managers(db, user.id) == 0
        ):
            raise DemoUserConflictError("Cannot remove the last active Store Manager.")

        before = {
            "user_key": user.user_key,
            "display_name": user.display_name,
            "access_level": user.access_level,
            "assigned_workspace": user.assigned_workspace,
        }
        db.delete(user)
        db.flush()

        audit_service.record_tier1_event(
            db,
            AuditEventPayload(
                module="SYS-01",
                action="DEMO_USER_REMOVED",
                entity_type="demo_users",
                entity_id=str(user_id),
                outcome="SUCCESS",
                action_source=provenance.action_source,
                correlation_id=provenance.correlation_id,
                selected_workspace=provenance.selected_workspace,
                operator_ref=provenance.operator_ref,
                before_values=before,
            ),
        )
        db.commit()


demo_user_service = DemoUserService()
