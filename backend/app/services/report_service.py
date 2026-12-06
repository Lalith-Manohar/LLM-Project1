"""Business Logic Service for SYS-04 — Reports & Export (DDR-10)."""

from __future__ import annotations

import csv
from datetime import date, datetime
from decimal import Decimal
import io
import json
from typing import Any, Dict, List, Optional, Tuple
import uuid

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.audit import AuditLog
from app.models.finance import CreditNote, Invoice, Payment
from app.models.forecasting import Forecast, ModelRun
from app.models.inventory import Inventory
from app.models.inventory_movement import InventoryMovement
from app.models.product import Product
from app.models.purchase_order import PurchaseOrder
from app.models.returns import Return
from app.models.shipping import Shipment
from app.models.supplier import Supplier
from app.models.transaction import Transaction, TransactionItem
from app.schemas.report import ExportFormatLiteral, ReportPreviewResponse, ReportTypeLiteral
from app.services.contracts import AuditEventPayload, AuditServiceProtocol

MAX_EXPORT_ROWS = 5000

WORKSPACE_ALLOWED_REPORTS: Dict[str, Tuple[str, ...]] = {
    "store_manager": (
        "sales",
        "inventory",
        "movements",
        "procurement",
        "forecasts",
        "returns",
        "finance",
        "shipping",
        "audit",
    ),
    "inventory_staff": ("inventory", "movements", "forecasts", "returns", "shipping"),
    "purchase_manager": ("procurement", "forecasts"),
    "finance_staff": ("sales", "returns", "finance", "shipping"),
}

_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")
_SENSITIVE_KEY_FRAGMENTS = (
    "password",
    "passwd",
    "secret",
    "token",
    "api_key",
    "apikey",
    "authorization",
    "credential",
    "private_key",
)


class ReportValidationError(ValueError):
    """Raised on invalid report parameters, date ranges, or export row limits (HTTP 422)."""


class ReportForbiddenError(PermissionError):
    """Raised when workspace is not permitted to access the requested report_type (HTTP 403)."""


def sanitize_csv_cell(value: Any) -> Any:
    """Neutralize CSV formula injection on string cells only; leave numeric values intact."""
    if value is None:
        return ""
    if isinstance(value, (int, float, Decimal)):
        return str(value)
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    if isinstance(value, (dict, list)):
        text_val = json.dumps(value, default=str)
    else:
        text_val = str(value)
    if text_val and text_val[0] in _FORMULA_PREFIXES:
        return f"'{text_val}"
    return text_val


def _redact_sensitive(obj: Any) -> Any:
    if isinstance(obj, dict):
        cleaned: Dict[str, Any] = {}
        for k, v in obj.items():
            if any(frag in str(k).lower() for frag in _SENSITIVE_KEY_FRAGMENTS):
                cleaned[k] = "[REDACTED]"
            else:
                cleaned[k] = _redact_sensitive(v)
        return cleaned
    if isinstance(obj, list):
        return [_redact_sensitive(item) for item in obj]
    return obj


def _json_safe(value: Any) -> Any:
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    return value


class ReportService:
    """Service implementing workspace-scoped report previews and CSV/JSON exports."""

    @staticmethod
    def _check_access(report_type: str, workspace: Optional[str]) -> None:
        if workspace is None or workspace == "store_manager":
            return
        allowed = WORKSPACE_ALLOWED_REPORTS.get(workspace, ())
        if report_type not in allowed:
            raise ReportForbiddenError(
                f"Workspace '{workspace}' is not permitted to access '{report_type}' reports."
            )

    @staticmethod
    def _validate_dates(start_date: Optional[date], end_date: Optional[date]) -> None:
        if start_date is not None and end_date is not None and start_date > end_date:
            raise ReportValidationError("start_date cannot be greater than end_date.")

    def _query_report(
        self,
        db: Session,
        report_type: ReportTypeLiteral,
        start_date: Optional[date],
        end_date: Optional[date],
        source_origin: Optional[str],
        status: Optional[str],
        stock_code: Optional[str],
        limit: int,
        offset: int,
    ) -> Tuple[List[str], List[Dict[str, Any]], int]:
        sc_filter = stock_code.strip() if stock_code else None

        if report_type == "sales":
            cols = [
                "transaction_id",
                "invoice_number",
                "transaction_date",
                "source_origin",
                "currency_code",
                "transaction_type",
                "stock_code",
                "quantity",
                "unit_price",
                "line_total",
            ]
            stmt = (
                select(
                    Transaction.id,
                    Transaction.invoice_number,
                    Transaction.transaction_date,
                    Transaction.source_origin,
                    Transaction.currency_code,
                    Transaction.transaction_type,
                    Product.stock_code,
                    TransactionItem.base_uom_quantity,
                    TransactionItem.unit_price,
                    TransactionItem.line_total,
                )
                .join(TransactionItem, TransactionItem.transaction_id == Transaction.id)
                .join(Product, TransactionItem.product_id == Product.id)
            )
            cnt_stmt = (
                select(func.count())
                .select_from(TransactionItem)
                .join(Transaction, TransactionItem.transaction_id == Transaction.id)
                .join(Product, TransactionItem.product_id == Product.id)
            )
            conds = []
            if source_origin:
                conds.append(Transaction.source_origin == source_origin)
            if status:
                conds.append(Transaction.status == status)
            if sc_filter:
                conds.append(Product.stock_code == sc_filter)
            if start_date:
                conds.append(Transaction.transaction_date >= datetime.combine(start_date, datetime.min.time()))
            if end_date:
                conds.append(Transaction.transaction_date <= datetime.combine(end_date, datetime.max.time()))
            for c in conds:
                stmt = stmt.where(c)
                cnt_stmt = cnt_stmt.where(c)
            total = int(db.execute(cnt_stmt).scalar_one())
            rows = db.execute(
                stmt.order_by(Transaction.transaction_date.desc(), TransactionItem.id.desc())
                .limit(limit)
                .offset(offset)
            ).all()
            items = [
                {
                    "transaction_id": r.id,
                    "invoice_number": r.invoice_number,
                    "transaction_date": _json_safe(r.transaction_date),
                    "source_origin": r.source_origin,
                    "currency_code": r.currency_code,
                    "transaction_type": r.transaction_type,
                    "stock_code": r.stock_code,
                    "quantity": _json_safe(r.base_uom_quantity),
                    "unit_price": _json_safe(r.unit_price),
                    "line_total": _json_safe(r.line_total),
                }
                for r in rows
            ]
            return cols, items, total

        if report_type == "inventory":
            cols = [
                "product_id",
                "stock_code",
                "description",
                "current_quantity",
                "reserved_quantity",
                "available_quantity",
                "minimum_stock",
                "current_unit_price",
                "currency_code",
            ]
            stmt = (
                select(
                    Product.id,
                    Product.stock_code,
                    Product.description,
                    Inventory.current_quantity,
                    Inventory.reserved_quantity,
                    Inventory.minimum_stock,
                    Product.current_unit_price,
                    Product.currency_code,
                )
                .join(Inventory, Inventory.product_id == Product.id)
                .where(Product.is_active.is_(True))
            )
            cnt_stmt = (
                select(func.count())
                .select_from(Inventory)
                .join(Product, Inventory.product_id == Product.id)
                .where(Product.is_active.is_(True))
            )
            if sc_filter:
                stmt = stmt.where(Product.stock_code == sc_filter)
                cnt_stmt = cnt_stmt.where(Product.stock_code == sc_filter)
            total = int(db.execute(cnt_stmt).scalar_one())
            rows = db.execute(stmt.order_by(Product.stock_code.asc()).limit(limit).offset(offset)).all()
            items = [
                {
                    "product_id": r.id,
                    "stock_code": r.stock_code,
                    "description": r.description,
                    "current_quantity": _json_safe(r.current_quantity),
                    "reserved_quantity": _json_safe(r.reserved_quantity),
                    "available_quantity": _json_safe(
                        Decimal(str(r.current_quantity)) - Decimal(str(r.reserved_quantity))
                    ),
                    "minimum_stock": _json_safe(r.minimum_stock),
                    "current_unit_price": _json_safe(r.current_unit_price),
                    "currency_code": r.currency_code,
                }
                for r in rows
            ]
            return cols, items, total

        if report_type == "movements":
            cols = [
                "movement_id",
                "stock_code",
                "movement_type",
                "quantity_delta",
                "previous_quantity",
                "resulting_quantity",
                "reference_type",
                "created_at",
            ]
            stmt = select(
                InventoryMovement.id,
                Product.stock_code,
                InventoryMovement.movement_type,
                InventoryMovement.quantity_delta,
                InventoryMovement.previous_quantity,
                InventoryMovement.resulting_quantity,
                InventoryMovement.reference_type,
                InventoryMovement.created_at,
            ).join(Product, InventoryMovement.product_id == Product.id)
            cnt_stmt = (
                select(func.count())
                .select_from(InventoryMovement)
                .join(Product, InventoryMovement.product_id == Product.id)
            )
            conds = []
            if sc_filter:
                conds.append(Product.stock_code == sc_filter)
            if status:
                conds.append(InventoryMovement.movement_type == status)
            if start_date:
                conds.append(InventoryMovement.created_at >= datetime.combine(start_date, datetime.min.time()))
            if end_date:
                conds.append(InventoryMovement.created_at <= datetime.combine(end_date, datetime.max.time()))
            for c in conds:
                stmt = stmt.where(c)
                cnt_stmt = cnt_stmt.where(c)
            total = int(db.execute(cnt_stmt).scalar_one())
            rows = db.execute(
                stmt.order_by(InventoryMovement.created_at.desc(), InventoryMovement.id.desc())
                .limit(limit)
                .offset(offset)
            ).all()
            items = [
                {
                    "movement_id": r.id,
                    "stock_code": r.stock_code,
                    "movement_type": r.movement_type,
                    "quantity_delta": _json_safe(r.quantity_delta),
                    "previous_quantity": _json_safe(r.previous_quantity),
                    "resulting_quantity": _json_safe(r.resulting_quantity),
                    "reference_type": r.reference_type,
                    "created_at": _json_safe(r.created_at),
                }
                for r in rows
            ]
            return cols, items, total

        if report_type == "procurement":
            cols = [
                "po_id",
                "po_number",
                "supplier_name",
                "order_status",
                "order_date",
                "expected_delivery_date",
                "currency_code",
                "total_cost",
            ]
            stmt = select(
                PurchaseOrder.id,
                PurchaseOrder.po_number,
                Supplier.supplier_name,
                PurchaseOrder.order_status,
                PurchaseOrder.order_date,
                PurchaseOrder.expected_delivery_date,
                PurchaseOrder.currency_code,
                PurchaseOrder.total_cost,
            ).join(Supplier, PurchaseOrder.supplier_id == Supplier.id)
            cnt_stmt = select(func.count()).select_from(PurchaseOrder)
            conds = []
            if status:
                conds.append(PurchaseOrder.order_status == status)
            if start_date:
                conds.append(PurchaseOrder.order_date >= start_date)
            if end_date:
                conds.append(PurchaseOrder.order_date <= end_date)
            for c in conds:
                stmt = stmt.where(c)
                cnt_stmt = cnt_stmt.where(c)
            total = int(db.execute(cnt_stmt).scalar_one())
            rows = db.execute(
                stmt.order_by(PurchaseOrder.order_date.desc(), PurchaseOrder.id.desc())
                .limit(limit)
                .offset(offset)
            ).all()
            items = [
                {
                    "po_id": r.id,
                    "po_number": r.po_number,
                    "supplier_name": r.supplier_name,
                    "order_status": r.order_status,
                    "order_date": _json_safe(r.order_date),
                    "expected_delivery_date": _json_safe(r.expected_delivery_date),
                    "currency_code": r.currency_code,
                    "total_cost": _json_safe(r.total_cost),
                }
                for r in rows
            ]
            return cols, items, total

        if report_type == "forecasts":
            cols = [
                "forecast_id",
                "stock_code",
                "forecast_date",
                "horizon_days",
                "predicted_quantity",
                "status_flag",
                "model_version",
            ]
            stmt = (
                select(
                    Forecast.id,
                    Product.stock_code,
                    Forecast.forecast_date,
                    Forecast.horizon_days,
                    Forecast.predicted_quantity,
                    Forecast.status_flag,
                    ModelRun.model_version,
                )
                .join(Product, Forecast.product_id == Product.id)
                .join(ModelRun, Forecast.model_run_id == ModelRun.id)
            )
            cnt_stmt = (
                select(func.count())
                .select_from(Forecast)
                .join(Product, Forecast.product_id == Product.id)
            )
            conds = []
            if sc_filter:
                conds.append(Product.stock_code == sc_filter)
            if start_date:
                conds.append(Forecast.forecast_date >= start_date)
            if end_date:
                conds.append(Forecast.forecast_date <= end_date)
            for c in conds:
                stmt = stmt.where(c)
                cnt_stmt = cnt_stmt.where(c)
            total = int(db.execute(cnt_stmt).scalar_one())
            rows = db.execute(
                stmt.order_by(Forecast.forecast_date.desc(), Forecast.id.desc())
                .limit(limit)
                .offset(offset)
            ).all()
            items = [
                {
                    "forecast_id": r.id,
                    "stock_code": r.stock_code,
                    "forecast_date": _json_safe(r.forecast_date),
                    "horizon_days": r.horizon_days,
                    "predicted_quantity": _json_safe(r.predicted_quantity),
                    "status_flag": r.status_flag,
                    "model_version": r.model_version,
                }
                for r in rows
            ]
            return cols, items, total

        if report_type == "returns":
            cols = [
                "return_id",
                "return_number",
                "return_status",
                "total_refund_amount",
                "created_at",
                "completed_at",
            ]
            stmt = select(
                Return.id,
                Return.return_number,
                Return.return_status,
                Return.total_refund_amount,
                Return.created_at,
                Return.completed_at,
            )
            cnt_stmt = select(func.count()).select_from(Return)
            conds = []
            if status:
                conds.append(Return.return_status == status)
            if start_date:
                conds.append(Return.created_at >= datetime.combine(start_date, datetime.min.time()))
            if end_date:
                conds.append(Return.created_at <= datetime.combine(end_date, datetime.max.time()))
            for c in conds:
                stmt = stmt.where(c)
                cnt_stmt = cnt_stmt.where(c)
            total = int(db.execute(cnt_stmt).scalar_one())
            rows = db.execute(
                stmt.order_by(Return.created_at.desc(), Return.id.desc())
                .limit(limit)
                .offset(offset)
            ).all()
            items = [
                {
                    "return_id": r.id,
                    "return_number": r.return_number,
                    "return_status": r.return_status,
                    "total_refund_amount": _json_safe(r.total_refund_amount),
                    "created_at": _json_safe(r.created_at),
                    "completed_at": _json_safe(r.completed_at),
                }
                for r in rows
            ]
            return cols, items, total

        if report_type == "finance":
            cols = [
                "invoice_id",
                "invoice_number",
                "invoice_date",
                "currency_code",
                "subtotal",
                "tax_amount",
                "grand_total",
                "amount_paid",
                "payment_status",
            ]
            stmt = select(
                Invoice.id,
                Invoice.invoice_number,
                Invoice.invoice_date,
                Invoice.currency_code,
                Invoice.subtotal,
                Invoice.tax_amount,
                Invoice.grand_total,
                Invoice.amount_paid,
                Invoice.payment_status,
            )
            cnt_stmt = select(func.count()).select_from(Invoice)
            conds = []
            if status:
                conds.append(Invoice.payment_status == status)
            if start_date:
                conds.append(Invoice.invoice_date >= start_date)
            if end_date:
                conds.append(Invoice.invoice_date <= end_date)
            for c in conds:
                stmt = stmt.where(c)
                cnt_stmt = cnt_stmt.where(c)
            total = int(db.execute(cnt_stmt).scalar_one())
            rows = db.execute(
                stmt.order_by(Invoice.invoice_date.desc(), Invoice.id.desc())
                .limit(limit)
                .offset(offset)
            ).all()
            items = [
                {
                    "invoice_id": r.id,
                    "invoice_number": r.invoice_number,
                    "invoice_date": _json_safe(r.invoice_date),
                    "currency_code": r.currency_code,
                    "subtotal": _json_safe(r.subtotal),
                    "tax_amount": _json_safe(r.tax_amount),
                    "grand_total": _json_safe(r.grand_total),
                    "amount_paid": _json_safe(r.amount_paid),
                    "payment_status": r.payment_status,
                }
                for r in rows
            ]
            return cols, items, total

        if report_type == "shipping":
            cols = [
                "shipment_id",
                "shipment_number",
                "order_id",
                "delivery_method",
                "shipping_status",
                "internal_tracking_ref",
                "created_at",
            ]
            stmt = select(
                Shipment.id,
                Shipment.shipment_number,
                Shipment.order_id,
                Shipment.delivery_method,
                Shipment.shipping_status,
                Shipment.internal_tracking_ref,
                Shipment.created_at,
            )
            cnt_stmt = select(func.count()).select_from(Shipment)
            conds = []
            if status:
                conds.append(Shipment.shipping_status == status)
            if start_date:
                conds.append(Shipment.created_at >= datetime.combine(start_date, datetime.min.time()))
            if end_date:
                conds.append(Shipment.created_at <= datetime.combine(end_date, datetime.max.time()))
            for c in conds:
                stmt = stmt.where(c)
                cnt_stmt = cnt_stmt.where(c)
            total = int(db.execute(cnt_stmt).scalar_one())
            rows = db.execute(
                stmt.order_by(Shipment.created_at.desc(), Shipment.id.desc())
                .limit(limit)
                .offset(offset)
            ).all()
            items = [
                {
                    "shipment_id": r.id,
                    "shipment_number": r.shipment_number,
                    "order_id": r.order_id,
                    "delivery_method": r.delivery_method,
                    "shipping_status": r.shipping_status,
                    "internal_tracking_ref": r.internal_tracking_ref,
                    "created_at": _json_safe(r.created_at),
                }
                for r in rows
            ]
            return cols, items, total

        # report_type == "audit"
        cols = [
            "audit_id",
            "timestamp",
            "module",
            "action",
            "entity_type",
            "entity_id",
            "outcome",
            "selected_workspace",
            "operator_ref",
            "correlation_id",
            "after_values",
        ]
        stmt = select(AuditLog)
        cnt_stmt = select(func.count()).select_from(AuditLog)
        conds = []
        if status:
            conds.append(AuditLog.outcome == status)
        if start_date:
            conds.append(AuditLog.timestamp >= datetime.combine(start_date, datetime.min.time()))
        if end_date:
            conds.append(AuditLog.timestamp <= datetime.combine(end_date, datetime.max.time()))
        for c in conds:
            stmt = stmt.where(c)
            cnt_stmt = cnt_stmt.where(c)
        total = int(db.execute(cnt_stmt).scalar_one())
        rows = db.execute(
            stmt.order_by(AuditLog.timestamp.desc(), AuditLog.id.desc())
            .limit(limit)
            .offset(offset)
        ).scalars().all()
        items = [
            {
                "audit_id": r.id,
                "timestamp": _json_safe(r.timestamp),
                "module": r.module,
                "action": r.action,
                "entity_type": r.entity_type,
                "entity_id": r.entity_id,
                "outcome": r.outcome,
                "selected_workspace": r.selected_workspace,
                "operator_ref": r.operator_ref,
                "correlation_id": r.correlation_id,
                "after_values": _redact_sensitive(r.after_values),
            }
            for r in rows
        ]
        return cols, items, total

    def preview_report(
        self,
        db: Session,
        report_type: ReportTypeLiteral,
        workspace: Optional[str] = None,
        start_date: Optional[date] = None,
        end_date: Optional[date] = None,
        source_origin: Optional[str] = None,
        status: Optional[str] = None,
        stock_code: Optional[str] = None,
        limit: int = 50,
        offset: int = 0,
    ) -> ReportPreviewResponse:
        self._check_access(report_type, workspace)
        self._validate_dates(start_date, end_date)
        cols, items, total = self._query_report(
            db, report_type, start_date, end_date, source_origin, status, stock_code, limit, offset
        )
        return ReportPreviewResponse(
            report_type=report_type,
            columns=cols,
            items=items,
            total=total,
            limit=limit,
            offset=offset,
        )

    def export_report(
        self,
        db: Session,
        report_type: ReportTypeLiteral,
        export_format: ExportFormatLiteral,
        audit_service: AuditServiceProtocol,
        workspace: Optional[str] = None,
        operator_ref: Optional[str] = None,
        correlation_id: Optional[str] = None,
        start_date: Optional[date] = None,
        end_date: Optional[date] = None,
        source_origin: Optional[str] = None,
        status: Optional[str] = None,
        stock_code: Optional[str] = None,
        max_rows: int = MAX_EXPORT_ROWS,
    ) -> Tuple[bytes, str, str]:
        self._check_access(report_type, workspace)
        self._validate_dates(start_date, end_date)
        if max_rows < 1 or max_rows > MAX_EXPORT_ROWS:
            raise ReportValidationError(
                f"max_rows must be between 1 and {MAX_EXPORT_ROWS}."
            )

        cols, items, total = self._query_report(
            db, report_type, start_date, end_date, source_origin, status, stock_code, max_rows, 0
        )
        if total > max_rows:
            raise ReportValidationError(
                f"Export row count ({total}) exceeds max_rows ({max_rows}). Narrow date or filter bounds."
            )

        audit_service.record_tier1_event(
            db,
            AuditEventPayload(
                module="SYS-04",
                action="REPORT_EXPORTED",
                entity_type="reports",
                entity_id=report_type,
                outcome="SUCCESS",
                action_source="API",
                correlation_id=correlation_id or str(uuid.uuid4()),
                selected_workspace=workspace,
                operator_ref=operator_ref,
                after_values={
                    "report_type": report_type,
                    "format": export_format,
                    "row_count": len(items),
                    "filters": {
                        "start_date": start_date.isoformat() if start_date else None,
                        "end_date": end_date.isoformat() if end_date else None,
                        "source_origin": source_origin,
                        "status": status,
                        "stock_code": stock_code,
                    },
                },
            ),
        )
        db.commit()

        filename = f"nexora_{report_type}_report.{export_format}"
        if export_format == "csv":
            buf = io.StringIO()
            writer = csv.writer(buf)
            writer.writerow(cols)
            for row in items:
                writer.writerow([sanitize_csv_cell(row.get(c)) for c in cols])
            return buf.getvalue().encode("utf-8"), "text/csv; charset=utf-8", filename

        payload = {
            "report_type": report_type,
            "columns": cols,
            "row_count": len(items),
            "items": items,
        }
        return json.dumps(payload, default=str).encode("utf-8"), "application/json; charset=utf-8", filename


report_service = ReportService()
