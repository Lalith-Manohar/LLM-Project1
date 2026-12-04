"""FastAPI Routes for M17 — Billing & Finance."""

from datetime import date
from typing import Optional

from fastapi import APIRouter, Depends, Header, HTTPException, Path, Query, status
from sqlalchemy.orm import Session

from app.api.routes.categories import _normalize_workspace_header, get_audit_service
from app.db.session import get_db
from app.schemas.finance import (
    CreditNoteCreateInput,
    CreditNoteResponse,
    FinanceReconciliationResponse,
    FinanceSettingsResponse,
    FinanceSettingsUpdate,
    InvoiceCreateInput,
    InvoicePaymentStatusLiteral,
    InvoiceResponse,
    PaginatedCreditNoteResponse,
    PaginatedInvoiceResponse,
    PaginatedRefundResponse,
    PaymentCreateInput,
    PaymentResponse,
    RefundCreateInput,
    RefundResponse,
)
from app.services.contracts import AuditServiceProtocol
from app.services.finance_service import (
    FinanceConflictError,
    FinanceForbiddenError,
    FinanceNotFoundError,
    FinanceValidationError,
    m17_finance_service,
)

invoices_router = APIRouter(prefix="/invoices", tags=["M17 Billing & Finance"])
credit_notes_router = APIRouter(prefix="/credit-notes", tags=["M17 Billing & Finance"])
refunds_router = APIRouter(prefix="/refunds", tags=["M17 Billing & Finance"])
finance_router = APIRouter(prefix="/finance", tags=["M17 Billing & Finance"])
finance_settings_router = APIRouter(prefix="/settings", tags=["M17 Billing & Finance"])


def _handle_finance_error(exc: Exception) -> HTTPException:
    if isinstance(exc, FinanceNotFoundError):
        return HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))
    if isinstance(exc, FinanceForbiddenError):
        return HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc))
    if isinstance(exc, FinanceConflictError):
        return HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc))
    if isinstance(exc, FinanceValidationError):
        return HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc))
    return HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(exc))


@invoices_router.post("", response_model=InvoiceResponse, status_code=status.HTTP_201_CREATED)
def create_invoice(
    payload: InvoiceCreateInput,
    db: Session = Depends(get_db),
    audit_service: AuditServiceProtocol = Depends(get_audit_service),
    x_nexora_workspace: Optional[str] = Header(default=None, alias="X-NEXORA-Workspace"),
    x_correlation_id: Optional[str] = Header(default=None, alias="X-Correlation-ID"),
) -> InvoiceResponse:
    try:
        return m17_finance_service.create_invoice(
            db,
            payload,
            audit_service=audit_service,
            correlation_id=x_correlation_id,
            workspace_header=_normalize_workspace_header(x_nexora_workspace),
        )
    except Exception as exc:
        raise _handle_finance_error(exc)


@invoices_router.get("", response_model=PaginatedInvoiceResponse)
def list_invoices(
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=100),
    customer_id: Optional[int] = Query(default=None, ge=1),
    payment_status: Optional[InvoicePaymentStatusLiteral] = Query(default=None),
    search: Optional[str] = Query(default=None),
    date_from: Optional[date] = Query(default=None),
    date_to: Optional[date] = Query(default=None),
    db: Session = Depends(get_db),
    x_nexora_workspace: Optional[str] = Header(default=None, alias="X-NEXORA-Workspace"),
) -> PaginatedInvoiceResponse:
    try:
        items, total, cur_page, cur_size, total_pages = m17_finance_service.list_invoices(
            db,
            workspace=_normalize_workspace_header(x_nexora_workspace),
            page=page,
            page_size=page_size,
            customer_id=customer_id,
            payment_status=payment_status,
            search=search,
            date_from=date_from,
            date_to=date_to,
        )
    except Exception as exc:
        raise _handle_finance_error(exc)
    return PaginatedInvoiceResponse(
        items=items, total=total, page=cur_page, page_size=cur_size, total_pages=total_pages
    )


@invoices_router.get("/{invoice_id}", response_model=InvoiceResponse)
def get_invoice(
    invoice_id: int = Path(..., ge=1),
    db: Session = Depends(get_db),
    x_nexora_workspace: Optional[str] = Header(default=None, alias="X-NEXORA-Workspace"),
) -> InvoiceResponse:
    try:
        return m17_finance_service.get_invoice(
            db, invoice_id, workspace=_normalize_workspace_header(x_nexora_workspace)
        )
    except Exception as exc:
        raise _handle_finance_error(exc)


@invoices_router.delete("/{invoice_id}", status_code=status.HTTP_405_METHOD_NOT_ALLOWED)
def delete_invoice_forbidden(invoice_id: int = Path(..., ge=1)) -> None:
    raise HTTPException(
        status_code=status.HTTP_405_METHOD_NOT_ALLOWED,
        detail=f"Issued Invoice {invoice_id} is immutable and cannot be deleted.",
    )


@invoices_router.post(
    "/{invoice_id}/payments", response_model=PaymentResponse, status_code=status.HTTP_201_CREATED
)
def record_payment(
    payload: PaymentCreateInput,
    invoice_id: int = Path(..., ge=1),
    db: Session = Depends(get_db),
    audit_service: AuditServiceProtocol = Depends(get_audit_service),
    x_nexora_workspace: Optional[str] = Header(default=None, alias="X-NEXORA-Workspace"),
    x_correlation_id: Optional[str] = Header(default=None, alias="X-Correlation-ID"),
) -> PaymentResponse:
    try:
        return m17_finance_service.record_payment(
            db,
            invoice_id,
            payload,
            audit_service=audit_service,
            correlation_id=x_correlation_id,
            workspace_header=_normalize_workspace_header(x_nexora_workspace),
        )
    except Exception as exc:
        raise _handle_finance_error(exc)


@credit_notes_router.post("", response_model=CreditNoteResponse, status_code=status.HTTP_201_CREATED)
def create_credit_note(
    payload: CreditNoteCreateInput,
    db: Session = Depends(get_db),
    audit_service: AuditServiceProtocol = Depends(get_audit_service),
    x_nexora_workspace: Optional[str] = Header(default=None, alias="X-NEXORA-Workspace"),
    x_correlation_id: Optional[str] = Header(default=None, alias="X-Correlation-ID"),
) -> CreditNoteResponse:
    try:
        return m17_finance_service.create_credit_note(
            db,
            payload,
            audit_service=audit_service,
            correlation_id=x_correlation_id,
            workspace_header=_normalize_workspace_header(x_nexora_workspace),
        )
    except Exception as exc:
        raise _handle_finance_error(exc)


@credit_notes_router.get("", response_model=PaginatedCreditNoteResponse)
def list_credit_notes(
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=100),
    invoice_id: Optional[int] = Query(default=None, ge=1),
    db: Session = Depends(get_db),
    x_nexora_workspace: Optional[str] = Header(default=None, alias="X-NEXORA-Workspace"),
) -> PaginatedCreditNoteResponse:
    try:
        items, total, cur_page, cur_size, total_pages = m17_finance_service.list_credit_notes(
            db,
            workspace=_normalize_workspace_header(x_nexora_workspace),
            page=page,
            page_size=page_size,
            invoice_id=invoice_id,
        )
    except Exception as exc:
        raise _handle_finance_error(exc)
    return PaginatedCreditNoteResponse(
        items=items, total=total, page=cur_page, page_size=cur_size, total_pages=total_pages
    )


@credit_notes_router.delete("/{credit_note_id}", status_code=status.HTTP_405_METHOD_NOT_ALLOWED)
def delete_credit_note_forbidden(credit_note_id: int = Path(..., ge=1)) -> None:
    raise HTTPException(
        status_code=status.HTTP_405_METHOD_NOT_ALLOWED,
        detail=f"CreditNote {credit_note_id} is immutable and cannot be deleted.",
    )


@refunds_router.post("", response_model=RefundResponse, status_code=status.HTTP_201_CREATED)
def create_refund(
    payload: RefundCreateInput,
    db: Session = Depends(get_db),
    audit_service: AuditServiceProtocol = Depends(get_audit_service),
    x_nexora_workspace: Optional[str] = Header(default=None, alias="X-NEXORA-Workspace"),
    x_correlation_id: Optional[str] = Header(default=None, alias="X-Correlation-ID"),
) -> RefundResponse:
    try:
        return m17_finance_service.create_refund(
            db,
            payload,
            audit_service=audit_service,
            correlation_id=x_correlation_id,
            workspace_header=_normalize_workspace_header(x_nexora_workspace),
        )
    except Exception as exc:
        raise _handle_finance_error(exc)


@refunds_router.get("", response_model=PaginatedRefundResponse)
def list_refunds(
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=100),
    invoice_id: Optional[int] = Query(default=None, ge=1),
    db: Session = Depends(get_db),
    x_nexora_workspace: Optional[str] = Header(default=None, alias="X-NEXORA-Workspace"),
) -> PaginatedRefundResponse:
    try:
        items, total, cur_page, cur_size, total_pages = m17_finance_service.list_refunds(
            db,
            workspace=_normalize_workspace_header(x_nexora_workspace),
            page=page,
            page_size=page_size,
            invoice_id=invoice_id,
        )
    except Exception as exc:
        raise _handle_finance_error(exc)
    return PaginatedRefundResponse(
        items=items, total=total, page=cur_page, page_size=cur_size, total_pages=total_pages
    )


@refunds_router.delete("/{refund_id}", status_code=status.HTTP_405_METHOD_NOT_ALLOWED)
def delete_refund_forbidden(refund_id: int = Path(..., ge=1)) -> None:
    raise HTTPException(
        status_code=status.HTTP_405_METHOD_NOT_ALLOWED,
        detail=f"Refund {refund_id} is immutable and cannot be deleted.",
    )


@finance_router.get("/reconciliation", response_model=FinanceReconciliationResponse)
def get_reconciliation(
    date_from: Optional[date] = Query(default=None),
    date_to: Optional[date] = Query(default=None),
    db: Session = Depends(get_db),
    x_nexora_workspace: Optional[str] = Header(default=None, alias="X-NEXORA-Workspace"),
) -> FinanceReconciliationResponse:
    try:
        return m17_finance_service.get_reconciliation(
            db,
            workspace=_normalize_workspace_header(x_nexora_workspace),
            date_from=date_from,
            date_to=date_to,
        )
    except Exception as exc:
        raise _handle_finance_error(exc)


@finance_settings_router.get("/finance", response_model=FinanceSettingsResponse)
def get_finance_settings(
    db: Session = Depends(get_db),
    x_nexora_workspace: Optional[str] = Header(default=None, alias="X-NEXORA-Workspace"),
) -> FinanceSettingsResponse:
    try:
        return m17_finance_service.get_finance_settings(
            db, workspace=_normalize_workspace_header(x_nexora_workspace)
        )
    except Exception as exc:
        raise _handle_finance_error(exc)


@finance_settings_router.put("/finance", response_model=FinanceSettingsResponse)
def update_finance_settings(
    payload: FinanceSettingsUpdate,
    db: Session = Depends(get_db),
    audit_service: AuditServiceProtocol = Depends(get_audit_service),
    x_nexora_workspace: Optional[str] = Header(default=None, alias="X-NEXORA-Workspace"),
    x_correlation_id: Optional[str] = Header(default=None, alias="X-Correlation-ID"),
) -> FinanceSettingsResponse:
    try:
        return m17_finance_service.update_finance_settings(
            db,
            payload,
            audit_service=audit_service,
            correlation_id=x_correlation_id,
            workspace_header=_normalize_workspace_header(x_nexora_workspace),
        )
    except Exception as exc:
        raise _handle_finance_error(exc)
