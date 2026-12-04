"""M16 — Return Intelligence Service."""

from contextlib import contextmanager
from datetime import date, datetime, timezone
from decimal import Decimal, ROUND_HALF_UP
import math
from typing import Iterator, Optional
import uuid

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.inventory import Inventory
from app.models.inventory_movement import InventoryMovement
from app.models.order import Order, OrderItem
from app.models.product import Product
from app.models.returns import DemandAdjustment, Return, ReturnItem
from app.models.transaction import Transaction, TransactionItem
from app.schemas.returns import (
    ReturnCreateInput,
    ReturnIntelligenceSummaryResponse,
    ReturnItemResponse,
    ReturnResponse,
    ReturnSummarySkuItem,
)
from app.services.contracts import AuditEventPayload, AuditServiceProtocol

_QUANT_2 = Decimal("0.01")
_QUANT_4 = Decimal("0.0001")
_QUANT_6 = Decimal("0.000001")
_ZERO_2 = Decimal("0.00")
_ZERO_4 = Decimal("0.0000")

_ALLOWED_RETURN_WORKSPACES = ("store_manager", "finance_staff", "inventory_staff")
_ELIGIBLE_ORDER_STATUSES = ("partially_fulfilled", "fulfilled")


class ReturnNotFoundError(LookupError):
    """Raised when a return, order, sale, or product does not exist (404)."""


class ReturnConflictError(ValueError):
    """Raised on over-return, ineligible order status, or idempotency conflict (409)."""


class ReturnForbiddenError(PermissionError):
    """Raised when workspace lacks M16 permission (403)."""


class ReturnValidationError(ValueError):
    """Raised on invalid return payload or SKU mismatch (422)."""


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


class M16ReturnService:
    """Atomic customer return intake, over-return prevention, restock, and DDR-06 adjustments."""

    @staticmethod
    def _ensure_workspace_allowed(workspace: Optional[str]) -> str:
        if workspace not in _ALLOWED_RETURN_WORKSPACES:
            raise ReturnForbiddenError(
                "Only Store Manager, Finance Staff, or Inventory Staff may access Returns."
            )
        return workspace

    @staticmethod
    def _to_response(session: Session, ret: Return) -> ReturnResponse:
        items = list(
            session.execute(
                select(ReturnItem)
                .where(ReturnItem.return_id == ret.id)
                .order_by(ReturnItem.id.asc())
            ).scalars()
        )
        return ReturnResponse(
            id=ret.id,
            return_number=ret.return_number,
            idempotency_key=ret.idempotency_key,
            order_id=ret.order_id,
            sale_id=ret.sale_id,
            invoice_id=ret.invoice_id,
            return_status=ret.return_status,  # type: ignore[arg-type]
            currency_code=ret.currency_code,
            total_refund_amount=_to_dec2(ret.total_refund_amount),
            selected_workspace=ret.selected_workspace,
            action_source=ret.action_source,
            operator_ref=ret.operator_ref,
            created_at=ret.created_at,
            completed_at=ret.completed_at,
            items=[ReturnItemResponse.model_validate(i) for i in items],
        )

    def _check_idempotency(
        self,
        session: Session,
        payload: ReturnCreateInput,
        supplied_key: str,
    ) -> Optional[ReturnResponse]:
        existing = session.execute(
            select(Return).where(Return.idempotency_key == supplied_key)
        ).scalar_one_or_none()
        if existing is None:
            return None

        if (
            existing.order_id != payload.order_id
            or existing.sale_id != payload.sale_id
            or existing.invoice_id != payload.invoice_id
        ):
            raise ReturnConflictError(
                f"Idempotency key '{supplied_key}' already used for a different parent reference."
            )

        existing_items = list(
            session.execute(
                select(ReturnItem)
                .where(ReturnItem.return_id == existing.id)
                .order_by(ReturnItem.product_id.asc(), ReturnItem.order_item_id.asc())
            ).scalars()
        )
        existing_sig = [
            (
                ri.order_item_id,
                ri.product_id,
                _to_dec4(ri.quantity),
                ri.return_classification,
                ri.disposition,
            )
            for ri in existing_items
        ]
        incoming_sig = sorted(
            (
                req.order_item_id,
                req.product_id,
                _to_dec4(req.quantity),
                req.return_classification,
                req.disposition,
            )
            for req in payload.items
        )
        if existing_sig != incoming_sig:
            raise ReturnConflictError(
                f"Idempotency key '{supplied_key}' already used with different return items."
            )
        return self._to_response(session, existing)

    def create_return(
        self,
        session: Session,
        payload: ReturnCreateInput,
        *,
        audit_service: AuditServiceProtocol,
        correlation_id: Optional[str] = None,
        workspace_header: Optional[str] = None,
        commit: bool = True,
    ) -> ReturnResponse:
        corr_id = (correlation_id or "").strip() or f"req-{uuid.uuid4().hex[:12]}"
        selected_ws = self._ensure_workspace_allowed(payload.selected_workspace or workspace_header)

        supplied_key = (payload.idempotency_key or "").strip() or None
        if supplied_key is not None:
            replay = self._check_idempotency(session, payload, supplied_key)
            if replay is not None:
                return replay

        try:
            return self._execute_create_return(
                session,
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
                replay = self._check_idempotency(session, payload, supplied_key)
                if replay is not None:
                    return replay
            raise ReturnConflictError("Concurrent or duplicate return conflict.") from exc

    def _execute_create_return(
        self,
        session: Session,
        payload: ReturnCreateInput,
        *,
        supplied_key: Optional[str],
        selected_ws: str,
        corr_id: str,
        audit_service: AuditServiceProtocol,
        commit: bool = True,
    ) -> ReturnResponse:
        with _transaction(session, commit=commit):
            order: Optional[Order] = None
            sale: Optional[Transaction] = None

            if payload.sale_id is not None:
                sale = session.execute(
                    select(Transaction).where(Transaction.id == payload.sale_id).with_for_update()
                ).scalar_one_or_none()
                if sale is None:
                    raise ReturnNotFoundError(f"Sale transaction {payload.sale_id} not found.")
                if sale.transaction_type != "standard" or sale.status != "completed":
                    raise ReturnConflictError(
                        f"Sale {sale.id} is not eligible for return (type={sale.transaction_type}, status={sale.status})."
                    )
                if payload.order_id is not None and sale.order_id != payload.order_id:
                    raise ReturnValidationError(
                        f"Sale {sale.id} does not belong to order {payload.order_id}."
                    )
                if payload.order_id is None and sale.order_id is not None:
                    order = session.execute(
                        select(Order).where(Order.id == sale.order_id).with_for_update()
                    ).scalar_one_or_none()

            if payload.order_id is not None:
                order = session.execute(
                    select(Order).where(Order.id == payload.order_id).with_for_update()
                ).scalar_one_or_none()
                if order is None:
                    raise ReturnNotFoundError(f"Order {payload.order_id} not found.")
                if order.order_status not in _ELIGIBLE_ORDER_STATUSES:
                    raise ReturnConflictError(
                        f"Order {order.id} cannot be returned in status '{order.order_status}'."
                    )

            effective_order_id = order.id if order is not None else payload.order_id
            effective_sale_id = sale.id if sale is not None else payload.sale_id
            currency_code = (
                order.currency_code
                if order is not None
                else (sale.currency_code if sale is not None else "INR")
            )

            # Build authoritative sold/fulfilled line lookup & prices
            order_items_by_id: dict[int, OrderItem] = {}
            order_items_by_prod: dict[int, OrderItem] = {}
            if order is not None:
                o_items = list(
                    session.execute(
                        select(OrderItem)
                        .where(OrderItem.order_id == order.id)
                        .order_by(OrderItem.id.asc())
                        .with_for_update()
                    ).scalars()
                )
                order_items_by_id = {oi.id: oi for oi in o_items}
                order_items_by_prod = {oi.product_id: oi for oi in o_items}

            sale_items_by_prod: dict[int, TransactionItem] = {}
            if sale is not None:
                s_items = list(
                    session.execute(
                        select(TransactionItem)
                        .where(TransactionItem.transaction_id == sale.id)
                        .order_by(TransactionItem.id.asc())
                    ).scalars()
                )
                sale_items_by_prod = {si.product_id: si for si in s_items}

            validated_lines: list[dict] = []
            restock_product_ids: set[int] = set()
            total_refund = _ZERO_2

            for req in payload.items:
                qty = _to_dec4(req.quantity)
                matched_oi: Optional[OrderItem] = None
                matched_si: Optional[TransactionItem] = None

                if order is not None:
                    if req.order_item_id is not None:
                        matched_oi = order_items_by_id.get(req.order_item_id)
                        if matched_oi is None or matched_oi.product_id != req.product_id:
                            raise ReturnValidationError(
                                f"order_item_id={req.order_item_id} with product_id={req.product_id} "
                                f"does not belong to Order {order.id}."
                            )
                    else:
                        matched_oi = order_items_by_prod.get(req.product_id)
                        if matched_oi is None:
                            raise ReturnValidationError(
                                f"Product {req.product_id} does not belong to Order {order.id}."
                            )

                    sold_qty = _to_dec4(matched_oi.fulfilled_quantity)
                    already_returned = _to_dec4(
                        session.execute(
                            select(func.coalesce(func.sum(ReturnItem.quantity), 0))
                            .join(Return, Return.id == ReturnItem.return_id)
                            .where(
                                ReturnItem.order_item_id == matched_oi.id,
                                Return.return_status != "rejected",
                            )
                        ).scalar_one()
                    )
                    uom_code = matched_oi.uom_code
                    conv_factor = _to_dec6(matched_oi.base_uom_conversion_factor)
                    unit_price = _to_dec2(matched_oi.unit_price)
                elif sale is not None:
                    matched_si = sale_items_by_prod.get(req.product_id)
                    if matched_si is None or _to_dec4(matched_si.quantity) <= _ZERO_4:
                        raise ReturnValidationError(
                            f"Product {req.product_id} does not belong to Sale {sale.id}."
                        )
                    sold_qty = _to_dec4(matched_si.quantity)
                    already_returned = _to_dec4(
                        session.execute(
                            select(func.coalesce(func.sum(ReturnItem.quantity), 0))
                            .join(Return, Return.id == ReturnItem.return_id)
                            .where(
                                Return.sale_id == sale.id,
                                ReturnItem.product_id == req.product_id,
                                Return.return_status != "rejected",
                            )
                        ).scalar_one()
                    )
                    uom_code = matched_si.uom_code
                    conv_factor = _to_dec6(matched_si.base_uom_conversion_factor)
                    unit_price = _to_dec2(matched_si.unit_price)
                else:
                    raise ReturnValidationError("Order or Sale parent reference is required.")

                remaining_returnable = _to_dec4(sold_qty - already_returned)
                if qty > remaining_returnable:
                    raise ReturnConflictError(
                        f"Over-return for product_id={req.product_id}: "
                        f"requested={qty}, remaining_returnable={remaining_returnable}."
                    )

                base_qty = _to_dec4(qty * conv_factor)
                line_refund = _to_dec2(qty * unit_price)
                total_refund = _to_dec2(total_refund + line_refund)

                if req.disposition == "restock":
                    restock_product_ids.add(req.product_id)

                validated_lines.append(
                    {
                        "order_item": matched_oi,
                        "product_id": req.product_id,
                        "uom_code": uom_code,
                        "quantity": qty,
                        "conv_factor": conv_factor,
                        "base_qty": base_qty,
                        "unit_price": unit_price,
                        "line_refund": line_refund,
                        "classification": req.return_classification,
                        "disposition": req.disposition,
                        "reason": req.reason,
                    }
                )

            inv_by_pid: dict[int, Inventory] = {}
            if restock_product_ids:
                inv_rows = list(
                    session.execute(
                        select(Inventory)
                        .where(Inventory.product_id.in_(sorted(restock_product_ids)))
                        .order_by(Inventory.product_id.asc())
                        .with_for_update()
                    ).scalars()
                )
                inv_by_pid = {inv.product_id: inv for inv in inv_rows}
                for pid in sorted(restock_product_ids):
                    if pid not in inv_by_pid:
                        raise ReturnNotFoundError(
                            f"Inventory record for product_id={pid} not found."
                        )

            now = _utcnow_naive()
            ret = Return(
                return_number=f"RMA-{uuid.uuid4().hex[:10].upper()}",
                idempotency_key=supplied_key,
                order_id=effective_order_id,
                sale_id=effective_sale_id,
                invoice_id=payload.invoice_id,
                return_status="completed",
                currency_code=currency_code,
                total_refund_amount=total_refund,
                selected_workspace=selected_ws,
                action_source=payload.action_source,
                operator_ref=payload.operator_ref,
                completed_at=now,
            )
            session.add(ret)
            session.flush()

            for line in validated_lines:
                oi: Optional[OrderItem] = line["order_item"]
                ri = ReturnItem(
                    return_id=ret.id,
                    order_id=effective_order_id if oi is not None else None,
                    order_item_id=oi.id if oi is not None else None,
                    product_id=line["product_id"],
                    uom_code=line["uom_code"],
                    quantity=line["quantity"],
                    base_uom_conversion_factor=line["conv_factor"],
                    base_uom_quantity=line["base_qty"],
                    unit_price=line["unit_price"],
                    line_refund=line["line_refund"],
                    return_classification=line["classification"],
                    disposition=line["disposition"],
                    reason=line["reason"],
                )
                session.add(ri)

                if line["disposition"] == "restock":
                    inv = inv_by_pid[line["product_id"]]
                    prev_qty = _to_dec4(inv.current_quantity)
                    resulting_qty = _to_dec4(prev_qty + line["base_qty"])
                    inv.current_quantity = resulting_qty

                    session.add(
                        InventoryMovement(
                            product_id=line["product_id"],
                            movement_type="return_restock",
                            quantity_delta=line["base_qty"],
                            previous_quantity=prev_qty,
                            resulting_quantity=resulting_qty,
                            reference_type="return",
                            reference_id=ret.id,
                            reason=f"Return {ret.return_number}: {line['reason']}",
                            selected_workspace=selected_ws,
                            action_source=payload.action_source,
                            operator_ref=payload.operator_ref,
                        )
                    )

                if (
                    line["classification"] == "excess_stock"
                    and effective_order_id is not None
                    and oi is not None
                ):
                    eff_date = (
                        order.requested_delivery_date
                        if order is not None and order.requested_delivery_date is not None
                        else now.date()
                    )
                    session.add(
                        DemandAdjustment(
                            adjustment_key=f"ret-{ret.id}-oi-{oi.id}",
                            order_id=effective_order_id,
                            order_item_id=oi.id,
                            return_id=ret.id,
                            product_id=line["product_id"],
                            uom_code=line["uom_code"],
                            adjustment_reason="excess_stock_return",
                            quantity_delta=_to_dec4(-line["quantity"]),
                            base_uom_conversion_factor=line["conv_factor"],
                            base_uom_quantity_delta=_to_dec4(-line["base_qty"]),
                            effective_date=eff_date,
                            selected_workspace=selected_ws,
                            action_source=payload.action_source,
                            operator_ref=payload.operator_ref,
                        )
                    )

            session.flush()

            audit_service.record_tier1_event(
                session,
                AuditEventPayload(
                    module="M16",
                    action="RETURN_COMPLETED",
                    entity_type="returns",
                    entity_id=str(ret.id),
                    outcome="SUCCESS",
                    action_source=payload.action_source,
                    selected_workspace=selected_ws,
                    operator_ref=payload.operator_ref,
                    correlation_id=corr_id,
                    idempotency_key=supplied_key,
                    after_values={
                        "return_number": ret.return_number,
                        "order_id": effective_order_id,
                        "sale_id": effective_sale_id,
                        "total_refund_amount": str(total_refund),
                        "item_count": len(validated_lines),
                    },
                ),
            )
            return self._to_response(session, ret)

    def list_returns(
        self,
        session: Session,
        *,
        workspace: Optional[str],
        page: int = 1,
        page_size: int = 25,
        order_id: Optional[int] = None,
        disposition: Optional[str] = None,
        return_classification: Optional[str] = None,
        date_from: Optional[date] = None,
        date_to: Optional[date] = None,
    ) -> tuple[list[ReturnResponse], int, int, int, int]:
        self._ensure_workspace_allowed(workspace)
        if date_from is not None and date_to is not None and date_from > date_to:
            raise ReturnValidationError("date_from cannot be after date_to.")

        stmt = select(Return)
        if order_id is not None:
            stmt = stmt.where(Return.order_id == order_id)
        if date_from is not None:
            stmt = stmt.where(Return.created_at >= datetime.combine(date_from, datetime.min.time()))
        if date_to is not None:
            stmt = stmt.where(Return.created_at <= datetime.combine(date_to, datetime.max.time()))
        if disposition is not None or return_classification is not None:
            sub = select(ReturnItem.return_id)
            if disposition is not None:
                sub = sub.where(ReturnItem.disposition == disposition)
            if return_classification is not None:
                sub = sub.where(ReturnItem.return_classification == return_classification)
            stmt = stmt.where(Return.id.in_(sub))

        total = int(
            session.execute(select(func.count()).select_from(stmt.subquery())).scalar_one()
        )
        total_pages = math.ceil(total / page_size) if total > 0 else 0
        rows = list(
            session.execute(
                stmt.order_by(Return.created_at.desc(), Return.id.desc())
                .offset((page - 1) * page_size)
                .limit(page_size)
            ).scalars()
        )
        return [self._to_response(session, r) for r in rows], total, page, page_size, total_pages

    def get_return(
        self,
        session: Session,
        return_id: int,
        *,
        workspace: Optional[str],
    ) -> ReturnResponse:
        self._ensure_workspace_allowed(workspace)
        ret = session.get(Return, return_id)
        if ret is None:
            raise ReturnNotFoundError(f"Return {return_id} not found.")
        return self._to_response(session, ret)

    def get_summary(
        self,
        session: Session,
        *,
        workspace: Optional[str],
    ) -> ReturnIntelligenceSummaryResponse:
        self._ensure_workspace_allowed(workspace)
        total_returns = int(
            session.execute(
                select(func.count()).select_from(Return).where(Return.return_status != "rejected")
            ).scalar_one()
        )
        total_refund = _to_dec2(
            session.execute(
                select(func.coalesce(func.sum(Return.total_refund_amount), 0)).where(
                    Return.return_status != "rejected"
                )
            ).scalar_one()
        )

        rows = session.execute(
            select(
                ReturnItem.product_id,
                Product.stock_code,
                Product.description,
                ReturnItem.disposition,
                func.coalesce(func.sum(ReturnItem.base_uom_quantity), 0).label("units"),
                func.coalesce(func.sum(ReturnItem.line_refund), 0).label("refund"),
            )
            .join(Return, Return.id == ReturnItem.return_id)
            .join(Product, Product.id == ReturnItem.product_id)
            .where(Return.return_status != "rejected")
            .group_by(
                ReturnItem.product_id,
                Product.stock_code,
                Product.description,
                ReturnItem.disposition,
            )
        ).all()

        by_sku: dict[int, dict] = {}
        total_units = _ZERO_4
        restocked_units = _ZERO_4
        damaged_units = _ZERO_4

        for r in rows:
            u = _to_dec4(r.units)
            ref = _to_dec2(r.refund)
            total_units = _to_dec4(total_units + u)
            if r.disposition == "restock":
                restocked_units = _to_dec4(restocked_units + u)
            else:
                damaged_units = _to_dec4(damaged_units + u)

            entry = by_sku.setdefault(
                int(r.product_id),
                {
                    "product_id": int(r.product_id),
                    "stock_code": r.stock_code,
                    "description": r.description,
                    "returned_units": _ZERO_4,
                    "restocked_units": _ZERO_4,
                    "damaged_units": _ZERO_4,
                    "refund_amount": _ZERO_2,
                },
            )
            entry["returned_units"] = _to_dec4(entry["returned_units"] + u)
            if r.disposition == "restock":
                entry["restocked_units"] = _to_dec4(entry["restocked_units"] + u)
            else:
                entry["damaged_units"] = _to_dec4(entry["damaged_units"] + u)
            entry["refund_amount"] = _to_dec2(entry["refund_amount"] + ref)

        return ReturnIntelligenceSummaryResponse(
            total_returns=total_returns,
            total_returned_units=total_units,
            restocked_units=restocked_units,
            damaged_units=damaged_units,
            total_refund_amount=total_refund,
            sku_breakdown=[
                ReturnSummarySkuItem(**v)
                for v in sorted(by_sku.values(), key=lambda x: x["returned_units"], reverse=True)
            ],
        )


m16_return_service = M16ReturnService()
