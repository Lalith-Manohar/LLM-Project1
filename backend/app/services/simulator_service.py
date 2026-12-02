"""M11 Stage A Stateless Procurement Simulator service (DDR-01, DDR-02, DDR-03)."""

from decimal import Decimal, ROUND_CEILING, ROUND_HALF_UP
from typing import Optional

from sqlalchemy.orm import Session

from app.models.supplier import Supplier
from app.schemas.forecast import ForecastRequest
from app.schemas.simulator import SimulatorCalculateRequest, SimulatorCalculateResponse
from app.services.historical_data_service import (
    DatasetUnavailableError,
    HistoricalDataNotFoundError,
    InsufficientHistoryError,
)
from app.services.inventory_control_service import (
    InventoryNotFoundError,
    m09_inventory_control_service,
)
from app.services.prediction_service import prediction_service
from app.services.supplier_product_service import resolve_supplier_lead_time

_QUANT_4 = Decimal("0.0001")
_QUANT_2 = Decimal("0.01")
_ZERO_4 = Decimal("0.0000")


class SimulatorNotFoundError(LookupError):
    """Raised when the target product, inventory, or supplier does not exist (404)."""


class SimulatorValidationError(ValueError):
    """Raised when forecast input is unavailable or invalid (422)."""


def _to_dec4(val: object) -> Decimal:
    return Decimal(str(val if val is not None else "0")).quantize(_QUANT_4, rounding=ROUND_HALF_UP)


def _to_dec2(val: object) -> Decimal:
    return Decimal(str(val if val is not None else "1.20")).quantize(_QUANT_2, rounding=ROUND_HALF_UP)


class M11SimulatorService:
    """Stateless what-if procurement simulator reusing M02, M09, and M12."""

    def calculate(
        self,
        session: Session,
        payload: SimulatorCalculateRequest,
    ) -> SimulatorCalculateResponse:
        try:
            inv_item = m09_inventory_control_service.get_inventory_by_product_id(
                session, payload.product_id
            )
        except InventoryNotFoundError as exc:
            raise SimulatorNotFoundError(str(exc)) from exc

        if payload.supplier_id is not None:
            supplier = session.get(Supplier, payload.supplier_id)
            if supplier is None:
                raise SimulatorNotFoundError(f"Supplier {payload.supplier_id} not found.")

        if payload.lead_time_override_days is not None:
            lead_time_days: Optional[int] = payload.lead_time_override_days
            lead_time_source = "manual_override"
            resolved_supplier_id = payload.supplier_id
        else:
            lt = resolve_supplier_lead_time(
                session, product_id=payload.product_id, supplier_id=payload.supplier_id
            )
            lead_time_days = lt.lead_time_days
            lead_time_source = lt.source
            resolved_supplier_id = lt.supplier_id

        safety_factor = _to_dec2(
            payload.safety_factor_override
            if payload.safety_factor_override is not None
            else inv_item.safety_factor
        )

        if payload.forecast_override is not None:
            forecast_demand = _to_dec4(payload.forecast_override)
            forecast_source = "manual_override"
        else:
            try:
                prediction_service.ensure_loaded()
                forecast_resp = prediction_service.get_forecast(
                    ForecastRequest(
                        stock_code=inv_item.stock_code,
                        horizons=[payload.forecast_horizon_days],
                    )
                )
            except (
                HistoricalDataNotFoundError,
                InsufficientHistoryError,
                DatasetUnavailableError,
                FileNotFoundError,
                RuntimeError,
                ValueError,
            ) as exc:
                raise SimulatorValidationError(
                    f"ML forecast unavailable for SKU '{inv_item.stock_code}' ({exc}). "
                    "Provide forecast_override to run a manual simulation."
                ) from exc
            raw_pred = forecast_resp.predictions.get(payload.forecast_horizon_days)
            if raw_pred is None:
                raise SimulatorValidationError(
                    f"Forecast horizon {payload.forecast_horizon_days}d missing from prediction output."
                )
            forecast_demand = _to_dec4(raw_pred)
            forecast_source = f"ml_baseline ({forecast_resp.model_version})"

        sim_po_qty = _to_dec4(payload.simulated_po_quantity)

        if lead_time_days is None:
            return SimulatorCalculateResponse(
                product_id=inv_item.product_id,
                stock_code=inv_item.stock_code,
                description=inv_item.description,
                supplier_id=resolved_supplier_id,
                physical_stock=inv_item.physical_stock,
                reserved_stock=inv_item.reserved_stock,
                available_stock=inv_item.available_stock,
                incoming_stock=inv_item.incoming_stock,
                projected_available_stock=inv_item.projected_available_stock,
                forecast_horizon_days=payload.forecast_horizon_days,
                forecast_demand=forecast_demand,
                forecast_source=forecast_source,
                lead_time_days=None,
                lead_time_source="UNAVAILABLE",
                safety_factor=safety_factor,
                lead_time_demand=None,
                replenishment_risk_threshold=None,
                suggested_po_quantity=None,
                simulated_po_quantity=sim_po_qty,
                simulated_ending_stock=None,
                lead_time_risk_status="UNAVAILABLE",
                explanation=(
                    f"Supplier lead time is UNAVAILABLE for {inv_item.stock_code}; "
                    "lead-time replenishment risk and suggested PO quantity cannot be calculated."
                ),
            )

        lead_time_demand = (
            (forecast_demand / Decimal(payload.forecast_horizon_days)) * Decimal(lead_time_days)
        ).quantize(_QUANT_4, rounding=ROUND_HALF_UP)
        threshold = (lead_time_demand * safety_factor).quantize(_QUANT_4, rounding=ROUND_HALF_UP)
        gap = threshold - inv_item.projected_available_stock
        suggested_po_qty = int(gap.to_integral_value(rounding=ROUND_CEILING)) if gap > _ZERO_4 else 0
        simulated_ending = (
            inv_item.projected_available_stock + sim_po_qty - lead_time_demand
        ).quantize(_QUANT_4, rounding=ROUND_HALF_UP)
        risk_status = "AT_RISK" if inv_item.projected_available_stock < threshold else "LOW"

        explanation = (
            f"Lead-Time Demand = ({forecast_demand} / {payload.forecast_horizon_days}d) x {lead_time_days}d "
            f"= {lead_time_demand}; Risk Threshold = {lead_time_demand} x {safety_factor} = {threshold}; "
            f"Projected Available = {inv_item.projected_available_stock}; "
            f"Suggested PO Qty = {suggested_po_qty}."
        )

        return SimulatorCalculateResponse(
            product_id=inv_item.product_id,
            stock_code=inv_item.stock_code,
            description=inv_item.description,
            supplier_id=resolved_supplier_id,
            physical_stock=inv_item.physical_stock,
            reserved_stock=inv_item.reserved_stock,
            available_stock=inv_item.available_stock,
            incoming_stock=inv_item.incoming_stock,
            projected_available_stock=inv_item.projected_available_stock,
            forecast_horizon_days=payload.forecast_horizon_days,
            forecast_demand=forecast_demand,
            forecast_source=forecast_source,
            lead_time_days=lead_time_days,
            lead_time_source=lead_time_source,
            safety_factor=safety_factor,
            lead_time_demand=lead_time_demand,
            replenishment_risk_threshold=threshold,
            suggested_po_quantity=suggested_po_qty,
            simulated_po_quantity=sim_po_qty,
            simulated_ending_stock=simulated_ending,
            lead_time_risk_status=risk_status,
            explanation=explanation,
        )


m11_simulator_service = M11SimulatorService()
