"""M11 Stage B Purchase Order Lifecycle & DDR-09 Governance service."""

from contextlib import contextmanager
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal, ROUND_HALF_UP
import math
from typing import Iterator, Optional
import uuid

from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db.base import PO_STATUS_VALUES
from app.models.inventory import Inventory
from app.models.inventory_movement import InventoryMovement
from app.models.operational_setting import OperationalSetting
from app.models.product import Product
from app.models.purchase_order import (
    PurchaseOrder,
    PurchaseOrderApproval,
    PurchaseOrderItem,
    PurchaseOrderReceipt,
    PurchaseOrderReceiptItem,
)
from app.models.supplier import Supplier
from app.models.supplier_product import SupplierProduct
from app.models.uom_conversion import UomConversion
from app.schemas.purchase_order import (
    ProcurementSettingsResponse,
    ProcurementSettingsUpdate,
    PurchaseOrderActionInput,
    PurchaseOrderApprovalResponse,
    PurchaseOrderCreate,
    PurchaseOrderItemInput,
    PurchaseOrderItemResponse,
    PurchaseOrderReceiptItemResponse,
    PurchaseOrderReceiptResponse,
    PurchaseOrderReceiveInput,
    PurchaseOrderReceiveResponse,
    PurchaseOrderRejectInput,
    PurchaseOrderResponse,
    PurchaseOrderUpdate,
)
from app.services.contracts import AuditEventPayload, AuditServiceProtocol

_QUANT_4 = Decimal("0.0001")
_QUANT_6 = Decimal("0.000001")
_QUANT_2 = Decimal("0.01")

DEFAULT_TIER1_LIMIT = Decimal("25000.00")
DEFAULT_SPLIT_WINDOW_DAYS = 7
DEFAULT_SPLIT_COUNT_THRESHOLD = 2

_EDITABLE_STATUSES = ("draft", "submitted", "approved")
_CANCELLABLE_STATUSES = ("draft", "submitted", "approved")
_RECEIVABLE_STATUSES = ("approved", "partially_received")
_APPROVER_WORKSPACES = ("purchase_manager", "store_manager")
_RECEIVER_WORKSPACES = ("inventory_staff", "purchase_manager", "store_manager")


class PurchaseOrderNotFoundError(LookupError):
    """Raised when a PO, supplier, or product does not exist (404)."""


class PurchaseOrderConflictError(ValueError):
    """Raised on invalid lifecycle transitions or inactive entity references (409)."""


class PurchaseOrderForbiddenError(PermissionError):
    """Raised when workspace authority is insufficient under DDR-09 (403)."""


class PurchaseOrderValidationError(ValueError):
    """Raised on invalid query/item/UoM parameters (422)."""


def _utcnow_naive() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _to_dec2(v: object) -> Decimal:
    return Decimal(str(v)).quantize(_QUANT_2, rounding=ROUND_HALF_UP)


def _to_dec4(v: object) -> Decimal:
    return Decimal(str(v)).quantize(_QUANT_4, rounding=ROUND_HALF_UP)


def _to_dec6(v: object) -> Decimal:
    return Decimal(str(v)).quantize(_QUANT_6, rounding=ROUND_HALF_UP)


@contextmanager
def _transaction(session: Session, *, commit: bool = True) -> Iterator[None]:
    if not commit:
        if not session.in_transaction():
            raise RuntimeError("commit=False requires an active caller-managed transaction.")
        with session.begin_nested():
            yield
        return

    if not session.in_transaction():
        with session.begin():
            yield
        return

    try:
        with session.begin_nested():
            yield
        session.commit()
    except Exception:
        session.rollback()
        raise


class M11PurchaseOrderService:
    """Purchase Order lifecycle, DDR-09 tiered governance, and procurement settings."""

    def _get_setting_val(self, session: Session, key: str, default: object) -> object:
        row = session.execute(
            select(OperationalSetting).where(OperationalSetting.setting_key == key)
        ).scalar_one_or_none()
        if row is None or row.setting_value is None:
            return default
        return row.setting_value

    def get_procurement_settings(self, session: Session) -> ProcurementSettingsResponse:
        limit = _to_dec2(self._get_setting_val(session, "po_tier1_approval_limit", str(DEFAULT_TIER1_LIMIT)))
        window_days = int(self._get_setting_val(session, "po_split_window_days", DEFAULT_SPLIT_WINDOW_DAYS))
        threshold = int(
            self._get_setting_val(session, "po_split_count_threshold", DEFAULT_SPLIT_COUNT_THRESHOLD)
        )
        return ProcurementSettingsResponse(
            po_tier1_approval_limit=limit,
            po_split_window_days=window_days,
            po_split_count_threshold=threshold,
        )

    def _upsert_setting(
        self,
        session: Session,
        *,
        key: str,
        value: object,
        default: object,
        value_type: str,
        description: str,
        workspace: Optional[str],
        action_source: str,
        operator_ref: Optional[str],
    ) -> None:
        row = session.execute(
            select(OperationalSetting).where(OperationalSetting.setting_key == key).with_for_update()
        ).scalar_one_or_none()
        if row is None:
            row = OperationalSetting(
                setting_key=key,
                setting_value=value,
                default_value=default,
                value_type=value_type,
                domain="procurement",
                description=description,
                selected_workspace=workspace,
                action_source=action_source,
                operator_ref=operator_ref,
            )
            session.add(row)
        else:
            row.setting_value = value
            row.selected_workspace = workspace
            row.action_source = action_source
            row.operator_ref = operator_ref
        session.flush()

    def update_procurement_settings(
        self,
        session: Session,
        payload: ProcurementSettingsUpdate,
        *,
        audit_service: AuditServiceProtocol,
        correlation_id: Optional[str] = None,
        workspace_header: Optional[str] = None,
        commit: bool = True,
    ) -> ProcurementSettingsResponse:
        corr_id = (correlation_id or "").strip() or f"req-{uuid.uuid4().hex[:12]}"
        selected_ws = payload.selected_workspace or workspace_header
        if selected_ws != "store_manager":
            raise PurchaseOrderForbiddenError(
                "Only Store Manager (Admin) may update procurement approval settings."
            )

        with _transaction(session, commit=commit):
            before = self.get_procurement_settings(session)
            if payload.po_tier1_approval_limit is not None:
                self._upsert_setting(
                    session,
                    key="po_tier1_approval_limit",
                    value=str(_to_dec2(payload.po_tier1_approval_limit)),
                    default=str(DEFAULT_TIER1_LIMIT),
                    value_type="DECIMAL",
                    description="DDR-09 Tier 1 PO approval spending limit in INR",
                    workspace=selected_ws,
                    action_source=payload.action_source,
                    operator_ref=payload.operator_ref,
                )
            if payload.po_split_window_days is not None:
                self._upsert_setting(
                    session,
                    key="po_split_window_days",
                    value=payload.po_split_window_days,
                    default=DEFAULT_SPLIT_WINDOW_DAYS,
                    value_type="INTEGER",
                    description="DDR-09 rolling window days for same-supplier PO split detection",
                    workspace=selected_ws,
                    action_source=payload.action_source,
                    operator_ref=payload.operator_ref,
                )
            if payload.po_split_count_threshold is not None:
                self._upsert_setting(
                    session,
                    key="po_split_count_threshold",
                    value=payload.po_split_count_threshold,
                    default=DEFAULT_SPLIT_COUNT_THRESHOLD,
                    value_type="INTEGER",
                    description="DDR-09 PO count threshold within rolling window for split flag",
                    workspace=selected_ws,
                    action_source=payload.action_source,
                    operator_ref=payload.operator_ref,
                )
            after = self.get_procurement_settings(session)

            audit_service.record_tier1_event(
                session,
                AuditEventPayload(
                    module="M11",
                    action="PROCUREMENT_SETTINGS_UPDATED",
                    entity_type="operational_setting",
                    entity_id="procurement",
                    outcome="SUCCESS",
                    action_source=payload.action_source,
                    selected_workspace=selected_ws,
                    operator_ref=payload.operator_ref,
                    correlation_id=corr_id,
                    before_values={
                        "po_tier1_approval_limit": str(before.po_tier1_approval_limit),
                        "po_split_window_days": before.po_split_window_days,
                        "po_split_count_threshold": before.po_split_count_threshold,
                    },
                    after_values={
                        "po_tier1_approval_limit": str(after.po_tier1_approval_limit),
                        "po_split_window_days": after.po_split_window_days,
                        "po_split_count_threshold": after.po_split_count_threshold,
                    },
                ),
            )
            return after

    def _build_po_items(
        self,
        session: Session,
        *,
        po_id: int,
        supplier_id: int,
        items_input: list[PurchaseOrderItemInput],
    ) -> tuple[list[PurchaseOrderItem], Decimal]:
        built: list[PurchaseOrderItem] = []
        total_cost = Decimal("0.00")

        for line in items_input:
            product = session.get(Product, line.product_id)
            if product is None:
                raise PurchaseOrderNotFoundError(f"Product {line.product_id} not found.")
            if not product.is_active:
                raise PurchaseOrderConflictError(f"Product {line.product_id} is inactive.")

            sp: Optional[SupplierProduct] = None
            if line.supplier_product_id is not None:
                sp = session.get(SupplierProduct, line.supplier_product_id)
                if sp is None or sp.supplier_id != supplier_id or sp.product_id != product.id:
                    raise PurchaseOrderValidationError(
                        f"supplier_product_id={line.supplier_product_id} does not match supplier={supplier_id}, product={product.id}."
                    )
                if not sp.is_active:
                    raise PurchaseOrderConflictError(f"SupplierProduct {sp.id} is inactive.")
            else:
                sp = session.execute(
                    select(SupplierProduct)
                    .where(
                        SupplierProduct.supplier_id == supplier_id,
                        SupplierProduct.product_id == product.id,
                        SupplierProduct.is_active.is_(True),
                    )
                    .order_by(SupplierProduct.is_preferred.desc(), SupplierProduct.id.asc())
                ).scalar_one_or_none()

            if line.unit_cost is not None:
                unit_cost = _to_dec2(line.unit_cost)
            elif sp is not None:
                unit_cost = _to_dec2(sp.purchase_price)
            else:
                raise PurchaseOrderValidationError(
                    f"unit_cost is required for product_id={product.id} when no active supplier_product mapping exists."
                )

            if line.uom_code == product.base_uom:
                factor = Decimal("1.000000")
            else:
                conv = session.execute(
                    select(UomConversion).where(
                        UomConversion.product_id == product.id,
                        UomConversion.uom_code == line.uom_code,
                        UomConversion.is_active.is_(True),
                    )
                ).scalar_one_or_none()
                if conv is None:
                    raise PurchaseOrderValidationError(
                        f"No active UoM conversion for product_id={product.id}, uom_code='{line.uom_code}'."
                    )
                factor = _to_dec6(conv.conversion_to_base)

            ordered_qty = _to_dec4(line.ordered_quantity)
            base_ordered_qty = (ordered_qty * factor).quantize(_QUANT_4, rounding=ROUND_HALF_UP)
            line_total = (ordered_qty * unit_cost).quantize(_QUANT_2, rounding=ROUND_HALF_UP)
            total_cost = (total_cost + line_total).quantize(_QUANT_2, rounding=ROUND_HALF_UP)

            item = PurchaseOrderItem(
                purchase_order_id=po_id,
                supplier_id=supplier_id,
                product_id=product.id,
                supplier_product_id=sp.id if sp is not None else None,
                supplier_product_code_snapshot=sp.supplier_product_code if sp is not None else None,
                lead_time_days_snapshot=sp.lead_time_days if sp is not None else None,
                moq_snapshot=sp.minimum_order_quantity if sp is not None else None,
                uom_code=line.uom_code,
                ordered_quantity=ordered_qty,
                received_quantity=Decimal("0.0000"),
                base_uom_conversion_factor=factor,
                base_uom_ordered_quantity=base_ordered_qty,
                base_uom_received_quantity=Decimal("0.0000"),
                unit_cost=unit_cost,
                line_total=line_total,
            )
            session.add(item)
            built.append(item)

        session.flush()
        return built, total_cost

    def _to_response(self, session: Session, po: PurchaseOrder) -> PurchaseOrderResponse:
        items = list(
            session.execute(
                select(PurchaseOrderItem)
                .where(PurchaseOrderItem.purchase_order_id == po.id)
                .order_by(PurchaseOrderItem.id.asc())
            ).scalars()
        )
        approvals = list(
            session.execute(
                select(PurchaseOrderApproval)
                .where(PurchaseOrderApproval.purchase_order_id == po.id)
                .order_by(PurchaseOrderApproval.id.asc())
            ).scalars()
        )
        resp = PurchaseOrderResponse.model_validate(po)
        resp.items = [PurchaseOrderItemResponse.model_validate(i) for i in items]
        resp.approvals = [PurchaseOrderApprovalResponse.model_validate(a) for a in approvals]
        return resp

    def create_draft(
        self,
        session: Session,
        payload: PurchaseOrderCreate,
        *,
        audit_service: AuditServiceProtocol,
        correlation_id: Optional[str] = None,
        workspace_header: Optional[str] = None,
        commit: bool = True,
    ) -> PurchaseOrderResponse:
        corr_id = (correlation_id or "").strip() or f"req-{uuid.uuid4().hex[:12]}"
        selected_ws = payload.selected_workspace or workspace_header

        with _transaction(session, commit=commit):
            supplier = session.get(Supplier, payload.supplier_id)
            if supplier is None:
                raise PurchaseOrderNotFoundError(f"Supplier {payload.supplier_id} not found.")
            if not supplier.is_active:
                raise PurchaseOrderConflictError(f"Supplier {payload.supplier_id} is inactive.")

            po_number = f"PO-{_utcnow_naive().strftime('%Y%m%d%H%M%S')}-{uuid.uuid4().hex[:6].upper()}"
            po = PurchaseOrder(
                po_number=po_number,
                supplier_id=supplier.id,
                order_status="draft",
                order_date=payload.order_date or date.today(),
                expected_delivery_date=payload.expected_delivery_date,
                currency_code="INR",
                total_cost=Decimal("0.00"),
                created_workspace=selected_ws,
                created_action_source=payload.action_source,
                created_operator_ref=payload.operator_ref,
            )
            session.add(po)
            session.flush()

            _, total_cost = self._build_po_items(
                session, po_id=po.id, supplier_id=supplier.id, items_input=payload.items
            )
            po.total_cost = total_cost
            session.flush()

            audit_service.record_tier2_event(
                session,
                AuditEventPayload(
                    module="M11",
                    action="PO_DRAFT_CREATED",
                    entity_type="purchase_order",
                    entity_id=str(po.id),
                    outcome="SUCCESS",
                    action_source=payload.action_source,
                    selected_workspace=selected_ws,
                    operator_ref=payload.operator_ref,
                    correlation_id=corr_id,
                    after_values={"po_number": po.po_number, "total_cost": str(po.total_cost)},
                ),
            )
            return self._to_response(session, po)

    def list_purchase_orders(
        self,
        session: Session,
        *,
        page: int = 1,
        page_size: int = 25,
        supplier_id: Optional[int] = None,
        order_status: Optional[str] = None,
        split_review_flagged: Optional[bool] = None,
    ) -> tuple[list[PurchaseOrderResponse], int, int, int, int]:
        if page < 1:
            raise PurchaseOrderValidationError("page must be >= 1.")
        if page_size < 1 or page_size > 100:
            raise PurchaseOrderValidationError("page_size must be between 1 and 100.")
        if order_status is not None and order_status not in PO_STATUS_VALUES:
            raise PurchaseOrderValidationError(f"Invalid order_status '{order_status}'.")

        conditions = []
        if supplier_id is not None:
            conditions.append(PurchaseOrder.supplier_id == supplier_id)
        if order_status is not None:
            conditions.append(PurchaseOrder.order_status == order_status)
        if split_review_flagged is not None:
            conditions.append(PurchaseOrder.split_review_flagged == split_review_flagged)

        count_stmt = select(func.count()).select_from(PurchaseOrder)
        stmt = select(PurchaseOrder)
        for cond in conditions:
            count_stmt = count_stmt.where(cond)
            stmt = stmt.where(cond)

        total = int(session.execute(count_stmt).scalar_one())
        total_pages = math.ceil(total / page_size) if total > 0 else 0
        offset = (page - 1) * page_size
        pos = list(
            session.execute(stmt.order_by(PurchaseOrder.id.desc()).offset(offset).limit(page_size)).scalars()
        )
        return [self._to_response(session, po) for po in pos], total, page, page_size, total_pages

    def get_purchase_order(self, session: Session, po_id: int) -> PurchaseOrderResponse:
        po = session.get(PurchaseOrder, po_id)
        if po is None:
            raise PurchaseOrderNotFoundError(f"PurchaseOrder {po_id} not found.")
        return self._to_response(session, po)

    def update_purchase_order(
        self,
        session: Session,
        po_id: int,
        payload: PurchaseOrderUpdate,
        *,
        audit_service: AuditServiceProtocol,
        correlation_id: Optional[str] = None,
        workspace_header: Optional[str] = None,
        commit: bool = True,
    ) -> PurchaseOrderResponse:
        corr_id = (correlation_id or "").strip() or f"req-{uuid.uuid4().hex[:12]}"
        selected_ws = payload.selected_workspace or workspace_header

        with _transaction(session, commit=commit):
            po = session.execute(
                select(PurchaseOrder).where(PurchaseOrder.id == po_id).with_for_update()
            ).scalar_one_or_none()
            if po is None:
                raise PurchaseOrderNotFoundError(f"PurchaseOrder {po_id} not found.")
            if po.order_status not in _EDITABLE_STATUSES:
                raise PurchaseOrderConflictError(
                    f"Cannot edit PurchaseOrder {po_id} in status '{po.order_status}'."
                )

            was_approved = po.order_status == "approved"
            old_supplier_id = po.supplier_id
            old_total = _to_dec2(po.total_cost)
            old_items = list(
                session.execute(
                    select(PurchaseOrderItem)
                    .where(PurchaseOrderItem.purchase_order_id == po.id)
                    .order_by(PurchaseOrderItem.id.asc())
                ).scalars()
            )
            old_sig = [(i.product_id, _to_dec4(i.ordered_quantity), _to_dec2(i.unit_cost)) for i in old_items]

            new_supplier_id = payload.supplier_id if payload.supplier_id is not None else po.supplier_id
            if new_supplier_id != po.supplier_id:
                sup = session.get(Supplier, new_supplier_id)
                if sup is None:
                    raise PurchaseOrderNotFoundError(f"Supplier {new_supplier_id} not found.")
                if not sup.is_active:
                    raise PurchaseOrderConflictError(f"Supplier {new_supplier_id} is inactive.")
                po.supplier_id = new_supplier_id

            if payload.order_date is not None:
                po.order_date = payload.order_date
            if payload.expected_delivery_date is not None:
                po.expected_delivery_date = payload.expected_delivery_date

            if payload.items is not None:
                session.execute(
                    delete(PurchaseOrderItem).where(PurchaseOrderItem.purchase_order_id == po.id)
                )
                session.flush()
                new_items, new_total = self._build_po_items(
                    session, po_id=po.id, supplier_id=po.supplier_id, items_input=payload.items
                )
                po.total_cost = new_total
                new_sig = [
                    (i.product_id, _to_dec4(i.ordered_quantity), _to_dec2(i.unit_cost))
                    for i in new_items
                ]
            else:
                new_sig = old_sig

            material_changed = (
                po.supplier_id != old_supplier_id
                or _to_dec2(po.total_cost) != old_total
                or new_sig != old_sig
            )

            if was_approved and material_changed:
                po.order_status = "submitted"
                po.approval_tier = None
                po.applied_tier1_limit = None
                po.reviewed_workspace = None
                po.reviewed_action_source = None
                po.reviewed_operator_ref = None
                po.reviewed_at = None

                session.add(
                    PurchaseOrderApproval(
                        purchase_order_id=po.id,
                        decision_event="invalidated",
                        approval_tier=None,
                        po_total_cost=po.total_cost,
                        tier1_limit_snapshot=None,
                        escalation_reason="Post-approval modification invalidated prior approval.",
                        split_review_flagged=po.split_review_flagged,
                        review_notes="Approval invalidated due to post-approval edit.",
                        selected_workspace=selected_ws,
                        action_source=payload.action_source,
                        operator_ref=payload.operator_ref,
                    )
                )
                audit_service.record_tier1_event(
                    session,
                    AuditEventPayload(
                        module="M11",
                        action="PO_APPROVAL_INVALIDATED",
                        entity_type="purchase_order",
                        entity_id=str(po.id),
                        outcome="SUCCESS",
                        action_source=payload.action_source,
                        selected_workspace=selected_ws,
                        operator_ref=payload.operator_ref,
                        correlation_id=corr_id,
                        before_values={"order_status": "approved", "total_cost": str(old_total)},
                        after_values={"order_status": "submitted", "total_cost": str(po.total_cost)},
                    ),
                )
            else:
                audit_service.record_tier2_event(
                    session,
                    AuditEventPayload(
                        module="M11",
                        action="PO_UPDATED",
                        entity_type="purchase_order",
                        entity_id=str(po.id),
                        outcome="SUCCESS",
                        action_source=payload.action_source,
                        selected_workspace=selected_ws,
                        operator_ref=payload.operator_ref,
                        correlation_id=corr_id,
                        after_values={"order_status": po.order_status, "total_cost": str(po.total_cost)},
                    ),
                )
            session.flush()
            return self._to_response(session, po)

    def submit_purchase_order(
        self,
        session: Session,
        po_id: int,
        payload: PurchaseOrderActionInput,
        *,
        audit_service: AuditServiceProtocol,
        correlation_id: Optional[str] = None,
        workspace_header: Optional[str] = None,
        commit: bool = True,
    ) -> PurchaseOrderResponse:
        corr_id = (correlation_id or "").strip() or f"req-{uuid.uuid4().hex[:12]}"
        selected_ws = payload.selected_workspace or workspace_header

        with _transaction(session, commit=commit):
            po = session.execute(
                select(PurchaseOrder).where(PurchaseOrder.id == po_id).with_for_update()
            ).scalar_one_or_none()
            if po is None:
                raise PurchaseOrderNotFoundError(f"PurchaseOrder {po_id} not found.")
            if po.order_status != "draft":
                raise PurchaseOrderConflictError(
                    f"Only draft PurchaseOrders can be submitted (current='{po.order_status}')."
                )

            item_count = session.execute(
                select(func.count()).select_from(PurchaseOrderItem).where(PurchaseOrderItem.purchase_order_id == po.id)
            ).scalar_one()
            if item_count == 0:
                raise PurchaseOrderValidationError("PurchaseOrder must have at least one item before submission.")

            cfg = self.get_procurement_settings(session)
            window_start = _utcnow_naive() - timedelta(days=cfg.po_split_window_days)
            recent_po_count = int(
                session.execute(
                    select(func.count())
                    .select_from(PurchaseOrder)
                    .where(
                        PurchaseOrder.supplier_id == po.supplier_id,
                        PurchaseOrder.order_status.not_in(("rejected", "cancelled")),
                        PurchaseOrder.created_at >= window_start,
                    )
                ).scalar_one()
            )
            split_flagged = recent_po_count >= cfg.po_split_count_threshold
            over_limit = _to_dec2(po.total_cost) > cfg.po_tier1_approval_limit
            reasons = []
            if over_limit:
                reasons.append(
                    f"Total cost {po.total_cost} exceeds Tier 1 limit {cfg.po_tier1_approval_limit}."
                )
            if split_flagged:
                reasons.append(
                    f"Split review flagged ({recent_po_count} POs for supplier within {cfg.po_split_window_days}d)."
                )

            po.order_status = "submitted"
            po.split_review_flagged = split_flagged
            po.escalation_required = bool(over_limit or split_flagged)
            po.escalation_reason = " ".join(reasons) if reasons else None
            session.flush()

            session.add(
                PurchaseOrderApproval(
                    purchase_order_id=po.id,
                    decision_event="escalated" if po.escalation_required else "submitted",
                    approval_tier="tier2_store_manager" if po.escalation_required else "tier1_routine",
                    po_total_cost=po.total_cost,
                    tier1_limit_snapshot=cfg.po_tier1_approval_limit,
                    escalation_reason=po.escalation_reason,
                    split_review_flagged=split_flagged,
                    review_notes=payload.review_notes,
                    selected_workspace=selected_ws,
                    action_source=payload.action_source,
                    operator_ref=payload.operator_ref,
                )
            )
            audit_service.record_tier1_event(
                session,
                AuditEventPayload(
                    module="M11",
                    action="PO_SUBMITTED",
                    entity_type="purchase_order",
                    entity_id=str(po.id),
                    outcome="SUCCESS",
                    action_source=payload.action_source,
                    selected_workspace=selected_ws,
                    operator_ref=payload.operator_ref,
                    correlation_id=corr_id,
                    after_values={
                        "order_status": "submitted",
                        "escalation_required": po.escalation_required,
                        "split_review_flagged": split_flagged,
                    },
                ),
            )
            return self._to_response(session, po)

    def approve_purchase_order(
        self,
        session: Session,
        po_id: int,
        payload: PurchaseOrderActionInput,
        *,
        audit_service: AuditServiceProtocol,
        correlation_id: Optional[str] = None,
        workspace_header: Optional[str] = None,
        commit: bool = True,
    ) -> PurchaseOrderResponse:
        corr_id = (correlation_id or "").strip() or f"req-{uuid.uuid4().hex[:12]}"
        selected_ws = payload.selected_workspace or workspace_header
        if selected_ws not in _APPROVER_WORKSPACES:
            raise PurchaseOrderForbiddenError(
                "Only Purchase Manager or Store Manager (Admin) may approve Purchase Orders."
            )

        with _transaction(session, commit=commit):
            po = session.execute(
                select(PurchaseOrder).where(PurchaseOrder.id == po_id).with_for_update()
            ).scalar_one_or_none()
            if po is None:
                raise PurchaseOrderNotFoundError(f"PurchaseOrder {po_id} not found.")
            if po.order_status != "submitted":
                raise PurchaseOrderConflictError(
                    f"Only submitted PurchaseOrders can be approved (current='{po.order_status}')."
                )

            cfg = self.get_procurement_settings(session)
            requires_store_mgr = (
                _to_dec2(po.total_cost) > cfg.po_tier1_approval_limit
                or po.escalation_required
                or po.split_review_flagged
            )
            if requires_store_mgr and selected_ws != "store_manager":
                raise PurchaseOrderForbiddenError(
                    "Escalated or over-limit Purchase Orders require Store Manager (Admin) approval."
                )

            tier = "tier2_store_manager" if (requires_store_mgr or selected_ws == "store_manager") else "tier1_routine"
            po.order_status = "approved"
            po.approval_tier = tier
            po.applied_tier1_limit = cfg.po_tier1_approval_limit
            po.reviewed_workspace = selected_ws
            po.reviewed_action_source = payload.action_source
            po.reviewed_operator_ref = payload.operator_ref
            po.review_notes = payload.review_notes
            po.reviewed_at = _utcnow_naive()
            session.flush()

            session.add(
                PurchaseOrderApproval(
                    purchase_order_id=po.id,
                    decision_event="approved",
                    approval_tier=tier,
                    po_total_cost=po.total_cost,
                    tier1_limit_snapshot=cfg.po_tier1_approval_limit,
                    escalation_reason=po.escalation_reason,
                    split_review_flagged=po.split_review_flagged,
                    review_notes=payload.review_notes,
                    selected_workspace=selected_ws,
                    action_source=payload.action_source,
                    operator_ref=payload.operator_ref,
                )
            )
            audit_service.record_tier1_event(
                session,
                AuditEventPayload(
                    module="M11",
                    action="PO_APPROVED",
                    entity_type="purchase_order",
                    entity_id=str(po.id),
                    outcome="SUCCESS",
                    action_source=payload.action_source,
                    selected_workspace=selected_ws,
                    operator_ref=payload.operator_ref,
                    correlation_id=corr_id,
                    before_values={"order_status": "submitted"},
                    after_values={"order_status": "approved", "approval_tier": tier},
                ),
            )
            return self._to_response(session, po)

    def reject_purchase_order(
        self,
        session: Session,
        po_id: int,
        payload: PurchaseOrderRejectInput,
        *,
        audit_service: AuditServiceProtocol,
        correlation_id: Optional[str] = None,
        workspace_header: Optional[str] = None,
        commit: bool = True,
    ) -> PurchaseOrderResponse:
        corr_id = (correlation_id or "").strip() or f"req-{uuid.uuid4().hex[:12]}"
        selected_ws = payload.selected_workspace or workspace_header
        if selected_ws not in _APPROVER_WORKSPACES:
            raise PurchaseOrderForbiddenError(
                "Only Purchase Manager or Store Manager (Admin) may reject Purchase Orders."
            )

        with _transaction(session, commit=commit):
            po = session.execute(
                select(PurchaseOrder).where(PurchaseOrder.id == po_id).with_for_update()
            ).scalar_one_or_none()
            if po is None:
                raise PurchaseOrderNotFoundError(f"PurchaseOrder {po_id} not found.")
            if po.order_status != "submitted":
                raise PurchaseOrderConflictError(
                    f"Only submitted PurchaseOrders can be rejected (current='{po.order_status}')."
                )

            cfg = self.get_procurement_settings(session)
            po.order_status = "rejected"
            po.reviewed_workspace = selected_ws
            po.reviewed_action_source = payload.action_source
            po.reviewed_operator_ref = payload.operator_ref
            po.review_notes = payload.review_notes
            po.reviewed_at = _utcnow_naive()
            session.flush()

            session.add(
                PurchaseOrderApproval(
                    purchase_order_id=po.id,
                    decision_event="rejected",
                    approval_tier="tier2_store_manager" if selected_ws == "store_manager" else "tier1_routine",
                    po_total_cost=po.total_cost,
                    tier1_limit_snapshot=cfg.po_tier1_approval_limit,
                    escalation_reason=po.escalation_reason,
                    split_review_flagged=po.split_review_flagged,
                    review_notes=payload.review_notes,
                    selected_workspace=selected_ws,
                    action_source=payload.action_source,
                    operator_ref=payload.operator_ref,
                )
            )
            audit_service.record_tier1_event(
                session,
                AuditEventPayload(
                    module="M11",
                    action="PO_REJECTED",
                    entity_type="purchase_order",
                    entity_id=str(po.id),
                    outcome="SUCCESS",
                    action_source=payload.action_source,
                    selected_workspace=selected_ws,
                    operator_ref=payload.operator_ref,
                    correlation_id=corr_id,
                    before_values={"order_status": "submitted"},
                    after_values={"order_status": "rejected", "review_notes": payload.review_notes},
                ),
            )
            return self._to_response(session, po)

    def cancel_purchase_order(
        self,
        session: Session,
        po_id: int,
        payload: PurchaseOrderActionInput,
        *,
        audit_service: AuditServiceProtocol,
        correlation_id: Optional[str] = None,
        workspace_header: Optional[str] = None,
        commit: bool = True,
    ) -> PurchaseOrderResponse:
        corr_id = (correlation_id or "").strip() or f"req-{uuid.uuid4().hex[:12]}"
        selected_ws = payload.selected_workspace or workspace_header

        with _transaction(session, commit=commit):
            po = session.execute(
                select(PurchaseOrder).where(PurchaseOrder.id == po_id).with_for_update()
            ).scalar_one_or_none()
            if po is None:
                raise PurchaseOrderNotFoundError(f"PurchaseOrder {po_id} not found.")
            if po.order_status not in _CANCELLABLE_STATUSES:
                raise PurchaseOrderConflictError(
                    f"Cannot cancel PurchaseOrder {po_id} in status '{po.order_status}'."
                )

            prev_status = po.order_status
            po.order_status = "cancelled"
            po.reviewed_workspace = selected_ws
            po.reviewed_action_source = payload.action_source
            po.reviewed_operator_ref = payload.operator_ref
            po.review_notes = payload.review_notes
            po.reviewed_at = _utcnow_naive()
            session.flush()

            session.add(
                PurchaseOrderApproval(
                    purchase_order_id=po.id,
                    decision_event="cancelled",
                    approval_tier=po.approval_tier,
                    po_total_cost=po.total_cost,
                    tier1_limit_snapshot=po.applied_tier1_limit,
                    escalation_reason=po.escalation_reason,
                    split_review_flagged=po.split_review_flagged,
                    review_notes=payload.review_notes,
                    selected_workspace=selected_ws,
                    action_source=payload.action_source,
                    operator_ref=payload.operator_ref,
                )
            )
            audit_service.record_tier1_event(
                session,
                AuditEventPayload(
                    module="M11",
                    action="PO_CANCELLED",
                    entity_type="purchase_order",
                    entity_id=str(po.id),
                    outcome="SUCCESS",
                    action_source=payload.action_source,
                    selected_workspace=selected_ws,
                    operator_ref=payload.operator_ref,
                    correlation_id=corr_id,
                    before_values={"order_status": prev_status},
                    after_values={"order_status": "cancelled"},
                ),
            )
            return self._to_response(session, po)

    def receive_purchase_order(
        self,
        session: Session,
        po_id: int,
        payload: PurchaseOrderReceiveInput,
        *,
        audit_service: AuditServiceProtocol,
        correlation_id: Optional[str] = None,
        workspace_header: Optional[str] = None,
        commit: bool = True,
    ) -> PurchaseOrderReceiveResponse:
        corr_id = (correlation_id or "").strip() or f"req-{uuid.uuid4().hex[:12]}"
        selected_ws = payload.selected_workspace or workspace_header
        if selected_ws not in _RECEIVER_WORKSPACES:
            raise PurchaseOrderForbiddenError(
                "Only Inventory Staff, Purchase Manager, or Store Manager (Admin) may receive Purchase Orders."
            )

        supplied_key = (payload.idempotency_key or "").strip() or None
        if supplied_key is not None:
            replay = self._check_existing_receipt_idempotency(session, po_id, payload, supplied_key)
            if replay is not None:
                return replay

        try:
            return self._execute_receive_purchase_order(
                session,
                po_id,
                payload,
                supplied_key=supplied_key,
                selected_ws=selected_ws,
                corr_id=corr_id,
                audit_service=audit_service,
                commit=commit,
            )
        except IntegrityError as exc:
            if supplied_key is not None:
                session.rollback()
                replay = self._check_existing_receipt_idempotency(
                    session, po_id, payload, supplied_key
                )
                if replay is not None:
                    return replay
            raise PurchaseOrderConflictError(
                f"Concurrent duplicate receipt conflict for PurchaseOrder {po_id}."
            ) from exc

    def _check_existing_receipt_idempotency(
        self,
        session: Session,
        po_id: int,
        payload: PurchaseOrderReceiveInput,
        supplied_key: str,
    ) -> Optional[PurchaseOrderReceiveResponse]:
        existing_receipt = session.execute(
            select(PurchaseOrderReceipt).where(
                PurchaseOrderReceipt.idempotency_key == supplied_key
            )
        ).scalar_one_or_none()
        if existing_receipt is None:
            return None

        if existing_receipt.purchase_order_id != po_id:
            raise PurchaseOrderConflictError(
                f"Idempotency key '{supplied_key}' already used for PurchaseOrder "
                f"{existing_receipt.purchase_order_id}."
            )

        existing_items = list(
            session.execute(
                select(PurchaseOrderReceiptItem)
                .where(PurchaseOrderReceiptItem.receipt_id == existing_receipt.id)
                .order_by(PurchaseOrderReceiptItem.purchase_order_item_id.asc())
            ).scalars()
        )
        existing_sig = [
            (ri.purchase_order_item_id, _to_dec4(ri.quantity_received)) for ri in existing_items
        ]
        incoming_sig = sorted(
            (req.purchase_order_item_id, _to_dec4(req.quantity_received)) for req in payload.items
        )
        if existing_sig != incoming_sig or (existing_receipt.notes or None) != (payload.notes or None):
            raise PurchaseOrderConflictError(
                f"Idempotency key '{supplied_key}' already used with a different receiving payload."
            )

        po = session.get(PurchaseOrder, po_id)
        if po is None:
            raise PurchaseOrderNotFoundError(f"PurchaseOrder {po_id} not found.")
        return PurchaseOrderReceiveResponse(
            purchase_order=self._to_response(session, po),
            receipt=PurchaseOrderReceiptResponse(
                id=existing_receipt.id,
                purchase_order_id=existing_receipt.purchase_order_id,
                receipt_number=existing_receipt.receipt_number,
                idempotency_key=existing_receipt.idempotency_key,
                notes=existing_receipt.notes,
                selected_workspace=existing_receipt.selected_workspace,
                action_source=existing_receipt.action_source,
                operator_ref=existing_receipt.operator_ref,
                received_at=existing_receipt.received_at,
                items=[
                    PurchaseOrderReceiptItemResponse.model_validate(ri)
                    for ri in existing_items
                ],
            ),
            movement_ids=[],
        )

    def _execute_receive_purchase_order(
        self,
        session: Session,
        po_id: int,
        payload: PurchaseOrderReceiveInput,
        *,
        supplied_key: Optional[str],
        selected_ws: str,
        corr_id: str,
        audit_service: AuditServiceProtocol,
        commit: bool = True,
    ) -> PurchaseOrderReceiveResponse:

        with _transaction(session, commit=commit):
            # Lock order 1: purchase_orders
            po = session.execute(
                select(PurchaseOrder).where(PurchaseOrder.id == po_id).with_for_update()
            ).scalar_one_or_none()
            if po is None:
                raise PurchaseOrderNotFoundError(f"PurchaseOrder {po_id} not found.")
            if po.order_status not in _RECEIVABLE_STATUSES:
                raise PurchaseOrderConflictError(
                    f"Cannot receive PurchaseOrder {po_id} in status '{po.order_status}'. "
                    "Only approved or partially_received orders may be received."
                )

            # Lock order 2: purchase_order_items (deterministic id order)
            po_items = list(
                session.execute(
                    select(PurchaseOrderItem)
                    .where(PurchaseOrderItem.purchase_order_id == po.id)
                    .order_by(PurchaseOrderItem.id.asc())
                    .with_for_update()
                ).scalars()
            )
            items_by_id = {item.id: item for item in po_items}

            validated_lines: list[tuple[PurchaseOrderItem, Decimal, Decimal]] = []
            target_product_ids: set[int] = set()
            for req_item in payload.items:
                po_item = items_by_id.get(req_item.purchase_order_item_id)
                if po_item is None:
                    raise PurchaseOrderNotFoundError(
                        f"PurchaseOrderItem {req_item.purchase_order_item_id} not found on PurchaseOrder {po_id}."
                    )
                qty_received = _to_dec4(req_item.quantity_received)
                if qty_received <= Decimal("0.0000"):
                    raise PurchaseOrderValidationError("quantity_received must be positive.")

                outstanding_qty = _to_dec4(
                    _to_dec4(po_item.ordered_quantity) - _to_dec4(po_item.received_quantity)
                )
                if qty_received > outstanding_qty:
                    raise PurchaseOrderConflictError(
                        f"Over-receipt for PurchaseOrderItem {po_item.id}: "
                        f"requested={qty_received}, outstanding={outstanding_qty}."
                    )

                base_qty_received = _to_dec4(
                    qty_received * _to_dec6(po_item.base_uom_conversion_factor)
                )
                if base_qty_received <= Decimal("0.0000"):
                    raise PurchaseOrderValidationError(
                        f"Base UOM received quantity must be positive for item {po_item.id}."
                    )
                validated_lines.append((po_item, qty_received, base_qty_received))
                target_product_ids.add(po_item.product_id)

            # Lock order 3: inventory (deterministic product_id order)
            inv_rows = list(
                session.execute(
                    select(Inventory)
                    .where(Inventory.product_id.in_(sorted(target_product_ids)))
                    .order_by(Inventory.product_id.asc())
                    .with_for_update()
                ).scalars()
            )
            inv_by_product_id = {inv.product_id: inv for inv in inv_rows}
            for pid in sorted(target_product_ids):
                if pid not in inv_by_product_id:
                    raise PurchaseOrderNotFoundError(
                        f"Inventory record for product_id={pid} not found."
                    )

            receipt_number = f"GRN-{po.id}-{uuid.uuid4().hex[:8].upper()}"
            idem_key = supplied_key or f"po-recv-{po.id}-{uuid.uuid4().hex}"
            receipt = PurchaseOrderReceipt(
                purchase_order_id=po.id,
                receipt_number=receipt_number,
                idempotency_key=idem_key,
                notes=payload.notes,
                selected_workspace=selected_ws,
                action_source=payload.action_source,
                operator_ref=payload.operator_ref,
            )
            session.add(receipt)
            session.flush()

            receipt_items_out: list[PurchaseOrderReceiptItem] = []
            movement_ids: list[int] = []
            audit_items_summary: list[dict[str, str | int]] = []

            for po_item, qty_received, base_qty_received in validated_lines:
                po_item.received_quantity = _to_dec4(
                    _to_dec4(po_item.received_quantity) + qty_received
                )
                po_item.base_uom_received_quantity = _to_dec4(
                    _to_dec4(po_item.base_uom_received_quantity) + base_qty_received
                )

                inv = inv_by_product_id[po_item.product_id]
                prev_qty = _to_dec4(inv.current_quantity)
                resulting_qty = _to_dec4(prev_qty + base_qty_received)
                inv.current_quantity = resulting_qty

                mv = InventoryMovement(
                    product_id=po_item.product_id,
                    movement_type="purchase_receipt",
                    quantity_delta=base_qty_received,
                    previous_quantity=prev_qty,
                    resulting_quantity=resulting_qty,
                    reference_type="purchase_order",
                    reference_id=po.id,
                    reason=payload.notes or f"PO {po.po_number} receipt {receipt_number}",
                    selected_workspace=selected_ws,
                    action_source=payload.action_source,
                    operator_ref=payload.operator_ref,
                )
                session.add(mv)
                session.flush()
                movement_ids.append(mv.id)

                r_item = PurchaseOrderReceiptItem(
                    purchase_order_id=po.id,
                    receipt_id=receipt.id,
                    purchase_order_item_id=po_item.id,
                    quantity_received=qty_received,
                    base_uom_quantity_received=base_qty_received,
                )
                session.add(r_item)
                session.flush()
                receipt_items_out.append(r_item)

                audit_items_summary.append(
                    {
                        "purchase_order_item_id": po_item.id,
                        "product_id": po_item.product_id,
                        "quantity_received": str(qty_received),
                        "base_uom_quantity_received": str(base_qty_received),
                        "movement_id": mv.id,
                    }
                )

            prev_status = po.order_status
            all_received = all(
                _to_dec4(item.received_quantity) >= _to_dec4(item.ordered_quantity)
                for item in po_items
            )
            po.order_status = "received" if all_received else "partially_received"
            session.flush()

            audit_service.record_tier1_event(
                session,
                AuditEventPayload(
                    module="M11",
                    action="PO_RECEIVED",
                    entity_type="purchase_order",
                    entity_id=str(po.id),
                    outcome="SUCCESS",
                    action_source=payload.action_source,
                    selected_workspace=selected_ws,
                    operator_ref=payload.operator_ref,
                    correlation_id=corr_id,
                    before_values={"order_status": prev_status},
                    after_values={
                        "order_status": po.order_status,
                        "receipt_id": receipt.id,
                        "receipt_number": receipt.receipt_number,
                        "items": audit_items_summary,
                    },
                ),
            )

            return PurchaseOrderReceiveResponse(
                purchase_order=self._to_response(session, po),
                receipt=PurchaseOrderReceiptResponse(
                    id=receipt.id,
                    purchase_order_id=receipt.purchase_order_id,
                    receipt_number=receipt.receipt_number,
                    idempotency_key=receipt.idempotency_key,
                    notes=receipt.notes,
                    selected_workspace=receipt.selected_workspace,
                    action_source=receipt.action_source,
                    operator_ref=receipt.operator_ref,
                    received_at=receipt.received_at,
                    items=[
                        PurchaseOrderReceiptItemResponse.model_validate(ri)
                        for ri in receipt_items_out
                    ],
                ),
                movement_ids=movement_ids,
            )


m11_purchase_order_service = M11PurchaseOrderService()
