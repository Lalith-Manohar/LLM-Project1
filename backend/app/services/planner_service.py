"""M14 Predictive Planner Service (DDR-01, DDR-02, DDR-03, DDR-07).

Evaluates active M01 SKUs using:
  - M12 multi-horizon demand forecasts (never triggering training in HTTP requests)
  - M09 live 5-metric inventory balances (Physical, Reserved, Available, Incoming, Projected Available)
  - M02 verified supplier lead times (supplier_products.lead_time_days -> suppliers.lead_time_days -> UNAVAILABLE)
"""

from datetime import datetime, timezone
from decimal import Decimal
import math
from typing import Dict, List, Optional, Tuple

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.provenance import RequestProvenance
from app.models.inventory import Inventory
from app.models.product import Product
from app.models.purchase_order import PurchaseOrder, PurchaseOrderItem
from app.models.supplier import Supplier
from app.models.supplier_product import SupplierProduct
from app.schemas.forecast import SUPPORTED_HORIZONS
from app.schemas.planner import (
    EvaluateSkuRequest,
    EvaluateSkuResponse,
    PlannerRecommendationsResponse,
    PlannerRecommendationsSummary,
    PlannerSkuEvaluation,
    PurchasePlannerHandoff,
    ReplenishmentCalculation,
    RiskStatus,
    StockMetrics,
    SupplierLeadTimeInfo,
)
from app.services.forecast_persistence_service import forecast_persistence_service

INCOMING_PO_STATUSES = ("approved", "partially_received")


class PlannerSkuNotFoundError(Exception):
    """Raised when the requested M01 SKU does not exist."""


class PlannerValidationError(Exception):
    """Raised on invalid planner parameters (e.g. unsupported horizon)."""


class PlannerService:
    """Deterministic M14 Predictive Planner evaluation engine."""

    @staticmethod
    def _validate_horizon(horizon_days: int) -> int:
        if horizon_days not in SUPPORTED_HORIZONS:
            raise PlannerValidationError(
                f"Unsupported forecast horizon {horizon_days}. Supported horizons: {SUPPORTED_HORIZONS}."
            )
        return horizon_days

    @staticmethod
    def _get_incoming_stock_map(db: Session, product_ids: List[int]) -> Dict[int, float]:
        """Aggregates unreceived base-UoM PO quantities from approved / partially_received POs only (DDR-02)."""
        if not product_ids:
            return {}
        rows = db.execute(
            select(
                PurchaseOrderItem.product_id,
                func.sum(
                    PurchaseOrderItem.base_uom_ordered_quantity
                    - PurchaseOrderItem.base_uom_received_quantity
                ).label("incoming_qty"),
            )
            .join(PurchaseOrder, PurchaseOrder.id == PurchaseOrderItem.purchase_order_id)
            .where(
                PurchaseOrderItem.product_id.in_(product_ids),
                PurchaseOrder.order_status.in_(INCOMING_PO_STATUSES),
            )
            .group_by(PurchaseOrderItem.product_id)
        ).all()
        return {
            int(row.product_id): max(0.0, float(row.incoming_qty or 0.0))
            for row in rows
        }

    @staticmethod
    def _resolve_supplier_lead_time(
        db: Session,
        product_id: int,
    ) -> SupplierLeadTimeInfo:
        """Resolves verified supplier lead time strictly per DDR-01 & DDR-07.

        Priority:
          1. Active supplier_products.lead_time_days (preferring is_preferred=True)
          2. Active suppliers.lead_time_days (preferring is_preferred=True)
          3. UNAVAILABLE (lead_time_days=None; never invented or defaulted)
        """
        rows = db.execute(
            select(SupplierProduct, Supplier)
            .join(Supplier, Supplier.id == SupplierProduct.supplier_id)
            .where(
                SupplierProduct.product_id == product_id,
                SupplierProduct.is_active.is_(True),
                Supplier.is_active.is_(True),
            )
            .order_by(SupplierProduct.is_preferred.desc(), SupplierProduct.id.asc())
        ).all()

        if not rows:
            return SupplierLeadTimeInfo(lead_time_days=None, lead_time_source="unavailable")

        # Prefer mapping with explicit product-level lead_time_days first
        chosen_sp: Optional[SupplierProduct] = None
        chosen_sup: Optional[Supplier] = None
        lead_time_days: Optional[int] = None
        source: str = "unavailable"

        for sp, sup in rows:
            if sp.lead_time_days is not None:
                chosen_sp, chosen_sup = sp, sup
                lead_time_days = int(sp.lead_time_days)
                source = "supplier_products"
                break

        if lead_time_days is None:
            for sp, sup in rows:
                if sup.lead_time_days is not None:
                    chosen_sp, chosen_sup = sp, sup
                    lead_time_days = int(sup.lead_time_days)
                    source = "suppliers"
                    break

        if chosen_sp is None or chosen_sup is None:
            chosen_sp, chosen_sup = rows[0]

        return SupplierLeadTimeInfo(
            supplier_id=chosen_sup.id,
            supplier_name=chosen_sup.supplier_name,
            supplier_product_id=chosen_sp.id,
            lead_time_days=lead_time_days,
            lead_time_source=source,  # type: ignore[arg-type]
            minimum_order_quantity=float(chosen_sp.minimum_order_quantity)
            if chosen_sp.minimum_order_quantity is not None
            else None,
            purchase_price=float(chosen_sp.purchase_price)
            if chosen_sp.purchase_price is not None
            else None,
            currency_code=chosen_sp.currency_code or "INR",
            is_preferred=bool(chosen_sp.is_preferred),
        )

    def evaluate_single_product(
        self,
        db: Session,
        *,
        product: Product,
        inventory: Optional[Inventory],
        incoming_qty: float,
        horizon_days: int,
        safety_factor_override: Optional[float] = None,
        persist_forecast: bool = False,
        provenance: Optional[RequestProvenance] = None,
    ) -> Tuple[PlannerSkuEvaluation, Optional[int]]:
        """Computes M14 stock metrics, lead-time demand, risk status, and M11 handoff for one SKU."""
        physical = max(0.0, float(inventory.current_quantity)) if inventory is not None else 0.0
        reserved = max(0.0, float(inventory.reserved_quantity)) if inventory is not None else 0.0
        available = max(0.0, round(physical - reserved, 4))
        incoming = max(0.0, round(incoming_qty, 4))
        projected_available = round(available + incoming, 4)
        min_stock = float(inventory.minimum_stock) if inventory is not None else 10.0
        safety_factor = (
            float(safety_factor_override)
            if safety_factor_override is not None
            else (float(inventory.safety_factor) if inventory is not None else 1.20)
        )

        stock_metrics = StockMetrics(
            physical_stock=round(physical, 2),
            reserved_stock=round(reserved, 2),
            available_stock=round(available, 2),
            incoming_stock=round(incoming, 2),
            projected_available_stock=round(projected_available, 2),
            minimum_stock=round(min_stock, 2),
            safety_factor=round(safety_factor, 2),
        )

        # Resolve M12 demand forecast
        fc_resp = forecast_persistence_service.get_or_generate_sku_forecast(
            db,
            sku_identifier=product.stock_code,
            horizons=SUPPORTED_HORIZONS,
            persist=persist_forecast,
            provenance=provenance,
        )
        persisted_id = fc_resp.persisted_runs[0].id if fc_resp.persisted_runs else None
        forecast_demand = max(0.0, float(fc_resp.predictions.get(horizon_days, 0.0)))
        daily_rate = round(forecast_demand / horizon_days, 4) if horizon_days > 0 else 0.0

        days_cover_avail = round(available / daily_rate, 1) if daily_rate > 0 else None
        days_cover_proj = round(projected_available / daily_rate, 1) if daily_rate > 0 else None

        # Resolve M02 supplier lead time (DDR-01 & DDR-07)
        supplier_info = self._resolve_supplier_lead_time(db, product.id)

        horizon_risk_note: Optional[str] = None
        if supplier_info.lead_time_days is None:
            risk_status: RiskStatus = "UNAVAILABLE"
            lead_time_demand = None
            threshold = None
            recommended_reorder_qty = 0.0
            if forecast_demand > 0:
                horizon_cover_ratio = round(available / forecast_demand, 2)
                horizon_risk_note = (
                    f"Horizon-based estimate only (NOT supplier lead-time risk): "
                    f"Available stock ({available:.2f}) covers {horizon_cover_ratio:.2f}x of "
                    f"{horizon_days}-day forecast demand ({forecast_demand:.2f} units)."
                )
            else:
                horizon_risk_note = (
                    f"Horizon-based estimate only (NOT supplier lead-time risk): "
                    f"0.00 projected demand over {horizon_days} days."
                )
            formula_notes = (
                "Supplier lead-time risk is UNAVAILABLE because no verified active supplier "
                "lead_time_days exists in M02 (supplier_products or suppliers). "
                "Lead time is never invented or defaulted (DDR-01)."
            )
        else:
            lt_days = supplier_info.lead_time_days
            lead_time_demand = round((forecast_demand / horizon_days) * lt_days, 2)
            threshold = round(lead_time_demand * safety_factor, 2)

            if available < lead_time_demand:
                risk_status = "CRITICAL"
            elif available < threshold or projected_available < threshold:
                risk_status = "ELEVATED"
            else:
                risk_status = "SAFE"

            recommended_reorder_qty = max(0.0, round(threshold - projected_available, 2))
            formula_notes = (
                f"Lead-Time Demand = ({forecast_demand:.2f} / {horizon_days}d) * {lt_days}d = {lead_time_demand:.2f} units. "
                f"Replenishment Risk Threshold = {lead_time_demand:.2f} * {safety_factor:.2f} = {threshold:.2f} units. "
                f"Recommended Reorder = max(0, {threshold:.2f} - {projected_available:.2f} Projected Available) = {recommended_reorder_qty:.2f} units."
            )

        moq = supplier_info.minimum_order_quantity or 1.0
        suggested_order_qty = (
            max(recommended_reorder_qty, moq) if recommended_reorder_qty > 0 else 0.0
        )
        if not product.allow_fractional_qty and suggested_order_qty > 0:
            suggested_order_qty = float(math.ceil(suggested_order_qty))

        est_unit_cost = supplier_info.purchase_price
        est_total_cost = (
            round(suggested_order_qty * est_unit_cost, 2)
            if est_unit_cost is not None
            else None
        )

        handoff = PurchasePlannerHandoff(
            product_id=product.id,
            stock_code=product.stock_code,
            description=product.description,
            supplier_id=supplier_info.supplier_id,
            supplier_name=supplier_info.supplier_name,
            supplier_product_id=supplier_info.supplier_product_id,
            recommended_qty=recommended_reorder_qty,
            suggested_order_qty=round(suggested_order_qty, 2),
            uom_code=product.base_uom,
            estimated_unit_cost=est_unit_cost,
            estimated_total_cost=est_total_cost,
            currency_code=supplier_info.currency_code,
            risk_status=risk_status,
            notes=(
                f"Generated by M14 Predictive Planner ({horizon_days}d horizon, "
                f"Risk={risk_status}, Source={supplier_info.lead_time_source})."
            ),
        )

        evaluation = PlannerSkuEvaluation(
            product_id=product.id,
            stock_code=product.stock_code,
            description=product.description,
            is_active=product.is_active,
            is_uci_baseline=product.is_uci_baseline,
            base_uom=product.base_uom,
            stock_metrics=stock_metrics,
            supplier_info=supplier_info,
            forecast_predictions=fc_resp.predictions,
            forecast_source=fc_resp.source,
            risk_status=risk_status,
            horizon_risk_note=horizon_risk_note,
            calculation=ReplenishmentCalculation(
                forecast_horizon_days=horizon_days,
                forecast_demand=round(forecast_demand, 2),
                daily_demand_rate=round(daily_rate, 2),
                lead_time_demand=lead_time_demand,
                safety_factor=round(safety_factor, 2),
                replenishment_risk_threshold=threshold,
                recommended_reorder_qty=recommended_reorder_qty,
                days_of_cover_available=days_cover_avail,
                days_of_cover_projected=days_cover_proj,
                formula_notes=formula_notes,
            ),
            handoff_payload=handoff,
        )
        return evaluation, persisted_id

    def get_recommendations(
        self,
        db: Session,
        *,
        horizon_days: int = 30,
        risk_filter: Optional[RiskStatus] = None,
        search: Optional[str] = None,
        page: int = 1,
        page_size: int = 25,
    ) -> PlannerRecommendationsResponse:
        """Evaluates all active M01 SKUs and returns risk KPIs + filtered paginated rows."""
        self._validate_horizon(horizon_days)

        stmt = (
            select(Product, Inventory)
            .outerjoin(Inventory, Inventory.product_id == Product.id)
            .where(Product.is_active.is_(True))
            .order_by(Product.stock_code.asc())
        )
        if search and search.strip():
            term = f"%{search.strip().lower()}%"
            stmt = stmt.where(
                (func.lower(Product.stock_code).like(term))
                | (func.lower(Product.description).like(term))
            )

        rows = db.execute(stmt).all()
        product_ids = [int(p.id) for p, _ in rows]
        incoming_map = self._get_incoming_stock_map(db, product_ids)

        evaluations: List[PlannerSkuEvaluation] = []
        counts = {"CRITICAL": 0, "ELEVATED": 0, "SAFE": 0, "UNAVAILABLE": 0}

        for product, inv in rows:
            ev, _ = self.evaluate_single_product(
                db,
                product=product,
                inventory=inv,
                incoming_qty=incoming_map.get(product.id, 0.0),
                horizon_days=horizon_days,
            )
            counts[ev.risk_status] += 1
            evaluations.append(ev)

        # Sort by urgency: CRITICAL -> ELEVATED -> UNAVAILABLE -> SAFE
        priority_order = {"CRITICAL": 0, "ELEVATED": 1, "UNAVAILABLE": 2, "SAFE": 3}
        evaluations.sort(key=lambda item: (priority_order[item.risk_status], item.stock_code))

        filtered = (
            [item for item in evaluations if item.risk_status == risk_filter]
            if risk_filter
            else evaluations
        )
        total_filtered = len(filtered)
        total_pages = max(1, math.ceil(total_filtered / page_size)) if total_filtered > 0 else 1
        start = (page - 1) * page_size
        paged_items = filtered[start : start + page_size]

        summary = PlannerRecommendationsSummary(
            total_evaluated=len(evaluations),
            critical_count=counts["CRITICAL"],
            elevated_count=counts["ELEVATED"],
            safe_count=counts["SAFE"],
            unavailable_count=counts["UNAVAILABLE"],
            horizon_days=horizon_days,
            evaluated_at=datetime.now(timezone.utc).isoformat(),
        )

        return PlannerRecommendationsResponse(
            summary=summary,
            items=paged_items,
            total=total_filtered,
            page=page,
            page_size=page_size,
            total_pages=total_pages,
        )

    def evaluate_sku(
        self,
        db: Session,
        *,
        request: EvaluateSkuRequest,
        provenance: Optional[RequestProvenance] = None,
    ) -> EvaluateSkuResponse:
        """Evaluates a single M01 SKU with full calculation transparency."""
        self._validate_horizon(request.horizon_days)

        if request.product_id is None and not request.stock_code:
            raise PlannerValidationError("Either 'product_id' or 'stock_code' must be provided.")

        stmt = select(Product, Inventory).outerjoin(Inventory, Inventory.product_id == Product.id)
        if request.product_id is not None:
            stmt = stmt.where(Product.id == request.product_id)
        else:
            stmt = stmt.where(Product.stock_code == request.stock_code.strip())

        row = db.execute(stmt).first()
        if row is None:
            target = request.product_id if request.product_id is not None else request.stock_code
            raise PlannerSkuNotFoundError(f"M01 Product '{target}' not found.")

        product, inv = row
        incoming_map = self._get_incoming_stock_map(db, [product.id])
        evaluation, persisted_id = self.evaluate_single_product(
            db,
            product=product,
            inventory=inv,
            incoming_qty=incoming_map.get(product.id, 0.0),
            horizon_days=request.horizon_days,
            safety_factor_override=request.safety_factor_override,
            persist_forecast=request.persist_forecast,
            provenance=provenance,
        )
        return EvaluateSkuResponse(evaluation=evaluation, persisted_forecast_id=persisted_id)


planner_service = PlannerService()
