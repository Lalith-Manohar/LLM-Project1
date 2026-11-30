"""M04 Sales Management service (transactions, transaction_items, reversals)."""

from datetime import date, datetime, timezone
from decimal import Decimal, ROUND_HALF_UP
from typing import List, Optional, Tuple
import uuid

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.customer import Customer
from app.models.inventory import Inventory
from app.models.inventory_movement import InventoryMovement
from app.models.product import Product
from app.models.transaction import Transaction, TransactionItem
from app.models.uom_conversion import UomConversion
from app.schemas.sale import SaleCreate, SaleResponse, SalesSummaryResponse
from app.services.audit_service import AuditEventPayload, audit_service
from app.services.quantity_validation import compute_exact_base_quantity, validate_quantity_for_product


class SaleNotFoundError(LookupError):
    pass


class SaleConflictError(ValueError):
    pass


class SaleValidationError(ValueError):
    pass


def _utcnow_naive() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _q2(val: Decimal) -> Decimal:
    return val.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def _to_sale_response(session: Session, tx: Transaction) -> SaleResponse:
    items = list(
        session.execute(
            select(TransactionItem).where(TransactionItem.transaction_id == tx.id).order_by(TransactionItem.id.asc())
        ).scalars().all()
    )
    resp = SaleResponse.model_validate(tx)
    resp.items = items  # type: ignore[assignment]
    return resp


def list_sales(
    session: Session,
    *,
    customer_id: Optional[int] = None,
    source_origin: Optional[str] = None,
    transaction_type: Optional[str] = None,
    search: Optional[str] = None,
    date_from: Optional[date] = None,
    date_to: Optional[date] = None,
    page: int = 1,
    page_size: int = 25,
) -> Tuple[List[SaleResponse], int]:
    if date_from and date_to and date_from > date_to:
        raise SaleValidationError("date_from cannot be after date_to.")
    stmt = select(Transaction)
    if customer_id is not None:
        stmt = stmt.where(Transaction.customer_id == customer_id)
    if source_origin:
        stmt = stmt.where(Transaction.source_origin == source_origin)
    if transaction_type:
        stmt = stmt.where(Transaction.transaction_type == transaction_type)
    if search and search.strip():
        stmt = stmt.where(Transaction.invoice_number.ilike(f"%{search.strip()}%"))
    if date_from:
        stmt = stmt.where(Transaction.transaction_date >= datetime.combine(date_from, datetime.min.time()))
    if date_to:
        stmt = stmt.where(Transaction.transaction_date <= datetime.combine(date_to, datetime.max.time()))

    total = session.execute(select(func.count()).select_from(stmt.subquery())).scalar_one()
    txs = session.execute(
        stmt.order_by(Transaction.transaction_date.desc(), Transaction.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).scalars().all()
    return [_to_sale_response(session, tx) for tx in txs], int(total)


def get_sale(session: Session, sale_id: int) -> SaleResponse:
    tx = session.execute(select(Transaction).where(Transaction.id == sale_id)).scalar_one_or_none()
    if tx is None:
        raise SaleNotFoundError(f"Sale {sale_id} not found.")
    return _to_sale_response(session, tx)


def get_sales_summary(
    session: Session, *, source_origin: str = "operational"
) -> SalesSummaryResponse:
    rows = session.execute(
        select(
            Transaction.transaction_type,
            TransactionItem.base_uom_quantity,
            TransactionItem.line_total,
        )
        .join(TransactionItem, TransactionItem.transaction_id == Transaction.id)
        .where(Transaction.source_origin == source_origin)
    ).all()
    tx_count = session.execute(
        select(func.count(Transaction.id)).where(Transaction.source_origin == source_origin)
    ).scalar_one()
    gross = Decimal("0.0000")
    canc = Decimal("0.0000")
    ret = Decimal("0.0000")
    net_rev = Decimal("0.00")
    for t_type, qty, total in rows:
        q = Decimal(str(qty))
        amt = Decimal(str(total))
        if t_type == "standard":
            gross += abs(q)
            net_rev += amt
        elif t_type == "cancellation":
            canc += abs(q)
            net_rev += amt
        elif t_type == "return":
            ret += abs(q)
            net_rev += amt
    return SalesSummaryResponse(
        source_origin=source_origin,
        currency_code="GBP" if source_origin == "uci_historical" else "INR",
        gross_units=gross,
        cancellation_units=canc,
        return_units=ret,
        net_units=gross - canc - ret,
        net_revenue=_q2(net_rev),
        transaction_count=int(tx_count),
    )


def create_direct_sale(
    session: Session, payload: SaleCreate, *, workspace: Optional[str] = None
) -> SaleResponse:
    if payload.customer_id is not None:
        cust = session.execute(select(Customer).where(Customer.id == payload.customer_id)).scalar_one_or_none()
        if cust is None:
            raise SaleNotFoundError(f"Customer {payload.customer_id} not found.")
        if not cust.is_active:
            raise SaleConflictError(f"Customer {payload.customer_id} is inactive.")

    tx_now = _utcnow_naive()
    tax_rate = payload.tax_rate if payload.tax_rate is not None else Decimal("0.00")
    subtotal = Decimal("0.00")
    prepared_items = []

    for item in sorted(payload.items, key=lambda i: i.product_id):
        prod = session.execute(select(Product).where(Product.id == item.product_id)).scalar_one_or_none()
        if prod is None:
            raise SaleNotFoundError(f"Product {item.product_id} not found.")
        if not prod.is_active or prod.lifecycle_stage == "Discontinued":
            raise SaleConflictError(f"Product {prod.stock_code} is inactive or Discontinued.")

        qty = validate_quantity_for_product(item.quantity, allow_fractional_qty=bool(prod.allow_fractional_qty))
        factor = Decimal("1.000000")
        if item.uom_code != prod.base_uom:
            conv = session.execute(
                select(UomConversion).where(
                    UomConversion.product_id == prod.id,
                    UomConversion.uom_code == item.uom_code,
                    UomConversion.is_active.is_(True),
                )
            ).scalar_one_or_none()
            if conv is None:
                raise SaleValidationError(f"No active UoM conversion '{item.uom_code}' for product {prod.id}.")
            factor = Decimal(str(conv.conversion_to_base))
        base_qty = compute_exact_base_quantity(
            qty, factor, allow_fractional_qty=bool(prod.allow_fractional_qty)
        )

        inv = session.execute(
            select(Inventory).where(Inventory.product_id == prod.id).with_for_update()
        ).scalar_one_or_none()
        if inv is None:
            raise SaleConflictError(f"Inventory record missing for product {prod.id}.")
        available = Decimal(str(inv.current_quantity)) - Decimal(str(inv.reserved_quantity))
        if available < base_qty:
            raise SaleConflictError(
                f"Insufficient available stock for {prod.stock_code}: available={available}, requested={base_qty}."
            )

        unit_price = _q2(item.unit_price if item.unit_price is not None else Decimal(str(prod.current_unit_price)))
        line_total = _q2(qty * unit_price)
        subtotal += line_total
        prepared_items.append((prod, inv, item.uom_code, qty, factor, base_qty, unit_price, line_total))

    tax_amount = _q2(subtotal * tax_rate / Decimal("100.00"))
    tx = Transaction(
        invoice_number=f"SALE-{uuid.uuid4().hex[:10].upper()}",
        customer_id=payload.customer_id,
        transaction_date=tx_now,
        country=payload.country.strip(),
        transaction_type="standard",
        source_origin="operational",
        currency_code="INR",
        tax_rate=_q2(tax_rate),
        tax_amount=tax_amount,
        total_amount=_q2(subtotal + tax_amount),
        status="completed",
        selected_workspace=workspace,
        action_source="UI",
        operator_ref=payload.operator_ref,
    )
    session.add(tx)
    session.flush()

    for prod, inv, uom_code, qty, factor, base_qty, unit_price, line_total in prepared_items:
        session.add(
            TransactionItem(
                transaction_id=tx.id,
                product_id=prod.id,
                uom_code=uom_code,
                quantity=qty,
                base_uom_conversion_factor=factor,
                base_uom_quantity=base_qty,
                unit_price=unit_price,
                line_total=line_total,
            )
        )
        prev_qty = Decimal(str(inv.current_quantity))
        new_qty = prev_qty - base_qty
        inv.current_quantity = new_qty
        inv.last_stock_update = tx_now
        session.add(
            InventoryMovement(
                product_id=prod.id,
                movement_type="sale_fulfillment",
                quantity_delta=-base_qty,
                previous_quantity=prev_qty,
                resulting_quantity=new_qty,
                reference_type="manual",
                reference_id=tx.id,
                selected_workspace=workspace,
                action_source="UI",
                operator_ref=payload.operator_ref,
            )
        )

    session.flush()
    audit_service.record_tier2_event(
        session,
        AuditEventPayload(
            module="M04_SALES",
            action="SALE_RECORDED",
            entity_type="transactions",
            entity_id=str(tx.id),
            outcome="SUCCESS",
            action_source="UI",
            selected_workspace=workspace,
            operator_ref=payload.operator_ref,
            correlation_id=str(uuid.uuid4()),
            after_values={"invoice_number": tx.invoice_number, "total_amount": str(tx.total_amount)},
        ),
    )
    return _to_sale_response(session, tx)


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
    if tx.status != "completed":
        raise SaleConflictError(f"Sale {sale_id} is already '{tx.status}'.")

    tx_now = _utcnow_naive()
    orig_items = list(
        session.execute(
            select(TransactionItem).where(TransactionItem.transaction_id == tx.id).order_by(TransactionItem.product_id.asc())
        ).scalars().all()
    )
    tx.status = "reversed"

    rev_tx = Transaction(
        invoice_number=f"REV-{tx.invoice_number}",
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
            before_values={"status": "completed"},
            after_values={"status": "reversed", "reversal_tx_id": rev_tx.id, "reason": reason},
        ),
    )
    return _to_sale_response(session, rev_tx)
