"""M17 — Billing & Finance Service (DDR-04, DDR-10)."""

from contextlib import contextmanager
from datetime import date, datetime, timezone
from decimal import Decimal, ROUND_HALF_UP
import math
from typing import Iterator, Optional
import uuid

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.customer import Customer
from app.models.finance import CreditNote, Invoice, InvoiceItem, Payment, Refund
from app.models.operational_setting import OperationalSetting
from app.models.order import Order, OrderItem
from app.models.product import Product
from app.models.returns import Return
from app.models.uom_conversion import UomConversion
from app.schemas.finance import (
    CreditNoteCreateInput,
    CreditNoteResponse,
    FinanceReconciliationResponse,
    FinanceSettingsResponse,
    FinanceSettingsUpdate,
    InvoiceCreateInput,
    InvoiceItemResponse,
    InvoiceResponse,
    PaymentCreateInput,
    PaymentResponse,
    RefundCreateInput,
    RefundResponse,
)
from app.services.contracts import AuditEventPayload, AuditServiceProtocol

_QUANT_2 = Decimal("0.01")
_QUANT_4 = Decimal("0.0001")
_QUANT_6 = Decimal("0.000001")
_ZERO_2 = Decimal("0.00")
_DEFAULT_TAX_RATE = Decimal("0.00")

_ALLOWED_FINANCE_WORKSPACES = ("store_manager", "finance_staff")


class FinanceNotFoundError(LookupError):
    """Raised when an invoice, customer, credit note, or return does not exist (404)."""


class FinanceConflictError(ValueError):
    """Raised on inactive customer, overpayment, over-credit, over-refund, or duplicate (409)."""


class FinanceForbiddenError(PermissionError):
    """Raised when workspace lacks M17 permission (403)."""


class FinanceValidationError(ValueError):
    """Raised on invalid finance inputs or mismatched references (422)."""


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


class M17FinanceService:
    """Billing, payments, credit notes, refunds, reconciliation, and DDR-04 tax config."""

    @staticmethod
    def _ensure_finance_workspace(workspace: Optional[str]) -> str:
        if workspace not in _ALLOWED_FINANCE_WORKSPACES:
            raise FinanceForbiddenError(
                "Only Store Manager (Admin) or Finance Staff may access Billing & Finance."
            )
        return workspace

    @staticmethod
    def _to_invoice_response(session: Session, inv: Invoice) -> InvoiceResponse:
        items = list(
            session.execute(
                select(InvoiceItem)
                .where(InvoiceItem.invoice_id == inv.id)
                .order_by(InvoiceItem.id.asc())
            ).scalars()
        )
        return InvoiceResponse(
            id=inv.id,
            invoice_number=inv.invoice_number,
            idempotency_key=inv.idempotency_key,
            order_id=inv.order_id,
            order_fulfillment_id=inv.order_fulfillment_id,
            customer_id=inv.customer_id,
            billing_snapshot=inv.billing_snapshot,
            currency_code=inv.currency_code,
            invoice_date=inv.invoice_date,
            subtotal=_to_dec2(inv.subtotal),
            tax_rate=_to_dec2(inv.tax_rate),
            tax_amount=_to_dec2(inv.tax_amount),
            grand_total=_to_dec2(inv.grand_total),
            amount_paid=_to_dec2(inv.amount_paid),
            payment_status=inv.payment_status,  # type: ignore[arg-type]
            selected_workspace=inv.selected_workspace,
            action_source=inv.action_source,
            operator_ref=inv.operator_ref,
            created_at=inv.created_at,
            items=[InvoiceItemResponse.model_validate(i) for i in items],
        )

    def get_finance_settings(
        self, session: Session, *, workspace: Optional[str]
    ) -> FinanceSettingsResponse:
        self._ensure_finance_workspace(workspace)
        row = session.execute(
            select(OperationalSetting).where(
                OperationalSetting.setting_key == "default_tax_rate"
            )
        ).scalar_one_or_none()
        tax_rate = _to_dec2(row.setting_value) if row is not None else _DEFAULT_TAX_RATE
        return FinanceSettingsResponse(default_tax_rate=tax_rate, currency_code="INR")

    def update_finance_settings(
        self,
        session: Session,
        payload: FinanceSettingsUpdate,
        *,
        audit_service: AuditServiceProtocol,
        correlation_id: Optional[str] = None,
        workspace_header: Optional[str] = None,
        commit: bool = True,
    ) -> FinanceSettingsResponse:
        corr_id = (correlation_id or "").strip() or f"req-{uuid.uuid4().hex[:12]}"
        selected_ws = payload.selected_workspace or workspace_header
        if selected_ws != "store_manager":
            raise FinanceForbiddenError(
                "Only Store Manager (Admin) may modify centralized finance tax settings."
            )

        with _transaction(session, commit=commit):
            row = session.execute(
                select(OperationalSetting)
                .where(OperationalSetting.setting_key == "default_tax_rate")
                .with_for_update()
            ).scalar_one_or_none()
            old_val = str(_to_dec2(row.setting_value)) if row is not None else str(_DEFAULT_TAX_RATE)
            new_val = str(_to_dec2(payload.default_tax_rate))

            if row is None:
                row = OperationalSetting(
                    setting_key="default_tax_rate",
                    setting_value=new_val,
                    default_value=str(_DEFAULT_TAX_RATE),
                    min_bound=Decimal("0.0000"),
                    max_bound=Decimal("100.0000"),
                    value_type="DECIMAL",
                    domain="finance",
                    description="DDR-04 default store tax rate percentage for future invoices",
                    selected_workspace=selected_ws,
                    action_source=payload.action_source,
                    operator_ref=payload.operator_ref,
                )
                session.add(row)
            else:
                row.setting_value = new_val
                row.selected_workspace = selected_ws
                row.action_source = payload.action_source
                row.operator_ref = payload.operator_ref
            session.flush()

            audit_service.record_tier1_event(
                session,
                AuditEventPayload(
                    module="M17",
                    action="FINANCE_TAX_UPDATED",
                    entity_type="operational_setting",
                    entity_id="default_tax_rate",
                    outcome="SUCCESS",
                    action_source=payload.action_source,
                    selected_workspace=selected_ws,
                    operator_ref=payload.operator_ref,
                    correlation_id=corr_id,
                    before_values={"default_tax_rate": old_val},
                    after_values={"default_tax_rate": new_val},
                ),
            )
            return FinanceSettingsResponse(
                default_tax_rate=_to_dec2(new_val), currency_code="INR"
            )

    def create_invoice(
        self,
        session: Session,
        payload: InvoiceCreateInput,
        *,
        audit_service: AuditServiceProtocol,
        correlation_id: Optional[str] = None,
        workspace_header: Optional[str] = None,
        commit: bool = True,
    ) -> InvoiceResponse:
        corr_id = (correlation_id or "").strip() or f"req-{uuid.uuid4().hex[:12]}"
        selected_ws = self._ensure_finance_workspace(payload.selected_workspace or workspace_header)
        supplied_key = (payload.idempotency_key or "").strip() or None

        if supplied_key is not None:
            existing = session.execute(
                select(Invoice).where(Invoice.idempotency_key == supplied_key)
            ).scalar_one_or_none()
            if existing is not None:
                if existing.customer_id != payload.customer_id or existing.order_id != payload.order_id:
                    raise FinanceConflictError(
                        f"Idempotency key '{supplied_key}' already used for another invoice."
                    )
                return self._to_invoice_response(session, existing)

        for seq_offset in range(10):
            try:
                return self._create_invoice_once(
                    session,
                    payload,
                    selected_ws=selected_ws,
                    corr_id=corr_id,
                    supplied_key=supplied_key,
                    audit_service=audit_service,
                    seq_offset=seq_offset,
                    commit=commit,
                )
            except IntegrityError as exc:
                msg = str(exc).lower()
                if ("uq_invoices_number" in msg or "invoice_number" in msg) and seq_offset < 9:
                    if commit:
                        session.rollback()
                    continue
                raise FinanceConflictError("Duplicate invoice or conflicting unique constraint.") from exc
        raise FinanceConflictError("Failed to allocate unique invoice_number after retries.")

    def _create_invoice_once(
        self,
        session: Session,
        payload: InvoiceCreateInput,
        *,
        selected_ws: str,
        corr_id: str,
        supplied_key: Optional[str],
        audit_service: AuditServiceProtocol,
        seq_offset: int = 0,
        commit: bool = True,
    ) -> InvoiceResponse:

        with _transaction(session, commit=commit):
            customer = session.get(Customer, payload.customer_id)
            if customer is None:
                raise FinanceNotFoundError(f"Customer {payload.customer_id} not found.")
            if payload.order_id is None and not customer.is_active:
                raise FinanceConflictError(
                    f"Customer {customer.id} is inactive; standalone invoicing is blocked."
                )

            order: Optional[Order] = None
            if payload.order_id is not None:
                order = session.get(Order, payload.order_id)
                if order is None:
                    raise FinanceNotFoundError(f"Order {payload.order_id} not found.")
                if order.customer_id != customer.id:
                    raise FinanceValidationError(
                        f"Order {order.id} does not belong to customer {customer.id}."
                    )
                if order.order_status == "cancelled":
                    raise FinanceConflictError(f"Cancelled Order {order.id} cannot be invoiced.")
                if payload.order_fulfillment_id is not None:
                    dup_inv = session.execute(
                        select(Invoice).where(
                            Invoice.order_fulfillment_id == payload.order_fulfillment_id
                        )
                    ).scalar_one_or_none()
                    if dup_inv is not None:
                        raise FinanceConflictError(
                            f"OrderFulfillment {payload.order_fulfillment_id} is already invoiced."
                        )

            tax_row = session.execute(
                select(OperationalSetting).where(
                    OperationalSetting.setting_key == "default_tax_rate"
                )
            ).scalar_one_or_none()
            tax_rate = _to_dec2(tax_row.setting_value) if tax_row is not None else _DEFAULT_TAX_RATE

            subtotal = _ZERO_2
            built_lines: list[dict] = []
            for req in payload.items:
                prod = session.get(Product, req.product_id)
                if prod is None:
                    raise FinanceNotFoundError(f"Product {req.product_id} not found.")

                conv_factor = Decimal("1.000000")
                if req.uom_code != prod.base_uom:
                    uom_row = session.execute(
                        select(UomConversion).where(
                            UomConversion.product_id == prod.id,
                            UomConversion.uom_code == req.uom_code,
                            UomConversion.is_active.is_(True),
                        )
                    ).scalar_one_or_none()
                    if uom_row is None:
                        raise FinanceValidationError(
                            f"Active UoM '{req.uom_code}' not found for product {prod.id}."
                        )
                    conv_factor = _to_dec6(uom_row.conversion_to_base)

                unit_price = (
                    _to_dec2(req.unit_price)
                    if req.unit_price is not None
                    else _to_dec2(prod.current_unit_price)
                )
                if req.order_item_id is not None and order is not None and req.unit_price is None:
                    oi = session.get(OrderItem, req.order_item_id)
                    if oi is not None and oi.order_id == order.id:
                        unit_price = _to_dec2(oi.unit_price)

                qty = _to_dec4(req.quantity)
                base_qty = _to_dec4(qty * conv_factor)
                line_total = _to_dec2(qty * unit_price)
                subtotal = _to_dec2(subtotal + line_total)
                built_lines.append(
                    {
                        "order_item_id": req.order_item_id,
                        "product_id": prod.id,
                        "description": req.description or prod.description,
                        "uom_code": req.uom_code,
                        "quantity": qty,
                        "conv_factor": conv_factor,
                        "base_qty": base_qty,
                        "unit_price": unit_price,
                        "line_total": line_total,
                    }
                )

            tax_amount = _to_dec2((subtotal * tax_rate) / Decimal("100"))
            grand_total = _to_dec2(subtotal + tax_amount)
            inv_date = payload.invoice_date or date.today()
            next_seq = (
                int(session.execute(select(func.coalesce(func.max(Invoice.id), 0))).scalar_one())
                + 1
                + seq_offset
            )
            invoice_number = f"INV-{inv_date.year}-{next_seq:06d}"

            snapshot = {
                "customer_name": customer.customer_name,
                "billing_address": customer.billing_address,
                "city": customer.city,
                "state": customer.state,
                "postal_code": customer.postal_code,
                "country": customer.country,
                "phone": customer.phone,
                "email": customer.email,
                "uci_customer_ref": customer.uci_customer_ref,
            }

            inv = Invoice(
                invoice_number=invoice_number,
                idempotency_key=supplied_key,
                order_id=payload.order_id,
                order_fulfillment_id=payload.order_fulfillment_id,
                customer_id=customer.id,
                billing_snapshot=snapshot,
                currency_code="INR",
                invoice_date=inv_date,
                subtotal=subtotal,
                tax_rate=tax_rate,
                tax_amount=tax_amount,
                grand_total=grand_total,
                amount_paid=_ZERO_2,
                payment_status="unpaid",
                selected_workspace=selected_ws,
                action_source=payload.action_source,
                operator_ref=payload.operator_ref,
            )
            session.add(inv)
            session.flush()

            for line in built_lines:
                session.add(
                    InvoiceItem(
                        invoice_id=inv.id,
                        order_id=payload.order_id,
                        order_item_id=line["order_item_id"],
                        product_id=line["product_id"],
                        description=line["description"],
                        uom_code=line["uom_code"],
                        quantity=line["quantity"],
                        base_uom_conversion_factor=line["conv_factor"],
                        base_uom_quantity=line["base_qty"],
                        unit_price=line["unit_price"],
                        line_total=line["line_total"],
                    )
                )
            session.flush()

            audit_service.record_tier1_event(
                session,
                AuditEventPayload(
                    module="M17",
                    action="INVOICE_CREATED",
                    entity_type="invoices",
                    entity_id=str(inv.id),
                    outcome="SUCCESS",
                    action_source=payload.action_source,
                    selected_workspace=selected_ws,
                    operator_ref=payload.operator_ref,
                    correlation_id=corr_id,
                    idempotency_key=supplied_key,
                    after_values={
                        "invoice_number": inv.invoice_number,
                        "customer_id": inv.customer_id,
                        "grand_total": str(grand_total),
                        "tax_rate": str(tax_rate),
                    },
                ),
            )
            return self._to_invoice_response(session, inv)

    def list_invoices(
        self,
        session: Session,
        *,
        workspace: Optional[str],
        page: int = 1,
        page_size: int = 25,
        customer_id: Optional[int] = None,
        payment_status: Optional[str] = None,
        search: Optional[str] = None,
        date_from: Optional[date] = None,
        date_to: Optional[date] = None,
    ) -> tuple[list[InvoiceResponse], int, int, int, int]:
        self._ensure_finance_workspace(workspace)
        if date_from is not None and date_to is not None and date_from > date_to:
            raise FinanceValidationError("date_from cannot be after date_to.")

        stmt = select(Invoice)
        if customer_id is not None:
            stmt = stmt.where(Invoice.customer_id == customer_id)
        if payment_status is not None:
            stmt = stmt.where(Invoice.payment_status == payment_status)
        if search and search.strip():
            stmt = stmt.where(Invoice.invoice_number.ilike(f"%{search.strip()}%"))
        if date_from is not None:
            stmt = stmt.where(Invoice.invoice_date >= date_from)
        if date_to is not None:
            stmt = stmt.where(Invoice.invoice_date <= date_to)

        total = int(
            session.execute(select(func.count()).select_from(stmt.subquery())).scalar_one()
        )
        total_pages = math.ceil(total / page_size) if total > 0 else 0
        rows = list(
            session.execute(
                stmt.order_by(Invoice.invoice_date.desc(), Invoice.id.desc())
                .offset((page - 1) * page_size)
                .limit(page_size)
            ).scalars()
        )
        return [self._to_invoice_response(session, r) for r in rows], total, page, page_size, total_pages

    def get_invoice(
        self, session: Session, invoice_id: int, *, workspace: Optional[str]
    ) -> InvoiceResponse:
        self._ensure_finance_workspace(workspace)
        inv = session.get(Invoice, invoice_id)
        if inv is None:
            raise FinanceNotFoundError(f"Invoice {invoice_id} not found.")
        return self._to_invoice_response(session, inv)

    def record_payment(
        self,
        session: Session,
        invoice_id: int,
        payload: PaymentCreateInput,
        *,
        audit_service: AuditServiceProtocol,
        correlation_id: Optional[str] = None,
        workspace_header: Optional[str] = None,
        commit: bool = True,
    ) -> PaymentResponse:
        corr_id = (correlation_id or "").strip() or f"req-{uuid.uuid4().hex[:12]}"
        selected_ws = self._ensure_finance_workspace(payload.selected_workspace or workspace_header)
        supplied_key = (payload.idempotency_key or "").strip() or None

        if supplied_key is not None:
            existing_pay = session.execute(
                select(Payment).where(Payment.idempotency_key == supplied_key)
            ).scalar_one_or_none()
            if existing_pay is not None:
                if (
                    existing_pay.invoice_id != invoice_id
                    or _to_dec2(existing_pay.amount) != _to_dec2(payload.amount)
                ):
                    raise FinanceConflictError(
                        f"Idempotency key '{supplied_key}' already used for another payment."
                    )
                return PaymentResponse.model_validate(existing_pay)

        with _transaction(session, commit=commit):
            inv = session.execute(
                select(Invoice).where(Invoice.id == invoice_id).with_for_update()
            ).scalar_one_or_none()
            if inv is None:
                raise FinanceNotFoundError(f"Invoice {invoice_id} not found.")

            total_credited = _to_dec2(
                session.execute(
                    select(func.coalesce(func.sum(CreditNote.amount), 0)).where(
                        CreditNote.invoice_id == inv.id
                    )
                ).scalar_one()
            )
            net_billable = max(_ZERO_2, _to_dec2(_to_dec2(inv.grand_total) - total_credited))
            already_paid = _to_dec2(inv.amount_paid)
            collectible = max(_ZERO_2, _to_dec2(net_billable - already_paid))
            pay_amt = _to_dec2(payload.amount)

            if pay_amt > collectible:
                raise FinanceConflictError(
                    f"Payment {pay_amt} exceeds remaining collectible balance {collectible} for Invoice {inv.id}."
                )

            pay = Payment(
                invoice_id=inv.id,
                idempotency_key=supplied_key,
                payment_reference=payload.payment_reference,
                currency_code=inv.currency_code,
                amount=pay_amt,
                payment_method=payload.payment_method,
                payment_date=payload.payment_date or date.today(),
                notes=payload.notes,
                selected_workspace=selected_ws,
                action_source=payload.action_source,
                operator_ref=payload.operator_ref,
            )
            session.add(pay)

            new_paid = _to_dec2(already_paid + pay_amt)
            inv.amount_paid = new_paid
            if total_credited == _ZERO_2:
                inv.payment_status = "paid" if new_paid >= net_billable else "partially_paid"
            session.flush()

            audit_service.record_tier1_event(
                session,
                AuditEventPayload(
                    module="M17",
                    action="PAYMENT_RECORDED",
                    entity_type="payments",
                    entity_id=str(pay.id),
                    outcome="SUCCESS",
                    action_source=payload.action_source,
                    selected_workspace=selected_ws,
                    operator_ref=payload.operator_ref,
                    correlation_id=corr_id,
                    idempotency_key=supplied_key,
                    before_values={"amount_paid": str(already_paid)},
                    after_values={"amount_paid": str(new_paid), "payment_status": inv.payment_status},
                ),
            )
            return PaymentResponse.model_validate(pay)

    def create_credit_note(
        self,
        session: Session,
        payload: CreditNoteCreateInput,
        *,
        audit_service: AuditServiceProtocol,
        correlation_id: Optional[str] = None,
        workspace_header: Optional[str] = None,
        commit: bool = True,
    ) -> CreditNoteResponse:
        corr_id = (correlation_id or "").strip() or f"req-{uuid.uuid4().hex[:12]}"
        selected_ws = self._ensure_finance_workspace(payload.selected_workspace or workspace_header)
        supplied_key = (payload.idempotency_key or "").strip() or None

        if supplied_key is not None:
            existing_cn = session.execute(
                select(CreditNote).where(CreditNote.idempotency_key == supplied_key)
            ).scalar_one_or_none()
            if existing_cn is not None:
                if existing_cn.invoice_id != payload.invoice_id or existing_cn.return_id != payload.return_id:
                    raise FinanceConflictError(
                        f"Idempotency key '{supplied_key}' already used for another credit note."
                    )
                return CreditNoteResponse.model_validate(existing_cn)

        with _transaction(session, commit=commit):
            inv = session.execute(
                select(Invoice).where(Invoice.id == payload.invoice_id).with_for_update()
            ).scalar_one_or_none()
            if inv is None:
                raise FinanceNotFoundError(f"Invoice {payload.invoice_id} not found.")

            cn_amount: Decimal
            if payload.return_id is not None:
                ret = session.execute(
                    select(Return).where(Return.id == payload.return_id).with_for_update()
                ).scalar_one_or_none()
                if ret is None:
                    raise FinanceNotFoundError(f"Return {payload.return_id} not found.")
                if ret.return_status != "completed":
                    raise FinanceConflictError(
                        f"Return {ret.id} is not completed (status='{ret.return_status}') "
                        "and cannot generate a credit note."
                    )
                if ret.invoice_id != inv.id:
                    raise FinanceValidationError(
                        f"Return {ret.id} is not linked to Invoice {inv.id}."
                    )
                dup_cn = session.execute(
                    select(CreditNote).where(CreditNote.return_id == ret.id)
                ).scalar_one_or_none()
                if dup_cn is not None:
                    raise FinanceConflictError(
                        f"CreditNote {dup_cn.credit_note_number} already exists for Return {ret.id}."
                    )
                cn_amount = _to_dec2(ret.total_refund_amount)
                if payload.amount is not None and _to_dec2(payload.amount) != cn_amount:
                    raise FinanceValidationError(
                        f"Credit note amount {payload.amount} must match Return {ret.id} total_refund_amount {cn_amount}."
                    )
            else:
                cn_amount = _to_dec2(payload.amount)

            existing_credited = _to_dec2(
                session.execute(
                    select(func.coalesce(func.sum(CreditNote.amount), 0)).where(
                        CreditNote.invoice_id == inv.id
                    )
                ).scalar_one()
            )
            new_total_credited = _to_dec2(existing_credited + cn_amount)
            if new_total_credited > _to_dec2(inv.grand_total):
                raise FinanceConflictError(
                    f"Cumulative credit notes ({new_total_credited}) exceed Invoice {inv.id} grand_total ({inv.grand_total})."
                )

            cn = CreditNote(
                credit_note_number=f"CN-{uuid.uuid4().hex[:10].upper()}",
                idempotency_key=supplied_key,
                invoice_id=inv.id,
                return_id=payload.return_id,
                currency_code=inv.currency_code,
                amount=cn_amount,
                reason=payload.reason,
                selected_workspace=selected_ws,
                action_source=payload.action_source,
                operator_ref=payload.operator_ref,
            )
            session.add(cn)

            inv.payment_status = (
                "fully_credited"
                if new_total_credited >= _to_dec2(inv.grand_total)
                else "partially_credited"
            )
            session.flush()

            audit_service.record_tier1_event(
                session,
                AuditEventPayload(
                    module="M17",
                    action="CREDIT_NOTE_ISSUED",
                    entity_type="credit_notes",
                    entity_id=str(cn.id),
                    outcome="SUCCESS",
                    action_source=payload.action_source,
                    selected_workspace=selected_ws,
                    operator_ref=payload.operator_ref,
                    correlation_id=corr_id,
                    idempotency_key=supplied_key,
                    after_values={
                        "credit_note_number": cn.credit_note_number,
                        "invoice_id": inv.id,
                        "return_id": payload.return_id,
                        "amount": str(cn_amount),
                    },
                ),
            )
            return CreditNoteResponse.model_validate(cn)

    def list_credit_notes(
        self,
        session: Session,
        *,
        workspace: Optional[str],
        page: int = 1,
        page_size: int = 25,
        invoice_id: Optional[int] = None,
    ) -> tuple[list[CreditNoteResponse], int, int, int, int]:
        self._ensure_finance_workspace(workspace)
        stmt = select(CreditNote)
        if invoice_id is not None:
            stmt = stmt.where(CreditNote.invoice_id == invoice_id)
        total = int(
            session.execute(select(func.count()).select_from(stmt.subquery())).scalar_one()
        )
        total_pages = math.ceil(total / page_size) if total > 0 else 0
        rows = list(
            session.execute(
                stmt.order_by(CreditNote.created_at.desc(), CreditNote.id.desc())
                .offset((page - 1) * page_size)
                .limit(page_size)
            ).scalars()
        )
        return [CreditNoteResponse.model_validate(r) for r in rows], total, page, page_size, total_pages

    def create_refund(
        self,
        session: Session,
        payload: RefundCreateInput,
        *,
        audit_service: AuditServiceProtocol,
        correlation_id: Optional[str] = None,
        workspace_header: Optional[str] = None,
        commit: bool = True,
    ) -> RefundResponse:
        corr_id = (correlation_id or "").strip() or f"req-{uuid.uuid4().hex[:12]}"
        selected_ws = self._ensure_finance_workspace(payload.selected_workspace or workspace_header)
        supplied_key = (payload.idempotency_key or "").strip() or f"ref-{uuid.uuid4().hex}"

        if payload.idempotency_key is not None:
            existing_ref = session.execute(
                select(Refund).where(Refund.idempotency_key == supplied_key)
            ).scalar_one_or_none()
            if existing_ref is not None:
                if (
                    existing_ref.invoice_id != payload.invoice_id
                    or existing_ref.credit_note_id != payload.credit_note_id
                    or _to_dec2(existing_ref.amount) != _to_dec2(payload.amount)
                ):
                    raise FinanceConflictError(
                        f"Idempotency key '{supplied_key}' already used for another refund."
                    )
                return RefundResponse.model_validate(existing_ref)

        with _transaction(session, commit=commit):
            inv = session.execute(
                select(Invoice).where(Invoice.id == payload.invoice_id).with_for_update()
            ).scalar_one_or_none()
            if inv is None:
                raise FinanceNotFoundError(f"Invoice {payload.invoice_id} not found.")

            cn = session.execute(
                select(CreditNote).where(CreditNote.id == payload.credit_note_id).with_for_update()
            ).scalar_one_or_none()
            if cn is None:
                raise FinanceNotFoundError(f"CreditNote {payload.credit_note_id} not found.")
            if cn.invoice_id != inv.id:
                raise FinanceValidationError(
                    f"CreditNote {cn.id} does not belong to Invoice {inv.id}."
                )

            already_refunded = _to_dec2(
                session.execute(
                    select(func.coalesce(func.sum(Refund.amount), 0)).where(
                        Refund.credit_note_id == cn.id,
                        Refund.refund_status != "cancelled",
                    )
                ).scalar_one()
            )
            refund_amt = _to_dec2(payload.amount)
            remaining_cn = _to_dec2(_to_dec2(cn.amount) - already_refunded)
            if refund_amt > remaining_cn:
                raise FinanceConflictError(
                    f"Refund {refund_amt} exceeds remaining CreditNote {cn.id} balance {remaining_cn}."
                )

            now = _utcnow_naive()
            ref = Refund(
                refund_number=f"REF-{uuid.uuid4().hex[:10].upper()}",
                idempotency_key=supplied_key,
                payout_batch_ref=payload.payout_batch_ref,
                invoice_id=inv.id,
                credit_note_id=cn.id,
                currency_code=inv.currency_code,
                amount=refund_amt,
                refund_method=payload.refund_method,
                refund_reference=payload.refund_reference,
                refund_status="completed",
                notes=payload.notes,
                selected_workspace=selected_ws,
                action_source=payload.action_source,
                operator_ref=payload.operator_ref,
                refunded_at=now,
            )
            session.add(ref)
            inv.payment_status = "refunded"
            session.flush()

            audit_service.record_tier1_event(
                session,
                AuditEventPayload(
                    module="M17",
                    action="REFUND_RECORDED",
                    entity_type="refunds",
                    entity_id=str(ref.id),
                    outcome="SUCCESS",
                    action_source=payload.action_source,
                    selected_workspace=selected_ws,
                    operator_ref=payload.operator_ref,
                    correlation_id=corr_id,
                    idempotency_key=supplied_key,
                    after_values={
                        "refund_number": ref.refund_number,
                        "invoice_id": inv.id,
                        "credit_note_id": cn.id,
                        "amount": str(refund_amt),
                    },
                ),
            )
            return RefundResponse.model_validate(ref)

    def list_refunds(
        self,
        session: Session,
        *,
        workspace: Optional[str],
        page: int = 1,
        page_size: int = 25,
        invoice_id: Optional[int] = None,
    ) -> tuple[list[RefundResponse], int, int, int, int]:
        self._ensure_finance_workspace(workspace)
        stmt = select(Refund)
        if invoice_id is not None:
            stmt = stmt.where(Refund.invoice_id == invoice_id)
        total = int(
            session.execute(select(func.count()).select_from(stmt.subquery())).scalar_one()
        )
        total_pages = math.ceil(total / page_size) if total > 0 else 0
        rows = list(
            session.execute(
                stmt.order_by(Refund.created_at.desc(), Refund.id.desc())
                .offset((page - 1) * page_size)
                .limit(page_size)
            ).scalars()
        )
        return [RefundResponse.model_validate(r) for r in rows], total, page, page_size, total_pages

    def get_reconciliation(
        self,
        session: Session,
        *,
        workspace: Optional[str],
        date_from: Optional[date] = None,
        date_to: Optional[date] = None,
    ) -> FinanceReconciliationResponse:
        self._ensure_finance_workspace(workspace)
        if date_from is not None and date_to is not None and date_from > date_to:
            raise FinanceValidationError("date_from cannot be after date_to.")

        inv_stmt = select(Invoice)
        if date_from is not None:
            inv_stmt = inv_stmt.where(Invoice.invoice_date >= date_from)
        if date_to is not None:
            inv_stmt = inv_stmt.where(Invoice.invoice_date <= date_to)
        invoices = list(session.execute(inv_stmt).scalars())

        inv_ids = [i.id for i in invoices]
        total_invoiced = _to_dec2(sum((_to_dec2(i.grand_total) for i in invoices), _ZERO_2))
        total_paid = _to_dec2(sum((_to_dec2(i.amount_paid) for i in invoices), _ZERO_2))

        credited_by_inv: dict[int, Decimal] = {}
        total_credited = _ZERO_2
        total_refunded = _ZERO_2

        if inv_ids:
            cn_rows = session.execute(
                select(CreditNote.invoice_id, func.coalesce(func.sum(CreditNote.amount), 0))
                .where(CreditNote.invoice_id.in_(inv_ids))
                .group_by(CreditNote.invoice_id)
            ).all()
            for r in cn_rows:
                amt = _to_dec2(r[1])
                credited_by_inv[int(r[0])] = amt
                total_credited = _to_dec2(total_credited + amt)

            total_refunded = _to_dec2(
                session.execute(
                    select(func.coalesce(func.sum(Refund.amount), 0)).where(
                        Refund.invoice_id.in_(inv_ids),
                        Refund.refund_status == "completed",
                    )
                ).scalar_one()
            )

        outstanding = _ZERO_2
        for inv in invoices:
            net_billable = max(
                _ZERO_2,
                _to_dec2(_to_dec2(inv.grand_total) - credited_by_inv.get(inv.id, _ZERO_2)),
            )
            inv_out = max(_ZERO_2, _to_dec2(net_billable - _to_dec2(inv.amount_paid)))
            outstanding = _to_dec2(outstanding + inv_out)

        return FinanceReconciliationResponse(
            currency_code="INR",
            invoice_count=len(invoices),
            total_invoiced=total_invoiced,
            total_paid=total_paid,
            total_credited=total_credited,
            total_refunded=total_refunded,
            outstanding_collectible_balance=outstanding,
        )


m17_finance_service = M17FinanceService()
