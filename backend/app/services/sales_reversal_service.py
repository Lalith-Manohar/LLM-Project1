"""M04 Sales Management compensating reversal service."""

from datetime import datetime, timezone
from decimal import Decimal
from typing import Optional
import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.inventory import Inventory
from app.models.inventory_movement import InventoryMovement
from app.models.transaction import Transaction, TransactionItem
from app.schemas.sale import SaleResponse
from app.services.audit_service import AuditEventPayload, audit_service


class SaleNotFoundError(LookupError):
    pass


class SaleConflictError(ValueError):
    pass


class SaleValidationError(ValueError):
    pass


def _utcnow_naive() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def to_sale_response(session: Session, tx: Transaction) -> SaleResponse:
    items = list(
        session.execute(
            select(TransactionItem)
            .where(TransactionItem.transaction_id == tx.id)
            .order_by(TransactionItem.id.asc())
        ).scalars().all()
    )
    resp = SaleResponse.model_validate(tx)
    resp.items = items  # type: ignore[assignment]
    return resp


def reverse_sale(
    session: Session,
    sale_id: int,
    *,
    reason: str,
    workspace: Optional[str] = None,
    operator_ref: Optional[str] = None,
) -> SaleResponse:
    tx = session.execute(
        select(Transaction).where(Transaction.id == sale_id).with_for_update()
    ).scalar_one_or_none()
    if tx is None:
        raise SaleNotFoundError(f"Sale {sale_id} not found.")
    if tx.source_origin == "uci_historical":
        raise SaleConflictError("Historical UCI baseline transactions cannot be reversed.")
    if tx.transaction_type != "standard":
        raise SaleConflictError(f"Only standard sales can be reversed (got '{tx.transaction_type}').")
    if tx.status != "completed":
        raise SaleConflictError(f"Sale {sale_id} is already '{tx.status}'.")

    rev_invoice = f"REV-{tx.invoice_number}"
    existing_rev = session.execute(
        select(Transaction.id).where(Transaction.invoice_number == rev_invoice)
    ).scalar_one_or_none()
    if existing_rev is not None:
        raise SaleConflictError(f"Sale {sale_id} has already been reversed.")

    tx_now = _utcnow_naive()
    orig_items = list(
        session.execute(
            select(TransactionItem)
            .where(TransactionItem.transaction_id == tx.id)
            .order_by(TransactionItem.product_id.asc())
        ).scalars().all()
    )

    rev_tx = Transaction(
        invoice_number=rev_invoice,
        order_id=tx.order_id,
        customer_id=tx.customer_id,
        transaction_date=tx_now,
        country=tx.country,
        transaction_type="return",
        source_origin="operational",
        currency_code=tx.currency_code,
        tax_rate=tx.tax_rate,
        tax_amount=-Decimal(str(tx.tax_amount)),
        total_amount=-Decimal(str(tx.total_amount)),
        status="completed",
        selected_workspace=workspace,
        action_source="UI",
        operator_ref=operator_ref,
    )
    session.add(rev_tx)
    session.flush()

    for oi in orig_items:
        session.add(
            TransactionItem(
                transaction_id=rev_tx.id,
                product_id=oi.product_id,
                uom_code=oi.uom_code,
                quantity=-Decimal(str(oi.quantity)),
                base_uom_conversion_factor=oi.base_uom_conversion_factor,
                base_uom_quantity=-Decimal(str(oi.base_uom_quantity)),
                unit_price=oi.unit_price,
                line_total=-Decimal(str(oi.line_total)),
            )
        )
        inv = session.execute(
            select(Inventory).where(Inventory.product_id == oi.product_id).with_for_update()
        ).scalar_one_or_none()
        if inv is not None:
            delta = Decimal(str(oi.base_uom_quantity))
            prev_qty = Decimal(str(inv.current_quantity))
            new_qty = prev_qty + delta
            inv.current_quantity = new_qty
            inv.last_stock_update = tx_now
            session.add(
                InventoryMovement(
                    product_id=oi.product_id,
                    movement_type="fulfillment_reversal",
                    quantity_delta=delta,
                    previous_quantity=prev_qty,
                    resulting_quantity=new_qty,
                    reference_type="return",
                    reference_id=rev_tx.id,
                    reason=reason,
                    selected_workspace=workspace,
                    action_source="UI",
                    operator_ref=operator_ref,
                )
            )

    session.flush()
    audit_service.record_tier1_event(
        session,
        AuditEventPayload(
            module="M04_SALES",
            action="SALE_REVERSED",
            entity_type="transactions",
            entity_id=str(tx.id),
            outcome="SUCCESS",
            action_source="UI",
            selected_workspace=workspace,
            operator_ref=operator_ref,
            correlation_id=str(uuid.uuid4()),
            before_values={"invoice_number": tx.invoice_number, "status": tx.status},
            after_values={
                "reversal_tx_id": rev_tx.id,
                "reversal_invoice_number": rev_tx.invoice_number,
                "reason": reason,
            },
        ),
    )
    return to_sale_response(session, rev_tx)
